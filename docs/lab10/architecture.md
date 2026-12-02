# Лаба 10, 2.1 — фінальна архітектура і Request Flow

## C4 — рівень контейнерів (лише реалізовані компоненти)

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
    wrappingWidth: 400
---
flowchart TB
    client["<b>Client</b><br/>[Person / k6]<br/>браузер з React-UI<br/>або генератор навантаження"]

    subgraph host["Docker Compose, одна машина (8 потоків)"]
        lb["<b>Load Balancer</b><br/>[Container: HAProxy 3.4]<br/>єдина точка входу :8080<br/>roundrobin, health checks, observe layer4<br/>повтори; be_vote повторює обірваний голос"]
        web["<b>Web UI</b><br/>[Container: nginx]<br/>статика React"]

        subgraph app["Application Instances — stateless, однаковий образ"]
            b1["<b>backend-1</b><br/>[Container: ASP.NET Core 10]<br/>REST API, JWT"]
            b2["<b>backend-2</b><br/>[Container: ASP.NET Core 10]<br/>REST API, JWT"]
            router["<b>Shard Router</b><br/>[Component у кожному backend]<br/>poll_id → 64 buckets → шард<br/>ReadDb: Primary / Replica, sticky RAW<br/>DbNodeMonitor: проба вузлів щосекунди"]
        end

        redis["<b>Distributed Cache</b><br/>[Container: Redis 8, без persistence]<br/>результати з поколіннями, lock промаху<br/>негативний кеш, sticky-позначки 5 с"]
        jaeger["<b>Jaeger</b><br/>[Container, профіль tracing]<br/>траси OpenTelemetry"]

        subgraph shardB["Shard B"]
            pb["<b>Primary B</b><br/>[Container: PostgreSQL 17]<br/>polls / options / votes своїх buckets"]
            rb["<b>Replica B</b><br/>[Container: PostgreSQL 17]<br/>hot standby, async streaming"]
        end
        subgraph shardA["Shard A"]
            pa["<b>Primary A</b><br/>[Container: PostgreSQL 17]<br/>users, послідовність poll_ids<br/>polls / options / votes своїх buckets"]
            ra["<b>Replica A</b><br/>[Container: PostgreSQL 17]<br/>hot standby, async streaming"]
        end
    end

    client -->|"HTTP :8080"| lb
    lb -->|"/ статика"| web
    lb -->|"/api"| b2
    lb -->|"/api"| b1
    b2 -.- router
    b1 -.- router
    app -->|"RESP"| redis
    app -.->|"OTLP"| jaeger
    router -->|"записи, строгі читання, промах кешу"| pb
    router -->|"записи, строгі читання, промах кешу"| pa
    router -.->|"eventual-читання"| rb
    router -.->|"eventual-читання"| ra
    pb -->|"WAL"| rb
    pa -->|"WAL"| ra
