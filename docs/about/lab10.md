# Лабораторна робота № 10 — Фінальна оптимізація та архітектурний огляд

**Платформа опитувань** · ASP.NET Core 10 + EF Core · Redis 8 · PostgreSQL 17 (два шарди, кожен Primary + Replica) · HAProxy 3.4 · k6 1.3.0 · Docker Compose

Повний звіт — [README, розділ «Лабораторна 10»](../../README.md#лабораторна-10-фінальна-оптимізація-та-архітектурний-огляд), звіти й таблиці — [`docs/lab10/`](../lab10/plan.md).
Рішення — ADR [0071](../ai/decisions/0071-lab10-baseline-method.md) (метод baseline і атрибуції), [0072](../ai/decisions/0072-lab10-failures-under-load.md) (відмови під навантаженням).
Вимірювання — одна машина на 8 потоків, по одному потоку на backend і на вузол БД.

---

## 1. Final System Engineering Summary (2.5)

| Поле | Значення |
|---|---|
| Architecture Style | Stateless modular monolith (2 інстанси ASP.NET Core) за HAProxy; Cache-Aside у Redis; шардинг агрегату опитування за `poll_id` на рівні застосунку (2 шарди, 64 buckets); у кожному шарді Primary + асинхронна репліка з розділенням читання й запису |
| Primary Workload Type | Mixed workflow з перевагою читання (каталог, деталі, голос, результати); одне гаряче опитування — write-heavy |
| Stable Throughput | C: **968 RPS** на 200 VU (код лаби 5: 769); читання: 2317 RPS на насиченні, 2655 на 200 VU; голоси в одне опитування: 370 RPS |
| p95 / p99 Latencies | C на 200 VU: **177 / 270 мс** (лаба 5: 376 / 591); C на 100 VU: 38 / 80 мс |
| Saturation Point | C: 200 VU; навантаження ×2 / ×5 — RPS тримається на 880–970, затримка росте, 0 % помилок |
| Main Bottleneck | CPU інстансів застосунку (97–100 %, БД ≈ 50 %), далі — Primary шардів; для одного опитування — гарячий рядок `options.vote_count` |
| Resilience Strategy | HAProxy health checks + `observe layer4` + повтори (безпечний повтор голосу); Primary Fallback і Read-Only Mode; Redis down → результати з Primary; single-flight + distributed lock з lease, TTL jitter, негативний кеш; неповний каталог при втраті шарду; retry-стратегія EF |
| Consistency Model | Strong — транзакційні записи; Read-Your-Own-Writes — результати для всіх (покоління кешу) і читання автора (sticky 5 с); Eventual — анонімний каталог і деталі (відставання ≈ 2 мс) |
| Identified SPOFs | HAProxy; Primary кожного шарду (без автоматичного failover); Shard A як власник `users` і `poll_ids`; один хост і диск стенду |
| Next Scaling Step | Більше інстансів застосунку із запасом N+1 і прогрівом до `/health = 200`; далі розбити гарячий лічильник голосів; далі Patroni / etcd для failover Primary |

## 2. Архітектура і Request Flow (2.1)

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
    wrappingWidth: 400
---
flowchart TB
    C["Client / k6"] -->|":8080"| LB["Load Balancer<br/>HAProxy"]
    subgraph app["Application Instances (stateless)"]
        B1["backend-1<br/>ASP.NET Core"]
        B2["backend-2<br/>ASP.NET Core"]
        SR["Shard Router<br/>(компонент кожного backend)"]
    end
    R["Distributed Cache<br/>Redis: результати, lock, sticky"]
    subgraph shardA["Shard A"]
        PA["Primary A<br/>+ users, poll_ids"]
        RA["Replica A"]
    end
    subgraph shardB["Shard B"]
        PB["Primary B"]
        RB["Replica B"]
    end
    LB --> B1
    LB --> B2
    B2 -.- SR
    B1 -.- SR
    app --> R
    SR -->|"записи, промах кешу"| PA
    SR -->|"записи, промах кешу"| PB
    SR -. "eventual-читання" .-> RA
    SR -. "eventual-читання" .-> RB
    PA -->|"WAL"| RA
    PB -->|"WAL"| RB
```

«Проголосувати → побачити результати» під навантаженням (C, 100 VU, траси Jaeger, медіана / p95):

| Крок | Затримка | Відмова → захист |
|---|---|---|
| HAProxy → backend | ≈ 3.5 мс (у p95 — до ≈ 50 мс черги) | backend упав → виключення за 0.3 с, повтор голосу на іншому вузлі |
| Транзакція голосу в Primary шарду (≈ 5 SQL) | SQL 3.7 / 17.5 мс | Primary недоступний → 503 Read-Only Mode, інший шард працює |
| Інвалідація покоління + sticky у Redis | 0.65 + 0.41 мс | Redis упав → best-effort, голос записано |
| Результати: пошук у Redis, HIT 37 % / MISS 63 % → lock → Primary | сервер 3.7 / 38.5 мс | Redis упав → `BYPASS` з Primary; власник lock упав → відповідь після lease 1 с |

Повна схема (C4 Container) і таблиці кроків — [`docs/lab10/architecture.md`](../lab10/architecture.md).

## 3. Baseline vs Final (2.2)

Код лаби 5 (`09ddfda`) і фінальний код на тому самому стенді, профіль лаби 5, 3 повтори по колу, медіана:

| Метрика | A читання | B запис у гаряче опитування | C повний сценарій |
|---|---|---|---|
| Stable Throughput, RPS | 2045 → 2317 (**+13 %**) | 464 → 370 (−20 %) | 769 → 968 (**+26 %**) |
| p50, мс | 4.6 → 9.4 | 18.7 → 21.3 | 83.5 → 57.4 (−31 %) |
| p95, мс | 40.1 → 23.5 (**−41 %**) | 42.8 → 66.5 | 376.3 → 176.7 (**−53 %**) |
| p99, мс | 62.1 → 35.7 (**−43 %**) | 59.1 → 103.1 | 590.9 → 269.7 (**−54 %**) |
| Error Rate at Saturation, % | 0 → 0 | 0 → 0 | 0 → 0 |
| Saturation Threshold, VUs | 25 → 25 | 10 → 10 | 200 → 200 |

Вузьке місце перемістилося з єдиного PostgreSQL (94–97 %) на backend-и (97–100 %). Запис гірший через спільний
віртуальний диск чотирьох PostgreSQL на стенді. З одним PostgreSQL p99 запису такий самий, як у лаби 5: 31–33 мс
проти 34–42. Таблиці — [`comparison-tables.md`](../lab10/comparison-tables.md), висновки — [`comparison.md`](../lab10/comparison.md).

## 4. Атрибуція і межі масштабованості (2.3)

| Покращення | Механізм | Доказ (драбина L0 → L4, 2 повтори) |
|---|---|---|
| Читання +38 % RPS, −35 % транзакцій БД | Кеш Redis (лаби 2, 4), уже в baseline | Лаба 5, A на 200 VU: 3054 → 4213 RPS без кешу / з кешем (інший стенд — лише відносний ефект) |
| Читання +72 % RPS (E = 0.86), запис гіршає | Другий інстанс за HAProxy (лаби 2–3), уже в baseline | Лаба 5: A 2444 → 4213 RPS, B 365 → 276 RPS |
| Змішане навантаження +20 % RPS, p95 −53 % | Другий шард (лаба 7) | C на 200 VU: 787 → 947 RPS, черга на Primary A 21.5 → 0.5 сесії |
| Читання +26 % до будь-якого перемикача | Денормалізація імені автора (лаба 7) | Той самий CPU PostgreSQL, на 26 % більше RPS |
| Хвіст читання вдвічі коротший | Дві репліки (лаба 7) | A на 200 VU: p95 330 → 182 мс |
| Хвіст читання −13…−21 % | Lock і TTL jitter (лаба 8) | A: p99 295 → 234 мс (ціна: `results` у C 136 → 225 мс) |
| CPU БД −20 % | Auto-prepare (лаба 9) | C: Primary A 70 → 56 %, B 89 → 69 % |
| Читання знято з Primary | Репліка (лаба 6) | Primary 96 → 2 %; RPS той самий, у C репліка майже не працює (sticky) |
| Голоси в одне опитування — без змін | — | Насичення на 10 VU на кожній сходинці (гарячий рядок) |

**Scaling Limits** (C на 400 і 1000 VU, ×2 і ×5): RPS 879–893, помилок 0 %. Backend-и — 98–100 %, бази даних —
47–56 %, Redis — 10 %, HAProxy — 19 %. Перший насичений компонент — інстанси застосунку. Таблиці —
[`attribution-tables.md`](../lab10/attribution-tables.md), висновки — [`attribution.md`](../lab10/attribution.md).

## 5. Відмови, SPOF, консистентність, вартість складності (2.4)

Під навантаженням C на 100 VU: 60 с до, 60 с без компонента, 60 с після повернення, 2 повтори.

| Відмова | Помилки | RPS | p95 до → під час |
|---|---|---|---|
| kill backend-1 | 0 (1–3 не-GET запити всередині вбитого процесу) | −10 % | 43 → 91 мс |
| stop Redis | 0 | −4 % | 54 → 47 мс |
| stop репліки A (C / читання A) | 0 | −10 % / −19 % | 39 → 48 / 23 → 24 мс |

- **Повернення backend-а гірше за відмову:** холодний JIT / PGO, 1–2 хв у 3–5 разів більше CPU на запит. Засіб — запас
  N+1. Деталі — [`failure-scenarios.md`](../lab10/failure-scenarios.md).
- **SPOF:** HAProxy, Primary кожного шарду, Shard A (`users`, `poll_ids`).
- **Консистентність:** Strong — записи; Read-Your-Own-Writes — результати для всіх і читання автора 5 с; Eventual —
  анонімний каталог і деталі.
- **Cost of Complexity:**
  - Final має +3 контейнери PostgreSQL і +63 % коду.
  - При навантаженні / 10 — без шарду B, маршрутизації на репліки й lock.

  Обґрунтування — [`architecture-review.md`](../lab10/architecture-review.md).

## 6. Live-демо (§4: пп. 2–3 процедури)

```bash
export MSYS_NO_PATHCONV=1
C="-f docker-compose.yml -f load-tests/docker-compose.loadtest-lab10.yml"
docker compose down -v && docker compose $C up -d --build --wait

# п. 2 — Live Load Testing, сценарій C, ≈ 3 хв
OVERLAY=load-tests/docker-compose.loadtest-lab10.yml bash load-tests/run.sh scenario-c-workflow live \
  LEVELS=50,100,200 STEP=30 WARMUP=30

# п. 3 — Live Failure: kill backend-1 під навантаженням, ≈ 3.5 хв (також redis, replica)
WARMUP=60 PHASE=30 bash load-tests/failure-under-load.sh backend live
```

Генеральна репетиція з холодного старту (2026-12-02):

```text
step        VUs   RPS     avg ms  p50 ms  p95 ms  p99 ms  max ms  errors %
vus_050       50    346     9.5     5.8    26.3    63.6   219.0     0.00
vus_100      100    679    12.4     6.8    40.5    98.8   302.7     0.00
vus_200      200    970    71.4    57.0   177.0   268.5   548.6     0.00

[04:26:13] backend-1 kill
[04:26:14] haproxy: backend-1 DOWN
[04:26:44] backend-1 start
[04:26:49] haproxy: backend-1 UP
phase      RPS     p50 ms  p95 ms  p99 ms  max ms  errors %
before      664     7.1    41.3    92.6  1021.3     0.01
failure     609    17.4    85.8   170.9  1013.4     0.00
after       458    35.4   263.8   563.2  2159.6     0.00
```
