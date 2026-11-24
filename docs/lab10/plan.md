# Лабораторна 10 (Final Optimization & Architecture Review) — план за етапами

> Вимоги: [`docs/labs/Lab10 - Final Optimization.md`](../labs/Lab10%20-%20Final%20Optimization.md).
> Лабу виконує Учасник 1 сам (за згодою обох учасників). Гілка `lab10/final` від `main` (лаби 1–9 уже там,
> `b6c1af0`). ADR лаби 10 — з 0071 поспіль. Робимо лише те, що вимагає методичка, і мінімум, щоб це показати.
> Хто що захищає (чи бере Учасник 2 частини лаб 7 і 9) — узгодити після роботи; guide пишеться так, щоб усе міг
> захистити один учасник, а частини лаб 7 і 9 позначені окремо.

## Вихідна точка

- **Фінальна система вже вся в коді:** HAProxy → `backend-1/2` (`backend-3` у профілі `scale`) → Redis (кеш
  результатів з поколіннями, distributed lock, негативний кеш, sticky Read-After-Write) → Shard Router (`Buckets`, 64)
  → Shard A (Primary + Replica, також `users`) і Shard B (Primary + Replica); Npgsql auto-prepare; Jaeger у профілі
  `tracing`.
- **Baseline лаби 5 знято на іншій машині** (24 vCPU Учасника 2, `docker-compose.loadtest.yml`). Машина цієї лаби і
  захисту — 8 логічних потоків, ≈ 7.7 ГБ для Docker. Абсолютні числа лаби 5 з новими не порівнюються (як і в лабах 6,
  8), тому baseline перезнімається в тій самій серії, що й фінальна система.
- **Вимикачі кожного покращення вже є:** `SHARD_COUNT`, `READ_REPLICA_ENABLED`, `STICKY_TTL_SECONDS`,
  `RESULTS_STAMPEDE_PROTECTION`, `RESULTS_NEGATIVE_CACHING`, `DB_MAX_AUTO_PREPARE`.
- **Головне вузьке місце лаби 5 — блокування рядків `options.vote_count` гарячого опитування — жодна лаба не
  прибрала:** шардинг розносить різні опитування, а одне вірусне лишається на одному шарді. Очікуємо, що запис у
  гаряче опитування майже не зміниться — це і є відповідь на Main Bottleneck / Scaling Limits.
- Відмови вже перевіряються окремими скриптами (`lb-failover.py`, `kill-test.py`, `redis-outage-check.py`,
  `db-failure-check.py`), але без k6-навантаження; лаба 10 вимагає відмову під навантаженням.

## Етап 0. Методичка, план, карта знань — ✅

- Методичка як Markdown у `docs/labs/`, цей план, рядок у карті знань `CLAUDE.md`, `status.md`.

## Етап 1. Стенд і два baseline (підготовка до 2.2, 2.3)

**Baseline = справжній код лаби 5 + вимикачі** (рішення 2026-11-24, [ADR 0071](../ai/decisions/0071-lab10-baseline-method.md)):