```

- **Shard Router — не окремий контейнер.** Це бібліотека в кожному backend-і (ADR 0055): маршрутизація на рівні
  застосунку, без проксі між backend-ом і БД.
- **Не показано pgAdmin** — він не бере участі в обробці запитів.
- **Ліміти стенду:** backend-и й вузли БД мають по одному потоку, lb і Redis ділять один потік (ADR 0071).

## Request Flow: «проголосувати → побачити результати»

Затримки взято з трас Jaeger під навантаженням: сценарій C, 100 VU, ≈ 640 RPS, Final із трасуванням (ввімкнене
трасування саме коштує ≈ 5 % RPS). Траси — 3000 голосів і 3000 читань результатів за останні 60 с, у
[`traces/`](traces/) (`profiling/traces.py --kind vote|results --window 60`). Затримка на боці клієнта — з k6 того самого
прогону. Формат — медіана / p95.

### 1. `POST /api/polls/{id}/vote` — клієнт бачить 13.2 / 94 мс, сервер — 9.7 / 43 мс

| Крок | Компонент | Затримка | Failure Mode | Fallback / захист |
|---|---|---|---|---|
| 1 | Client → HAProxy → backend (`be_vote`, roundrobin) | ≈ 3.5 мс медіана; у p95 до ≈ 50 мс черги перед обробкою (клієнт мінус серверний спан) | backend упав | `observe layer4`: вузол виключено за 0.3 с; запит, що не дійшов, — на інший вузол; обірваний голос HAProxy повторює (безпечно: одна транзакція + `UNIQUE`, ADR 0037). HAProxy упав — повна недоступність (SPOF) |
| 2 | backend: JWT, валідація, Shard Router (`poll_id` → bucket → шард) | у складі «backend поза SQL і Redis»: 4.5 / 18.6 мс разом з BEGIN / COMMIT, які Npgsql не трасує | — | Роутер у пам'яті, без мережі |
| 3 | Primary шарду: перевірки `SELECT` опитування і варіанта, далі транзакція — `SELECT … FOR UPDATE` наявного голосу і в середньому 2 `UPDATE` (зміна голосу: рядок голосу і лічильники `options.vote_count` старого й нового варіанта; новий голос — `INSERT` + `UPDATE`) | SQL разом 3.7 / 17.5 мс; один запит 0.6 / 3.8 мс; плюс `COMMIT` з fsync WAL (у кроці 2) | Primary шарду недоступний | `DbNodeMonitor` знає про це ще до запиту → одразу 503 Read-Only Mode (ADR 0052); інший шард працює |
| | | | Гаряче опитування: черга на блокуванні рядка `vote_count` | Немає. На насиченні — секунди; межа моделі даних (етап 3) |
| | | | Тимчасова помилка БД | Retry-стратегія EF (ADR 0008) |
| 4 | Redis: інвалідація — `EVAL` (`INCR` покоління + `UNLINK` старого значення) | 0.65 / 5.9 мс | Redis недоступний | Best-effort: голос уже закомічено, клієнт отримує 201 / 200 (ADR 0043) |
| 5 | Redis: sticky-позначка `SETEX` на 5 с (Read-After-Write) | 0.41 / 3.2 мс | Redis недоступний | Позначка не збережеться, але без Redis кожне читання автентифікованого користувача й так іде на Primary (ADR 0051) |

### 2. `GET /api/polls/{id}/results` — клієнт бачить 6.6 / 82 мс, сервер — 3.7 / 38.5 мс

| Крок | Компонент | Затримка | Failure Mode | Fallback / захист |
|---|---|---|---|---|
| 1 | Client → HAProxy (`be_api`) → backend | ≈ 3 мс медіана | backend упав | Як у голосу. GET HAProxy повторює навіть після обриву (`retry-on empty-response`) |
| 2 | Redis: пошук — `EVAL` (покоління + значення під ним одним викликом) | 0.39 / 3.3 мс | Redis недоступний | `X-Cache: BYPASS` — читання прямо з Primary, нічого не пишеться (ADR 0043). Під навантаженням: 0 помилок, результати навіть швидші |
| 3a | **HIT** (у C — лише 37 % запитів: кожен голос інвалідує своє опитування) | — | — | — |
| 3b | **MISS** (63 %): lock `SET NX PX` → повторна перевірка `GET` → Primary шарду: `SELECT` агрегату (`-- results-load`) → `PSETEX` значення під поколінням → звільнення lock `EVAL` | lock 0.27 / 3.3; SQL 0.73 / 4.3; запис 0.50 / 5.5 мс | Власник lock помер | Чекач отримує відповідь після lease 1 с (ADR 0061); максимум очікування 2 с |
| | | | Primary недоступний | Читання з репліки (Primary Preferred), але **без запису в кеш**: застарілий агрегат не потрапить у спільний кеш (ADR 0052) |
| | | | Опитування не існує | Негативний кеш: `not-found` на 30 с ± jitter, далі 404 без БД (ADR 0063) |
| 4 | Відповідь з `X-Cache: HIT / MISS / BYPASS` | — | — | — |

**Консистентність цього шляху.** Голос інкрементує покоління до відповіді клієнту, тож читання результатів, яке
почалося після відповіді, бачить новий голос — це гарантовано всім користувачам, а не лише автору (ADR 0041). Деталі — в
[`architecture-review.md`](architecture-review.md).

### Що видно з трас

- **Голос — це в основному БД, розкидана на кроки.** ≈ 5 SQL-запитів по ≈ 0.6 мс плюс неперехоплені BEGIN / COMMIT
  (fsync). Redis додає ≈ 1 мс. Хвіст p95 (43 мс на сервері, 94 мс у клієнта) — це черги: на CPU backend-ів і на
  гарячому рядку.
- **Результати в змішаному сценарії здебільшого промахуються кешем (63 %).** Голоси постійно інвалідують ті самі
  6 опитувань. Тому lock і його очікування стоять на шляху більшості читань. Це пояснює, чому на етапі 3 lock погіршив
  `results` у C, а без Redis результати швидші.
- **Каталог перевіряє sticky-позначку двічі:** `EXISTS` для кожного шарду (2.0 на запит, 0.38 мс кожна, паралельно).
  Це дрібна надмірність: позначку можна читати один раз на запит. Не виправлено — вона на 0.4 мс із 5.3 мс медіани.

## Request Flow каталогу (для порівняння, той самий прогін)

`GET /api/polls?status=active` — сервер 5.3 / 19 мс. Scatter-gather на обидва шарди паралельно, по 2 `SELECT` на шард
(сторінка і `count`, 1.05–1.13 / 4.8 мс кожен), SQL wall 3.3 мс. Потім сторінки зливаються в backend-і (1.2 мс).
Якщо шард лежить, приходить неповна сторінка з `X-Shard-Unavailable` (ADR 0057).