- **Колонка «Lab 5 Baseline» у таблиці 2.2 — код коміту `09ddfda`** (merge PR #14): один PostgreSQL, без шардів,
  реплік, lock, негативного кешу й auto-prepare. Окремий `git worktree` поза репозиторієм, власний образ
  `polling-platform/backend:lab5` (обидва compose називають образ `backend:latest` — інакше збірка одного затре інший),
  overlay під 8 потоків для старого compose. Сценарії `scenario-a/b/c` і `lib.js` з лаби 5 не змінювались — ті самі.
- **«Драбина» для атрибуції (2.3) — поточний код з вимикачами**, щоразу вмикаємо одне покращення:

  | Сходинка | Що ввімкнено | Вимикачі |
  |---|---|---|
  | L0 | нічого (поведінка лаби 5) | `SHARD_COUNT=1`, `READ_REPLICA_ENABLED=false`, `STICKY_TTL_SECONDS=0`, `RESULTS_STAMPEDE_PROTECTION=SingleFlight`, `RESULTS_NEGATIVE_CACHING=false`, `DB_MAX_AUTO_PREPARE=0` |
  | L1 | + репліка (лаба 6) | `READ_REPLICA_ENABLED=true`, `STICKY_TTL_SECONDS=5` |
  | L2 | + другий шард (лаба 7) | `SHARD_COUNT=2` |
  | L3 | + lock і негативний кеш (лаба 8) | `Lock`, `RESULTS_NEGATIVE_CACHING=true` |
  | L4 = Final | + auto-prepare (лаба 9) | `DB_MAX_AUTO_PREPARE=20` (усе за замовчуванням) |

  L0 близько до коду лаби 5 — доказ, що вимикачі чесні; різниця між ними — ціна «сплячих» механізмів (Shard Router,
  зайві контейнери, `pg_stat_statements`).
- **Overlay `load-tests/docker-compose.loadtest-lab10.yml`**: ті самі ліміти на ті самі компоненти в обох конфігураціях
  (backend-и, lb, Redis, Primary Shard A), додаткові вузли БД фінальної системи — на потоках, які baseline не
  використовує; це різниця архітектур, а не стенду, і вона записується у звіт. Розкладку (і скільки потоків лишається
  k6) вирішує пілотний прогін: k6 не повинен сам упертися в CPU.
- Пілот: по одному короткому прогону A / B / C на Lab 5 і Final — стенд стартує, генератор не насичений, числа
  правдоподібні.

## Етап 2. Baseline vs Final (2.2)

- `load-tests/series-lab10.sh`: свіжий стек на кожен прогін (ADR 0047), профіль лаби 5 (warm-up 20 с → 10 / 25 / 50 /
  100 / 200 VU × 40 с), сценарії A, B, C + C розширений до 400 / 800 VU (`SEED_USERS=800`) — для Saturation Threshold;
  Lab 5 і Final — по 3 повтори по колу (як у лабі 8), формат медіана [min–max].
- Звіт `series-lab10-report.py` → таблиця з методички для кожного сценарію (Stable RPS, p50, p95, p99, Error Rate at
  Saturation, Saturation Threshold, приріст %) + ресурси компонентів по ступенях.
- `docs/lab10/comparison.md`.

## Етап 3. Атрибуція і межі масштабованості (2.3)

- Драбина L0 → L4, A / B / C, по одному прогону (повтор, де різниця сходинок < 10 % — її не вважаємо доведеною).
  Таблиця «покращення → механізм → доказ» (наприклад: читання деталей / каталогу → репліка і шарди; каталог → auto-prepare;
  p99 під інвалідаціями → lock; запис у гаряче опитування → нічого).
- Scaling Limits: фінальна система під навантаженням ×2–5 від свого максимуму; за ресурсами (CPU по контейнерах, PG
  `Lock` / active) — який компонент насичується першим для читання, запису і каталогу.

## Етап 4. Відмови під навантаженням, SPOF, консистентність, вартість складності (2.4)

- `load-tests/failure-under-load.sh <backend|redis|replica>`: сценарій C на стабільному рівні, фази «до / відмова /
  після відновлення» як окремі k6-scenario; на початку другої фази — `docker compose stop`, на початку третьої —
  `start`. Таблиця по фазах: RPS, p95, p99, помилки — Graceful Degradation. Той самий скрипт — для live failure на захисті.
- SPOF: HAProxy (один), Primary кожного шарду (без автоматичного failover — Read-Only Mode), Shard A як власник `users`
  (логін і записи), Redis (деградує до БД) — і чому не усунуто (Keepalived / VRRP, Patroni, Sentinel — вартість).
- Consistency: класифікація кожного читання (Eventual / Stale Read, Read-Your-Own-Writes, Strong) з посиланнями на
  ADR 0050, 0051, 0041.
- Cost of Complexity: що дав кожен шар і що прибрати при навантаженні / 10 (з числами драбини).
- `docs/lab10/failure-scenarios.md`, `docs/lab10/architecture-review.md`.

## Етап 5. Архітектура і Request Flow (2.1)

- C4 Container діаграма (Mermaid) лише з реалізованих компонентів.
- Request Flow «проголосувати → побачити результати»: LB → backend (JWT) → Shard Router → Primary шарду (транзакція,
  `FOR UPDATE`) → інвалідація покоління в Redis → sticky → `GET /results` (HIT / MISS → lock → Primary). На кожному кроці
  — затримка з трас Jaeger під навантаженням (`profiling/traces.py`), Failure Mode і Fallback.
- `docs/lab10/architecture.md`.

## Етап 6. Final Engineering Summary, README, захист (2.5, §3, §4)

- Final System Engineering Summary, README «Лабораторна 10» (схема, flow, таблиця порівняння, атрибуція, SPOF,
  консистентність, вартість складності, summary).
- `docs/lab10-guide.md` (презентація, live load test, live failure, Q&A), `docs/about/lab10.md`.
- Генеральна репетиція з холодного старту на цій машині; `labs/lab10-summary.md` після захисту.
