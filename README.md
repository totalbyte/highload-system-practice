# Платформа опитувань — Highload Systems Practice

Наш варіант — платформа опитувань у реальному часі. Проєкт розвивається від лаби 1 (MVP) до лаби 10 (фінальна оптимізація й архітектурний огляд); методички та дизайн-документи — у [`docs/`](docs/).

> **Розгорнутий посібник до лаби 1** (архітектура, логіка, обґрунтування рішень, питання на захист): [`docs/lab1-guide.md`](docs/lab1-guide.md).
>
> **Посібник до захисту лаби 2** (stateless, аудит стану, сценарій захисту з командами, питання на захист): [`docs/lab2-guide.md`](docs/lab2-guide.md).
>
> **Посібники до захисту лаб 3 і 4** (шпаргалка, сценарій за пунктами процедури, питання на захист): [`docs/lab3-guide.md`](docs/lab3-guide.md), [`docs/lab4-guide.md`](docs/lab4-guide.md); сторінки для викладача — [`docs/about/`](docs/about/lab4.md).
>
> **Посібник до захисту лаби 6** (реплікація, сценарій захисту, теорія: синхронна / асинхронна реплікація, Split-Brain, CAP, PACELC, Raft): [`docs/lab6-guide.md`](docs/lab6-guide.md); сторінка для викладача — [`docs/about/lab6.md`](docs/about/lab6.md).
>
> **Посібник до захисту лаби 7** (шардинг, сценарій захисту, теорія: партиціювання / шардинг / реплікація, distributed JOIN, 2PC, Saga, Consistent Hashing): [`docs/lab7-guide.md`](docs/lab7-guide.md); сторінка для викладача — [`docs/about/lab7.md`](docs/about/lab7.md).
>
> **Посібник до захисту лаби 8** (stampede, lock, avalanche, negative caching, сценарій захисту, теорія: Redlock, Bloom filter, XFetch): [`docs/lab8-guide.md`](docs/lab8-guide.md); сторінка для викладача — [`docs/about/lab8.md`](docs/about/lab8.md).
>
> **Посібник до захисту лаби 9** (профілювання: цикл Symptom → Root Cause, Sampling vs Instrumentation, prepared statements, компроміси): [`docs/lab9-guide.md`](docs/lab9-guide.md); сторінка для викладача — [`docs/about/lab9.md`](docs/about/lab9.md), артефакти — [`profiling/`](profiling/README.md).
>
> **Посібник до захисту лаби 10** (фінальний огляд: архітектура і Request Flow, live load test, live failure, SPOF, консистентність, вартість складності): [`docs/lab10-guide.md`](docs/lab10-guide.md); сторінка для викладача — [`docs/about/lab10.md`](docs/about/lab10.md), звіти — [`docs/lab10/`](docs/lab10/plan.md).
>
> Контекст для учасників і AI-агентів: [`CLAUDE.md`](CLAUDE.md) → [`docs/ai/`](docs/ai/status.md) (стан, рішення/ADR, контракти, runbook, журнал сесій).

**Стек:** C# / ASP.NET Core 10 · EF Core 10 + Npgsql · PostgreSQL 17 (два шарди, кожен Primary + Replica) · Redis 8 (розподілений кеш) · HAProxy 3.4 · JWT · FluentValidation · Docker Compose

## Швидкий старт

Потрібен лише Docker.

```bash
docker compose up -d --build
```

| Що | Адреса |
|---|---|
| API (через балансувальник HAProxy) | http://localhost:8080 |
| Swagger UI | http://localhost:8080/swagger |
| Health check | http://localhost:8080/health |
| Статистика балансувальника | http://localhost:8404/stats |
| PostgreSQL (з хоста) | Primary `localhost:5433`, Replica `localhost:5435` (лише читання), БД/користувач/пароль `polling` |
| Redis (з хоста) | `localhost:6379`; консоль — `docker compose exec redis redis-cli` |
| Adminer (опційно) | `docker compose --profile tools up -d` → http://localhost:8081 |
| pgAdmin 4 | http://localhost:5050 (піднімається разом зі стеком, ~40 с), сервер `polling (docker)` уже додано, пароль БД `polling` |

Стек запускає два однакові інстанси backend з одного образу за балансувальником HAProxy (лаба 3); назовні відкритий лише балансувальник, заголовок `X-Instance-ID` у кожній відповіді показує, який інстанс її обробив (`backend-1` / `backend-2`). Третій інстанс — `docker compose --profile scale up -d`. При старті backend сам застосовує міграції та заповнює порожню БД тестовими даними. Жодних ручних кроків не потрібно. Значення за замовчуванням можна перевизначити через `.env` (див. [`.env.example`](.env.example)).

```bash
docker compose restart postgres   # дані переживають перезапуск БД (named volume pgdata)
docker compose down -v            # повне очищення, включно з даними
```

### Тестові дані (сід)

| Дані | Значення |
|---|---|
| Користувачі | `user001@example.com` … `user500@example.com`, пароль `Password123!` |
| Опитування | 50 шт.: ~70% active, ~15% closed, ~15% draft, з голосами |
| Опитування #1 | «гаряче»: active, без голосів, `allowVoteChange = true` — ціль для write-сценарію в лабі 5 |

Генератор детермінований (фіксований seed), тож холодний старт дає ті самі дані.

### Локальна розробка без Docker для backend

```bash
docker compose up -d postgres redis
dotnet run --project src/PollingPlatform.Api   # http://localhost:5094/swagger, середовище Development
```

Нова міграція: `dotnet ef migrations add <Name> --project src/PollingPlatform.Api -o Data/Migrations`.

## API

Формат — JSON; помилки — RFC 7807 `application/problem+json`. Колекція запитів для демо: [`requests/polls.http`](requests/polls.http).

| Method | Endpoint | Auth | Призначення |
|---|---|---|---|
| POST | `/api/auth/register` | — | Реєстрація |
| POST | `/api/auth/login` | — | Вхід, повертає JWT |
| GET | `/api/auth/me` | JWT | Поточний користувач |
| POST | `/api/polls` | JWT | Створити опитування з варіантами (status `draft`) |
| GET | `/api/polls?status=&creatorId=&page=&pageSize=` | — | Список з фільтрами та пагінацією |
| GET | `/api/polls/{id}` | — | Деталі опитування та варіанти |
| PATCH | `/api/polls/{id}/publish` | автор | `draft → active` |
| PATCH | `/api/polls/{id}/close` | автор | Дострокове закриття, `active → closed` |
| DELETE | `/api/polls/{id}` | автор | Видалити (лише `draft`) |
| POST | `/api/polls/{id}/vote` | JWT | Проголосувати: 201 — новий голос, 200 — змінений або повторний |
| GET | `/api/polls/{id}/results` | — | Агреговані результати (голоси та відсотки) |
| GET | `/health` | — | Готовність сервісу та стан БД |

Кожна відповідь містить заголовок `X-Instance-ID` з ідентифікатором інстансу, який її обробив (hostname контейнера або змінна `INSTANCE_ID`).

**Правила видимості:** чернетку бачить лише її автор, для інших вона повертає 404. Непублічне опитування (`isPublic = false`) не показується в загальному списку, але доступне за прямим посиланням.

**Коди помилок:**

| Код | Коли |
|---|---|
| 400 | Запит неможливо розпарсити (битий JSON, невірний тип) |
| 401 | Немає токена або токен невалідний; невірний логін |
| 403 | Дія над чужим опитуванням |
| 404 | Опитування не існує або це чужа чернетка |
| 409 | Недопустимий перехід статусу; дублікат email чи username; повторний голос; голос поза часовим вікном |
| 422 | Валідація полів |
| 503 | БД тимчасово недоступна (транзієнтний збій після вичерпання повторів EF) або недоступний Redis при читанні результатів |

**Голосування:** один голос на користувача на опитування — гарантує унікальний індекс `(poll_id, user_id)`, а не перевірка в коді. Якщо `allowVoteChange = true`, повторний запит змінює голос (200), а повтор того самого варіанта ідемпотентний і не змінює лічильники. Голос поза вікном `startsAt … endsAt` повертає 409 навіть для опитування зі статусом `active` — фонового закривача немає.

## Модель даних

```mermaid
erDiagram
    users ||--o{ polls : creates
    polls ||--|{ options : has
    polls ||--o{ votes : receives
    options ||--o{ votes : chosen_in
    users ||--o{ votes : casts
    users {
        bigint id PK
        varchar username UK
        varchar email UK
        varchar password_hash
        timestamptz created_at
    }
    polls {
        bigint id PK
        bigint creator_id FK
        varchar title
        varchar status
        bool is_public
        bool allow_vote_change
        timestamptz starts_at
        timestamptz ends_at
    }
    options {
        bigint id PK
        bigint poll_id FK
        varchar text
        int position
        int vote_count
    }
    votes {
        bigint id PK
        bigint poll_id FK
        bigint option_id FK
        bigint user_id FK
        timestamptz created_at
    }
```

Ключові обмеження:

- `UNIQUE(poll_id, user_id)` на `votes` гарантує один голос від користувача на опитування.
- `UNIQUE(poll_id, position)` на `options`.
- CHECK на `polls.status` і на умову `starts_at < ends_at`.
- `vote_count >= 0`.

Схема описана EF-міграціями в [`src/PollingPlatform.Api/Data/Migrations`](src/PollingPlatform.Api/Data/Migrations).

## Архітектура (Lab 2)

C4 Component Diagram: сервісний шар — два однакові stateless-інстанси з одного образу, весь стан — у централізованих сховищах. Компоненти показано для `backend-1`; `backend-2` — та сама збірка з тими самими компонентами.

```mermaid
flowchart LR
    Client["Клієнт<br/>curl / Swagger / REST Client"]

    subgraph app-network [app-network]
        subgraph B1 ["Контейнер backend-1 :8080 (stateless)"]
            MW["Middleware<br/>валідація JWT, X-Instance-ID"]
            CTRL["Контролери<br/>Auth / Polls / Votes / Results"]
            SVC["Сервіси<br/>AuthService, PollService,<br/>VoteService, ResultsService"]
            RC["ResultsCache<br/>клієнт Redis"]
            DBC["AppDbContext<br/>EF Core + пул Npgsql"]
            DP["DataProtection<br/>ключі в Redis"]
            HC["/health<br/>перевірка PostgreSQL"]
            MW --> CTRL --> SVC
            SVC --> DBC
            SVC --> RC
        end
        B2["Контейнер backend-2 :8082 (stateless)<br/>той самий образ і компоненти"]
        PG[("PostgreSQL 17<br/>користувачі, опитування,<br/>варіанти з vote_count, голоси<br/>volume pgdata")]
        RD[("Redis 8<br/>кеш результатів<br/>results:{pollId}, TTL 10 с;<br/>ключі DataProtection")]
    end

    Client -->|HTTP/JSON + JWT| MW
    Client -->|HTTP/JSON + JWT| B2
    DBC -->|SQL, транзакції, блокування рядків| PG
    HC -->|SELECT 1| PG
    RC -->|GET / SET / DEL| RD
    DP -->|ключі| RD
    B2 -->|SQL| PG
    B2 -->|кеш, ключі| RD
```

- **Між запитами в процесі нічого не лишається:** бізнес-дані — у PostgreSQL, кеш результатів і ключі DataProtection — у Redis, ідентичність користувача — у JWT на боці клієнта. Тому будь-який інстанс обробить будь-який запит, і будь-який можна вбити без втрати даних.
- **Однакова конфігурація:** обидва інстанси — один YAML-якір у `docker-compose.yml` (той самий JWT-секрет і рядки підключення); відрізняються лише `INSTANCE_ID` і портом ([ADR 0021](docs/ai/decisions/0021-redis-and-two-backend-instances.md)).
- **Узгодженість записів** тримає PostgreSQL: транзакція «голос + лічильник», `UNIQUE(poll_id, user_id)`, `FOR UPDATE`; міграції й сід при одночасному старті серіалізуються блокуваннями в БД ([ADR 0022](docs/ai/decisions/0022-concurrent-startup-verified.md)).
- **Балансувальника ще немає** (стан лаби 2): клієнт сам обирає інстанс портом. З лаби 3 перед пулом стоїть HAProxy — схема в розділі «Лабораторна 3 → Архітектура і розгортання з балансувальником».

## Структура репозиторію

```
src/PollingPlatform.Api/
  Auth/          JWT, реєстрація/логін, ClaimsPrincipal.GetUserId()
  Polls/         CRUD і життєвий цикл опитувань
  Votes/         голосування: транзакція + атомарний лічильник
  Results/       агреговані результати і їхній кеш (з лаби 2 — у Redis)
  Domain/        сутності User, Poll, PollOption, Vote
  Data/          DbContext, конфігурації EF, міграції, сід
  Sharding/      Shard Router (лаба 7): poll_id → шард, контексти шардів
  Common/        бізнес-винятки → HTTP-коди, обробник помилок, X-Instance-ID
frontend/       веб-інтерфейс (React + Vite + TypeScript), у стеку — контейнер web (nginx) за HAProxy, http://localhost:8080
docker-compose.yml        стек: lb (HAProxy), web, backend-1/2 (+ backend-3 у профілі scale), postgres + postgres-replica (Shard A),
                          postgres-shard-b + postgres-shard-b-replica (Shard B), redis, pgAdmin
docker-compose.debug.yml  лише для налагодження: порти 8091–8093 до окремих інстансів
haproxy/         конфіг балансувальника (haproxy.cfg)
postgres/        налаштування реплікації (лаба 6): роль і слот на Primary, pg_basebackup на Replica
requests/        колекції запитів для демо (polls.http, cross-instance.http)
scripts/         перевірки й експерименти лаб 2–6 (lb-algorithm.sh, lb-distribution.py, lb-failover.py, cross-instance.sh,
                 load.py, cache-demo.py, cache-race-check.py, replication-check.py, rw-routing-check.py, stale-read-demo.py,
                 db-failure-check.py та ін.; Python — лише стандартна
                 бібліотека, запуск — у runbook)
docs/            методички та дизайн-документи
docs/lab2/, docs/lab3/  розподіл задач лаб 2 і 3 між учасниками
docs/lab4/       задачі лаби 4 (виконує Учасник 1)
docs/lab6/       план лаби 6 і порівняльний звіт Single Primary / Primary + Replica (виконує Учасник 1)
docs/lab7/       план лаби 7 і звіти: розподіл і Hot Shard, Cross-Shard, решардинг, Single Node / шарди (виконує Учасник 2)
docs/lab8/       план лаби 8, Failure Modes і Resilience Profile (виконує Учасник 1)
docs/lab9/       план лаби 9 (виконує Учасник 2)
docs/lab10/      план, звіти й таблиці лаби 10 (виконує Учасник 1)
profiling/       лаба 9: збір доказів (collect.sh), flame graph, A/B-серія, pgbench; артефакти до / після оптимізації
docs/ai/         контекст для AI-агентів: стан, ADR, контракти, runbook, журнал сесій
CLAUDE.md        точка входу для Claude Code
```

## Розподіл відповідальності (RACI)

R — Responsible, A — Accountable, C — Consulted, I — Informed.

| Модуль | Учасник 1 | Учасник 2 |
|---|---|---|
| Каркас, Docker, мережі, volumes | R/A | I |
| Схема БД, міграції, сід | R/A | C |
| Автентифікація (JWT) | R/A | I |
| CRUD і життєвий цикл опитувань | R/A | I |
| Голосування (POST /vote) | I | R/A |
| Результати + кеш | I | R/A |
| Обробка помилок | C | R/A |
| Bottleneck Analysis | C | R/A |
| README, OpenAPI, схема C4 | R | R |
| Лаба 2: Redis, два інстанси, одночасний старт | R/A | C |
| Лаба 2: ключі DataProtection у Redis | R/A | I |
| Лаба 2: кеш результатів у Redis | C | R/A |
| Лаба 2: аудит стану | R (платформа) | R/A (голосування, результати) |
| Лаба 2: Stateless Request Flow | I | R/A |
| Лаба 2: cross-instance перевірка | R/A | C |
| Лаба 2: тест втрати інстансу | C | R/A |
| Лаба 3: HAProxy, інкапсуляція, пул інстансів, бюджет з'єднань | R/A | C |
| Лаба 3: health checks, повтори, відмова вузла (читання) | R/A | C |
| Лаба 3: алгоритми балансування, live-перемикання, статистика розподілу | R/A | C |
| Лаба 3: затримка, генератор навантаження, RR vs Least Connections | C | R/A |
| Лаба 3: відмова вузла під час запису, scale-out, наступний bottleneck | C | R/A |
| Лаба 3: схема, розгортання, SPOF | R/A | C |
| Лаба 4 (за домовленістю виконує Учасник 1): вибір об'єкта кешування, ключі, TTL, інвалідація | R/A | C (рев'ю) |
| Лаба 4: `X-Cache`, fallback на БД, захист від Cache Stampede | R/A | C (рев'ю) |
| Лаба 4: заміри, демо- і перевірочні скрипти, схема, документація | R/A | C (рев'ю) |
| Лаба 6 (за домовленістю виконує Учасник 1): топологія реплікації, Read/Write Separation, Read-After-Write | R/A | C (рев'ю) |
| Лаба 6: відмови вузлів БД, порівняння продуктивності, схема, документація | R/A | C (рев'ю) |

## High-Load сценарій

Пікова операція системи — **масове голосування в одне опитування в останні хвилини перед його завершенням**: тисячі конкурентних `POST /api/polls/{id}/vote`, кожен з яких перевіряє унікальність голосу і оновлює лічильник, плюс паралельний потік `GET /results` для лайв-дашборду. Ціль для навантажувального тесту — «гаряче» опитування #1 із сіду.

## Bottleneck Analysis

Формат: **Компонент / Root Cause / Симптоматика**. Аналіз теоретичний (лаба 1); кількісне підтвердження — у лабі 5.

### 1. Оновлення лічильника `options.vote_count`

- **Компонент:** `UPDATE options SET vote_count = vote_count + 1` у транзакції `POST /vote` — рядок одного популярного варіанта.
- **Root Cause:** Lock Contention. Усі голоси за один варіант оновлюють **той самий рядок**; row-level lock у PostgreSQL серіалізує їх, і паралельність на цій ділянці вироджується в чергу. Голоси за різні варіанти конкурують лише за `votes` (вставки в різні сторінки індексу дешевші).
- **Симптоматика:** зростання p99 на `POST /vote` при майже незмінному p50, черга транзакцій у `pg_locks`, `lock_waits` у логах, у гіршому разі — deadlock або statement timeout.
- **Стан:** інкремент виконується на рівні SQL (не load-modify-save), а зміна голосу блокує рядок голосу користувача (`SELECT … FOR UPDATE`) і оновлює два лічильники в порядку зростання id (ADR 0017). Без блокування паралельні зміни голосу одним користувачем розсинхронізовували лічильники по варіантах (або падали з 500 на `CHECK vote_count >= 0`), хоча загальна `SUM(vote_count) = COUNT(votes)` зберігалася, — тому перевіряти треба **по кожному варіанту**, а не сумою. Перевірено: 200 паралельних голосів різних користувачів, 40 паралельних змін голосу одним користувачем, 100 зустрічних змін (A→B і B→A) — лічильники точні, deadlock немає. Серіалізація на рядку популярного варіанта лишається і є головним кандидатом на точку насичення в лабі 5.

### 2. `GET /results` як read-intensive навантаження

- **Компонент:** ендпоінт агрегованих результатів — найчастіше читання (дашборд оновлюється в усіх глядачів одночасно).
- **Root Cause:** без кешу кожен запит іде в БД по агрегат. Читань на порядок більше, ніж записів, тож саме вони з'їдають CPU та I/O основної БД.
- **Симптоматика:** падіння Throughput/RPS, зростання CPU і I/O Wait на контейнері БД, деградація *усіх* ендпоінтів, бо вони ділять один connection pool.
- **Стан:** пом'якшено на двох рівнях — агрегат читається з денормалізованого `vote_count` (без `COUNT`/`JOIN` по `votes`), а відповідь кешується з явною інвалідацією на голос, publish, close і delete. У лабі 1 кеш був **навмисно локальним** (ADR 0013); у лабі 2 він розійшовся між інстансами і переїхав у Redis (ADR 0026), а в лабі 4 оформиться як Cache-Aside зі схемою ключів, обґрунтуванням TTL і fallback на БД.

### 3. Вичерпання пулу з'єднань до БД

- **Компонент:** пул Npgsql між backend і PostgreSQL (спільний для всіх ендпоінтів).
- **Root Cause:** Connection Pool Exhaustion. Транзакції з п.1 тримають з'єднання довше, ніж зазвичай, бо чекають на лок. При сплеску голосів вільні з'єднання закінчуються, і запити стають у чергу ще до того, як дійдуть до БД.
- **Симптоматика:** час очікування з'єднання в метриках пулу, таймаути на рівні API, різке зростання Error Rate при майже незавантаженому CPU БД — класична ознака, що вузьке місце не в обчисленнях, а в очікуванні.
- **Стан:** пул обмежено до 30 з'єднань на інстанс (`Maximum Pool Size`, змінна `DB_MAX_POOL_SIZE`, ADR 0018). Раніше пул Npgsql за замовчуванням (100) дорівнював `max_connections` PostgreSQL (100): після навантаження один інстанс забирав усі з'єднання, і БД відмовляла навіть `psql` (`too many clients already`); з двома інстансами в лабі 2 це була б гарантована відмова. Правило: *інстанси × розмір пулу ≤ `max_connections` − 3*. Тепер надлишкові запити чекають на вільне з'єднання в пулі — саме це очікування і є вимірюваною формою цього bottleneck у лабі 5. Транзієнтні збої БД повертають **503**, а не 500, а `/health` відповідає не довше 2 с (ADR 0019), — у лабі 3 за ним балансувальник вимикатиме вузол.

### 4. N+1 при створенні опитування з багатьма варіантами

- **Компонент:** `POST /api/polls` з до 20 варіантами.
- **Root Cause:** наївний ORM-код вставляє кожен варіант окремим запитом — N round-trip до БД замість одного.
- **Симптоматика:** латентність створення росте лінійно з кількістю варіантів; на тлі мережевої затримки до БД саме round-trip, а не сама вставка, домінує в часі відповіді.
- **Стан:** усунено — опитування і всі його варіанти зберігаються одним `SaveChanges`, EF відправляє їх батчем (ADR 0007). Залишено в аналізі як приклад проблеми, яку легко внести назад необережною правкою.

## Лабораторна 2: Stateless-архітектура

Вимоги — [`docs/labs/Lab2 - Stateless Architecture.md`](docs/labs/Lab2%20-%20Stateless%20Architecture.md), розподіл задач — [`docs/lab2/`](docs/lab2/). Кожен підрозділ заповнює вказаний учасник у своїй гілці.

### Аудит стану

Класифікація за трьома категоріями методички: **Ephemeral / Local Safe**, **Shared / Externalized**, **Critical Stateful Dependencies** (підлягають вилученню). Пройдено весь `src/` і `Program.cs` — по коду, з пошуком `static`, singleton-реєстрацій, `Concurrent*`, `IMemoryCache`, блокувань, таймерів, фонових задач, роботи з файлами й сесій. Платформну частину (Auth, опитування, старт БД, інфраструктура) аудитував Учасник 1, голосування й результати — Учасник 2.

| Елемент | Модуль | Категорія | Обґрунтування |
|---|---|---|---|
| Кеш результатів: `ResultsCache` поверх `IMemoryCache` | Results | **Critical** → усунено | Агрегат жив у пам'яті процесу, інвалідація доходила лише до інстансу, що обробив запис; інший до 10 с віддавав старе. Тепер Redis ([ADR 0026](docs/ai/decisions/0026-results-cache-in-redis.md)) |
| Рішення про доступ у кешованому записі (`Status`, `CreatorId`) | Results | **Critical** → усунено разом з кешем | Після publish на одному інстансі інший до 10 с повертав стороннім 404 замість результатів |
| Ключі DataProtection у файловій системі контейнера | Платформа | **Critical** → усунено | У кожного інстансу свій набір ключів, зникає з контейнером. Тепер Redis ([ADR 0023](docs/ai/decisions/0023-dataprotection-keys-in-redis.md)) |
| Сесії та ідентичність користувача | Auth | **Shared / Externalized** | Серверних сесій немає: ідентичність — у підписаному JWT на боці клієнта (claim `sub`), cookie сервер не видає ([ADR 0006](docs/ai/decisions/0006-stateless-jwt-auth.md)) |
| `Jwt:Secret`, issuer, audience | Auth | **Shared** (конфігурація) | Однакові на всіх інстансах — спільний блок змінних у `docker-compose.yml` |
| Користувачі, опитування, варіанти, статуси | Auth, Polls | **Shared / Externalized** | PostgreSQL; переходи статусу — умовні `UPDATE`/`DELETE` ([ADR 0004](docs/ai/decisions/0004-atomic-status-transitions.md)), унікальність email/username — індекси БД |
| Лічильник `options.vote_count` | Votes | **Shared** | Рядок у PostgreSQL, змінюється SQL `vote_count ± 1` у транзакції голосу, а не лічильник у пам'яті ([ADR 0014](docs/ai/decisions/0014-vote-transaction-and-counter.md)) |
| «Один голос на користувача» | Votes | **Shared** | `UNIQUE(poll_id, user_id)` у БД: повтор, що прийшов на інший інстанс, усе одно отримає 409 |
| Серіалізація змін голосу | Votes | **Shared** | `SELECT … FOR UPDATE` — рядкове блокування PostgreSQL працює між інстансами, на відміну від `lock` у процесі ([ADR 0017](docs/ai/decisions/0017-serialize-vote-changes.md)) |
| Стан опитування для голосу (статус, вікно, `allowVoteChange`), належність варіанта | Votes | **Shared** | Читається з PostgreSQL на кожен голос; у шляху голосування нічого не кешується |
| Міграції та сід при старті | Data | **Shared** | Серіалізуються блокуваннями в PostgreSQL (`LOCK TABLE` історії міграцій, `pg_advisory_xact_lock`) ([ADR 0022](docs/ai/decisions/0022-concurrent-startup-verified.md)) |
| `AppDbContext` (з change tracker), `AuthService`, `PollService`, `VoteService`, `ResultsService` | усі | **Ephemeral** | Scoped: живуть один запит і знищуються після відповіді |
| Singleton без змінних даних: `JwtTokenService`, `PasswordHasher`, `TimeProvider`, `IConnectionMultiplexer`, `ResultsCache`, `GlobalExceptionHandler` | усі | **Ephemeral / Local Safe** | Лише незмінні налаштування, потокобезпечні обробники й з'єднання; дані лежать у PostgreSQL / Redis |
| Статичні константи й чисті функції: `DataSeeder.Topics`, `ResultsCache.Ttl` / `Key()`, `IsTransient` | Data, Results, Common | **Ephemeral / Local Safe** | `static readonly` або без стану, однакові в кожному образі |
| Пул з'єднань Npgsql, метадані моделі EF | Data | **Ephemeral / Local Safe** | Інфраструктура процесу; бюджет 2 × 30 = 60 ≤ 97 з'єднань ([ADR 0018](docs/ai/decisions/0018-connection-pool-budget.md)) |
| `InstanceIdentity` (`X-Instance-ID`) | Common | **Ephemeral / Local Safe** | Навмисно різний на кожному інстансі — діагностика |
| `/health` | Common | **Ephemeral / Local Safe** | Кожна перевірка відкриває власне з'єднання ([ADR 0019](docs/ai/decisions/0019-health-check-timeout.md)) |
| Логи, об'єкти винятків | усі | **Ephemeral / Local Safe** | stdout контейнера; винятки живуть у межах запиту |

Фонових задач, таймерів, in-memory колекцій з даними, блокувань у процесі (`lock`, `SemaphoreSlim`) і файлових сесій у коді немає.

#### Аудит коду

Команда для захисту — шукає в коді конструкції, що можуть тримати стан у процесі (міграції EF виключено):

```bash
grep -rnE "\bstatic\b|AddSingleton|AddHostedService|IMemoryCache|AddMemoryCache|Concurrent[A-Z]|lock *\(|SemaphoreSlim|Interlocked|Timer|BackgroundService|\bFile\.|Directory\.|Session|ThreadStatic|AsyncLocal|AddExceptionHandler" src/PollingPlatform.Api --include=*.cs | grep -v /Migrations/
```

Кожен збіг (стан на `main` після лаби 2):

| Збіг | Де | Чому це не стан |
|---|---|---|
| `AddSingleton` ×6, `AddExceptionHandler` | `Program.cs` | `IConnectionMultiplexer` — з'єднання, дані в Redis; `TimeProvider` — годинник; `PasswordHasher` — без полів; `JwtTokenService` — лише налаштування і потокобезпечний `JsonWebTokenHandler` (єдині інстансні поля в коді); `ResultsCache` — лише з'єднання і логер; `InstanceIdentity` — навмисно різний на інстансах; `GlobalExceptionHandler` — лише сервіси |
| `static readonly` ×3 | `DataSeeder.Topics`, `ResultsCache.Ttl`, `ResultsCache.Json` | Незмінні константи й налаштування серіалізатора |
| статичні методи й класи-розширення | `AuthService`, `ClaimsPrincipalExtensions`, `JwtTokenService.CreateSigningKey`, `GlobalExceptionHandler`, `InstanceIdentityExtensions`, `ValidatorExtensions`, `DatabaseInitializer`, `DataSeeder`, `ResultsCache` | Чисті функції без полів |
| `lock` | `DataSeeder` — `pg_advisory_xact_lock`; коментар у `DatabaseInitializer` | Блокування в PostgreSQL, а не в процесі |

Не знайдено жодного: `IMemoryCache` / `AddMemoryCache`, `Concurrent*`, `lock (…)`, `SemaphoreSlim`, `Interlocked`, таймерів, фонових сервісів, роботи з файлами, сесій, `ThreadStatic` / `AsyncLocal`. До лаби 2 (`06692fe`) той самий пошук знаходив `AddMemoryCache()` у `Program.cs` і `ResultsCache(IMemoryCache cache)` — це і є усунений кеш у пам'яті процесу.

З лаби 3 той самий пошук дає **32** збіги замість 30: два нові — `public static class ArtificialDelayExtensions` і його метод `UseArtificialDelay` (`Common/Diagnostics`, Учасник 2, [ADR 0036](docs/ai/decisions/0036-artificial-delay-middleware.md)). Це клас-розширення без полів: затримка читається з конфігурації один раз при старті, між запитами нічого не зберігається.

#### Доказ, що сесій немає

Стек з двома інстансами:

| Крок | Інстанс | Результат |
|---|---|---|
| `POST /api/auth/register` | `backend-2` | 201 |
| `POST /api/auth/login` тим самим користувачем | `backend-1` | 200, токен; заголовка `Set-Cookie` немає |
| `GET /api/auth/me` з цим токеном | `backend-2`, потім `backend-1` | 200 на обох, той самий користувач |
| той самий токен зі зміненим останнім символом | `backend-2` | 401 — довіра тримається на підписі, а не на пам'яті інстансу |

#### Приклад прихованої affinity

Тимчасовий третій інстанс з іншим `Jwt__Secret` (`docker compose run`, порт 8083) на токен від `backend-1` відповідає `401 invalid_token: The signature key was not found`, а `backend-2` з тим самим секретом — 200. Якби кожен інстанс генерував секрет сам (наприклад, при старті), користувач був би «прив'язаний» до інстансу, що видав токен, — і ніякої помилки в коді б не було видно, доки не з'явиться другий інстанс.

#### Що ще показав аудит

1. **Застаріває не лише число, а й доступ.** Кешований запис тримає статус опитування, тому після publish інший інстанс до 10 с повертає стороннім 404 — сильніший приклад прихованої affinity, ніж застарілий `totalVotes`.
2. **`GlobalExceptionHandler` — singleton, а не scoped.** Безпечно, бо змінного стану немає; пояснення для аудиту коду, який шукає `AddSingleton`.
3. **Гонка «прочитали до коміту — поклали в кеш після інвалідації».** Якщо `GET /results` порахував агрегат до коміту голосу, а поклав у кеш уже після інвалідації, застаріле значення живе до 10 с — навіть на одному інстансі. Перенос у Redis її **не** усуває; це тема лаби 4.
4. **Невідомий результат коміту.** Якщо з'єднання обірвалось після `COMMIT`, але до відповіді, повтор (retry-стратегія EF або клієнт на іншому інстансі) знайде вже записаний голос і поверне 409 (або 200 при `allowVoteChange` і тому самому варіанті). Голос записано рівно один раз, але клієнт бачить 409 замість 201.

### Усунені in-memory залежності

| Залежність | Було | Стало | Доказ |
|---|---|---|---|
| Кеш результатів | `IMemoryCache` у кожному процесі | Redis, `results:{pollId}`, TTL 10 с, `DEL` при змінах | `scripts/results-cache-demo.py`, крок 8 `scripts/cross-instance.sh` |
| Ключі DataProtection | файли в кожному контейнері | Redis, список `DataProtection-Keys`, одна назва застосунку | `redis-cli LRANGE DataProtection-Keys 0 -1`, зникло попередження в логах |

#### Кеш результатів

**До: кеш у пам'яті кожного процесу.** Демо — [`scripts/results-cache-demo.py`](scripts/results-cache-demo.py) (лише стандартна бібліотека Python, стек має бути піднятий): `python scripts/results-cache-demo.py`. Вивід від 2026-10-27, стабільний у трьох прогонах поспіль:

```text
Scenario A: vote through backend-1, read through backend-2
  1. warm cache:     GET results               backend-2  HTTP 200  totalVotes=0  status=active  generatedAt=2026-10-27T10:19:41.7607238+00:00
  2. vote:           POST vote                 backend-1  HTTP 201
  3. right after:    GET results               backend-2  HTTP 200  totalVotes=0  status=active  generatedAt=2026-10-27T10:19:41.7607238+00:00
     right after:    GET results               backend-1  HTTP 200  totalVotes=1  status=active  generatedAt=2026-10-27T10:19:42.088658+00:00
  ... waiting 11s for the TTL ...
  4. after TTL:      GET results               backend-2  HTTP 200  totalVotes=1  status=active  generatedAt=2026-10-27T10:19:53.2569791+00:00

Scenario B: publish through backend-1, read through backend-2
  1. author previews draft: GET results        backend-2  HTTP 200  totalVotes=0  status=draft  generatedAt=2026-10-27T10:19:53.3833789+00:00
  2. publish:        PATCH publish             backend-1  HTTP 200
  3. anonymous:      GET results               backend-2  HTTP 404
     anonymous:      GET results               backend-1  HTTP 200  totalVotes=0  status=active  generatedAt=2026-10-27T10:19:53.4810787+00:00
```

Що тут видно:

- **A.** Голос пройшов через backend-1, і backend-1 інвалідував **свій** кеш — він одразу бачить `totalVotes=1`. До backend-2 інвалідація не дійшла: він віддає `0` і той самий `generatedAt`, тобто стару копію з власної пам'яті. Розбіжність тримається, поки не спливе TTL (крок 4) — тож TTL тут єдине, що обмежує неузгодженість.
- **B.** Автор переглянув чернетку через backend-2, і той закешував її зі статусом `draft`. Після publish через backend-1 сторонній отримує від backend-2 **404**, хоча опитування вже публічне, а backend-1 на той самий запит відповідає 200. Застаріло не число, а рішення про доступ.

Обидва випадки — прихована affinity: правильність відповіді залежить від того, на який інстанс потрапив запит. Sticky sessions лише сховали б це — клієнт «прилипав» би до одного інстансу, але різні клієнти так само бачили б різне. Тому кеш — **critical stateful dependency**, і його виносимо в спільне сховище.

**Після: кеш у Redis (ADR 0026).** `ResultsCache` працює через спільний для процесу `IConnectionMultiplexer`: ключ `results:{pollId}`, значення — JSON, TTL 10 с, інвалідація — `DEL`. `AddMemoryCache()` прибрано; `ResultsCache` лишився singleton, бо даних у ньому більше немає — лише посилання на з'єднання. Той самий скрипт, без жодних змін:

```text
Scenario A: vote through backend-1, read through backend-2
  1. warm cache:     GET results               backend-2  HTTP 200  totalVotes=0  status=active  generatedAt=2026-10-27T10:25:50.5231928+00:00
  2. vote:           POST vote                 backend-1  HTTP 201
  3. right after:    GET results               backend-2  HTTP 200  totalVotes=1  status=active  generatedAt=2026-10-27T10:25:51.063114+00:00
     right after:    GET results               backend-1  HTTP 200  totalVotes=1  status=active  generatedAt=2026-10-27T10:25:51.063114+00:00

Scenario B: publish through backend-1, read through backend-2
  1. author previews draft: GET results        backend-2  HTTP 200  totalVotes=0  status=draft  generatedAt=2026-10-27T10:25:51.2707272+00:00
  2. publish:        PATCH publish             backend-1  HTTP 200
  3. anonymous:      GET results               backend-2  HTTP 200  totalVotes=0  status=active  generatedAt=2026-10-27T10:25:51.3377633+00:00
     anonymous:      GET results               backend-1  HTTP 200  totalVotes=0  status=active  generatedAt=2026-10-27T10:25:51.3377633+00:00

Summary
  backend-2 served stale vote counts after a vote on backend-1:  no
  backend-2 answered 404 for a poll published on backend-1:      no
```

Найпереконливіше тут — **однаковий `generatedAt` на обох інстансах** на кроці 3: агрегат порахував один інстанс, а другий віддав саме цю копію з Redis. Інвалідація, зроблена backend-1, тепер одразу видна backend-2, а TTL знову лише страховка. Перевірка в Redis: `docker compose exec redis redis-cli TTL results:1` після читання — не більше 10; після голосу `EXISTS results:1` → 0.

Що перенос у Redis **не** усуває: гонку «агрегат порахували до коміту голосу, а в кеш поклали вже після інвалідації» — застаріле значення може прожити до TTL. Це тема лаби 4, разом зі схемою ключів, обґрунтуванням TTL і fallback на БД.

**Якщо Redis недоступний (ADR 0027).** Redis — нова зовнішня залежність, і її відмова не повинна давати 500 чи вводити клієнта в оману. Без обробки так і було: `GET /results` → 500, а `POST /vote` → 500, **хоча голос уже був записаний** — клієнт повторив би запит і отримав 409 на голос, який насправді пройшов. Тепер:

| Операція при зупиненому Redis | Відповідь | Чому |
|---|---|---|
| `GET /results` | **503**, `detail: "The cache is temporarily unavailable"` | Інфраструктурний збій, повтор має сенс; fallback на БД — лаба 4 |
| `POST /vote`, `PATCH publish/close`, `DELETE` | звичайний успіх (201 / 200 / 204) | Інвалідація йде вже після коміту в БД; її збій лише логується одним рядком `warn` |
| Redis знову піднято | усе працює, результати свіжі | Клієнт Redis перепідключається сам, рестарт backend не потрібен |

Застаріле значення після невдалої інвалідації можливе лише при короткому збої, коли Redis зберіг дані, — і живе не довше TTL 10 с. Після рестарту Redis порожній (без volume), тож застарілого немає взагалі. Відома ціна: поки Redis лежить, кожен запит, що його торкається, чекає ~5 с — клієнт тримає команду в черзі до свого таймауту. Короткі збої це переживає без помилок, але тривалий робить повільним; швидка відмова разом із fallback на БД — лаба 4.

Перевірка — [`scripts/redis-outage-check.py`](scripts/redis-outage-check.py): зупиняє Redis, голосує, читає, публікує, запускає Redis і перевіряє відновлення. Прогін від 2026-10-27:

```text
Redis stopped (docker compose stop redis)
  OK   GET results -> 503 with ProblemDetails                     HTTP 503 in 5.2s, detail: The cache is temporarily unavailable. Please retry.
  OK   POST vote -> 201 (committed vote not reported as failed)   HTTP 201 in 5.9s
  OK   vote stored in PostgreSQL exactly once                     rows=1
  OK   PATCH publish -> 200 (failed invalidation tolerated)       HTTP 200 in 5.4s
  OK   per-option counters consistent                             mismatches=0

Redis started again (docker compose start redis)
  OK   GET results -> 200 again                                   after 1.6s
  OK   results are fresh (the outage vote is counted)             totalVotes=1
  OK   no backend restart
```

#### Ключі DataProtection

ASP.NET Core завжди реєструє DataProtection і за замовчуванням зберігає ключі у файловій системі контейнера — у кожного інстансу свій набір, і він зникає разом з контейнером. Ми DataProtection зараз не використовуємо (автентифікація — JWT), але це прихована прив'язка до інстансу: cookie чи antiforgery-токен, виданий одним інстансом, інший не розшифрував би.

| | До | Після |
|---|---|---|
| Де ключі | `/home/app/.aspnet/DataProtection-Keys` у кожному контейнері | Redis, список `DataProtection-Keys`, назва застосунку `polling-platform` на всіх інстансах |
| Скільки наборів ключів | по одному на інстанс | один спільний |
| У логах | `Storing keys in a directory ... that may not be persisted outside of the container` | попередження немає |
| Після перестворення контейнерів | нові ключі | той самий ключ із Redis |

Перевірка: `docker compose exec redis redis-cli LRANGE DataProtection-Keys 0 -1` — один ключ і після холодного старту, і після `docker compose rm -sf backend-1 backend-2 && docker compose up -d`. Рішення — [ADR 0023](docs/ai/decisions/0023-dataprotection-keys-in-redis.md).

### Stateless Request Flow: `POST /api/polls/{id}/vote`

Сценарій — голосування, high-load сценарій проєкту. Запит може прийти на будь-який інстанс; нижче — що він бере з запиту, що читає зі спільних сховищ, що змінює атомарно і чому після відповіді в процесі нічого не лишається.

| Вимога 2.3 | Як це зроблено | Код |
|---|---|---|
| Вхідні параметри / context token | `Authorization: Bearer <JWT>` → middleware JwtBearer перевіряє підпис ключем із `Jwt:Secret` (env `JWT_SECRET`, однаковий на всіх інстансах) → `userId` з claim `sub`. `pollId` — з маршруту, `{optionId}` — з тіла, валідатор (`optionId > 0`, інакше 422) | `Votes/VotesController.cs`, `Auth/ClaimsPrincipalExtensions.cs` |
| Вичитування контексту зі shared storage | PostgreSQL: опитування (видимість, статус, часове вікно, `allowVoteChange`) і належність варіанта цьому опитуванню | `VoteService.LoadVotablePollAsync`, перевірка `optionId` у `CastAsync` |
| Атомарні зміни у зовнішньому сховищі | Одна транзакція в execution strategy: наявний голос `SELECT … FOR UPDATE` → `INSERT` (новий голос; дубль ловить унікальний індекс) **або** `UPDATE votes` + `vote_count ± 1` у порядку зростання id варіантів (зміна) **або** нічого (той самий варіант) → `COMMIT`. Після коміту — інвалідація `results:{pollId}` | `VoteService.CastOnceAsync`, `InsertVoteAsync`, `ChangeVoteCountAsync` |
| Відсутність залишкових мутацій у пам'яті | `VoteService` і `AppDbContext` scoped — знищуються після відповіді; `static`-полів із даними немає; наступний запит того ж користувача може піти на інший інстанс | `Program.cs` — `AddScoped` |

> Останній рядок виконується лише з лаби 2 (ADR 0026). У лабі 1 інвалідація була `IMemoryCache.Remove` на поточному інстансі — запит голосування змінював пам'ять процесу, і ця зміна переживала запит. Тепер це `DEL results:{pollId}` у Redis, і в пам'яті процесу нічого не лишається.

```mermaid
sequenceDiagram
    participant C as Клієнт
    participant B as backend-N (будь-який)
    participant P as PostgreSQL
    participant R as Redis

    C->>B: POST /api/polls/{id}/vote<br/>Bearer JWT, {optionId}
    Note over B: перевірка підпису JWT спільним секретом<br/>userId = sub — без сховища сесій
    B->>P: SELECT опитування (статус, вікно, allowVoteChange)
    B->>P: SELECT чи належить optionId опитуванню
    B->>P: BEGIN
    B->>P: SELECT голос користувача FOR UPDATE
    alt голосу немає
        B->>P: INSERT votes (UNIQUE(poll_id, user_id) ловить дубль → 409)
        B->>P: UPDATE options SET vote_count = vote_count + 1
    else інший варіант і зміна дозволена
        B->>P: UPDATE votes SET option_id
        B->>P: UPDATE options ±1 у порядку зростання id
    end
    B->>P: COMMIT
    B->>R: DEL results:{pollId}
    B-->>C: 201 новий голос / 200 зміна або повтор
    Note over B: VoteService і DbContext знищено,<br/>у пам'яті процесу нічого не лишилось
```

**Інваріант після будь-якого запиту** — перевіряти по кожному варіанту, не сумою (ADR 0017):

```sql
SELECT count(*) FROM options o
WHERE o.vote_count <> (SELECT count(*) FROM votes v WHERE v.option_id = o.id);   -- 0
```

**Якщо інстанс упаде на півдорозі:**

- до `COMMIT` — транзакція обривається разом зі з'єднанням, PostgreSQL її відкочує; голосу без лічильника не буває, бо обидві зміни в одній транзакції;
- після `COMMIT`, але до відповіді — голос збережено; повтор на іншому інстансі отримає 409 від унікального індексу, подвійного голосу немає;
- після `COMMIT`, але до інвалідації кешу — результати застаріють максимум на TTL 10 с.

**Перевірка під конкуренцією через обидва інстанси.** Гарантії цього потоку — транзакція, `UNIQUE(poll_id, user_id)`, `FOR UPDATE`, порядок блокувань — мають триматися, коли запити одного й того самого користувача приходять одночасно на **різні** процеси. [`scripts/concurrency-checks.py`](scripts/concurrency-checks.py) ділить запити навпіл між backend-1 і backend-2 і стартує їх одночасно (бар'єр); після кожної перевірки звіряє лічильники по кожному варіанту з `votes` і результати обох інстансів із БД. Прогін від 2026-10-27, стабільний у чотирьох прогонах поспіль (~16 с):

```text
Check 1: 200 different users vote into one poll at once
  OK   all 201, no 5xx                                      201x200
  OK   one vote row per user                                rows=200
  OK   per-option counters = votes rows (whole DB)          mismatches=0
  OK   results on backend-1 and backend-2 match the DB      db=100,100 b1=100,100 b2=100,100

Check 2: one user changes the vote 40 times in parallel
  OK   fresh poll: all 200                                  200x40
  OK   fresh poll: exactly one vote row for the user        rows=1
  OK   hot poll #1: all 200                                 200x40
  OK   hot poll #1: exactly one vote row for the user       rows=1
  (+ per-option counters and results on both instances after each poll — OK)

Check 3: 100 users make opposite changes (A->B and B->A) at once
  OK   opposite changes: all 200                            200x100
  OK   still 50/50 after the swap                           50/50

Logs since the start of this run
  OK   no 'deadlock detected' in postgres logs              count=0
  OK   no 'fail:' entries in backend logs                   count=0
```

**Чи тест взагалі здатен щось зловити.** Зелений тест нічого не доводить, якщо він не падає на справжній помилці. Тому `FOR UPDATE` тимчасово прибрали з `VoteService` і прогнали той самий скрипт: зміна голосу на свіжому опитуванні дала **21 × 500 із 40**, на опитуванні #1 — **6 × 500**, у логах backend — 54 записи `fail:`. Це та сама гонка, яку виправляє ADR 0017 (там було 23 з 40). Блокування повернули — знову все зелене. Отже, перевірка 2 справді ловить цю гонку, і тепер — через два процеси.

### Мульти-інстансне розгортання

> Стан на кінець лаби 2. З лаби 3 інстанси стоять за балансувальником і портів назовні не мають: `:8082` і змінні `API_PORT` / `API2_PORT` прибрано, усе йде через `http://localhost:8080` — див. «Лабораторна 3 → Балансувальник і інкапсуляція».

Потрібен лише Docker. Одна команда піднімає PostgreSQL, Redis і два інстанси backend з одного образу; міграції та сід виконуються автоматично, навіть коли обидва інстанси стартують одночасно.

```bash
docker compose up -d --build        # postgres, redis, backend-1, backend-2 (+ pgAdmin)
docker compose ps                   # стан контейнерів
```

| Інстанс | Адреса | `X-Instance-ID` |
|---|---|---|
| `backend-1` | http://localhost:8080 | `backend-1` |
| `backend-2` | http://localhost:8082 | `backend-2` |

Порти змінюються через `.env` (`API_PORT`, `API2_PORT`). Який інстанс обробив запит — видно в заголовку відповіді:

```bash
curl -i http://localhost:8080/health   # X-Instance-ID: backend-1
curl -i http://localhost:8082/health   # X-Instance-ID: backend-2
```

Керування окремим інстансом і спільними сховищами:

```bash
docker compose logs -f backend-2                   # логи одного інстансу
docker compose stop backend-1                      # плавна зупинка
docker compose kill backend-1                      # аварійна зупинка (SIGKILL)
docker compose start backend-1                     # повернути інстанс (після stop/kill Docker сам не перезапускає)
docker compose exec redis redis-cli KEYS '*'       # що лежить у Redis
docker compose down -v                             # повне очищення, наступний up — холодний старт
```

Приклади запитів для перевірки узгодженості між інстансами — у наступному підрозділі.

### Перевірка cross-instance консистентності

Ланцюжок запитів, де кроки йдуть на різні інстанси (п. 2.5 методички: POST → Instance 1, GET → Instance 2, PUT → Instance 2, GET → Instance 1). PUT у нашому API немає — зміну стану робить `PATCH …/publish`. Cookies не використовуються, інстанс обирається портом, тож sticky sessions немає.

```bash
bash scripts/cross-instance.sh     # curl; кожен крок друкує X-Instance-ID, HTTP-код і ключове поле
```

Те саме вручну — [`requests/cross-instance.http`](requests/cross-instance.http) (VS Code REST Client / Rider / Visual Studio).

| Крок | Запит | Інстанс | Очікування |
|---|---|---|---|
| 1 | `POST /api/auth/login` | `backend-1` | 200, токен |
| 2 | `POST /api/polls` | `backend-1` | 201, `draft` |
| 3 | `GET /api/polls/{id}` | `backend-2` | `draft` — токен від `backend-1` прийнято |
| 4 | `PATCH /api/polls/{id}/publish` | `backend-2` | `active` |
| 5 | `GET /api/polls/{id}` | `backend-1` | `active` |
| 6 | `GET /api/polls/{id}/results` | `backend-2` | `totalVotes = 0` |
| 7 | `POST /api/polls/{id}/vote` | `backend-1` | 201 |
| 8 | `GET /api/polls/{id}/results` | `backend-2` | `totalVotes = 1` |

**Результат** (кеш результатів у Redis, спільний для інстансів, [ADR 0026](docs/ai/decisions/0026-results-cache-in-redis.md)):

```
1   POST   :8080/api/auth/login                 backend-1, HTTP 200
2   POST   :8080/api/polls                      backend-1, HTTP 201
    status: draft
3   GET    :8082/api/polls/63                   backend-2, HTTP 200
    status: draft
4   PATCH  :8082/api/polls/63/publish           backend-2, HTTP 200
    status: active
5   GET    :8080/api/polls/63                   backend-1, HTTP 200
    status: active
6   GET    :8082/api/polls/63/results           backend-2, HTTP 200
    totalVotes: 0
7   POST   :8080/api/polls/63/vote              backend-1, HTTP 201
8   GET    :8082/api/polls/63/results           backend-2, HTTP 200
    totalVotes: 1   (очікується 1)
```

Усі кроки узгоджені: після голосу через `backend-1` інстанс `backend-2` одразу бачить `totalVotes: 1`. Поки кеш був у пам'яті процесу, крок 8 повертав `0` до 10 с (TTL) — `backend-2` віддавав копію, закешовану на кроці 6; демо «до» — у підрозділі «Усунені in-memory залежності».

### Відмовостійкість: втрата інстансу

Аварійна зупинка одного інстансу **під час голосування** не повинна ні загубити, ні задвоїти жодного голосу, а другий інстанс має підхопити обробку. [`scripts/kill-test.py`](scripts/kill-test.py): 400 сід-користувачів голосують у двох свіжих опитуваннях (800 голосів, 32 потоки, по черзі на backend-1 і backend-2); після ~10 % голосів — `docker compose kill backend-1` (SIGKILL). Клієнт, не отримавши відповіді від backend-1, повторює той самий запит на backend-2 і далі шле запити backend-1 одразу туди — так у лабі 3 робитиме балансувальник. Прогін від 2026-10-27:

```text
Voting: 400 users x 2 polls = 800 votes over 32 threads; `docker compose kill backend-1` after 80 votes
  run took 4.5s; the kill command took 1.1s
  answered by backend-1: 100, by backend-2: 400, failed on backend-1 and retried on backend-2: 5 ['RemoteDisconnected'], rerouted to backend-2 after that: 295
  PostgreSQL saw 2 client connection(s) break; of them with an open transaction (rolled back): 1

Checks
  OK   backend-1 died mid-run and the client failed over            retried=5, rerouted=295
  OK   every vote ended with 201, or 409 on a retry                 201x800, 409x0, other=[]
  OK   poll 90: vote rows = users (stored exactly once)             rows=400
  OK   poll 91: vote rows = users (stored exactly once)             rows=400
  OK   per-option counters = votes rows (whole DB)                  mismatches=0
  OK   results on backend-2 match the DB                            db=['134,133,133', '134,133,133'] backend-2=['134,133,133', '134,133,133']

Instance comes back
  Docker restarted backend-1 by itself within 10 s: no (restart: unless-stopped)
  -> docker compose start backend-1
  OK   backend-1 /health = 200                                      after 3.3s
  OK   backend-1 serves the same results right away (no warm-up)    backend-1=['134,133,133', '134,133,133']
```

Три прогони з `kill` поспіль і один зі штатною зупинкою — усі зелені; кожен зачепив запити на льоту по-різному:

| Прогін | Обірвано на льоту → повтор на backend-2 | Транзакцій, відкочених PostgreSQL | Повтор отримав 409 | Голосів записано |
|---|---|---|---|---|
| `kill` № 1 | 5 | 1 | 0 | 800 з 800, кожен один раз |
| `kill` № 2 | 7 | 3 | **1** | 800 з 800, кожен один раз |
| `kill` № 3 | 14 | 10 | 0 | 800 з 800, кожен один раз |
| `stop` (`--stop`) | 2 | 0 — з'єднання закрито штатно | 0 | 800 з 800, кожен один раз |

Чому бізнес-стан цілий — два можливі моменти смерті інстансу посеред голосу:

- **До `COMMIT`.** Транзакція обривається разом зі з'єднанням, PostgreSQL її відкочує — у логах postgres `unexpected EOF on client connection with an open transaction`, саме ці рядки рахує скрипт. Голосу без лічильника не буває, бо обидві зміни в одній транзакції (ADR 0014). Повтор на backend-2 записує голос з нуля → **201**.
- **Після `COMMIT`, але до відповіді.** Голос уже збережено, клієнт про це не знає і повторює запит. Повтор упирається в `UNIQUE(poll_id, user_id)` → **409**, подвійного голосу немає (прогін № 2). Клієнт бачить 409 замість 201, але для `allowVoteChange = false` це правдива відповідь: голос цього користувача в опитуванні вже є.

**`kill` проти `stop`.** При `stop` ASP.NET завершує прийняті запити і сам закриває з'єднання з БД — PostgreSQL не бачить жодного обриву; відмову отримують лише запити, що прийшли вже під час зупинки. При `kill` процес зникає миттєво, з усіма відкритими транзакціями.

**Повернення інстансу.** Docker **не** підняв контейнер сам, попри `restart: unless-stopped`: ручні `docker kill` / `docker stop` вимикають політику перезапуску до наступного ручного старту — вона спрацьовує, коли процес падає сам. Після `docker compose start backend-1` інстанс здоровий за ~3 с і **одразу** віддає ті самі результати: стану, який треба було б відновлювати чи «прогрівати», у нього немає — голоси в PostgreSQL, кеш у Redis, ідентичність у JWT.

## Лабораторна 3: Горизонтальне масштабування

Методичка — [`docs/labs/Lab3 - Horizontal Scaling.md`](docs/labs/Lab3%20-%20Horizontal%20Scaling.md), розподіл задач — [`docs/lab3/`](docs/lab3/participant-1.md). Кожен підрозділ має власника: кожен пише лише у свої підрозділи.

> Скрипти й колекції лаби 2 раніше зверталися до `backend-2` напряму на `:8082`, якого тепер немає. `scripts/cross-instance.sh` і `requests/cross-instance.http` уже йдуть через балансувальник (П1-5); Python-скрипти Учасника 2 (`load.py`, `kill-test.py`, `concurrency-checks.py`, `redis-outage-check.py`) за замовчуванням теж ідуть через балансувальник (П2-7); історичне демо `results-cache-demo.py` працює лише з прямим доступом до інстансів. Прямий доступ до інстансу для налагодження — [`docker-compose.debug.yml`](docker-compose.debug.yml) (порти 8091–8093 лише на `127.0.0.1`), ніколи не в стандартному стеку.

### Балансувальник і інкапсуляція *(Учасник 1)*

Єдина точка входу — HAProxy ([`haproxy/haproxy.cfg`](haproxy/haproxy.cfg), [ADR 0031](docs/ai/decisions/0031-haproxy-single-entry-point.md)). Назовні відкриті лише два порти балансувальника: `8080` — API, `8404` — сторінка статистики. Інстанси `backend-1`, `backend-2` (і `backend-3` у профілі `scale`) портів не публікують і доступні тільки всередині мережі `app-network` як `backend-N:8080` (п. 2.2 методички).

```bash
docker compose up -d --build                    # postgres, redis, lb, backend-1, backend-2
docker compose --profile scale up -d            # + backend-3; балансувальник підхоплює його сам, без перезапуску
curl -i http://localhost:8080/health            # X-Instance-ID чергується: backend-1, backend-2, ...
curl http://localhost:8082/health               # connection refused — інстанси ззовні недоступні
docker compose logs -f lb                       # HTTP-лог: який вузол обробив запит, код, таймінги
```

| Що | Адреса / значення |
|---|---|
| API | http://localhost:8080 (`LB_PORT`) |
| Статистика HAProxy: стан вузлів, кількість запитів, час відповіді | http://localhost:8404/stats (`LB_STATS_PORT`) |
| Пул | `backend-1`, `backend-2`; `backend-3` — `--profile scale` |
| Алгоритм зараз | `roundrobin` (решта — підрозділ «Алгоритми балансування») |

**Чому HAProxy, а не Nginx.** Відкритий Nginx не вміє активних health checks (лише платний NGINX Plus), а методичка оцінює саме «автоматичне відновлення та деградацію пулу»: вузол має випадати з пулу і повертатися за результатом `/health`, а не після того, як на ньому вже впав клієнтський запит. HAProxy безкоштовно дає активні й пасивні перевірки, повтор на інший вузол, усі чотири алгоритми з методички і вбудовану сторінку статистики. Повна таблиця — у [`docs/lab3/participant-1.md`](docs/lab3/participant-1.md).

**Як HAProxy знаходить інстанси.** Імена `backend-N` резолвляться через Docker DNS під час роботи, а не лише на старті (`resolvers docker`, `init-addr none`). Тому балансувальник стартує без `backend-3` (вузол чекає в стані `MAINT (resolution)`), а коли контейнер з'являється, вмикає його сам. Перевірено: `backend-3` з'явився на сторінці статистики як UP за ~9 с після `--profile scale up -d`, і 30 запитів розподілилися 10 / 10 / 10.

**Конфіг міняється без перезбирання і перезапуску:** HAProxy в образі працює в режимі master-worker, тож `docker compose kill -s USR2 lb` перечитує змонтований `haproxy.cfg` і запускає новий worker, а старий доробляє свої з'єднання. Під потоком із 60 запитів — 0 помилок, перезавантаження ≈ 0.4 с.

### Алгоритми балансування і статистика розподілу *(Учасник 1)*

Алгоритм перемикається **наживо однією командою**, без перезбирання образу і без перезапуску контейнера ([ADR 0034](docs/ai/decisions/0034-balancing-algorithms-and-live-switch.md)):

```bash
bash scripts/lb-algorithm.sh leastconn      # roundrobin | leastconn | weighted | source; без аргументу — поточний
python scripts/lb-distribution.py           # 300 GET через балансувальник → розподіл по X-Instance-ID
```

Скрипт змінює рядок `balance` (і вагу `backend-1` для `weighted`) у [`haproxy/haproxy.cfg`](haproxy/haproxy.cfg), перевіряє конфіг тим самим HAProxy у контейнері (битий файл відновлюється і до перезавантаження не доходить) і шле master-процесу SIGUSR2: новий worker читає новий конфіг, старий доробляє свої з'єднання. `lb-distribution.py` поруч із підрахунком `X-Instance-ID` друкує приріст відповідей кожного сервера зі сторінки статистики HAProxy — числа збігалися завжди, до запиту.

**Розподіл** (300 послідовних `GET /health`, 2026-10-28):

| Алгоритм | 2 інстанси (b1 / b2) | 3 інстанси (b1 / b2 / b3) | Для якого профілю навантаження |
|---|---|---|---|
| `roundrobin` | 50.0 / 50.0 % | 33.3 / 33.3 / 33.3 % | однакові вузли, короткі однакові запити — наш випадок після лаби 2; повільного вузла не бачить |
| `leastconn` | 52.7 / 47.3 % | 31.0 / 34.0 / 35.0 % | запити різної тривалості або вузол деградує: повільний вузол довше тримає з'єднання і отримує менше нових |
| weighted 3 : 1 (: 1) | 75.3 / 24.7 % | 60.3 / 19.7 / 20.0 % | вузли різної потужності; ваги ставляться руками і не реагують на раптову деградацію |
| `source` (IP Hash) | 0 / 100 % | 0 / 100 / 0 % | прив'язка клієнта до вузла; нам не потрібна, бо стану в інстансах немає |

- **Least Connections ≈ Round Robin** у цьому тесті, бо запити йдуть по одному: у кожного вузла 0 активних з'єднань, і нічия розв'язується по черзі. Різниця з'являється лише при паралельних запитах різної тривалості — це експеримент Учасника 2 з повільним вузлом (підрозділ нижче).
- **`source` віддає все одному інстансу**, бо всі запити з хоста потрапляють у Docker-мережу з однієї адреси шлюзу (`172.20.0.1` у лозі HAProxy). Це той самий ефект, що й NAT або корпоративний проксі в реальному світі: тисячі клієнтів — «один IP», і IP Hash вантажить один вузол.
- **Live-перемикання під навантаженням:** `scripts/load.py --scenario mixed --threads 16 --duration 14` (≈ 600 rps), посередині RR → Least Connections → RR — 8365 запитів, **0 5xx, 0 обривів з'єднання**.

На захисті ті самі числа видно на сторінці статистики http://localhost:8404/stats (стовпці Sessions → Total і стан кожного сервера). Після демо — `bash scripts/lb-algorithm.sh roundrobin`, щоб у Git лишився алгоритм за замовчуванням.

### Асиметричне навантаження: Round Robin vs Least Connections *(Учасник 2)*

**Як зроблено «повільний вузол».** Middleware [`Common/Diagnostics/ArtificialDelay.cs`](src/PollingPlatform.Api/Common/Diagnostics/ArtificialDelay.cs) ([ADR 0036](docs/ai/decisions/0036-artificial-delay-middleware.md)) затримує кожен запит інстансу на `Diagnostics__ArtificialDelayMs` мілісекунд — крім `/health`, щоб вузол лишався «повільним, але живим» і перевірки балансувальника не викинули його з пулу. За замовчуванням 0, і middleware взагалі не підключається. Вмикається лише на одному інстансі локальним `docker-compose.override.yml` (у `.gitignore`):

```yaml
services:
  backend-2:
    environment:
      Diagnostics__ArtificialDelayMs: 200
```

```bash
docker compose up -d backend-2                   # backend-2 стає повільним: +200 мс на кожен запит
python scripts/load.py --scenario read --threads 32 --duration 20 --runs 3
bash scripts/lb-algorithm.sh leastconn          # перемкнути алгоритм наживо (м'яке перезавантаження HAProxy)
python scripts/load.py --scenario read --threads 32 --duration 20 --runs 3
```

`Task.Delay` не займає ні CPU, ні потоку — це модель вузла з повільною залежністю (диск, мережа, «важкий» запит до БД), а не перевантаженого процесора.

**Генератор навантаження** — [`scripts/load.py`](scripts/load.py): закритий цикл, 32 потоки, кожен зі своїм keep-alive з'єднанням шле наступний запит одразу після відповіді. Сценарій `read` — `GET /api/polls/{id}/results`. Генератор працює на тій самій машині, що й стек, тож числа порівнюємо між конфігураціями, а абсолютну продуктивність міряємо k6 у лабі 5.

**Результати** (2 інстанси, `backend-2` +200 мс, `read`, 32 потоки × 20 с, 3 прогони кожного; 2026-10-28; заміряно ще з TCP-перевірками П1-1 — на результат це не впливає, бо `/health` повільного вузла не затримується і він увесь час лишався UP):

| Алгоритм | Частка `backend-1` / `backend-2` | RPS | p50, мс | p95, мс | p99, мс | CPU `backend-1` / `backend-2` | 5xx |
|---|---|---|---|---|---|---|---|
| Round Robin | 50.0 % / 50.0 % | 298 – 303 | 14 – 199 * | 208 – 210 | 210 – 215 | ≈ 35 % / ≈ 35 % | 0 |
| Least Connections | 97.5 % / 2.5 % | 1708 – 2007 | 10 – 13 | 23 – 28 | 213 – 216 | ≈ 255 % / ≈ 13 % | 0 |
| Least Connections, **без затримки** (контроль) | 50 % / 50 % | 1711 – 1727 | 17 | 36 | 47 | — | 0 |

\* p50 у Round Robin «стрибає»: рівно половина запитів швидкі (≈ 5 мс), половина — повільні (≈ 205 мс), і медіана потрапляє точно на межу двох груп.

**Що це означає.**

- **Round Robin не бачить, що вузол повільний.** Він чесно віддає кожен другий запит на `backend-2`, тож половина клієнтів чекає 200 мс. У закритому циклі це ще й обвалює пропускну здатність: потік, що потрапив на повільний вузол, 200 мс нічого не робить, і система видає ≈ 300 RPS замість ≈ 1700. Швидкий `backend-1` при цьому простоює (CPU ≈ 35 %) — ресурси не використовуються.
- **Least Connections реагує сам.** Повільний вузол довше тримає кожне з'єднання, тому в нього завжди більше активних з'єднань, і HAProxy шле нові запити на швидкий. Результат — 97.5 / 2.5, RPS ×6, p95 у 8 разів нижчий, а `backend-1` завантажений по-справжньому (CPU ≈ 255 %). Без затримки Least Connections ділить навпіл, як Round Robin, — тобто нічого не ламає, коли вузли однакові.
- **p99 не покращився (≈ 215 мс в обох) — і це чесний результат.** На повільний вузол усе одно йде 2.5 % запитів (Least Connections не виключає вузол, лише рідше його обирає), а 2.5 % > 1 %, тож 99-й перцентиль — це латентність повільного вузла. p95 — уже ні. Щоб прибрати хвіст повністю, повільний вузол треба виводити з пулу (degraded-перевірка по `/health` з порогом часу відповіді) або знижувати йому вагу.
- **Чому з одним швидким вузлом RPS той самий, що й з двома.** Читання впирається не в backend, а в генератор, HAProxy (CPU `lb` ≈ 110–120 %) і спільний CPU машини — див. «Scale-out» і «Наступний bottleneck».

**Який алгоритм під який профіль навантаження:**

| Профіль | Алгоритм | Чому |
|---|---|---|
| Однакові вузли, короткі однакові запити | Round Robin | найпростіший, рівний розподіл; Least Connections дає те саме |
| Вузли різної потужності, відомої заздалегідь | Weighted Round Robin | ваги задаються руками і не змінюються самі |
| Запити різної тривалості або вузол, що може деградувати (наш голос під блокуванням, повільна БД на одному вузлі) | **Least Connections** | бачить «застряглі» з'єднання і обходить повільний вузол без ручного налаштування |
| Потрібна прив'язка клієнта до вузла | IP Hash (`balance source`) | лише для stateful-сервісів; у нас стану в інстансах немає (лаба 2), тому не потрібна |

Для нашої системи висновок — **Least Connections**: тривалість запитів дуже різна (читання з кешу — мілісекунди, голос у гаряче опитування під рядковим блокуванням — до секунди, див. «Scale-out»), і за деградації одного вузла він не втрачає пропускну здатність.

### Health checks і виключення вузла *(Учасник 1)*

**Readiness-ендпоінт** `GET /health` (з лаби 1, [ADR 0012](docs/ai/decisions/0012-instance-id-and-health.md), [0019](docs/ai/decisions/0019-health-check-timeout.md)): власний `SELECT 1` до PostgreSQL з таймаутом 2 с, без EF-повторів; 200 `Healthy` або 503 `Unhealthy`. Redis навмисно не перевіряє: падіння одного спільного Redis зробило б «хворими» всі інстанси одночасно, і балансувальник вимкнув би весь пул навіть для запитів, яким Redis не потрібен ([ADR 0021](docs/ai/decisions/0021-redis-and-two-backend-instances.md)). Штучна затримка Учасника 2 `/health` теж не зачіпає — повільний вузол лишається в пулі.

Налаштування в `backend be_api` ([ADR 0033](docs/ai/decisions/0033-health-checks-and-retries.md)):

| Механізм | Конфіг | Що робить |
|---|---|---|
| Активна перевірка | `option httpchk` + `http-check send meth GET uri /health`, `expect status 200`, `inter 2s fastinter 500ms fall 2 rise 2`, `timeout check 3s` | HAProxy сам питає `/health` кожного вузла кожні 2 с; 2 невдачі поспіль → вузол поза пулом, 2 успіхи → назад. Вузол без БД (503) — «degraded», теж поза пулом. `timeout check` більший за 2 с, з якими `/health` повідомляє про мертву БД |
| Пасивна перевірка | `observe layer4 error-limit 1 on-error mark-down` | перша ж помилка з'єднання на живому запиті одразу виключає вузол, не чекаючи наступної перевірки |
| Повтор, коли не вдалося з'єднатися | `retries 2`, `option redispatch 1` | запит ще не відправлено — безпечно для будь-якого методу; кожен повтор іде на **інший** вузол |
| Повтор обірваного запиту | `retry-on conn-failure empty-response` + `http-request disable-l7-retry if !METH_GET` | вузол помер посеред відповіді: GET повторюється, POST / PATCH / DELETE — ні (повтор `POST /api/polls` створив би друге опитування) |

**Чого навмисно немає — «пастка 503».** Ні `observe layer7`, ні `retry-on 503`: наше API чесно віддає 503 ProblemDetails, коли недоступні БД або Redis ([ADR 0016](docs/ai/decisions/0016-transient-db-errors-503.md), [0027](docs/ai/decisions/0027-redis-unavailable.md)), і віддає їх **усі інстанси одночасно**. Якби балансувальник вважав це відмовою вузла, падіння Redis вимкнуло б увесь пул, і клієнт побачив би сторінку HAProxy замість відповіді API. Повтори голосування — окреме рішення Учасника 2 (підрозділ «Відмова вузла: запис»).

**Коли падає PostgreSQL** (перевірено): `/health` усіх вузлів віддає 503, через ~4.6 с після `docker compose stop postgres` обидва вузли поза пулом, і нові запити за ~3 мс отримують від HAProxy `503 text/html` «No server is available» замість очікування 13–19 с на наш 503. Після `docker compose start postgres` пул повертається сам за ~2.3 с. Це ціна вимоги 2.4.1 (готовність = доступна БД).

### Відмова вузла: читання *(Учасник 1)*

Сценарій для захисту (п. 3 процедури): потік GET через балансувальник, посеред нього вузол зупиняється, потім повертається.

```bash
python scripts/lb-failover.py           # docker compose stop backend-2 на 3-й с, start на 10-й
python scripts/lb-failover.py --kill    # те саме з kill (SIGKILL)
```

Вивід прогону з `kill` (8 потоків × `GET /api/polls?pageSize=5`, 2026-10-28):

```text
    3.03s  docker compose kill backend-2
    3.55s  HAProxy: backend-2 DOWN
   10.03s  docker compose start backend-2
   16.12s  HAProxy: backend-2 DOWN 1/2
   16.65s  HAProxy: backend-2 UP

phase        requests  by instance                       non-2xx / errors    max latency
before           1925  backend-1 962, backend-2 963      0                          80ms
node down        3587  backend-1 3480, backend-2 107     0                        1041ms
after start      9302  backend-1 7333, backend-2 1969    0                         417ms

client saw 0 non-2xx responses / connection errors out of 14834 requests
```

| Прогін | Запитів | 5xx / обривів у клієнта | Вузол поза пулом через | Повторено на backend-1 | Повернувся після `start` |
|---|---|---|---|---|---|
| `stop` № 1 | 18 943 | **0** | 0.49 с | — | 7.8 с |
| `stop` № 2 | 20 924 | **0** | 0.44 с | 2 | 6.3 с |
| `kill` № 1 | 14 834 | **0** | 0.52 с | — | 6.6 с |
| `kill` № 2 | 21 421 | **0** | 0.34 с | 7 | 6.8 с |

- **Виявлення за пів секунди**, а не за `inter × fall` ≈ 4 с: першим вузол вимикає пасивна перевірка — у лозі HAProxy `reason: Health analyze, info: "Detected 1 consecutive errors, last one was: L4 unsuccessful connection"`.
- **Нуль помилок у клієнта.** Запити, що встигли піти на мертвий вузол, HAProxy повторив на `backend-1` (у лозі — `+1` у полі повторів); клієнт отримав 200, лише довше (до ~1 с замість ~20 мс).
- **Повернення без перезапуску `lb`.** Після `start` HAProxy сам знаходить контейнер через Docker DNS (навіть якщо IP змінився) і повертає його в пул після двох вдалих перевірок `/health`. Більшість із ~6–8 с — старт самого ASP.NET (перевірка міграцій і сіду); від першої вдалої перевірки (`DOWN 1/2`) до `UP` — ~0.5 с.
- **`stop` проти `kill`.** При `stop` ASP.NET закриває listener і доробляє прийняті запити; при `kill` процес зникає миттєво, і запити на льоту обриваються — для GET це закриває `retry-on empty-response`. Для запису (голосування) повтор після відправлення — рішення Учасника 2 нижче.

### Відмова вузла: запис *(Учасник 2)*

**Що перевіряємо.** [`scripts/kill-test.py`](scripts/kill-test.py): 400 користувачів голосують у двох свіжих опитуваннях (800 голосів, 32 потоки) через балансувальник; після 10 % голосів — `docker compose kill backend-1` (SIGKILL) або з `--stop` — `docker compose stop backend-1` (SIGTERM). Клієнт інстансів не знає: будь-яка відповідь 5xx чи обрив з'єднання — це помилка, яку побачив би користувач. Після помилки клієнт один раз повторює той самий голос, щоб перевірити, що голос записано рівно один раз. Далі — ті самі перевірки цілісності, що в лабі 2, і повернення вузла.

```bash
python scripts/kill-test.py           # аварійна зупинка
python scripts/kill-test.py --stop    # штатна зупинка
```

**Рішення: окрема секція `be_vote` з повтором уже відправленого голосу** ([`haproxy/haproxy.cfg`](haproxy/haproxy.cfg), [ADR 0037](docs/ai/decisions/0037-vote-backend-retries.md)). У `be_api` Учасник 1 повторює запит на інший вузол лише тоді, коли не вдалося з'єднатися (запит ще не відправлено), а обрив уже відправленого запиту — лише для GET: повтор `POST /api/polls` створив би друге опитування. Для голосу повтор безпечний і після відправлення:

- голос і лічильник — одна транзакція (ADR 0014): на вбитому вузлі вона або закомічена цілком, або PostgreSQL її відкотить разом з обірваним з'єднанням — «половинчастого» голосу не буває;
- якщо коміт встиг, а відповідь загубилась, повтор на іншому вузлі отримає 409 завдяки `UNIQUE(poll_id, user_id)` — подвійного голосу не буває; повтор зміни голосу на той самий варіант дає 200 без змін.

Тому `POST /api/polls/{id}/vote` іде в `be_vote` з `retry-on conn-failure empty-response` і `option redispatch`. 5xx не повторюємо, як і в `be_api` — це «пастка 503» (нижче).

**Результати** (2 інстанси, 2026-10-28):

| Конфігурація HAProxy | Прогони | Помилки в клієнта (на 800 голосів) | Вузол виключено через | Голосів втрачено | Цілісність |
|---|---|---|---|---|---|
| П1-1: TCP-перевірки, без `redispatch` | 1 × kill | 52 (48 × 503, 4 × 502), до 18 с після kill | 11.2 с | 16 (повтор теж потрапив на мертвий вузол) | лічильники узгоджені |
| П1-3: `/health`, `redispatch`, `observe layer4`; голоси через `be_api` | 1 × kill | 6 × 502 — голоси, що саме оброблялись на вбитому вузлі | 0.9 с | 0 (повтор клієнта — 201) | ✓ |
| + `be_vote` з `track be_api/...` | 3 × kill + 1 × stop | 0, 1 × 502, 0; stop — 0 | 5.7 – 6.3 с | 0 | ✓ |
| + `be_vote` з власними перевірками, без `http-buffer-request` | 9 × kill + 1 × stop, потім холодний старт | 0 у 9 з 10, але після холодного старту до 6 × 502 (`SH--`, повтор не відбувся) | **0.9 – 1.2 с** | 0 | ✓ |
| **+ `option http-buffer-request` (обрано)** | 6 × kill + 1 × stop після холодного старту | **0 у кожному прогоні** (5 600 голосів); 3 голоси отримали 409 — HAProxy повторив уже закомічений голос | **0.9 – 1.2 с** | 0 | ✓ |

У всіх прогонах: рядків у `votes` = користувачів, лічильники по варіантах = рядки голосів, результати через балансувальник = БД; після `docker compose start backend-1` HAProxy повертає вузол у пул сам за 4–5 с, і він одразу віддає ті самі результати.

**Чому власні перевірки, а не `track`.** Учасник 1 запропонував брати стан вузлів з `be_api` (`track be_api/backend-N`) — менше запитів `/health`. Заміри показали ціну: у секції з `track` немає пасивної перевірки, а голоси вже не йдуть через `be_api`, тож його `observe layer4` їхніх помилок не бачить. Вбитий вузол лишався в пулі ≈ 6 с (до двох невдалих активних перевірок), і кожен голос, що потрапляв на нього, чекав 2 с `timeout connect`, перш ніж піти на інший вузол. Прогін тривав 9.5 с замість 6.5 с, а в одному прогоні голос, оброблений уже після коміту, отримав 502 (повтор клієнта — 409). З власними перевірками і `observe layer4` перша ж помилка з'єднання голосу виключає вузол за ≈ 1 с.

**Навіщо `http-buffer-request`.** Повторити можна лише запит, який HAProxy тримає в буфері цілком. Клієнт шле заголовки і тіло окремими пакетами, і HAProxy встигав переслати заголовки на вузол до приходу тіла — такий голос уже не відтворити, і в лозі були 502 `SH--` з 0 повторів. Опція змушує дочекатися тіла (кілька десятків байт) перед відправленням.

**Ціна повтору — 409 замість 201.** Якщо вузол закомітив голос і загинув, не встигнувши відповісти, HAProxy повторює голос на іншому вузлі, і клієнт отримує 409 «вже голосували» (у прогонах — 3 з 5 600). Голос при цьому записаний рівно один раз. Для клієнта це не помилка: 409 означає, що голос є.

**Чесна межа.** Повтор не рятує відповідь, яку вузол почав відправляти і не дописав (HAProxy уже передає її клієнту — повторювати нема чого). На 10 прогонів (8 000 голосів) з обраною конфігурацією такого не трапилось, а з `track` — один раз на 3 200 голосів. Навіть тоді клієнт, повторивши, отримує 409, тобто бачить, що голос є.

**Пастка 503 — перевірено.** `python scripts/redis-outage-check.py` через балансувальник: поки Redis зупинено, обидва вузли лишаються UP в обох секціях, `GET /results` — наш 503 ProblemDetails («The cache is temporarily unavailable»), а не сторінка HAProxy; голос — 201 і записаний рівно раз; після старту Redis усе працює без рестарту backend. Якби 5xx вважалися відмовою вузла (`observe layer7`) або причиною повтору (`retry-on 503`), падіння одного Redis вимкнуло б увесь пул.

### Scale-out: 1, 2, 3 інстанси *(Учасник 2)*

**Як міряли.** [`scripts/load.py`](scripts/load.py) через балансувальник, Round Robin, без затримки; конфігурації: 1 інстанс (`docker compose stop backend-2`), 2, 3 (`docker compose --profile scale up -d`). `read` — `GET /results` (кеш у Redis), `write` — голоси і зміни голосу 300 користувачів в одному опитуванні з 4 варіантами (гаряче опитування з high-load сценарію). Поруч знімали `docker stats` (CPU контейнерів) і `pg_stat_activity` (на що чекають активні сесії PostgreSQL). Машина — 24 ядра, усе (стек і генератор) на ній.

**Серія 1 — як є, без лімітів CPU** (1 генератор × 32 потоки, 3 прогони × 15 с):

| Інстансів | `read`, RPS | `read` p99, мс | `write`, RPS | `write` p99, мс | 5xx |
|---|---|---|---|---|---|
| 1 | 1749 – 1791 | 46 – 47 | 250 – 306 | 947 – 1132 | 0 |
| 2 | 1721 – 1834 | 46 – 48 | 233 – 282 | 1107 – 1371 | 0 |
| 3 | 1741 – 2082 | 42 – 46 | 234 – 288 | 1035 – 1347 | 0 |

Масштабування не видно ні для читання, ні для запису. Причини різні, і їх треба було розділити:

- **Читання впиралося в генератор.** Один процес Python (GIL) видає ≈ 1.8k RPS незалежно від кількості інстансів; три генератори паралельно — ≈ 4.7–5.1k. Але й тоді — **≈ 4.8k на 1, 2 і 3 інстансах**: один `backend-1` сам обробляв ≈ 5k RPS, займаючи 5.6 ядра з 24. Контейнери без лімітів, тож на одній машині другий інстанс не додає заліза — лише ділить те саме (CPU кожного падає з ≈ 560 % до ≈ 250 %).
- **Запис упирається не в backend** — див. серію 3.

**Серія 2 — `read`, кожен інстанс = «сервер» з одним ядром** (`cpus: 1.0` на кожен backend у локальному `docker-compose.override.yml`, 3 генератори × 32 потоки, 20 с; показано другий прогін — перший включає прогрів JIT після рестарту):

| Інстансів | RPS (сума 3 генераторів) | p95, мс | p99, мс | CPU кожного backend | CPU `lb` |
|---|---|---|---|---|---|
| 1 | 1491 | 110 | 167 | ≈ 100 % | ≈ 2 % |
| 2 | 2785 (× 1.87) | 89 | 116 | ≈ 100 % | ≈ 4 % |
| 3 | 3218 (× 2.16) | 80 | 106 | ≈ 100 % | ≈ 7 % |

Так видно, для чого горизонтальне масштабування: читання не торкається PostgreSQL (результати з кешу Redis), інстанси нічого не ділять, тож кожен новий вузол додає ≈ ще одну порцію пропускної здатності, а латентність падає. Третій інстанс дав менший приріст, ніж другий (`backend-3` щойно стартував і ще прогрівався, генератори теж ближчі до своєї стелі).

**Серія 3 — `write`, ті самі ліміти в одне ядро** (1 генератор × 32 потоки, 15 с, другий прогін):

| Інстансів | RPS | p99, мс | Активні сесії PostgreSQL, що чекають на `Lock` | CPU `postgres` |
|---|---|---|---|---|
| 1 | 108 | 2685 | — (backend на 96 % CPU — межа в ньому) | ≈ 1 % |
| 2 | 153 | 2009 | 26 з ≈ 28 | ≈ 160 % |
| 3 | 242 | 1229 | 26–29 з ≈ 30 | ≈ 150 % |
| для порівняння: 3 без лімітів (серія 1) | 234 – 288 | 1035 – 1347 | — | ≈ 300–350 % |

Поки backend слабкий (1 ядро), запис росте з кількістю інстансів. Але вже на трьох він виходить на ту саму стелю ≈ 250–300 RPS, що й без лімітів, і далі не росте: майже всі активні сесії PostgreSQL стоять у черзі на рядкове блокування. Лічильники після кожного прогону узгоджені (0 розбіжностей), 5xx — 0.

**З'єднання з БД (другий критерій П1-2):** під навантаженням на трьох інстансах — 77–79 клієнтських з'єднань у `pg_stat_activity` (бюджет 3 × 30 = 90, ADR 0032), на двох — 55, на одному — 21–31. Пул жодного разу не вичерпався (немає таймаутів очікування з'єднання, 0 помилок).

### Наступний bottleneck *(Учасник 2)*

Висновок за числами з «Scale-out» по чотирьох кандидатах методички:

| Кандидат | Що показали заміри | Обмежує? |
|---|---|---|
| **Shared Storage Locks** | на 2–3 інстансах 26–29 з ≈ 30 активних сесій PostgreSQL чекають на `Lock`; запис виходить на стелю ≈ 250–300 RPS і з новими інстансами не росте; p99 запису ≈ 1 с | **так — головне обмеження запису** |
| Database connection pool | 77–79 з'єднань на трьох інстансах при бюджеті 90; без таймаутів очікування | поки ні, але це наступне: кожен інстанс — ще 30 з'єднань, а `max_connections` = 100 (ADR 0018, 0032). Четвертий інстанс уже вимагає зменшити пул до 22 |
| CPU Load Balancer | ≈ 2–7 % при ≈ 1.5–3.2k RPS, ≈ 270–295 % (≈ 3 ядра з 24) при ≈ 5k RPS | ні; для читання на одній машині — наступний кандидат після самих backend-ів |
| Network I/O | усе всередині одного хоста через Docker bridge, відповіді малі (JSON ≈ 0.5 КБ) | ні |

**Чому саме блокування.** У гарячому опитуванні голоси всіх користувачів змінюють `options.vote_count` у тих самих 4 рядках (`vote_count ± 1` у транзакції голосу, ADR 0014), а зміна голосу ще й блокує рядок голосу `FOR UPDATE` (ADR 0017). Транзакції на один рядок PostgreSQL виконує по черзі — скільки б backend-ів не надсилало їх паралельно. Це bottleneck №1 з лаби 1 («Bottleneck Analysis» вище), тепер підтверджений числами: горизонтальне масштабування compute-шару його не лікує, бо сховище спільне (і так і має бути — саме це дає узгодженість між інстансами з лаби 2).

**Що далі (не в цій лабі):**

- **читання** вже винесено з PostgreSQL у кеш Redis — тому воно й масштабується; схема ключів, TTL, fallback на БД, захист від stampede — лаба 4;
- **запис:** розбити гарячий лічильник на кілька рядків-«шардів» (`vote_count` = сума N рядків, кожен голос оновлює випадковий шард) — менше конкуренції за один рядок; або писати голос одразу, а лічильник оновлювати пакетно / асинхронно (черга, фоновий агрегатор), прийнявши, що результати відстають на секунду-дві; або рахувати результати з `votes` (`COUNT ... GROUP BY`) і кешувати — без гарячого рядка взагалі;
- **пул з'єднань:** для 4+ інстансів — менший пул на інстанс (ADR 0032) або PgBouncer перед PostgreSQL.

Повні заміри на 200 VU з k6, saturation point і p95 / p99 як baseline — лаба 5.

### Архітектура і розгортання з балансувальником *(Учасник 1)*

```mermaid
flowchart LR
    Client["Клієнт<br/>curl / Swagger / load.py"]

    subgraph host ["Хост: опубліковані порти"]
        P8080[":8080 — API"]
        P8404[":8404 — /stats"]
    end

    subgraph net ["app-network — приватна мережа, назовні відкритий лише lb"]
        LB["lb: HAProxy 3.4<br/>frontend fe_api :8080<br/>backend be_api: roundrobin<br/>активна перевірка GET /health, пасивна layer4<br/>retries + redispatch"]
        subgraph pool ["Upstream-пул be_api (stateless, один образ)"]
            B1["backend-1:8080"]
            B2["backend-2:8080"]
            B3["backend-3:8080<br/>профіль scale"]
        end
        PG[("PostgreSQL 17<br/>max_connections 100<br/>≤ 30 з'єднань на інстанс")]
        RD[("Redis 8<br/>кеш результатів,<br/>ключі DataProtection")]
    end

    Client -->|HTTP/JSON + JWT| P8080 --> LB
    Client -.->|браузер| P8404 -.-> LB
    LB -->|HTTP + X-Forwarded-For| B1
    LB -->|HTTP| B2
    LB -->|HTTP| B3
    B1 --> PG
    B2 --> PG
    B3 --> PG
    B1 --> RD
    B2 --> RD
    B3 --> RD
```

- **Клієнтський трафік** іде лише на `lb:8080`; backend-и портів не мають, тож обійти балансувальник неможливо (п. 2.2). Сторінка статистики — інтерфейс самого балансувальника.
- **Upstream-пул** — 2 інстанси за замовчуванням, 3-й у профілі `scale`; HAProxy знаходить їх через Docker DNS під час роботи. Компоненти всередині інстансу ті самі, що на C4 лаби 2 (розділ «Архітектура»).
- **Сховища спільні й не масштабуються разом із пулом:** кожен інстанс тримає до 30 з'єднань з PostgreSQL, тому для 4+ інстансів пул одного інстансу зменшується до `floor(90 / N)` ([ADR 0032](docs/ai/decisions/0032-connection-budget-for-scale-out.md)).

**Розгортання з балансувальником** — усе однією командою, без ручних кроків:

```bash
docker compose up -d --build                     # 2 інстанси: postgres, redis, lb, backend-1, backend-2 (+ pgAdmin)
docker compose --profile scale up -d             # 3 інстанси: + backend-3, у пулі за ~9 с без перезапуску lb
docker compose stop backend-2                    # 1 інстанс: балансувальник виключає вузол сам за < 1 с
docker compose start backend-2                   # вузол повертається в пул сам після 2 вдалих перевірок
docker compose --profile scale rm -sf backend-3  # прибрати 3-й інстанс
bash scripts/lb-algorithm.sh leastconn           # перемкнути алгоритм наживо (roundrobin | leastconn | weighted | source)
docker compose logs -f lb                        # лог HAProxy: вузол, код, таймінги кожного запиту; зміни стану вузлів
docker compose down -v                           # повне очищення → наступний up — холодний старт
```

| Що | Де |
|---|---|
| Стан вузлів, кількість запитів і час відповіді кожного | http://localhost:8404/stats (CSV — `/stats;csv`) |
| Лог запитів: `fe_api be_api/backend-2 0/0/0/3/3 200 …` — вузол, таймінги `Tq/Tw/Tc/Tr/Ta`, код, повтори (`+1`) | `docker compose logs lb` |
| Конфіг балансувальника | [`haproxy/haproxy.cfg`](haproxy/haproxy.cfg) (змонтований read-only; зміни — `docker compose kill -s USR2 lb`) |
| Прямий доступ до інстансу (налагодження) | `docker compose -f docker-compose.yml -f docker-compose.debug.yml up -d` → `127.0.0.1:8091 / 8092 / 8093` |

На холодному старті перші секунди (поки backend-и застосовують міграції й сід) HAProxy відповідає власним 503 «No server is available» — вузли ще DOWN на сторінці статистики.

### Балансувальник як SPOF *(Учасник 1)*

Ми прибрали точку відмови в compute-шарі — будь-який backend можна вбити без помилок у клієнта, — але поставили перед ним **один** HAProxy. Якщо впаде він, система недоступна при повністю живих backend-ах: це і є Single Point of Failure (п. 4 процедури захисту). Шляхи усунення:

| Підхід | Як працює | Ціна / обмеження |
|---|---|---|
| **Keepalived / VRRP** (active-passive) | два балансувальники ділять одну віртуальну IP-адресу (VIP); активний шле VRRP-heartbeat, а коли той зникає, резервний забирає VIP за 1–3 с. Клієнти й DNS бачать ту саму адресу | потрібна спільна L2-мережа; резервний вузол простоює; конфіги двох LB тримати однаковими |
| **DNS Round Robin** | кілька A-записів на різні балансувальники, клієнти розходяться між ними | дешево, але DNS кешується (TTL): клієнт не знає, що адреса мертва, health check-ів немає — частина клієнтів «висить» до спливання TTL |
| **Керований хмарний балансувальник** (AWS ALB / NLB, GCP LB), anycast | провайдер сам тримає кілька екземплярів у різних зонах доступності за однією адресою | залежність від провайдера, гроші |

```mermaid
flowchart LR
    C["Клієнти"] --> VIP(["VIP 10.0.0.100"])
    VIP --> LB1["HAProxy #1<br/>MASTER"]
    VIP -.->|після відмови #1| LB2["HAProxy #2<br/>BACKUP"]
    LB1 <-.->|VRRP heartbeat| LB2
    LB1 --> POOL["backend-1..N"]
    LB2 -.-> POOL
```

У нашому стенді один HAProxy у compose — свідомо: це навчальний стенд на одному хості, де сам хост і так є точкою відмови, а Keepalived потребує окремої мережі й прав `NET_ADMIN`. На захисті показуємо схему вище і пояснюємо, як VIP переїжджає на резервний вузол.

### Підсумок лаби 3: порівняння алгоритмів і відмова вузла *(С-3, обидва)*

**Порівняльний аналіз алгоритмів** — одна таблиця з двох експериментів: розподіл послідовних запитів (П1-4, 300 × `GET /health`) і поведінка під паралельним навантаженням із повільним вузлом (П2-3, `backend-2` +200 мс, 32 потоки × 20 с).

| Алгоритм | Розподіл, однакові вузли (2 / 3 інстанси) | Повільний вузол: частка на нього · RPS · p95 · p99 | Коли обирати |
|---|---|---|---|
| Round Robin | 50 / 50 · 33 / 33 / 33 % | 50 % · ≈ 300 · 209 мс · ≈ 215 мс | однакові вузли, короткі однакові запити |
| **Least Connections** | 53 / 47 · 31 / 34 / 35 % | **2.5 % · 1700–2000 · 23–28 мс** · ≈ 215 мс | запити різної тривалості, вузол може деградувати — **наш вибір** |
| Weighted 3 : 1 | 75 / 25 · 60 / 20 / 20 % | не міряли — частку задає вага, а не стан вузла | вузли різної відомої потужності |
| IP Hash (`source`) | 0 / 100 · 0 / 100 / 0 % | — | лише для stateful-сервісів; за NAT / з одного хоста все йде на один вузол |

Наш профіль — суміш мілісекундних читань із кешу і голосів у гаряче опитування, що стоять у черзі на рядкове блокування до ~1 с (див. «Scale-out»). Тривалість запитів різна, тож Least Connections кращий за Round Robin; на однакових вузлах він поводиться так само (53 / 47), тож нічого не втрачаємо. p99 з повільним вузлом не покращує жоден алгоритм — для цього вузол треба виводити з пулу (degraded-перевірка) або знижувати йому вагу.

**Відмова вузла — результати разом** (2 інстанси, потік запитів, посеред — `docker compose stop` / `kill` одного вузла):

| Сценарій | Скрипт | Прогонів | 5xx / обривів у клієнта | Вузол поза пулом через | Цілісність даних |
|---|---|---|---|---|---|
| Читання (GET), `be_api` | `lb-failover.py [--kill]` | 2 × stop + 2 × kill, ≈ 76 тис. запитів | **0** | 0.34 – 0.52 с | — |
| Запис (голосування), `be_vote` | `kill-test.py [--stop]` | 6 × kill + 1 × stop після холодного старту, 5 600 голосів | **0** (3 голоси — 409 після повтору вже закоміченого) | 0.9 – 1.2 с | рядків = користувачів, лічильники узгоджені, результати = БД |
| Падіння Redis (не вузла) | `redis-outage-check.py` | 2 | 0 «чужих» помилок: клієнт бачить наш 503 ProblemDetails, вузли лишаються UP | — (пастка 503 обійдена) | голос записаний рівно раз |
| Падіння PostgreSQL | вручну, «Health checks» | 1 | HAProxy 503 за ~3 мс замість 13–19 с очікування | ~4.6 с (усі вузли) | — |

Повернення вузла після `docker compose start` — 4–8 с без перезапуску балансувальника; майже весь час — старт ASP.NET.

**Вимоги розділу 3 методички:**

| Вимога | Де |
|---|---|
| Конфігураційний файл балансувальника | [`haproxy/haproxy.cfg`](haproxy/haproxy.cfg) — `be_api` (Учасник 1, ADR 0031, 0033, 0034) і `be_vote` (Учасник 2, ADR 0037) |
| Оновлена архітектурна схема: клієнт, балансувальник, upstream-пул | «Архітектура і розгортання з балансувальником» (Mermaid) |
| Звіт: порівняльний аналіз алгоритмів і результати відмови вузла | ця таблиця + підрозділи «Алгоритми балансування», «Асиметричне навантаження», «Відмова вузла: читання / запис» |

Сценарій захисту за чотирма пунктами процедури з командами і відповідями на типові питання — [`docs/lab3-guide.md`](docs/lab3-guide.md).

## Лабораторна 4: Розподілене кешування

Методичка — [`docs/labs/Lab4 - Distributed Caching.md`](docs/labs/Lab4%20-%20Distributed%20Caching.md), список задач — [`docs/lab4/participant-1.md`](docs/lab4/participant-1.md), посібник до захисту — [`docs/lab4-guide.md`](docs/lab4-guide.md), сторінка для викладача — [`docs/about/lab4.md`](docs/about/lab4.md). Лабу 4 за домовленістю учасників виконує Учасник 1. Рішення — ADR 0041 і далі в [`docs/ai/decisions/`](docs/ai/decisions/README.md).

Відправна точка — кеш результатів у Redis з лаби 2 (ADR 0026, 0027): спільний для всіх інстансів, ключ `results:{pollId}`, TTL 10 с, `DEL` при голосі, publish, close і delete. Лаба 4 доводить його до вимог методички: обґрунтування, схема ключів і TTL, інвалідація без гонки, `X-Cache`, заміри, fallback на БД.

### Вибір об'єкта кешування

Кешуємо **лише `GET /api/polls/{id}/results`** — агреговані результати для лайв-дашборду. Критерії методички (2.1) для всіх кандидатів:

| Ендпоінт | Читання vs запис | Допустима застарілість | Вартість без кешу | Варіанти ключа / точки інвалідації | Рішення |
|---|---|---|---|---|---|
| `GET /polls/{id}/results` | Найчастіше читання в системі: кожен глядач дашборду опитує його раз на 1–2 с, тисячі на гаряче опитування; запис — голоси в це опитування | Секунди для дашборду прийнятні; але сам виборець має одразу побачити свій голос | Один запит (опитування + ≤ 20 варіантів за PK) і сума в застосунку — дешево, **але** кожен запит займає з'єднання з пулу саме тоді, коли транзакції голосів стоять у черзі на блокування (bottleneck №2, №3) | Один на опитування (видимість перевіряється після читання, `CreatorId` у записі); 4 точки інвалідації, усі в нашому коді | **Кешуємо** |
| `GET /polls/{id}` | Приблизно раз на виборця (відкрив сторінку — проголосував); змінюється лише при publish / close | Статус має змінитися швидко (кнопка голосування) | Опитування + автор + варіанти, порівнянно | Один на опитування; publish / close | Поки ні: не на шляху пікового навантаження — `POST /vote` читає опитування сам, а не через цей ендпоінт. Кандидат, якщо лаба 5 покаже його в профілі |
| `GET /polls?status=&creatorId=&page=&pageSize=` | Помірно: перегляд каталогу, а не піковий сценарій (виборці гарячого опитування приходять за прямим посиланням) | Десятки секунд прийнятні — нове опитування може з'явитися в каталозі трохи пізніше | Дорожче за результати: `COUNT(*)` росте з кількістю опитувань, плюс сторінка з `JOIN users` і підрахунком варіантів | Публічний вигляд змінюється **лише при publish / close** (create створює чернетку, видаляти можна лише чернетки, редагування немає), тож один лічильник покоління інвалідував би всі сторінки; ключ потребує хешу параметрів (status, creatorId, page, pageSize). **Але видимість персональна:** автор бачить ще й свої чернетки та непублічні опитування, тож спільний запис годиться лише для анонімних запитів або потребує додаткового запиту в БД, щоб довести, що таких опитувань у користувача немає | **Ні** — не на шляху пікового навантаження, а спільний запис обслуговував би лише частину трафіку. Кандидат, якщо лаба 5 покаже каталог у профілі: кешувати анонімний вигляд, ключ `polling:polls:list:v1:g{gen}:{params_hash}`, TTL ≈ 30 с, `INCR` при publish / close |
| `GET /auth/me` | Раз на сесію | — | Пошук за PK | Свій для кожного користувача | **Ні** — тривіальний запит, персональні дані |
| `POST /auth/login` | По суті запис (перевірка пароля) | — | Навмисно дорогий PBKDF2 | — | **Ні** — кешувати перевірку облікових даних небезпечно |
| `POST /vote`, `POST / PATCH / DELETE /polls` | Запис | — | — | — | **Ні** — це мутації, вони **інвалідують** кеш |
| Читання всередині `POST /vote` (статус і дати опитування, належність варіанта) | Тисячі однакових читань одного опитування під час піку; дані змінюються лише при publish / close | **Жодної** для статусу: застарілий `active` пропустить голос у вже закрите опитування — це порушене бізнес-правило, а не старе число | Два пошуки за PK, частки мілісекунди | Один на опитування; publish / close | **Ні** — bottleneck голосування — блокування рядка `vote_count` (лаба 3, П2-6: 26–29 з ≈ 30 сесій у `Lock`), а не ці читання: ризик без виграшу. Перенести сам лічильник у Redis (write-behind) означало б атакувати блокування, але Redis став би джерелом правди — це інший патерн, поза межами лаби |
| `/health` | Перевірка балансувальника раз на 2 с | Жодної: має показувати живий стан БД | `SELECT 1` | — | **Ніколи** |

Чесна примітка: SQL для результатів дешевий завдяки денормалізованому `options.vote_count` (ADR 0014) — агрегат не рахується `COUNT(*)` по `votes`. Тож головний виграш кешу не в latency одного запиту, а в тому, що потік читань дашборду **не забирає з'єднання з пулу і не конкурує з транзакціями голосів** у момент піку. Заміри cold vs hot — нижче.

### Cache-Aside, схема ключів і TTL

Рішення — ADR 0041, код — [`Results/ResultsCache.cs`](src/PollingPlatform.Api/Results/ResultsCache.cs) і [`Results/ResultsService.cs`](src/PollingPlatform.Api/Results/ResultsService.cs). Алгоритм Cache-Aside (2.3):

1. **Key lookup.** Один Lua-скрипт за один round-trip читає лічильник покоління опитування і значення цього покоління.
2. **Cache Hit** — відповідь віддається з Redis без звернення до БД. Видимість чернетки перевіряється за `CreatorId`, який лежить у записі.
3. **Cache Miss** — агрегат читається з PostgreSQL і записується в Redis (`SET … EX`) під поколінням, прочитаним на кроці 1, з TTL за статусом опитування.

**Специфікація ключів** — шаблон `domain:entity:format:id:state`:

| Ключ | Тип | TTL | Що зберігає |
|---|---|---|---|
| `polling:results:v1:{pollId}:g{generation}` | string (JSON `CachedPollResults`) | за статусом, див. нижче | агрегат результатів + `CreatorId` для перевірки видимості |
| `polling:results:gen:{pollId}` | integer (немає ключа = 0) | **без TTL** | покоління: збільшується при кожній мутації опитування |

- `polling` — простір імен застосунку (у тому ж Redis лежать ключі DataProtection, ADR 0023), `results` — сутність, `v1` — версія формату значення: якщо `CachedPollResults` змінить форму, ключі стануть `v2`, і під час поступового оновлення інстанси різних версій не читатимуть JSON одне одного.
- Колізії неможливі: усі змінні сегменти — цілі числа між фіксованими літералами.
- **Хешу параметрів немає, бо відповідь від параметрів не залежить:** у запиту немає query-параметрів, а відповідь однакова для всіх користувачів (видимість вирішується після читання). З'являться параметри — стануть сегментом `{params_hash}` після `{pollId}`.
- Лічильник без TTL навмисно: якби він сплив, поки живе значення його покоління, читач міг би повернутися до старого покоління. Коштує це один маленький ключ на опитування.

**Регламент TTL.** TTL — страховка на випадок втраченої інвалідації (Redis «моргнув», ADR 0027), а не механізм актуальності: актуальність забезпечує явна інвалідація. Тому TTL залежить від того, чи можуть дані ще змінитися:

| Статус опитування в записі | TTL | Чому |
|---|---|---|
| `active` | 10 с + 0–20 % | Голоси йдуть, тож якщо інвалідація загубиться, застарілість має бути обмежена секундами: для дашборду це прийнятно, хвилина — вже ні. Коротший TTL нічого не дає: під час голосування інвалідації приходять набагато частіше за будь-який TTL, а тихе опитування коштує одне читання з БД раз на 10 с |
| `draft` | 10 с + 0–20 % | Читає лише автор; publish і delete інвалідують. Тримати довше немає сенсу |
| `closed` | 1 год + 0–20 % | Результати остаточні: голосувати можна лише в `active`, із `closed` переходів немає, видаляти можна лише чернетки. TTL тут лише обмежує пам'ять |

- Довгий TTL отримують **лише дані, які вже не зміняться.** Запис, порахований, поки опитування було активним, лишається з TTL 10 с, навіть якщо опитування закрили мить потому. Тож навіть при втраченій інвалідації застаріле значення живе не довше ≈ 12 с.
- **Jitter** (+0–20 % випадково) — захист від Cache Avalanche. Після рестарту Redis або холодного старту багато записів створюються в одну секунду; з фіксованим TTL вони і спливли б в одну секунду і разом пішли б у PostgreSQL. З jitter спливання розтягується на 2 с (active) і 12 хв (closed).

Перевірка в Redis (`docker compose exec redis redis-cli`): `GET polling:results:gen:1` → `n`, далі `TTL polling:results:v1:1:g<n>` → 10–12 після читання активного опитування; для закритого виміряно 3906 с.

### Інвалідація

Кожна мутація, що змінює результати чи видимість, — `POST /vote`, `PATCH publish`, `PATCH close`, `DELETE` — після коміту в БД викликає `InvalidateAsync`. Це один атомарний Lua-скрипт: `INCR` лічильника покоління і `UNLINK` значення попереднього покоління. Наступне читання будь-яким інстансом шукає нове покоління, промахується і йде в БД. Ці чотири виклики були й у лабі 2; змінилося те, **як** вони інвалідують.

**Чому не просто `DEL`, як у лабі 2.** `DEL` мав відому гонку (ADR 0026):

1. Читач промахнувся і прочитав агрегат із БД **до** коміту голосу.
2. Голос закомітився, зробив `DEL` і віддав виборцю 201.
3. Читач поклав свій старий агрегат у кеш **після** `DEL`.

Далі всі читали застаріле значення аж до TTL, хоча виборець уже отримав 201 — тобто вимога 2.5 «наступне читання гарантовано свіже» не виконувалась.

З поколіннями читач записує агрегат під поколінням, прочитаним **до** запиту в БД:
- якщо інвалідація встигла між читанням з БД і записом, запис ляже під старе покоління, яке ніхто вже не читає, і зникне за TTL;
- якщо читач прочитав покоління вже після інвалідації, то й до БД він звернувся після коміту, тож бачить зміну.

Звідси гарантія: **будь-яке читання, що почалося після відповіді на мутацію, бачить цю мутацію** — на будь-якому інстансі.

**Доказ — [`scripts/cache-race-check.py`](scripts/cache-race-check.py).** 60 раундів; у кожному 8 нових користувачів одночасно голосують за один варіант, а 12 потоків увесь цей час читають результати. Після раунду контрольне читання має показати рівно стільки голосів, скільки закомічено. Нових голосів до наступного раунду немає, тож застарілий запис дожив би до TTL і контрольне читання його гарантовано побачило б. Два інстанси, через балансувальник, 2026-11-02:

| Інвалідація | Прогонів | Раундів із застарілим читанням після 201 (з 60) |
|---|---|---|
| `DEL` (код лаби 2, тимчасово зібраний для порівняння) | 5 | 2, ≥ 3, ≥ 3, 5, 4 — кеш відставав на 1–2 голоси |
| **Покоління (лаба 4)** | 5 | **0, 0, 0, 0, 0** (3.4–4.1 тис. паралельних читань у кожному прогоні) |

Один голос на раунд гонку не відтворює (0 з 200 на обох версіях): для неї потрібна друга інвалідація саме тоді, коли читач, що промахнувся після першої, ще між читанням з БД і записом у кеш. Тому в скрипті — пачки одночасних голосів: їхні коміти вишиковуються в чергу на блокуванні рядка `vote_count`, і кожен інвалідує кеш окремо.

Ціна рішення: значення старих поколінь, записані «запізнілими» читачами, ніхто не читає, і вони живуть до свого TTL. Під піком це не більше ніж «читань за секунду × 10 с» маленьких ключів.

### `X-Cache` і логування

Рішення — ADR 0042. Джерело даних видно трьома способами, від найпростішого до найдокладнішого:

| Де | Що видно | Як подивитися |
|---|---|---|
| Заголовок відповіді `X-Cache` | `HIT` — з Redis без звернення до БД, `MISS` — прочитано з БД і покладено в кеш | `curl -si localhost:8080/api/polls/1/results \| grep -i x-cache` |
| Лог балансувальника | джерело, інстанс і час відповіді кожного читання в одному рядку: `{HIT}` / `{MISS}` (у решти ендпоінтів — `{}`) | `docker compose logs lb \| grep results` |
| Лог backend (рівень Debug) | кожна операція кешу: `HIT` / `MISS` з поколінням, `STORE` зі статусом і TTL, `INVALIDATE n -> n+1` | `CACHE_LOG_LEVEL=Debug docker compose up -d`, далі `docker compose logs -f backend-1 backend-2` |

Лог backend за замовчуванням на рівні `Information` і про кеш мовчить: під навантаженням це був би рядок на кожен запит. Для демонстрації рівень вмикається змінною `CACHE_LOG_LEVEL` без перезбирання образу. Попередження про недоступний Redis пишуться завжди.

Приклад через балансувальник (2026-11-02): читання → голос → читання.

```text
fe_api be_api/backend-2 0/0/0/75/75 200 426 - - ---- 1/1/0/0/0 0/0 {MISS} "GET /api/polls/73/results HTTP/1.1"
fe_api be_api/backend-1 0/0/0/30/30 200 425 - - ---- 1/1/0/0/0 0/0 {HIT} "GET /api/polls/73/results HTTP/1.1"
fe_api be_api/backend-2 0/0/0/14/14 200 425 - - ---- 1/1/0/0/0 0/0 {HIT} "GET /api/polls/73/results HTTP/1.1"
                                                         (POST /vote → 201 через backend-1)
fe_api be_api/backend-1 0/0/0/51/51 200 428 - - ---- 1/1/0/0/0 0/0 {MISS} "GET /api/polls/73/results HTTP/1.1"
fe_api be_api/backend-2 0/0/0/5/5   200 427 - - ---- 1/1/0/0/0 0/0 {HIT} "GET /api/polls/73/results HTTP/1.1"
```

Те саме в лозі backend з `CACHE_LOG_LEVEL=Debug`:

```text
backend-2  Results cache MISS: poll 73, generation 1
backend-2  Results cache STORE: poll 73, generation 1, status Active, TTL 10.1 s
backend-2  Results cache HIT: poll 73, generation 1
backend-1  Results cache INVALIDATE: poll 73, generation 1 -> 2
backend-1  Results cache MISS: poll 73, generation 2
backend-1  Results cache STORE: poll 73, generation 2, status Active, TTL 11.0 s
backend-2  Results cache HIT: poll 73, generation 2
```

Копію, яку поклав у кеш `backend-2`, одразу віддає `backend-1`, і навпаки: кеш один на всі інстанси. Час у цих рядках — з першого прогону після старту (прогрів JIT), тому він не є заміром; заміри cold vs hot — нижче.

### Cold vs Hot

**Як міряли — [`scripts/cache-latency.py`](scripts/cache-latency.py).** Кожна пара вимірювань:
- **cold** — перше читання після інвалідації. Скрипт сам робить `INCR polling:results:gen:1` — те саме, що голос чи publish, — тож backend промахується, читає PostgreSQL і пише в Redis;
- **hot** — одразу наступне читання того самого опитування, тобто попадання.

Кожне вимірювання звіряється з `X-Cache` (MISS / HIT); невідповідні відкидаються. Спершу 50 пар прогріву (JIT, пули з'єднань), їх не рахуємо. Запити йдуть через балансувальник по одному keep-alive з'єднанню, по черзі на обидва інстанси. Час міряє клієнт, тож він включає HAProxy і мережу Docker. Опитування — гаряче #1 із сіду (4 варіанти), стек без навантаження. Три прогони по 500 пар, 2026-11-02:

| Запит | p50 | p95 | p99 | середнє | мін |
|---|---|---|---|---|---|
| cold (MISS) | 3.80 / 3.79 / 3.82 мс | 4.80–5.48 мс | 6.54–8.16 мс | ≈ 4.0 мс | ≈ 2.9 мс |
| hot (HIT) | 1.99 / 2.00 / 1.99 мс | 2.52–2.70 мс | 3.67–3.82 мс | ≈ 2.1 мс | ≈ 1.5 мс |
| cold / hot | **× 1.9** | × 1.9–2.0 | × 1.7–2.1 | | |

Що з цього випливає:
- **Попадання вдвічі швидше за промах.** З ~2 мс hot-запиту ~1.5 мс — це спільні накладні витрати (HTTP, HAProxy, мережа Docker, ASP.NET); сам Redis відповідає за частки мілісекунди. Отже, без цих накладних витрат кеш скорочує роботу backend у кілька разів.
- **Абсолютний виграш — ~2 мс, і це очікувано.** Запит результатів дешевий за конструкцією: агрегат читається з денормалізованого `vote_count`, а не рахується `COUNT(*)` по `votes` (ADR 0014). На порожній БД промах коштує один короткий запит до PostgreSQL.
- **Головна цінність кешу — не latency одного запиту, а те, що при HIT немає жодного звернення до БД.** Під час піку голосування транзакції голосів стоять у черзі на блокуванні рядка `vote_count` і тримають з'єднання з пулу (лаба 3, П2-6: 26–29 з ≈ 30 активних сесій у `Lock`). Кожне читання дашборду, яке йде в БД, забирає ще одне з'єднання. Кеш знімає з PostgreSQL усі читання, крім першого після кожного голосу. Кількісне порівняння під навантаженням (cache on / off, p99 під ramp-up) — сценарій лаби 5.
- Найперший запит після старту контейнера — 50–75 мс (прогрів JIT і пулу з'єднань): видно в лозі HAProxy в підрозділі «`X-Cache` і логування». Тому скрипт відкидає прогрів.

**Демонстрація всіх трьох пунктів процедури захисту — [`scripts/cache-demo.py`](scripts/cache-demo.py)** (`--pause` — чекати Enter перед кожним кроком). Біля кожного читання скрипт показує інстанс, `X-Cache`, `totalVotes`, час відповіді, а також покоління і TTL ключа в Redis, прочитані напряму. Прогін 2026-11-02:

```text
=== 1. Cache Hit / Miss ===
  first read (cold)          backend-1  HTTP 200  X-Cache=MISS   totalVotes=0 status=active    6.6 ms   redis: gen=1 TTL(g1)=10s
  second read                backend-2  HTTP 200  X-Cache=HIT    totalVotes=0 status=active   21.8 ms   redis: gen=1 TTL(g1)=10s
  third read                 backend-1  HTTP 200  X-Cache=HIT    totalVotes=0 status=active    5.0 ms   redis: gen=1 TTL(g1)=10s

=== 2. Invalidation on a mutation ===
  POST vote                  backend-1  HTTP 201  25.4 ms   redis: gen=2 TTL(g2)=no entry
  read after the vote        backend-2  HTTP 200  X-Cache=MISS   totalVotes=1 status=active    8.2 ms   redis: gen=2 TTL(g2)=11s
  read again                 backend-1  HTTP 200  X-Cache=HIT    totalVotes=1 status=active    5.7 ms   redis: gen=2 TTL(g2)=11s
  PATCH close                backend-2  HTTP 200   redis: gen=3 TTL(g3)=no entry
  read after close           backend-1  HTTP 200  X-Cache=MISS   totalVotes=1 status=closed    8.4 ms   redis: gen=3 TTL(g3)=3845s
  read again                 backend-2  HTTP 200  X-Cache=HIT    totalVotes=1 status=closed    5.5 ms   redis: gen=3 TTL(g3)=3845s
  poll 92: warm the cache    backend-1  HTTP 200  X-Cache=MISS   totalVotes=0 status=active   26.1 ms   redis: gen=1 TTL(g1)=11s
  read again                 backend-2  HTTP 200  X-Cache=HIT    totalVotes=0 status=active   20.0 ms   redis: gen=1 TTL(g1)=11s

=== 3. Fallback: docker compose stop redis ===
  read, Redis down           backend-1  HTTP 200  X-Cache=BYPASS totalVotes=0 status=active    6.5 ms   redis: unavailable
  POST vote, Redis down      backend-2  HTTP 201  11.5 ms
  read after the vote        backend-2  HTTP 200  X-Cache=BYPASS totalVotes=1 status=active   23.8 ms   redis: unavailable
  GET /health                           HTTP 200  Healthy - nodes stay in the LB pool

=== 3. Fallback: docker compose start redis ===
  read, Redis back           backend-2  HTTP 200  X-Cache=BYPASS totalVotes=1 status=active   14.1 ms   redis: gen=0 TTL(g0)=no entry
  ... (ще 4 такі рядки: клієнт Redis перепідключається ~2.5 с)
  read, Redis back           backend-1  HTTP 200  X-Cache=MISS   totalVotes=1 status=active   19.1 ms   redis: gen=0 TTL(g0)=10s
  read again                 backend-2  HTTP 200  X-Cache=HIT    totalVotes=1 status=active   14.0 ms   redis: gen=0 TTL(g0)=10s
```

На що звернути увагу:
- Копію, яку поклав у кеш один інстанс, одразу віддає інший.
- Голос і закриття збільшують покоління, і нове покоління ще не має запису (`no entry`). Тому наступне читання — MISS зі свіжими даними.
- Закрите опитування отримує TTL ≈ 1 год, активне — 10–12 с.
- Під час збою читання йдуть у БД і вже бачать голос, зроблений під час збою.
- Після `start` Redis порожній (`gen=0`), а не з воскреслими старими записами.
- Час в одиничних запитах демо — «шумний» (інколи 20+ мс); для цифр — `cache-latency.py`.

### Захист від Cache Stampede

Рішення — ADR 0044, код — [`Results/ResultsSingleFlight.cs`](src/PollingPlatform.Api/Results/ResultsSingleFlight.cs).

**Де stampede виникає в нас.** Кожен голос у гаряче опитування збільшує покоління, і всі глядачі дашборду, що прийшли до першого запису нового агрегату в кеш, промахуються разом. Кожен із них рахує той самий агрегат у PostgreSQL. Розмір цього «натовпу» ≈ читань за секунду × час перерахунку. У спокої перерахунок триває ~2 мс, тож натовп малий. Під піком голосування транзакції голосів займають майже весь пул з'єднань (лаба 3, П2-6), перерахунок чекає на з'єднання, натовп росте і забирає ще більше з'єднань. Виходить петля зворотного зв'язку саме тоді, коли кеш потрібен найбільше.

**Рішення — single-flight у процесі.** Одночасні промахи одного інстансу по тому самому (опитування, покоління) не йдуть у БД кожен окремо, а чекають **одне спільне читання**. Воно ж записує агрегат у Redis. Деталі:
- **Ключ — пара (опитування, покоління).** Тому гарантія «читання після мутації бачить мутацію» зберігається: читання, що почалося після відповіді на голос, бачить уже нове покоління і до старого спільного читання не приєднається.
- **Спільне читання йде у власному DI-scope і без токена скасування першого клієнта.** Якщо той відключиться, решта отримає свою відповідь.
- **У режимі BYPASS (Redis недоступний) запити не об'єднуються.** Без покоління не видно, чи спільне читання почалося до мутації, чи після.

**Чому не інші способи** (це теорія для захисту):

| Спосіб | Чому ні |
|---|---|
| Розподілений lock у Redis (`SET … NX PX`) | Дав би 1 звернення на весь кластер замість 1 на інстанс, але ціною додаткових запитів до Redis, очікування в циклі й обробки падіння власника lock. Для 2–3 інстансів виграш непомітний |
| Stale-while-revalidate (віддавати старе, поки хтось оновлює) | Ламає 2.5: виборець після свого 201 бачив би старий результат |
| Ймовірнісне дострокове оновлення (XFetch) | Розраховане на stampede через спливання TTL, а в нас його спричиняє інвалідація |
| Інвалідувати не частіше ніж раз на N мс | Теж ламає «наступне читання свіже» |

**Заміри — [`scripts/cache-stampede-check.py`](scripts/cache-stampede-check.py).** Кожен раунд: інвалідація (`INCR` покоління), одразу після неї 100 одночасних читань через балансувальник. Скільки разів агрегат рахували з БД, видно без логів: кожне читання з БД ставить свій `generatedAt`, а копія з кешу має той самий. Два інстанси, 20 раундів, 2026-11-02:

| | Звернень до БД на одну інвалідацію, середнє (3–4 прогони) | Максимум за раунд |
|---|---|---|
| Без захисту | 6.7 / 10.7 / 14.4 | 98 зі 100 (перший раунд, холодні з'єднання → повільний перерахунок → більший натовп) |
| **Single-flight** | **2.1 / 2.1 / 2.4 / 2.2** (і 2.2 зі 200 читачами) | 3 |

Залишається ≈ одне звернення на інстанс. Зрідка буває ще одне: читач промахнувся в Redis за мить до запису, а до спільного читання дійшов, коли воно вже завершилося. Гарантія свіжості не постраждала: `cache-race-check.py` — 0 із 60 у трьох прогонах. Latency промаху й попадання не змінилася.

**Чого single-flight не виправляє:** частки попадань під піком. При ~250 голосах/с запис живе ~4 мс до наступної інвалідації, тож більшість читань однаково промахуються. Але тепер кожен такий промах дешевий: одне звернення до БД на інстанс на голос замість одного на кожного читача. Кількісно під реальним навантаженням — лаба 5.

### Fallback: Redis недоступний

Рішення — ADR 0043 (замінює ADR 0027 з лаби 2). Кеш лише прискорює читання, а джерело правди — PostgreSQL. Тому недоступний Redis — не помилка для клієнта: читання результатів іде прямо в БД і повертає **200 з `X-Cache: BYPASS`** (graceful degradation).

| Що зроблено | Навіщо |
|---|---|
| `ResultsCache.GetAsync` перехоплює відмову з'єднання / таймаут Redis і повертає «кеш недоступний»; `ResultsService` читає з БД і **нічого не пише** в Redis | Відповідь клієнту з БД. Запис без покоління, прочитаного до запиту в БД, міг би повернути гонку з лаби 2 (ADR 0041) |
| Клієнт Redis у режимі fail-fast: `BacklogPolicy.FailFast`, таймаут команди 1 с замість 5 с (`Program.cs`) | Поки з'єднання немає, команда падає одразу, а не чекає в черзі до таймауту. У лабі 2 кожен запит, що торкався Redis, чекав ~5 с |
| Інвалідація і запис у кеш, як і раніше, best-effort | Голос, publish, close і delete уже закомічені в БД — клієнт отримує свій 201 / 200 / 204 |
| Redis без збереження на диск: `redis-server --save "" --appendonly no` | Після рестарту Redis порожній, і запис, інвалідацію якого він пропустив, поки лежав, не «воскресне» (див. нижче) |
| `/health` як і раніше не перевіряє Redis (ADR 0021) | Балансувальник не виключає вузли: без Redis вони повністю працездатні |

**Що з'ясувалося по дорозі.** У лабі 2 ми вважали, що після рестарту Redis порожній, бо в нього немає volume. Це правда лише для `docker compose down` / перестворення контейнера. Образ запускав Redis з налаштуваннями за замовчуванням (`save 3600 1 300 100 60 10000`): при `docker compose stop` він пише `dump.rdb` у файлову систему контейнера, а при `start` завантажує його назад (у лозі: `keys loaded: 24`). Поки збій тривав ~15 с (три очікування по 5 с), записи встигали спливти за TTL. З fail-fast збій може тривати секунду, і після рестарту повертався б застарілий запис. Контрольний прогін це підтвердив: зі збереженням, увімкненим на час тесту, перше читання після `start` було **HIT із `totalVotes=0`**, хоча голос, зроблений під час збою, уже лежав у БД. Для кешу збереження на диск не потрібне, тож його вимкнено.

**Перевірка — [`scripts/redis-outage-check.py`](scripts/redis-outage-check.py)** (переписаний під лабу 4). Скрипт прогріває кеш, сам робить `docker compose stop redis` / `start redis`, через балансувальник, 2026-11-02:

```text
Redis up: warm the cache
  OK   GET results -> 200 HIT, totalVotes=0                       HTTP 200 X-Cache=HIT
  OK   author reads own draft (cached as draft)                   HTTP 200

Redis stopped (docker compose stop redis)
  OK   GET results -> 200 BYPASS (read from PostgreSQL)           HTTP 200 X-Cache=BYPASS in 68 ms
  OK     ... without waiting for a Redis timeout                  68 ms
  OK   POST vote -> 201 (committed vote not reported as failed)   HTTP 201 in 197 ms
  OK   vote stored in PostgreSQL exactly once                     rows=1
  OK   next read sees the vote (BYPASS, totalVotes=1)             X-Cache=BYPASS totalVotes=1
  OK   PATCH publish -> 200 (failed invalidation tolerated)       HTTP 200 in 61 ms
  OK   just-published poll visible to others (not a stale 404)    HTTP 200
  OK   /health 200 - nodes stay in the LB pool                    HTTP 200
  OK   per-option counters consistent                             mismatches=0

Redis started again (docker compose start redis)
  OK   cache used again, first read MISS (Redis came back empty)  X-Cache=MISS after 1.5s
  OK   results are fresh (the outage vote is counted)             totalVotes=1
  OK   no backend restart

ALL CHECKS PASSED
```

| Redis зупинено | Лаба 2 (ADR 0027) | Лаба 4 (ADR 0043) |
|---|---|---|
| `GET /results` | **503** через 5.2 с | **200 `BYPASS`** за 68 мс, дані з БД |
| `POST /vote` | 201 через 5.9 с | 201 за 197 мс, наступне читання вже його бачить |
| `PATCH publish` | 200 через 5.4 с | 200 за 61 мс, опитування одразу видно стороннім |
| Після `start redis` | 200 через 1.6 с | перше читання — MISS через 1.5 с (Redis порожній), дані свіжі, рестарт backend не потрібен |

**Межі деградованого режиму:**
- Якщо Redis втратив інвалідації, але **не** перезапускався (мережевий збій, завислий процес), запис, зроблений до збою, може віддаватися ще до свого TTL: не довше ≈ 12 с для активного опитування чи чернетки (ADR 0041). Запис закритого опитування застаріти не може. Це єдиний задокументований виняток із вимоги «наступне читання після мутації — свіже».
- Без кешу **кожне** читання дашборду йде в PostgreSQL і забирає з'єднання з пулу в транзакцій голосів — те, від чого кеш і захищав (bottleneck №2, №3). Деградований режим зберігає коректність і доступність, але не швидкість. Захист БД при тривалому збої (rate limiting, локальний L1-кеш у процесі) — поза межами лаби.
- Redis, що відповідає, але дуже повільно (завис), коштує до 1 с на запит — це таймаут клієнта, після якого спрацьовує той самий fallback.

### Архітектура з шаром кешу

Розподілений кеш — окремий контейнер Redis у тій самій приватній мережі, що й інстанси. Усі інстанси працюють з **одними й тими самими ключами**: запис, покладений одним інстансом, одразу віддає інший, а інвалідація одного інстансу видна всім. PostgreSQL лишається єдиним джерелом правди. Redis — лише кеш: без збереження на диск, і при його недоступності читання йде в БД.

```mermaid
flowchart TB
    Client["Клієнт: дашборд / виборець"]
    LB["HAProxy 3.4 :8080 — be_api / be_vote<br/>у лозі кожного запиту: інстанс, час, X-Cache"]

    subgraph inst ["backend-1 / backend-2 / backend-3 — stateless, один образ; у кожному:"]
        direction LR
        WR["VoteService / PollService<br/>vote, publish, close, delete"]
        RS["ResultsService<br/>Cache-Aside, X-Cache"]
        SF["ResultsSingleFlight<br/>одне читання з БД на<br/>(опитування, покоління)"]
        RC["ResultsCache<br/>Lua-скрипти, TTL за статусом,<br/>fail-fast клієнт"]
    end

    RD[("Redis 8 — Distributed Cache<br/>polling:results:gen:ID — покоління<br/>polling:results:v1:ID:gN — агрегат<br/>TTL 10 с / 1 год, без збереження на диск")]
    PG[("PostgreSQL 17 — джерело правди<br/>options.vote_count")]

    Client -->|"GET /results"| LB
    Client -->|"POST /vote"| LB
    LB --> RS
    LB --> WR
    RS -->|"1. lookup"| RC
    RS -->|"2. MISS"| SF
    SF -->|"SELECT агрегату"| PG
    SF -->|"SET … EX під прочитаним поколінням"| RC
    RC <-->|"спільні ключі для всіх інстансів"| RD
    RS -.->|"Redis недоступний: BYPASS"| PG
    WR -->|"транзакція, COMMIT"| PG
    WR -->|"після коміту: INCR покоління + UNLINK"| RC
```

Як іде запит — читання результатів і голос, що їх інвалідує:

```mermaid
sequenceDiagram
    autonumber
    participant C as Клієнт
    participant LB as HAProxy
    participant B as backend-N
    participant R as Redis
    participant DB as PostgreSQL

    C->>LB: GET /api/polls/1/results
    LB->>B: roundrobin
    B->>R: Lua: покоління n і значення polling:results:v1:1:gn
    alt HIT — значення є
        R-->>B: агрегат
        B-->>C: 200, X-Cache: HIT (БД не зачіпається)
    else MISS — значення немає
        R-->>B: покоління n, значення немає
        Note over B: single-flight (1, n): інші промахи цього інстансу чекають це саме читання
        B->>DB: SELECT опитування + варіанти (vote_count)
        DB-->>B: агрегат
        B->>R: SET polling:results:v1:1:gn EX 10 с (active) або 1 год (closed), + 0–20 %
        B-->>C: 200, X-Cache: MISS
    else Redis недоступний
        R--xB: помилка з'єднання одразу (fail-fast)
        B->>DB: SELECT, у кеш нічого не пишемо
        B-->>C: 200, X-Cache: BYPASS
    end

    C->>LB: POST /api/polls/1/vote
    LB->>B: be_vote
    B->>DB: BEGIN, INSERT vote, UPDATE vote_count, COMMIT
    B->>R: Lua: INCR покоління (n стає n+1), UNLINK значення gn
    B-->>C: 201
    Note over C,R: наступне читання шукає покоління n+1 — значення немає, MISS зі свіжими даними
```

| Компонент | Роль у кешуванні | Рішення |
|---|---|---|
| Redis | Спільне сховище кешу для всіх інстансів, без збереження на диск | ADR 0021, 0026, 0043 |
| `ResultsService` | Cache-Aside: HIT з Redis, MISS → БД → запис у кеш, BYPASS при недоступному Redis; ставить `X-Cache` | ADR 0041, 0042, 0043 |
| `ResultsSingleFlight` | Одночасні промахи інстансу по одному поколінню — одне читання з БД (проти Cache Stampede) | ADR 0044 |
| `ResultsCache` | Ключі з поколінням, Lua-скрипти пошуку й інвалідації, TTL за статусом із jitter, best-effort запис / інвалідація | ADR 0041, 0043 |
| `VoteService`, `PollService` | Інвалідують кеш після коміту: голос, publish, close, delete | ADR 0026, 0041 |
| HAProxy | Записує `X-Cache` у лог кожного запиту; `/health` не залежить від Redis, тож падіння кешу не виключає вузли | ADR 0033, 0042 |

### Підсумок лаби 4

**Вимоги методички → що зроблено → чим доведено:**

| Пункт | Що зроблено | Доказ |
|---|---|---|
| 2.1 Аналіз і вибір об'єкта кешування | Кешуємо лише `GET /results`; 8 кандидатів оцінено за критеріями методички | «Вибір об'єкта кешування», ADR 0041 |
| 2.2 Redis окремим контейнером, спільний для всіх інстансів | Один Redis, однакові ключі на всіх інстансах | `cache-demo.py`: запис одного інстансу — HIT на іншому |
| 2.3 Cache-Aside | Lookup → HIT / MISS → БД → `SET … EX` | «Cache-Aside, схема ключів і TTL» |
| 2.4.1 Схема ключів | `polling:results:v1:{pollId}:g{generation}` + `polling:results:gen:{pollId}` | ADR 0041, `redis-cli` |
| 2.4.2 Регламент TTL | `active` / `draft` 10 с, `closed` 1 год, + 0–20 % jitter | виміряно: 10–12 с і 3845–4240 с |
| 2.5 Інвалідація, наступне читання свіже | Покоління замість `DEL`: закрито гонку з лаби 2 | `cache-race-check.py`: `DEL` — 2–5 застарілих раундів із 60 у кожному прогоні, покоління — 0 |
| 2.6.1 `X-Cache` / логування | `HIT` / `MISS` / `BYPASS`, той самий заголовок у лозі HAProxy, Debug-лог операцій кешу | «`X-Cache` і логування», ADR 0042 |
| 2.6.2 Cold vs hot | MISS p50 ≈ 3.8 мс, HIT p50 ≈ 2.0 мс | `cache-latency.py`, «Cold vs Hot» |
| 2.6.3 `docker stop redis` | 200 `BYPASS` за десятки мс замість 503 через 5 с; голоси працюють; вузли в пулі | `redis-outage-check.py`, ADR 0043 |
| §3 Обґрунтування ендпоінта, ключі і TTL, cold vs hot, схема з Redis | Підрозділи цього розділу | — |
| §4 п. 1–3 Демонстрації | Три пункти процедури одним скриптом | `cache-demo.py [--pause]` |
| §4 п. 4 Теорія | Stampede — ще й на практиці (single-flight), Avalanche — jitter, eviction — при ліміті пам'яті `volatile-lru` (ключі без TTL не витісняються; LRU, а не LFU, бо старі покоління, які раніше часто читали, мають іти першими), Expiration vs Invalidation — TTL як страховка, інвалідація як основний механізм | ADR 0041, 0044, «Захист від Cache Stampede» |

**Під навантаженням** — 24 потоки читання + 8 потоків голосування, по 15 с на фазу, через балансувальник, 2 інстанси, 2026-11-02. Клієнт на тій самій машині, що й стек, тож порівнюємо фази, а не абсолютні числа:

| Фаза | Читань/с | p50 / p95 / p99, мс | `X-Cache` | Звернень до БД за читаннями, /с | Голосів/с | Помилок | Активних сесій PostgreSQL (макс.) |
|---|---|---|---|---|---|---|---|
| Лише читання, кеш працює | **2730** | 8.1 / 16.2 / 21.5 | HIT 100 % | **0** | — | 0 | 0 |
| Читання + голоси, кеш працює | 1769 | 11.7 / 28.4 / 43.7 | HIT 47 %, MISS 53 % | 209 | 116 | 0 | 3 |
| Лише читання, Redis зупинено | 1355 | 15.0 / 38.8 / 57.5 | BYPASS 100 % | 1355 | — | 0 | 12 |
| Читання + голоси, Redis зупинено | 1323 | 16.4 / 35.3 / 47.9 | BYPASS 100 % | 1323 | 102 | 0 | 18 |

Що видно:
- Поки кеш працює, **БД не отримує жодного запиту на читання**.
- Під голосуванням кожен голос скидає кеш, тож попадань близько половини. Проте ~930 промахів за секунду перетворюються лише на 209 звернень до БД — приблизно 2 на голос, по одному на інстанс (single-flight).
- Без Redis система працює без жодної помилки, але читань удвічі менше, p95 у 2.4 раза вищий, і читання займають сесії PostgreSQL, потрібні голосам.
- Після прогону лічильники кожного варіанта дорівнюють кількості голосів, а результати через API — даним у БД.

**Перевірка з нуля** (`docker compose down -v` → `up -d --build`, 2026-11-02): `/health` 200 через 22 с, без ручних кроків. Пройшли smoke-тест з runbook (разом із перевіркою ключів і TTL у Redis), `cross-instance.sh` 8/8, `concurrency-checks.py`, `cache-demo.py`, `cache-latency.py`, `cache-race-check.py`, `cache-stampede-check.py`, `redis-outage-check.py`, `kill-test.py`, `lb-failover.py --kill` (0 помилок із 16 354).

**Захист за процедурою методички:**

```bash
python scripts/cache-demo.py --pause          # п. 1–3: HIT/MISS, інвалідація, docker compose stop/start redis
docker compose logs lb | grep results         # те саме в лозі балансувальника: {MISS} / {HIT} / {BYPASS}
docker compose exec redis redis-cli --scan --pattern 'polling:results:*'   # ключі; TTL <ключ> — регламент TTL
python scripts/cache-race-check.py            # інвалідація без гонки: 0 of 60
python scripts/cache-stampede-check.py        # Cache Stampede: ~1 звернення до БД на інстанс
```

## Лабораторна 5: Навантажувальне тестування і Performance Baseline

Методичка — [`docs/labs/Lab5 - Load Performance Baseline.md`](docs/labs/Lab5%20-%20Load%20Performance%20Baseline.md), план за етапами — [`docs/lab5/plan.md`](docs/lab5/plan.md). Скрипти — [`load-tests/`](load-tests/README.md), рішення — ADR [0045](docs/ai/decisions/0045-load-test-environment.md) (середовище), [0046](docs/ai/decisions/0046-results-cache-switch.md) (кеш on / off), [0047](docs/ai/decisions/0047-fresh-stack-per-load-run.md) (чиста БД перед кожним прогоном).

### Середовище тестування (2.2)

Генератор — **k6 1.3.0** у Docker, усередині мережі стеку (б'є в `lb:8080`, без проброса порту Windows). Кожен компонент закріплено за власними ядрами (`cpuset`) з лімітами CPU / RAM, генератор — на ядрах, яких система не використовує:

| Компонент | Ядра | CPU / RAM | Конфігурація |
|---|---|---|---|
| HAProxy `lb` | 0–1 | 2 / 256 МБ | `roundrobin`, health checks (ADR 0033) |
| `backend-1`, `-2` (`-3` для scale-out) | 2–3, 4–5, 6–7 | по 2 / 1 ГБ | ASP.NET Core 10, пул Npgsql 30 з'єднань на інстанс |
| PostgreSQL 17 | 8–11 | 4 / 2 ГБ | `max_connections` 100, `shared_buffers` 128 МБ |
| Redis 8 | 12 | 1 / 256 МБ | без збереження на диск, кеш результатів (лаба 4) |
| **k6 (генератор)** | **16–23** | 8 / 2 ГБ | ізольований від SUT |

Хост — 24 vCPU, 12 ГБ RAM у Docker Desktop (WSL2), Windows 11. Специфікацію кожного прогону знімає [`load-tests/env-spec.sh`](load-tests/env-spec.sh). **Кожен прогін — на чистому стеку з тим самим сідом** (500 користувачів, 50 опитувань): перша серія без цього дала хибне порівняння, бо сценарій C за прогін створював тисячі опитувань і наступні прогони міряли вже іншу базу (ADR 0047).

```bash
bash load-tests/series.sh       # уся серія (≈ 55 хв): baseline A / B / C, C до 800 VU, 1 / 3 інстанси, кеш вимкнено, відкрита модель
python load-tests/report.py load-tests/results/scenario-b-write-baseline-*.json     # таблиці й графіки одного прогону
```

### Сценарії і профіль навантаження (2.1, 2.3)

| Сценарій | Тип | Що робить | Ресурсний профіль |
|---|---|---|---|
| **A** [`scenario-a-read.js`](load-tests/scenario-a-read.js) | Read-Intensive | 60 % результати опитування (половина — гаряче #1), 25 % деталі, 15 % каталог; без пауз | кеш Redis, читання PostgreSQL, CPU backend |
| **B** [`scenario-b-write.js`](load-tests/scenario-b-write.js) | Write-Intensive | голоси і зміни голосу 500 користувачів, 70 % — у гаряче опитування #1; без пауз | транзакції, `FOR UPDATE`, рядкові блокування `vote_count`, інвалідація кешу |
| **C** [`scenario-c-workflow.js`](load-tests/scenario-c-workflow.js) | Complex Workflow | каталог → деталі → голос → результати; у 20 % ітерацій автор створює, публікує, закриває опитування; паузи 100–300 мс між кроками | усе разом |

**Профіль:** warm-up 20 с (пули з'єднань, DNS, JIT, кеш) → плато по 40 с на **10 → 25 → 50 → 100 → 200 VU**, пауза 5 с між ступенями; кожен ступінь — окремий k6-scenario, тому метрики окремо по кожному. Логін 500 користувачів — у `setup()`, не міряється. Конфігурація для таблиць нижче — **2 інстанси, кеш увімкнено**.

### Scenario A — Read-Intensive (2.4)

| VUs | Throughput, RPS | Avg, мс | p50, мс | p95, мс | p99, мс | Max, мс | Error rate, % |
|---|---|---|---|---|---|---|---|
| warm-up | 2011 | 4.8 | 3.8 | 11.6 | 17.5 | 343.8 | 0.00 |
| 10 | 2310 | 4.1 | 3.5 | 8.5 | 11.3 | 32.5 | 0.00 |
| 25 | 3138 | 7.7 | 7.1 | 14.4 | 19.0 | 81.0 | 0.00 |
| 50 | 3695 | 13.3 | 12.5 | 24.0 | 30.7 | 127.9 | 0.00 |
| 100 | 3934 | 25.2 | 23.9 | 44.5 | 57.0 | 180.9 | 0.00 |
| 200 | 4213 | 47.3 | 44.3 | 83.8 | 120.9 | 312.6 | 0.00 |

Ресурси, середнє по плато ступеня:

| VUs | CPU backend-1, % | CPU backend-2, % | CPU lb, % | CPU postgres, % | CPU redis, % | PG транзакцій/с | PG active | PG wait Lock | PG idle in tx | PG conns |
|---|---|---|---|---|---|---|---|---|---|---|
| 10 | 128 | 131 | 61 | 130 | 19 | 2112 | 0.8 | 0.0 | 0.0 | 14 |
| 25 | 200 | 198 | 102 | 263 | 31 | 3483 | 3.0 | 0.0 | 0.0 | 22 |
| 50 | 203 | 204 | 104 | 293 | 33 | 4100 | 2.0 | 0.0 | 0.0 | 34 |
| 100 | 153 | 154 | 74 | 290 | 26 | 3946 | 3.2 | 0.0 | 0.0 | 57 |
| 200 | 153 | 154 | 76 | 246 | 27 | 4831 | 3.7 | 0.0 | 0.0 | 60 |

```mermaid
xychart-beta
    title "Throughput, RPS"
    x-axis "VUs" [10, 25, 50, 100, 200]
    y-axis "RPS"
    line [2310, 3138, 3695, 3934, 4213]
```

```mermaid
xychart-beta
    title "Latency p50 / p95 / p99, ms"
    x-axis "VUs" [10, 25, 50, 100, 200]
    y-axis "ms"
    line [3.5, 7.1, 12.5, 23.9, 44.3]
    line [8.5, 14.4, 24.0, 44.5, 83.8]
    line [11.3, 19.0, 30.7, 57.0, 120.9]
```

**Насичення ≈ 50 VU (≈ 3.7k RPS).** До 50 VU пропускна здатність росте (+36 %, +18 % на ступінь), далі — +6–7 % на кожне подвоєння VU, а затримка подвоюється разом із VU. Причину видно в ресурсах: з 25 VU обидва backend-и працюють на 150–200 % при ліміті 200 % (2 ядра) — нові VU лише стоять у черзі до їхнього CPU.

### Scenario B — Write-Intensive (2.4)

| VUs | Throughput, RPS | Avg, мс | p50, мс | p95, мс | p99, мс | Max, мс | Error rate, % |
|---|---|---|---|---|---|---|---|
| warm-up | 397 | 24.8 | 21.1 | 44.5 | 63.1 | 750.0 | 0.00 |
| 10 | 469 | 20.9 | 18.5 | 39.2 | 53.8 | 117.8 | 0.00 |
| 25 | 432 | 57.5 | 19.9 | 264.7 | 515.2 | 1734.7 | 0.00 |
| 50 | 320 | 156.1 | 23.4 | 893.1 | 1769.5 | 5532.8 | 0.00 |
| 100 | 289 | 347.1 | 231.7 | 1277.1 | 2643.7 | 7769.9 | 0.00 |
| 200 | 276 | 731.9 | 614.4 | 1898.8 | 3131.8 | 6949.9 | 0.00 |

Ресурси, середнє по плато ступеня:

| VUs | CPU backend-1, % | CPU backend-2, % | CPU lb, % | CPU postgres, % | CPU redis, % | PG транзакцій/с | PG active | PG wait Lock | PG idle in tx | PG conns |
|---|---|---|---|---|---|---|---|---|---|---|
| 10 | 114 | 114 | 20 | 163 | 12 | 2633 | 3.5 | 0.5 | 1.5 | 18 |
| 25 | 107 | 107 | 18 | 182 | 9 | 2152 | 15.2 | 13.8 | 1.0 | 37 |
| 50 | 114 | 112 | 18 | 275 | 8 | 1931 | 46.8 | 33.0 | 1.0 | 60 |
| 100 | 107 | 105 | 17 | 274 | 7 | 1609 | 57.2 | 44.5 | 0.8 | 60 |
| 200 | 103 | 92 | 16 | 273 | 7 | 1637 | 42.5 | 22.8 | 1.2 | 60 |

```mermaid
xychart-beta
    title "Throughput, RPS"
    x-axis "VUs" [10, 25, 50, 100, 200]
    y-axis "RPS"
    line [469, 432, 320, 289, 276]
```

```mermaid
xychart-beta
    title "Latency p50 / p95 / p99, ms"
    x-axis "VUs" [10, 25, 50, 100, 200]
    y-axis "ms"
    line [18.5, 19.9, 23.4, 231.7, 614.4]
    line [39.2, 264.7, 893.1, 1277.1, 1898.8]
    line [53.8, 515.2, 1769.5, 2643.7, 3131.8]
```

**Насичення — вже на 10 VU (≈ 470 RPS), далі пропускна здатність падає**: 469 → 432 → 320 → 289 → 276 RPS. Backend-и використовують ≈ половину своїх ядер, PostgreSQL — до 2.75 з 4, а **14–45 сесій PostgreSQL чекають на `Lock`**: усі голоси гарячого опитування змінюють ті самі 4 рядки `options.vote_count`, і транзакції стають у чергу. Що більше одночасних транзакцій, то довша черга і більше накладних витрат на неї — тому пропускна здатність не тримається, а зменшується (retrograde scaling). Помилок 0: перевантаження видно в затримці, а не в кодах відповіді.

### Scenario C — Complex Workflow (2.4)

| VUs | Throughput, RPS | Avg, мс | p50, мс | p95, мс | p99, мс | Max, мс | Error rate, % |
|---|---|---|---|---|---|---|---|
| warm-up | 66 | 18.7 | 8.0 | 47.5 | 213.5 | 592.2 | 0.00 |
| 10 | 67 | 12.6 | 7.9 | 40.3 | 48.1 | 269.7 | 0.00 |
| 25 | 170 | 10.8 | 7.5 | 28.3 | 47.5 | 277.8 | 0.00 |
| 50 | 346 | 9.6 | 7.3 | 19.3 | 40.4 | 267.2 | 0.00 |
| 100 | 687 | 10.6 | 8.3 | 22.3 | 32.8 | 186.2 | 0.00 |
| 200 | 1291 | 19.9 | 15.6 | 47.2 | 76.6 | 202.2 | 0.00 |

Ресурси, середнє по плато ступеня:

| VUs | CPU backend-1, % | CPU backend-2, % | CPU lb, % | CPU postgres, % | CPU redis, % | PG транзакцій/с | PG active | PG wait Lock | PG idle in tx | PG conns |
|---|---|---|---|---|---|---|---|---|---|---|
| 10 | 26 | 22 | 5 | 20 | 3 | 233 | 0.2 | 0.0 | 0.0 | 10 |
| 25 | 48 | 48 | 11 | 46 | 4 | 558 | 0.0 | 0.0 | 0.0 | 13 |
| 50 | 64 | 66 | 14 | 69 | 6 | 1091 | 0.8 | 0.0 | 0.0 | 23 |
| 100 | 136 | 138 | 35 | 179 | 13 | 2300 | 1.2 | 0.0 | 0.5 | 52 |
| 200 | 191 | 193 | 58 | 330 | 16 | 4455 | 4.0 | 0.5 | 1.0 | 60 |

```mermaid
xychart-beta
    title "Throughput, RPS"
    x-axis "VUs" [10, 25, 50, 100, 200]
    y-axis "RPS"
    line [67, 170, 346, 687, 1291]
```

```mermaid
xychart-beta
    title "Latency p50 / p95 / p99, ms"
    x-axis "VUs" [10, 25, 50, 100, 200]
    y-axis "ms"
    line [7.9, 7.5, 7.3, 8.3, 15.6]
    line [40.3, 28.3, 19.3, 22.3, 47.2]
    line [48.1, 47.5, 40.4, 32.8, 76.6]
```

До 200 VU сценарій C не насичується: паузи «людина читає» обмежують темп кожного VU, і RPS росте лінійно (×2 на кожне подвоєння VU). Щоб знайти межу, C проганяли і далі — з 800 різними користувачами (сід `SEED_USERS=800`), бо один VU = один користувач:

| VUs | Throughput, RPS | Avg, мс | p50, мс | p95, мс | p99, мс | Max, мс | Error rate, % |
|---|---|---|---|---|---|---|---|
| warm-up | 883 | 92.7 | 61.5 | 269.9 | 555.1 | 1153.5 | 0.00 |
| 200 | 1256 | 23.5 | 18.2 | 59.3 | 88.8 | 193.3 | 0.00 |
| 400 | 1572 | 119.0 | 90.5 | 312.5 | 458.9 | 806.5 | 0.00 |
| 800 | 1540 | 395.1 | 290.9 | 1260.4 | 1380.9 | 2152.9 | 0.00 |

Ресурси, середнє по плато ступеня:

| VUs | CPU backend-1, % | CPU backend-2, % | CPU lb, % | CPU postgres, % | CPU redis, % | PG транзакцій/с | PG active | PG wait Lock | PG idle in tx | PG conns |
|---|---|---|---|---|---|---|---|---|---|---|
| 200 | 148 | 169 | 42 | 240 | 11 | 3867 | 2.5 | 0.0 | 1.2 | 60 |
| 400 | 203 | 202 | 60 | 379 | 15 | 5591 | 8.8 | 1.5 | 7.8 | 60 |
| 800 | 198 | 203 | 58 | 357 | 14 | 5163 | 6.2 | 2.2 | 6.5 | 60 |

```mermaid
xychart-beta
    title "Throughput, RPS"
    x-axis "VUs" [200, 400, 800]
    y-axis "RPS"
    line [1256, 1572, 1540]
```

```mermaid
xychart-beta
    title "Latency p50 / p95 / p99, ms"
    x-axis "VUs" [200, 400, 800]
    y-axis "ms"
    line [18.2, 90.5, 290.9]
    line [59.3, 312.5, 1260.4]
    line [88.8, 458.9, 1380.9]
```

**Насичення ≈ 400 VU (≈ 1.6k RPS):** від 200 до 400 VU — лише +25 % RPS при p95 ×5.3, на 800 VU RPS уже не росте (1 540), а p95 — 1.26 с. Обидва backend-и — на межі ядер (≈ 200 %), PostgreSQL — ≈ 3.8 з 4 ядер.

### Середнє проти хвоста: чому p99 росте нелінійно (2.4)

| Сценарій, 200 VU | avg | p50 | p95 | p99 | max |
|---|---|---|---|---|---|
| A (читання) | 47 мс | 44 мс | 84 мс | 121 мс | 313 мс |
| B (запис) | 732 мс | 614 мс | 1 899 мс | **3 132 мс** | 6 950 мс |

- **Середнє ховає хвіст.** У B середнє 0.7 с, але кожен сотий голос чекає понад 3 с — саме ці користувачі пишуть «сайт висить». Тому SLO і висновки — за p95 / p99, а не за середнім.
- **Звідки хвіст у B:** черга на рядкове блокування. Транзакція, що прийшла, коли перед нею вже 30 інших на той самий рядок, чекає їх усіх; черга то росте, то спадає — частина запитів проходить за 20 мс (p50 на 25 VU ще 20 мс), частина — за секунди (p99 515 мс на тих самих 25 VU).
- **Звідки хвіст в A:** у закритій моделі на 200 VU запити стоять у черзі до CPU backend-ів; p99 / p50 ≈ 2.7 — черга рівномірна. Окремі сплески `max` (313 мс) — паузи GC і перемикання потоків.
- **JIT / прогрів:** у кожному прогоні найгірший `max` — у warm-up (A 344 мс, B 750 мс): перші запити йдуть через неоптимізований код, порожні пули з'єднань і холодний кеш. Тому warm-up у вимірювання не входить.

### Точка насичення і первинний bottleneck (2.5)

| Сценарій | Saturation point | Ознаки | Що обмежує |
|---|---|---|---|
| A — читання | ≈ 50 VU, ≈ 3.7k RPS | RPS +6 % на подвоєння VU, latency ×2 | **CPU backend-ів** (2 / 2 ядра з 25 VU); на 3 інстансах — уже **CPU PostgreSQL** (4 / 4 ядра) від некешованих деталей і каталогу |
| B — запис | ≈ 10 VU, ≈ 470 RPS | RPS **падає**, p99 0.05 → 3.1 с | **Lock contention** на рядках `options.vote_count` гарячого опитування (14–45 сесій у `Lock`), CPU ні backend, ні БД не вичерпано |
| C — workflow | ≈ 400 VU, ≈ 1.6k RPS | RPS +25 % при p95 ×5.3, далі не росте | CPU backend-ів і PostgreSQL одночасно |

**Первинне вузьке місце системи — блокування рядків при записі** (Shared Storage Locks): це єдине обмеження, яке не лікується ні кешем, ні додаванням інстансів — навпаки, погіршується від них (нижче). Його передбачали ще в лабі 1 («Bottleneck Analysis», п. 1).

### Scale-out: 1 vs 2 vs 3 інстанси (2.6)

**Scenario A (читання):**

| VUs | 1 інстанс: RPS · p95 · p99 мс · err % | 2 інстанси: RPS · p95 · p99 мс · err % | 3 інстанси: RPS · p95 · p99 мс · err % |
|---|---|---|---|
| 10 | 1630 · 10.6 · 14.0 · 0.00 | 2310 · 8.5 · 11.3 · 0.00 | 2144 · 8.7 · 11.4 · 0.00 |
| 25 | 2019 · 19.4 · 24.8 · 0.00 | 3138 · 14.4 · 19.0 · 0.00 | 3762 · 12.9 · 17.2 · 0.00 |
| 50 | 2191 · 34.1 · 41.2 · 0.00 | 3695 · 24.0 · 30.7 · 0.00 | 4283 · 24.1 · 37.5 · 0.00 |
| 100 | 2272 · 63.5 · 74.7 · 0.00 | 3934 · 44.5 · 57.0 · 0.00 | 5100 · 42.8 · 59.2 · 0.00 |
| 200 | 2444 · 197.0 · 223.9 · 0.00 | 4213 · 83.8 · 120.9 · 0.00 | 5243 · 116.0 · 177.0 · 0.00 |

Серії на графіках — у порядку: 1 інстанс, 2 інстанси, 3 інстанси

```mermaid
xychart-beta
    title "Throughput, RPS"
    x-axis "VUs" [10, 25, 50, 100, 200]
    y-axis "RPS"
    line [1630, 2019, 2191, 2272, 2444]
    line [2310, 3138, 3695, 3934, 4213]
    line [2144, 3762, 4283, 5100, 5243]
```

```mermaid
xychart-beta
    title "p95 latency, ms"
    x-axis "VUs" [10, 25, 50, 100, 200]
    y-axis "ms"
    line [11, 19, 34, 63, 197]
    line [8.5, 14, 24, 44, 84]
    line [8.7, 13, 24, 43, 116]
```

**Scenario B (запис):**

| VUs | 1 інстанс: RPS · p95 · p99 мс · err % | 2 інстанси: RPS · p95 · p99 мс · err % | 3 інстанси: RPS · p95 · p99 мс · err % |
|---|---|---|---|
| 10 | 413 · 42.4 · 57.3 · 0.00 | 469 · 39.2 · 53.8 · 0.00 | 477 · 38.3 · 53.1 · 0.00 |
| 25 | 391 · 283.6 · 539.9 · 0.00 | 432 · 264.7 · 515.2 · 0.00 | 435 · 254.7 · 514.1 · 0.00 |
| 50 | 340 · 500.5 · 1023.0 · 0.00 | 320 · 893.1 · 1769.5 · 0.00 | 315 · 906.8 · 1777.6 · 0.00 |
| 100 | 355 · 646.3 · 1101.0 · 0.00 | 289 · 1277.1 · 2643.7 · 0.00 | 243 · 2158.3 · 4147.6 · 0.00 |
| 200 | 365 · 913.5 · 1365.3 · 0.00 | 276 · 1898.8 · 3131.8 · 0.00 | 229 · 2990.0 · 5499.9 · 0.00 |

Серії на графіках — у порядку: 1 інстанс, 2 інстанси, 3 інстанси

```mermaid
xychart-beta
    title "Throughput, RPS"
    x-axis "VUs" [10, 25, 50, 100, 200]
    y-axis "RPS"
    line [413, 391, 340, 355, 365]
    line [469, 432, 320, 289, 276]
    line [477, 435, 315, 243, 229]
```

```mermaid
xychart-beta
    title "p95 latency, ms"
    x-axis "VUs" [10, 25, 50, 100, 200]
    y-axis "ms"
    line [42, 284, 500, 646, 914]
    line [39, 265, 893, 1277, 1899]
    line [38, 255, 907, 2158, 2990]
```

**Scalability Efficiency Factor** `E(N) = RPS(N) / (N × RPS(1))`, на 100 і 200 VU:

| Сценарій | E(2), 100 / 200 VU | E(3), 100 / 200 VU | Висновок |
|---|---|---|---|
| A — читання | **0.87 / 0.86** | **0.75 / 0.72** | масштабується майже лінійно, поки не впирається в PostgreSQL (на 3 інстансах — 4 / 4 ядра БД) |
| B — запис | 0.41 / 0.38 | 0.23 / 0.21 | **від'ємне масштабування:** 365 → 276 → 229 RPS на 200 VU |

Чому запис гіршає від інстансів: кожен інстанс — ще 30 з'єднань до БД (30 → 60 → 90), тобто більше транзакцій одночасно стоїть у черзі на ті самі 4 рядки (`Lock` до 70 сесій на 3 інстансах), а p99 росте до 5.5 с. Compute-шар stateless і масштабується, сховище — спільне і ні.

### Кеш: вимкнено vs увімкнено (2.6)

Scenario A, 2 інстанси; «кеш вимкнено» — `RESULTS_CACHE_ENABLED=false` (кожне читання результатів — запит до БД, `X-Cache: DISABLED`, ADR 0046):

| VUs | кеш увімкнено: RPS · p95 · p99 мс · err % | кеш вимкнено: RPS · p95 · p99 мс · err % |
|---|---|---|
| 10 | 2310 · 8.5 · 11.3 · 0.00 | 1598 · 10.2 · 13.5 · 0.00 |
| 25 | 3138 · 14.4 · 19.0 · 0.00 | 2373 · 17.3 · 22.1 · 0.00 |
| 50 | 3695 · 24.0 · 30.7 · 0.00 | 2687 · 30.6 · 38.6 · 0.00 |
| 100 | 3934 · 44.5 · 57.0 · 0.00 | 3018 · 53.3 · 68.6 · 0.00 |
| 200 | 4213 · 83.8 · 120.9 · 0.00 | 3054 · 133.1 · 170.5 · 0.00 |

Серії на графіках — у порядку: кеш увімкнено, кеш вимкнено

```mermaid
xychart-beta
    title "Throughput, RPS"
    x-axis "VUs" [10, 25, 50, 100, 200]
    y-axis "RPS"
    line [2310, 3138, 3695, 3934, 4213]
    line [1598, 2373, 2687, 3018, 3054]
```

```mermaid
xychart-beta
    title "p95 latency, ms"
    x-axis "VUs" [10, 25, 50, 100, 200]
    y-axis "ms"
    line [8.5, 14, 24, 44, 84]
    line [10, 17, 31, 53, 133]
```

| 200 VU | Кеш увімкнено | Кеш вимкнено | Різниця |
|---|---|---|---|
| RPS | 4 213 | 3 054 | −28 % |
| p95 / p99 | 84 / 121 мс | 133 / 171 мс | +58 % / +41 % |
| Транзакцій PostgreSQL за секунду | 4 831 | 7 464 | **+55 %** |
| CPU PostgreSQL | 246 % | 370 % (з 400) | +50 % |

Кеш знімає з PostgreSQL третину запитів сценарію A і тримає БД нижче насичення. Виграш у latency помірний, бо наша база мала і вся в пам'яті, а агрегат результатів — сума 4–5 рядків `vote_count` (ADR 0014); на великих даних і складніших агрегатах різниця більша. Холодний кеш проти гарячого на одному запиті — у лабі 4: MISS ≈ 4.1 мс, HIT ≈ 1.9 мс (p50, `scripts/cache-latency.py`).

### Відкрита модель і coordinated omission

Усі таблиці вище — **закрита модель**: VU шле наступний запит лише після відповіді на попередній. Коли система гальмує, генератор сам шле менше — і затримка запитів, які «мали б» прийти в цей час, у статистику не потрапляє (**coordinated omission**). [`open-model.js`](load-tests/open-model.js) запускає той самий голос сценарію B з **фіксованою частотою прибуття** (до 200 VU — стільки ж, скільки слотів користувачів у B):

| Цільова частота | Реально відправлено | Пропущено ітерацій | p50 | p95 | p99 |
|---|---|---|---|---|---|
| 300 запитів/с (нижче ємності) | 300 / с | 0 | 15 мс | 24 мс | 42 мс |
| 1 200 запитів/с (вище ємності) | 295 / с | **36 190 (75 %)** | 533 мс | 1 759 мс | 2 998 мс |

На 300 / с система встигає і затримки малі. На 1 200 / с вона пропускає лише ≈ 295 / с, а 75 % запланованих запитів k6 навіть не зміг відправити (немає вільних VU) — у закритій моделі цих запитів просто не існувало б, і перцентилі виглядали б кращими, ніж їх побачив би реальний потік користувачів.

### System Performance Baseline (2.7)

```text
=== SYSTEM PERFORMANCE BASELINE ===
Environment Config:  host 24 vCPU / 12 GB (Docker Desktop, WSL2); HAProxy 2 CPU; 2 × backend (ASP.NET Core 10)
                     2 CPU / 1 GB each, Npgsql pool 30; PostgreSQL 17 4 CPU / 2 GB, max_connections 100;
                     Redis 8 1 CPU (results cache on); k6 1.3.0 on 8 isolated cores; seed 500 users / 50 polls
Stable Throughput:   A read 3.7k RPS (p95 24 ms) · B write 470 RPS (p95 39 ms) · C workflow 1.3k RPS (p95 47 ms)
Saturation Point:    A ≈ 50 VUs · B ≈ 10 VUs (throughput falls beyond) · C ≈ 400 VUs (≈ 1.6k RPS)
p95 / p99 Latency:   A 24 / 31 ms (50 VUs) · B 39 / 54 ms (10 VUs) · C 47 / 77 ms (200 VUs)
Error Rate:          0 % at every step up to 200 VUs (C: up to 800); overload shows as latency;
                     open model at 1200 req/s → 0 % errors, 75 % of requests never sent (dropped)
Critical Scenario:   B — Write-Intensive (voting into the hot poll)
Primary Bottleneck:  row-lock contention on options.vote_count of the hot poll (PostgreSQL Lock waits);
                     reads: backend CPU, then PostgreSQL CPU (uncached details / catalog)
```

**Обмеження вимірювань.** Усе на одній машині: ядра розділені (`cpuset`), але пам'ять, диск і хост-ОС Windows — спільні. Між нічною і ранковою серією абсолютні числа відрізнялися приблизно вдвічі (ранкова — нижча, хост був зайнятий іншим), тому порівнюються лише прогони однієї серії; висновки (точки насичення, вузьке місце, ефект інстансів і кешу) в обох серіях однакові. Таблиці — з ранкової серії, перша збережена як `load-tests/results/run1/` (поза Git).


## Лабораторна 6: Реплікація БД і розділення читання та запису

> Лабу виконує Учасник 1 (за домовленістю учасників). Посібник до захисту — [`docs/lab6-guide.md`](docs/lab6-guide.md), сторінка для викладача — [`docs/about/lab6.md`](docs/about/lab6.md), рішення — ADR [0049](docs/ai/decisions/0049-primary-replica-topology.md)–[0053](docs/ai/decisions/0053-replica-load-comparison.md).

### Топологія і потоки R/W (2.1, §3)

`postgres` — Primary, приймає всі записи. `postgres-replica` — read-only вузол, який асинхронно відтворює WAL Primary. Репліка стартує без ручних кроків: на порожньому томі сама робить `pg_basebackup`. Налаштування: [`docker-compose.yml`](docker-compose.yml) (WAL, `hot_standby_feedback`), [`postgres/primary-init.sh`](postgres/primary-init.sh) (роль `replicator`, слот `replica_1`), [`postgres/replica-entrypoint.sh`](postgres/replica-entrypoint.sh).

```mermaid
flowchart LR
    Client["Клієнт"] --> LB["HAProxy :8080"]

    subgraph inst ["backend-1 / backend-2"]
        direction TB
        WR["<b>Записи і строгі читання</b><br/>голос, publish, close,<br/>логін, /me, мій голос"]
        EV["<b>Eventual-читання</b><br/>каталог, деталі опитування"]
        RS["<b>Результати</b><br/>Cache-Aside"]
    end

    LB --> WR
    LB --> EV
    LB --> RS

    P[("<b>PostgreSQL Primary</b><br/>усі записи")]
    R[("<b>PostgreSQL Replica</b><br/>read-only")]
    RED[("<b>Redis</b><br/>кеш результатів,<br/>позначки Sticky")]

    WR -->|"читання і запис"| P
    EV -->|"читання"| R
    EV -.->|"щойно писав або Replica лежить"| P
    RS -->|"MISS"| P
    RS -.->|"Primary лежить, без запису в кеш"| R
    P ==>|"асинхронний WAL, слот replica_1"| R
    WR -->|"позначка Sticky, TTL 5 с"| RED
    EV <-->|"перевірка позначки"| RED
    RS <-->|"HIT, запис у кеш"| RED
```

Вибір живого вузла при відмовах робить `DbNodeMonitor` (розділ «Відмови вузлів»). Перевірка: `python scripts/replication-check.py [--pause]`. Міграції й сід застосовуються лише на Primary і з'являються на Replica; INSERT, UPDATE і DELETE через API доходять до неї, а запис напряму відхиляється: `cannot execute UPDATE in a read-only transaction`. `replay_lag` на простої ≈ 4–12 мс. Після `restart postgres` потік відновлюється сам (≈ 2 с), а зупинена репліка наздоганяє через слот без нового `pg_basebackup`.

### Read/Write Separation і класифікація читань (2.2, 2.3)

Маршрутизація — у застосунку: проксі не розрізнить два однакові `SELECT`, з яких лише один можна читати із застарілими даними. Увесь код за замовчуванням працює з Primary ([`AppDbContext`](src/PollingPlatform.Api/Data/AppDbContext.cs)), а на репліку веде лише [`ReadDb`](src/PollingPlatform.Api/Data/ReadDb.cs). Забута класифікація коштує зайвого навантаження на Primary, а не застарілих даних. Заголовок `X-DB-Node` ставить перехоплювач з'єднань EF, тож він показує, куди запит справді ходив.

| Вузол | Операції | Чому |
|---|---|---|
| **Replica** (eventual) | каталог `GET /api/polls`, деталі `GET /api/polls/{id}`, результати при вимкненому кеші | коротке відставання не шкодить, відповідь ніде не зберігається |
| **Primary** (strict) | логін, реєстрація, `/me` | автентифікація має бачити поточні дані |
| **Primary** (strict) | голос, publish, close, delete і перевірки перед ними | застаріла перевірка відхилила б голос у щойно опублікованому опитуванні |
| **Primary** (strict) | відповідь після запису, `GET /api/polls/{id}/vote` | користувач має бачити власну дію |
| **Primary** | результати при MISS і BYPASS | інакше застарілий агрегат потрапить у спільний кеш, див. нижче |

Доказ: `python scripts/rw-routing-check.py [--pause]` перевіряє 10 операцій і незалежно лічильники самого PostgreSQL: за 300 читань каталогу на репліці ≈ +1206 транзакцій, на Primary ≈ +30 (фон).

**Чому результати при MISS читаються з Primary, виміряно.** Голос збільшує покоління кешу, і промах, що прочитав репліку, яка цього голосу ще не має, записав би старий агрегат під новим поколінням для всіх. `cache-race-check.py`, застарілих раундів із 60:

| MISS читає з | Без штучної затримки | Затримка 200 мс | Затримка 1 с |
|---|---|---|---|
| Replica (тимчасовий дослід) | 11, 6 | 60 | є, кількість не зафіксовано |
| Primary (реальний код) | 0 | 0 | 0 |

### Stale Read і Read-After-Write (2.3, 2.4)

Механізм — **Session Sticky Routing** ([`StickySessions.cs`](src/PollingPlatform.Api/Data/StickySessions.cs), [ADR 0051](docs/ai/decisions/0051-read-after-write-sticky-routing.md)): після успішного запису читання цього користувача 5 с ідуть на Primary. Позначка в Redis, бо наступний запит може потрапити на інший інстанс, і ставиться до відправки відповіді. Redis недоступний — автентифіковані читання йдуть на Primary. Перелік критичних читань вище — це Explicit Primary Routing.

```mermaid
sequenceDiagram
    autonumber
    participant A as Автор
    participant O as Інший читач
    participant B as backend
    participant Rd as Redis
    participant P as Primary
    participant R as Replica

    A->>B: POST /api/polls, PATCH publish
    B->>P: запис, COMMIT
    B->>Rd: SET polling:sticky:userId EX 5 до відповіді
    B-->>A: 200
    Note over P,R: WAL іде асинхронно, Replica ще не має запису
    O->>B: GET /api/polls/ID без токена
    B->>R: читання
    R-->>O: 404, Stale Read
    A->>B: GET /api/polls/ID із токеном
    B->>Rd: позначка є
    B->>P: читання
    P-->>A: 200, автор бачить свою зміну
    P--)R: WAL відтворено
    O->>B: GET /api/polls/ID
    B->>R: читання
    R-->>O: 200
```

`python scripts/stale-read-demo.py [--pause] [--lag 3]`, керована затримка через `recovery_min_apply_delay`:

| Ситуація | Результат |
|---|---|
| Сторонній читач одразу після запису | 404 з репліки, бачить опитування через 2.5–2.9 с |
| Автор, захист увімкнено | 200 з Primary на обох інстансах |
| Автор після завершення TTL | знову читає з репліки |
| Автор, захист вимкнено (`STICKY_TTL_SECONDS=0`) | 404 на власне опитування |
| Затримка 8 с, більша за TTL 5 с | після TTL автор теж отримує 404: межа механізму |

### Відмови вузлів (2.5)

[`DbNodeMonitor`](src/PollingPlatform.Api/Data/DbNodeMonitor.cs) щосекунди перевіряє обидва вузли окремим з'єднанням поза пулом і реагує на першу невдалу спробу з'єднання живого запиту. До цього зупинена репліка давала 503 через 8.6–10.6 с, а `/health` дивився лише на Primary, і без нього HAProxy виключив би всі інстанси ([ADR 0052](docs/ai/decisions/0052-db-node-failures.md)).

`python scripts/db-failure-check.py [--pause]`, сам зупиняє і запускає вузли, 4 читачі каталогу у фоні:

| Відмова | Читання | Записи та строгі читання | Відновлення, без рестарту backend |
|---|---|---|---|
| **Replica** | 0 помилок, найповільніше 39–152 мс, далі на Primary | працюють, 201 | читання на репліці за 0.7–1.3 с |
| **Primary** | 0 помилок, найповільніше 34–42 мс, на Replica; деталі й результати теж | 503 `Read-Only Mode`: створення, голос, логін, `/me` за 9–87 мс після прогріву | записи за 1.3–2.3 с, потік WAL за 0.3–0.8 с |
| **Обидва** | `/health` 503 через 3.9–4.7 с, контрольована 503 | те саме | за 1.2–1.3 с |

Автоматичного призначення нового Primary немає: завдання вимагає Read-Only Mode, а вибір лідера — теоретичне питання. Відомі межі: перший запис після падіння Primary чекає 4–8 с до своєї 503; голос у момент падіння може бути закомічений, хоча клієнт отримав 503 (повтор дасть 409 або 200, подвійного голосу не буде); backend не стартує без Primary через міграції; у веб-інтерфейсі під час відмови користувач виглядає незалогіненим після перезавантаження сторінки, бо `/me` відповідає 503, але токен не втрачається.

### Порівняння: Single Primary проти Primary + Replica (2.6)

Повний звіт з усіма ступенями — [`docs/lab6/load-comparison.md`](docs/lab6/load-comparison.md), стенд — [ADR 0053](docs/ai/decisions/0053-replica-load-comparison.md). 17 прогонів скриптами лаби 5 на 8 логічних потоках, кожен на чистому стеку, **0 % помилок**. Абсолютні числа з лабою 5 не порівнюються: її міряно на іншій машині.

**Висновок:** одна репліка такого самого розміру **не збільшує пропускну здатність**, бо читання лише переїжджають на такий самий вузол, а Primary простоює. Її користь — **ізоляція читання від запису**. Значення по прогонах:

| Сценарій | Показник | Single Primary | Primary + Replica |
|---|---|---|---|
| A, кеш увімк., 200 VU | RPS · p95 · p99 | 1870 · 442 · 615 | 1935 · 436 · 612 |
| A, кеш вимк., 200 VU | RPS · p95 · p99 | 1163 · 461 · 601; 1154 · 445 · 586 | 1091 · 485 · 627; 1149 · 457 · 608 |
| A + 15 VU запису, 50 VU | RPS читання | 1201; 1444 | 1372; 1336; 1345 |
| | p95 читання, мс | 158; 134 | **73; 78; 74** |
| | p99 читання, мс | 256; 204 | **109; 147; 118** |
| 15 VU запису, весь прогін | RPS | 152; 127 | **197; 193; 198** |
| | p99, мс | 972; 1071 | **425; 398; 386** |
| B, запис, 10 VU | RPS | **420; 427** | 324; 316; 296 |
| B, запис, 200 VU | RPS | 198; 198 | 185; 195; 184 |
| C, workflow, 200 VU | RPS · p95 · p99 | 687 · 447 · 698 | 659 · 469 · 706 |

```mermaid
%%{init: {"themeVariables": {"xyChart": {"plotColorPalette": "#dc2626, #2563eb"}}}}%%
xychart-beta
    title "p95 читання, мс. Червона — Single, синя — Replica"
    x-axis "VUs" [10, 25, 50, 100, 200]
    y-axis "ms"
    line [32, 68, 146, 237, 492]
    line [35, 42, 75, 232, 655]
```

**Точка насичення.** Чисте читання: ≈ 25–50 VU в обох конфігураціях. Запис: ≈ 10 VU в обох, далі блокування рядків `vote_count`. Змішане: Primary + Replica виходить на плато близько 50 VU (≈ 1350 RPS), Single повільно росте далі, але ціною вдвічі більшого p95 на 50 VU. Вище насичення перевага репліки зникає.

**Сценарій C** показує ціну Read-After-Write: цикл користувача коротший за TTL, тож Sticky веде майже всі його читання на Primary, і на репліці лише 4–5 транзакцій/с.

**Затримка реплікації.** До насичення — щонайбільше 206 мс, у ≈ 24 рази менше за TTL. Вище насичення у змішаному навантаженні вона стрибала до 4.1, 24.8 і 29.5 с із великим розкидом, а в одному прогоні лишалася нижче 0.5 с. Причину не встановлено. У 2 з 4 прогонів вона перевищила TTL, тож там автор міг би побачити застарілі дані. Рішення: TTL лишається 5 с, це записана межа механізму (ADR 0053).

**Обмеження вимірювань.** Сусідні логічні потоки ділять фізичне ядро, диск спільний, прогонів по 1–3, розкид Single у змішаному навантаженні великий, тому висновки стосуються лише великих різниць. Перша версія серії була спотворена: слот зупиненої репліки сповільнював запис Single у 1.6 раза. Це виявлено, виправлено і описано у звіті.

### Підсумок лаби 6

| Вимога | Де і чим підтверджено |
|---|---|
| 2.1 Топологія, автореплікація | `postgres-replica`, `scripts/replication-check.py` |
| 2.2 Read/Write Separation | `ReadDb`, `X-DB-Node`, `scripts/rw-routing-check.py` |
| 2.3 Класифікація, Replication Lag, Stale Read | таблиця класифікації, `recovery_min_apply_delay`, `scripts/stale-read-demo.py` |
| 2.4 Read-After-Write | Session Sticky у Redis і Explicit Primary, той самий скрипт |
| 2.5 Відмови | `DbNodeMonitor`, `scripts/db-failure-check.py` |
| 2.6 Порівняння | `load-tests/series-lab6.sh`, `docs/lab6/load-comparison.md` |
| §3 Конфігурація, код, звіт, схема | цей розділ |

Перевірка з холодного старту (`down -v` → `up`, 2026-11-08): готовність 18 с без ручних кроків; `replication-check`, `rw-routing-check`, `stale-read-demo`, `db-failure-check` — ALL PASSED, разом ≈ 100 с. Веб-інтерфейс перевірено в браузері під затримкою 3 с: автор одразу бачить нове опитування; без Primary каталог працює, а голос показує повідомлення про недоступність.

## Лабораторна 7: Шардинг і партиціювання даних

> Лабу виконує Учасник 2. Посібник до захисту — [`docs/lab7-guide.md`](docs/lab7-guide.md), сторінка для викладача — [`docs/about/lab7.md`](docs/about/lab7.md), звіти по пунктах — [`docs/lab7/`](docs/lab7/plan.md), рішення — ADR [0054](docs/ai/decisions/0054-shard-dataset-and-key.md)–[0059](docs/ai/decisions/0059-sharding-load-comparison.md).

### Dataset і Shard Key (2.1)

Шардуємо агрегат «опитування»: `polls` разом з `options` і `votes`. Це найбільша частина даних (голосів у десятки разів більше, ніж користувачів), і саме вона приймає записи: у лабі 5 вузьким місцем було блокування рядка лічильника голосів. **Ключ шардингу — `poll_id`.** Таблицю `users` не шардуємо: вона мала, а email і логін мають бути унікальними глобально, тож вона лежить на Shard A.

Скільки шардів зачіпає кожна операція з різними кандидатами в ключ (N — кількість шардів):

| Операція | `poll_id` | `user_id` | `votes.id` (сурогатний) | `creator_id` |
|---|---|---|---|---|
| голос (вставка + лічильник в одній транзакції) | 1 | 2: голос і лічильник на різних шардах | голос будь-де, `UNIQUE (poll_id, user_id)` не перевірити | 1 |
| результати | 1 | N | N | 1 |
| деталі, publish, close, delete | 1 | 1 | 1 | 1 |
| «мій голос» | 1 | 1 | N | 1 |
| каталог | N | N | N | N (фільтр за автором — 1) |

З `poll_id` кожна гаряча операція йде на один шард, а «один голос від користувача» лишається одним унікальним індексом і звичайною локальною транзакцією. Сліпий сурогатний ключ `votes.id` розкидає голоси одного опитування по всіх шардах: результати стають fan-out, а унікальність голосу вже не перевірити однією БД. `creator_id` має низьку Cardinality (20 авторів у сіді), і «великий автор» перевантажить свій шард.

Що довелося змінити в схемі (міграція `ShardPollAggregate`): FK на `users` прибрано, бо між різними базами він неможливий; ім'я автора копіюється в `polls.creator_username`, щоб каталогу не був потрібен розподілений JOIN; id опитувань видає одна послідовність `poll_ids` на Shard A, бо автоінкремент кожного шарду роздав би однакові id.

### Топологія і Shard Router (2.2, §3)

Два незалежні шарди, кожен — пара Primary + Replica з лаби 6: Shard A — `postgres` + `postgres-replica` (плюс `users` і `poll_ids`), Shard B — `postgres-shard-b` + `postgres-shard-b-replica` з тими самими скриптами реплікації. Маршрутизація — у застосунку: [`Sharding/ShardRouter.cs`](src/PollingPlatform.Api/Sharding/ShardRouter.cs) за `poll_id` обчислює шард, [`ShardContexts`](src/PollingPlatform.Api/Sharding/ShardContexts.cs) дає контекст його Primary або `ReadDb` з лаби 6. Стратегії перемикаються змінною `SHARD_STRATEGY`: `Range`, `Modulo`, `Hash` і за замовчуванням `Buckets` — `fmix64(poll_id) % 64` → таблиця «бакет → шард». `SHARD_COUNT=1` — конфігурація Single Node. Заголовок `X-Shard` показує, куди насправді пішов запит.

```mermaid
flowchart LR
    Client["Клієнт"] --> LB["HAProxy :8080"]

    subgraph inst ["backend-1 / backend-2"]
        direction TB
        R["<b>Shard Router</b><br/>fmix64(poll_id) % 64<br/>→ бакет → шард"]
        AUTH["<b>Користувачі</b><br/>логін, реєстрація, /me,<br/>id нового опитування"]
        CAT["<b>Каталог</b><br/>Scatter-Gather"]
    end

    LB --> R
    LB --> AUTH
    LB --> CAT

    subgraph SA ["Shard A"]
        PA[("<b>Primary A</b><br/>опитування A,<br/>users, poll_ids")]
        RA[("<b>Replica A</b>")]
    end
    subgraph SB ["Shard B"]
        PB[("<b>Primary B</b><br/>опитування B")]
        RB[("<b>Replica B</b>")]
    end

    R -->|"запис і строгі читання, бакети A"| PA
    R -->|"запис і строгі читання, бакети B"| PB
    R -.->|"eventual-читання"| RA
    R -.->|"eventual-читання"| RB
    AUTH --> PA
    CAT -->|"паралельно"| RA
    CAT -->|"паралельно"| RB
    PA ==>|"WAL"| RA
    PB ==>|"WAL"| RB
    R <-->|"кеш результатів, Sticky"| RED[("Redis")]
```

Перевірка: `python scripts/shard-routing-check.py [--pause]`. 10 нових опитувань потрапляють на обчислений шард і лише туди (перевірено прямо в БД обох шардів), повторні запити через обидва інстанси йдуть на той самий шард, голос і результати — shard-local, каталог — `A,B`, кожне опитування сіду лежить на своєму шарді, на Shard B немає жодного користувача. Сід з `Buckets`: Shard A — 18 опитувань і 1937 голосів, Shard B — 32 і 3659.

### Розподіл даних і Hot Shard (2.3)

Data Distribution Matrix (`scripts/shard-distribution.py --live`: 100 нових опитувань і 3000 голосів через API, `Buckets`):

| Шард / Вузол | Кількість записів | Частка даних (%) | Частка Write Operations (%) |
|---|---|---|---|
| Shard A | 4934 | 42.2 | 55.6 (за PostgreSQL — 55.1) |
| Shard B | 6758 | 57.8 | 44.4 (за PostgreSQL — 44.9) |

Hot Shard відтворено стратегією `Range` — це партиціювання за часом: сід (id 1..50) лежить на Shard A як «архів», а всі нові опитування, куди й ідуть голоси, — на Shard B. Те саме навантаження k6 (`load-tests/hot-shard.sh`, одне ядро на Primary шарду):

| | `Range` (до) | `Buckets` (після) |
|---|---|---|
| частка запитів A / B | 0 / 100 % | 47 / 53 % |
| CPU Primary A / B | 1–3 % / 99 % | до 86 % / до 100 % |
| пропускна здатність | ≈ 520 RPS | ≈ 1000 RPS |
| p95 на 10 / 25 / 50 VU | 35 / 85 / 177 мс | 23 / 56 / 127 мс |

Одне вірусне опитування — це гарячий **ключ**, а не шард: його не розкладе жоден хеш. Читання такого опитування бере кеш результатів (лаба 4), запис лишається обмеженим одним рядком лічильника. Повний звіт і графіки — [`docs/lab7/hot-shard.md`](docs/lab7/hot-shard.md).

### Cross-Shard запити і транзакції (2.4)

Каталог — fan-out: кожен шард паралельно віддає свої перші `сторінка × розмір` рядків і кількість, backend зливає їх. На простої затримка майже як у shard-local запиту (шарди опитуються паралельно), але роботи БД утричі більше: 8.8 транзакції на двох вузлах проти 2.8 на одному (`scripts/cross-shard-check.py`). Якщо шард лежить повністю, каталог за 16 мс віддає опитування інших шардів із заголовком `X-Shard-Unavailable: B`, а опитування мертвого шарду одразу отримують 503 `Shard Unavailable`.

Міжшардова транзакція в API не потрібна: голос, лічильник і опитування лежать на одному шарді (шард-локальний агрегат), а створення опитування бере id з нетранзакційної послідовності. 2PC свідомо не використовуємо (блокуючий координатор); видалення акаунта розібрано як Saga. Деталі — [`docs/lab7/cross-shard.md`](docs/lab7/cross-shard.md).

### Решардинг і Consistent Hashing (2.5)

`scripts/resharding-model.py`, 100 000 id, частка ключів, що переїжджають:

| Спосіб | 2 → 3 | 3 → 4 | 4 → 5 |
|---|---|---|---|
| `key % N` | 66.7 % | 75.0 % | 80.0 % |
| кільце, 1 віртуальний вузол | 63.6 % | 2.1 % | 40.3 % |
| кільце, 100 віртуальних вузлів | 36.4 % | 25.2 % | 18.8 % |
| Virtual Buckets, 64 | 32.6 % | 24.9 % | 18.6 % |
| ідеал (M − N) / M | 33.3 % | 25.0 % | 20.0 % |

`key % N` при N → N + 1 переносить N / (N + 1) даних, і що більший кластер, то ближче до 100 %. Віртуальні вузли й бакети переносять лише те, що має опинитися на новому шарді. На реальних даних стеку перехід 2 → 3 переніс би 67 % рядків з modulo і 36 % з бакетами. Модель і порядок перенесення бакета — [`docs/lab7/resharding.md`](docs/lab7/resharding.md).

### Single Node проти шардів (2.6)

`load-tests/series-lab7.sh`: той самий стек з `SHARD_COUNT=1` і `SHARD_COUNT=2`, одне ядро на кожен вузол БД, 10 → 200 VU, 0 % помилок у всіх прогонах.

| Режим | Single Node | 2 шарди | Приріст | Точка насичення Single → Sharded |
|---|---|---|---|---|
| shard-local запис (голоси) | ≈ 420 RPS | ≈ 780 RPS | ×1.9 | 10 VU / 420 RPS → 25 VU / 772 RPS |
| shard-local читання (деталі) | ≈ 1400 RPS | ≈ 2700 RPS | ×1.9 | 10 VU / 1445 RPS → 25 VU / 2675 RPS |
| fan-out (каталог) | ≈ 390 RPS | ≈ 420 RPS | ×1.1 | 10 VU / 455 RPS → 10 VU / 410 RPS |

```mermaid
%%{init: {"themeVariables": {"xyChart": {"plotColorPalette": "#2563eb"}}}}%%
xychart-beta
    title "RPS на 50 VU (1 — один сервер, 2 — два шарди)"
    x-axis ["запис, 1", "запис, 2", "читання, 1", "читання, 2", "каталог, 1", "каталог, 2"]
    y-axis "RPS" 0 --> 3000
    bar [418, 777, 1385, 2673, 373, 413]
```

Масштабуються лише запити, які знають ключ: другий шард подвоює запис і читання опитувань, розкиданих по шардах (у тесті їх 40; одне вірусне опитування лишається на одному шарді), а fan-out каталогу виконує свою роботу на кожному шарді, тож майже не росте, і на 200 VU його p95 навіть гірший (853 проти 665 мс). Таблиці по ступенях і CPU кожного вузла — [`docs/lab7/load-comparison.md`](docs/lab7/load-comparison.md).

### Підсумок лаби 7

| Вимога | Де і чим підтверджено |
|---|---|
| 2.1 Dataset і Shard Key | таблиця операцій вище, [ADR 0054](docs/ai/decisions/0054-shard-dataset-and-key.md) |
| 2.2 Два шарди, Shard Router | `postgres-shard-b` (+ репліка), `Sharding/ShardRouter.cs`, `X-Shard`, `scripts/shard-routing-check.py` |
| 2.3 Розподіл, Hot Shard, оптимізація | `scripts/shard-distribution.py`, `load-tests/hot-shard.sh`, [`docs/lab7/hot-shard.md`](docs/lab7/hot-shard.md) |
| 2.4 Cross-Shard запити й транзакції | каталог Scatter-Gather, `scripts/cross-shard-check.py`, [`docs/lab7/cross-shard.md`](docs/lab7/cross-shard.md) |
| 2.5 Решардинг, Consistent Hashing | `scripts/resharding-model.py`, [`docs/lab7/resharding.md`](docs/lab7/resharding.md) |
| 2.6 Порівняння продуктивності | `load-tests/series-lab7.sh`, [`docs/lab7/load-comparison.md`](docs/lab7/load-comparison.md) |
| §3 Код, скрипти, звіти, схема | цей розділ |

Регресії попередніх лаб на шардах проходять: `concurrency-checks.py`, `kill-test.py`, `redis-outage-check.py`, `replication-check.py --shard A` і `--shard B`, `db-failure-check.py` (крок «обидва вузли лежать» тепер про Shard A при живому Shard B).

## Лабораторна 8: Інженерія стійкості кешу

> Лабу виконує Учасник 1 (за згодою обох учасників). Посібник до захисту — [`docs/lab8-guide.md`](docs/lab8-guide.md), сторінка для викладача — [`docs/about/lab8.md`](docs/about/lab8.md). План за етапами — [`docs/lab8/plan.md`](docs/lab8/plan.md), рішення — ADR [0060](docs/ai/decisions/0060-stampede-experiment.md), [0061](docs/ai/decisions/0061-distributed-lock-for-results-miss.md), [0062](docs/ai/decisions/0062-avalanche-and-ttl-jitter.md), [0063](docs/ai/decisions/0063-negative-caching.md), [0064](docs/ai/decisions/0064-lab8-comparison-series.md); Failure Modes і Resilience Profile — [`docs/lab8/resilience-profile.md`](docs/lab8/resilience-profile.md).

### Об'єкт: результати гарячого опитування (2.1)

Кешований read-сценарій — `GET /api/polls/{id}/results`, агреговані результати опитування (кількість голосів і відсотки по варіантах). Це найчастіше читання системи: лайв-дашборд опитування, яке всі зараз дивляться. Кеш з лаби 4 — Cache-Aside у Redis з поколіннями: голос не видаляє ключ, а збільшує покоління (ADR 0041), тож **кожен голос у гаряче опитування — це примусова інвалідація ключа, на який дивляться всі глядачі одразу**.

Чим небезпечний промах: усі читачі, що прийшли до першого запису нового агрегату в кеш, рахують той самий агрегат у PostgreSQL. Кожен такий перерахунок займає з'єднання з пулу (30 на інстанс), за яке під піком голосування вже змагаються транзакції голосів (лаба 3, П2-6: 26–29 з ≈ 30 сесій чекали на блокування). Що повільніший перерахунок, то більший натовп і то довше з'єднання зайняті.

Чесне застереження: наш агрегат **дешевий** — він читається з денормалізованого `options.vote_count` за 1–2 мс, тож вікно промаху коротке. Щоб показати поведінку важкого агрегату (наприклад, підрахунку голосів вірусного опитування), є діагностичний перемикач `RESULTS_LOAD_DELAY_MS`: кожне читання агрегату з БД додатково тримає з'єднання стільки мілісекунд (`pg_sleep`). За замовчуванням 0. Це той самий прийом, що й «повільний вузол» у лабі 3 (ADR 0036); нижче — числа і для справжнього агрегату, і з імітацією.

### Відтворення Cache Stampede і Thundering Herd (2.2)

- **Перемикач захисту** `RESULTS_STAMPEDE_PROTECTION`: `None` — кожен промах сам читає БД і пише в кеш; `SingleFlight` — одночасні промахи одного інстансу чекають одне читання з БД (лаба 4, ADR 0044); `Lock` (за замовчуванням з лаби 8) — single-flight плюс distributed lock у Redis, див. 2.4.
- **Інвалідація** — та сама, що робить голос: `INCR` покоління в Redis. Її робить сам k6 ([`load-tests/scenario-stampede.js`](load-tests/scenario-stampede.js)).
- **Звернення до БД рахує сам PostgreSQL** — `pg_stat_statements` на Primary обох шардів (розширення ставить міграція `EnablePgStatStatements`). Запит агрегату позначено тегом `results-load` (коментар у SQL), і кількість його виконань після скидання статистики = кількість читань агрегату з БД.
- **Два режими k6, 500 VU:** `burst` — усі 500 чекають спільного моменту, за 50 мс до нього ключ скидається, і всі читають одночасно (5 раундів, раунд 0 — прогрів без інвалідації); `sustained` — 500 VU читають без пауз, ключ скидається кожні 200 мс, як голоси в гаряче опитування.

```bash
export MSYS_NO_PATHCONV=1
docker compose -f docker-compose.yml -f load-tests/docker-compose.loadtest-lab8.yml up -d --build
bash load-tests/stampede.sh None burst                                  # без захисту, справжній агрегат
RESULTS_LOAD_DELAY_MS=50 bash load-tests/stampede.sh None burst         # без захисту, важкий агрегат
RESULTS_LOAD_DELAY_MS=50 bash load-tests/stampede.sh SingleFlight burst # single-flight
```

Перші одиночні прогони 2026-11-17 на машині Учасника 1 (8 потоків, одне ядро на кожен backend і на Primary кожного шарду), 2 інстанси, опитування #1 (Shard A), 0 % помилок у кожному прогоні. Підсумкові числа — серія з трьома повторами в розділі «Матриця (2.7)»: кількість звернень до БД у ній та сама, а RPS і p95 одиночних прогонів розходилися з серією до 30–50 %.

| Прогін | Захист | Звернень до БД на інвалідацію | RPS | p95 | p99 |
|---|---|---|---|---|---|
| burst, справжній агрегат | None | 21.2 (142 у першому прогоні після холодного старту, p95 3.8 с) | — | 511 мс | 523 мс |
| burst, справжній агрегат | SingleFlight | 2.2 | — | 433 мс | 444 мс |
| burst, агрегат + 50 мс | **None** | **433.8 з 500 читачів** | — | **1676 мс** | **1754 мс** |
| burst, агрегат + 50 мс | SingleFlight | 2.0 | — | 564 мс | 612 мс |
| sustained 20 с, справжній агрегат | None | 83.7 | 3202 | 472 мс | 790 мс |
| sustained 20 с, справжній агрегат | SingleFlight | 2.2 | 2302 | 480 мс | 758 мс |
| sustained 30 с, агрегат + 50 мс | **None** | **111.1** | **593** | **1621 мс** | **2103 мс** |
| sustained 30 с, агрегат + 50 мс | SingleFlight | 2.2 | 2467 | 423 мс | 630 мс |

Що видно:
- **Thundering Herd на важкому агрегаті** — після скидання ключа в БД іде майже весь натовп (434 з 500). Пули з'єднань (2 × 30) вичерпуються, запити стоять у черзі за з'єднанням: під потоком інвалідацій пропускна здатність у 4.2 раза нижча, а p95 у 3.8 раза вищий, ніж із single-flight. 91 % відповідей у цьому прогоні — промахи.
- **На справжньому агрегаті** натовп менший (21–84 звернення на інвалідацію), і в одиночних прогонах вище захист пропускної здатності не додав. Серія з трьома повторами (2.7) це спростувала: під потоком інвалідацій захист дає +50 % RPS і в 2.4 раза нижчий p95. Перший прогін після холодного старту показує, як натовп росте, коли перерахунок повільний (холодні з'єднання, JIT): 142 звернення на інвалідацію і p95 3.8 с.
- **Single-flight лишає по одному зверненню на інстанс** (2.0–2.2 на двох інстансах). До одного на весь кластер доводить distributed lock — наступний розділ.

### Distributed lock: одне звернення до БД на кластер (2.4)

Рішення — [ADR 0061](docs/ai/decisions/0061-distributed-lock-for-results-miss.md), код — [`Results/ResultsDistributedLock.cs`](src/PollingPlatform.Api/Results/ResultsDistributedLock.cs) і примітиви lock у [`ResultsCache.cs`](src/PollingPlatform.Api/Results/ResultsCache.cs). Режим `Lock` — за замовчуванням.

Навіщо: single-flight об'єднує промахи лише всередині одного інстансу, тож два інстанси дають 2 звернення до БД, N інстансів — N. Щоб у БД ішов рівно один запит, інстанси мають домовитися, хто з них читає. Для цього **backend-інстанс** перед читанням БД бере «замок» — ключ у Redis, який може створити лише один (`SET … NX`). Redis тут — спільне місце, яке бачать усі інстанси; база даних про замок нічого не знає. Хто взяв замок — читає БД і кладе результат у кеш, решта чекають результат у кеші.

```mermaid
flowchart TD
    M["Дії одного backend-інстансу (A чи B):<br/>голос скинув кеш, сотні читачів промахнулися"] --> SF["Single-flight: з усіх промахів інстансу<br/>далі йде лише один запит"]
    SF --> C{"Результат уже є в кеші?"}
    C -- так --> R["Віддати читачам результат"]
    C -- ні --> L{"Інстанс узяв замок у Redis?<br/>(замок живе 1 с)"}
    L -- "так" --> DB["Прочитати БД — єдине звернення на кластер"]
    DB --> W["Покласти результат у кеш<br/>і зняти свій замок"]
    W --> R
    L -- "ні, замок в іншого інстансу" --> T{"Чекаю вже довше 2 с?"}
    T -- ні --> P["Почекати 10–20 мс"]
    P --> C
    T -- так --> DB2["Прочитати БД самому"]
    DB2 --> R
```

- **Два рівні.** Single-flight з лаби 4 лишається перед lock: у Redis іде один запит з інстансу, а не сотні. Lock узгоджує інстанси між собою.
- **Ключ lock містить покоління** — з тієї ж причини, що й ключ single-flight: читання, що почалося після відповіді на голос, бачить нове покоління і старого читання не чекає.
- **Перед lock і одразу після нього — перевірка значення.** Запит, що промахнувся за мить до запису в кеш, не бере вже вільний lock і не читає БД вдруге.
- **Замок знімає лише інстанс, який його взяв** (Lua: `DEL`, тільки якщо в ключі його token). Інакше після спливу lease перший власник зняв би lock другого, і в БД пішов би третій запит.
- **Таймаути замість deadlock.** Lease 1 с: якщо інстанс, що взяв замок, впав чи завис, Redis сам видаляє ключ через 1 с. Якщо читання триває довше за lease, lock бере наступний і читає БД ще раз. Це зайве читання, а не помилка: обидва пишуть той самий агрегат під тим самим поколінням, тому fencing token не потрібен. Чекач не чекає довше 2 с, далі читає БД сам. Redis недоступний — читання без lock, як BYPASS (ADR 0043).
- Redis у нас один, тож це `SET NX` з lease, а не Redlock (кілька незалежних Redis, більшість, запас на дрейф годинників). Redlock — теорія до захисту.

Виміряно 2026-11-17 тим самим `stampede.sh`, 500 VU, 0 % помилок:

| Прогін | SingleFlight | **Lock** |
|---|---|---|
| burst, справжній агрегат: звернень до БД на інвалідацію / p95 | 2.2 / 433 мс | **1.0** / 394 мс |
| burst, агрегат + 50 мс: звернень / p95 | 2.0 / 564 мс | **1.0** / 634 мс |
| sustained 30 с, агрегат + 50 мс, медіана 3 повторів (2.7): звернень / RPS / p95 / p99 | 2.2 / 3765 / 294 / 387 мс | **1.0** / 3420 / 257 / 397 мс |

Lock доводить кількість звернень до 1, але **пропускної здатності порівняно з single-flight не додає**: з двома інстансами різниця між 2 і 1 зверненням для БД непомітна, а очікування lock коштує кілька запитів у Redis. У серії Lock дав на 9 % менше RPS і на 13 % нижчий p95. Одиночний прогін раніше показував «3520 проти 2467 RPS» на користь Lock — це був шум. Виграш від lock росте з кількістю інстансів: N звернень single-flight проти одного.

**Відмови самого lock:**

| Сценарій | Як перевірено | Результат |
|---|---|---|
| Інстанс, що взяв lock, аварійно зупинився і не зняв його | [`scripts/lock-check.py`](scripts/lock-check.py): скрипт сам ставить lock нового покоління з чужим token і `PX 1000`, потім 50 одночасних читачів (і окремо 200) | кожен читач отримав `HTTP 200` через 1.01–1.02 с, тобто одразу після спливу lease; 1 звернення до БД; ключів lock у Redis не лишилося |
| Читання довше за lease | `RESULTS_LOAD_DELAY_MS=1500 bash load-tests/stampede.sh Lock burst -e PERIOD=5` | 2.0 звернення на інвалідацію замість 1, 0 % помилок, p95 2.6 с; у лозі обох інстансів «lease expired before the load finished» — чужий lock ніхто не зняв |
| Redis недоступний | `scripts/redis-outage-check.py` | lock не використовується, читання з БД (`X-Cache: BYPASS`), як у лабі 4 |

Ціна: чекачі опитують Redis кожні 10–20 мс (по одному запиту з інстансу на гарячий ключ), а в burst p95 трохи вищий, ніж із single-flight, бо значення помічають із запізненням до одного інтервалу опитування.

### Cache Avalanche і TTL Jitter (2.3, 2.5)

Рішення — [ADR 0062](docs/ai/decisions/0062-avalanche-and-ttl-jitter.md). Stampede — це багато запитів до **одного** ключа. Avalanche — одночасне спливання **багатьох** ключів, наприклад записаних в одну секунду з однаковим TTL. Захист від нього на рівні одного ключа (lock) не допомагає: кожен ключ і так читається з БД один раз, але всі разом.

**Розкид TTL:** `TTL = Base × (1 + U(−j, +j))`, перемикач `RESULTS_TTL_JITTER`, за замовчуванням 0.2: активне опитування живе в кеші 10 с ± 20 % (8–12 с), закрите — 1 год ± 20 %. У лабі 4 розкид був лише вгору (`+0…20 %`) і без перемикача. `0` вимикає розкид, лише для демонстрації лавини.

**Експеримент** ([`load-tests/avalanche.sh`](load-tests/avalanche.sh), [`scenario-avalanche.js`](load-tests/scenario-avalanche.js), [`avalanche-report.py`](load-tests/avalanche-report.py)):
- стек із `SEED_POLLS=1000`, тобто 832 видимих опитування = 832 ключі кешу;
- k6 одночасно прогріває всі ключі, потім 300 VU 60 с читають результати випадкових опитувань. Голосів немає, тож ключі зникають лише за TTL;
- щосекунди з Primary обох шардів знімаються кількість читань агрегату (`pg_stat_statements`) і активні сесії, а k6 рахує затримку і промахи по секундах;
- захист — `Lock` за замовчуванням, тож на кожен ключ одне звернення до БД.

```bash
docker compose down -v && SEED_POLLS=1000 docker compose -f docker-compose.yml -f load-tests/docker-compose.loadtest-lab8.yml up -d --build
RESULTS_LOAD_DELAY_MS=50 bash load-tests/avalanche.sh 0      # без розкиду: хвилі
RESULTS_LOAD_DELAY_MS=50 bash load-tests/avalanche.sh 0.2    # ±20 %
python load-tests/avalanche-report.py load-tests/results/avalanche-jitter0-delay50.json load-tests/results/avalanche-jitter0.2-delay50.json --mermaid
```

Звернення до БД за секунду, агрегат + 50 мс: **помаранчева** лінія — без розкиду TTL, **синя** — ±20 % (секунди 0–1 — прогрів, не показано):

```mermaid
%%{init: {"themeVariables": {"xyChart": {"plotColorPalette": "#e8590c, #1c7ed6"}}}}%%
xychart-beta
    title "Звернення до БД за секунду"
    x-axis "секунда" 2 --> 59
    y-axis "читань агрегату"
    line [0, 0, 0, 0, 0, 0, 34, 128, 245, 248, 25, 0, 0, 0, 0, 0, 2, 68, 158, 269, 168, 14, 1, 0, 0, 0, 0, 28, 112, 165, 264, 104, 6, 1, 0, 0, 0, 10, 61, 149, 210, 204, 43, 3, 0, 0, 0, 1, 32, 99, 177, 226, 127, 18, 0, 0, 0, 0]
    line [0, 0, 0, 0, 0, 15, 72, 146, 162, 160, 105, 19, 1, 0, 4, 24, 48, 103, 148, 120, 112, 76, 34, 12, 8, 23, 50, 67, 108, 117, 104, 83, 62, 46, 17, 21, 46, 49, 96, 77, 119, 89, 85, 51, 32, 29, 35, 58, 80, 82, 99, 81, 96, 58, 38, 31, 52, 40]
```

Виміряно 2026-11-17, 832 ключі, 300 VU, 60 с, 0 % помилок (перші 5 с — прогрів, не враховано):

| Прогін | Звернень до БД за с: max / медіана / stdev | Активних сесій БД, max | Секунди хвилі (≥ 200 промахів): p95 / RPS | Тихі секунди (< 20 промахів): p95 / RPS | p95 / p99 за прогін |
|---|---|---|---|---|---|
| агрегат + 50 мс, **без розкиду** | **269** / 6 / **86** | **26** | 12 с: **370 мс** / 2169 | 29 с: 245 мс / 2781 | 278 / 459 мс |
| агрегат + 50 мс, **±20 %** | 162 / 58 / 43 | 17 | 5 с: 285 мс / 2524 | 8 с: 236 мс / 2530 | 252 / 397 мс |
| справжній агрегат, без розкиду | 325 / 11 / 85 | 1 | 11 с: 285 мс / 2361 | 28 с: 196 мс / 3282 | 231 / 334 мс |
| справжній агрегат, ±20 % | 178 / 53 / 46 | 1 | 5 с: 277 мс / 2734 | 9 с: 220 мс / 3128 | 251 / 394 мс |

Що видно:
- **Без розкиду ключі лишаються синхронними.** Кожні ≈ 10 с усі 832 ключі спливають за 4–5 с: до 269 звернень до БД за секунду, до 26 активних сесій, p95 у ці секунди ≈ 370 мс проти ≈ 245 мс між хвилями, RPS на чверть нижчий. Між хвилями БД 5 с простоює (0 звернень).
- **З розкидом ±20 % лавина розмазується.** Перша хвиля ще є, бо всі ключі записані в одну секунду, а ±20 % від 10 с розкидає їх лише на 4 с. Але кожен цикл бере новий випадковий TTL, і вже з третього циклу навантаження рівне: 30–120 звернень за секунду, пік на 40 % нижчий, розкид по секундах удвічі менший.
- **На справжньому агрегаті (1–2 мс)** лавину видно лише в кількості звернень до БД, а не в сесіях (max 1) чи затримці: БД її поглинає. Розкид TTL — дешева страховка, яка важлива, коли перерахунок дорогий.
- Промахи в k6 випереджають криву звернень до БД приблизно на 1 с: промах рахується за секундою початку запиту, а звернення — за секундою, коли PostgreSQL завершив запит і його побачив щосекундний семплер. В обох прогонах є по одній ≈ 1-секундній паузі, не пов'язаній з кешем (сек 3 і 14–15: менше запитів, p95 0.6–1.2 с), тому максимальний p95 за секунду тут не показовий.
- Розкид не рятує, коли ключі зникають разом з іншої причини (рестарт Redis, flush): це холодний кеш і знову перша хвиля. Від неї на рівні кожного ключа захищає lock — одне звернення на ключ.

### Cache Penetration і Negative Caching (2.6)

Рішення — [ADR 0063](docs/ai/decisions/0063-negative-caching.md). Cache Penetration — це запити до того, чого немає ніде (`GET /api/polls/9999999/results`). Кеш нічого не знає про такий id, тож кожен запит іде в PostgreSQL, отримує «немає» і повертає 404. Так атакують або так ходять биті посилання.

**Захист — негативний запис у кеші.** Коли Primary відповів «опитування немає», у той самий ключ значення (`polling:results:v1:{id}:g{покоління}`) пишеться маркер `not-found` з TTL 30 с ± 20 %. Наступні запити отримують 404 з Redis без БД, а ті, хто чекав під lock, теж бачать маркер. Перемикач `RESULTS_NEGATIVE_CACHING`, за замовчуванням `true`.

**Чому не сховається нове опитування.** Id видає послідовність `poll_ids`, тож наступний id передбачуваний: хтось міг уже спитати його і закешувати «немає». Тому створення опитування тепер збільшує покоління свого id: негативний запис більше ніхто не прочитає, і нове опитування видно одразу. Чернетка — це не «немає»: вона кешується як агрегат з автором, і чужий отримує 404 через правила видимості, а автор — 200.

```bash
python scripts/negative-cache-check.py                         # коректність: 1 звернення до БД на 150 читань, створення, видалення
bash load-tests/penetration.sh false                           # без негативного кешу, 100 неіснуючих id по колу
bash load-tests/penetration.sh true                            # з ним
bash load-tests/penetration.sh true -e IDS=0                   # новий id на кожен запит — межа методу
```

Виміряно 2026-11-17, 200 VU, 30 с, справжній агрегат, 0 % помилок (404 тут — очікувана відповідь):

| Потік | Негативний кеш | Звернень до БД / запитів | RPS | p95 | p99 | Додалося в Redis |
|---|---|---|---|---|---|---|
| 100 неіснуючих id по колу | вимкнено | 12 082 / 22 465 (53.8 %) | 744 | 545 мс | 861 мс | — |
| 100 неіснуючих id по колу | **увімкнено** | **171 / 44 131 (0.39 %)** | **1468** | **320 мс** | **550 мс** | 51 ключ, 13 КіБ |
| новий id на кожен запит | вимкнено | 16 337 / 16 337 (100 %) | 540 | 835 мс | 1222 мс | — |
| новий id на кожен запит | увімкнено | 14 054 / 14 054 (100 %) | 465 | 1108 мс | 1548 мс | 13 999 ключів, 1.5 МіБ |

`scripts/negative-cache-check.py`: 150 читань id 9999999 (50 одночасних + 100 послідовних) — усі 404 і одне звернення до БД, у Redis `not-found` з TTL ≤ 36 с; наступний id послідовності до створення — 404 і маркер, після створення автор одразу отримує 200; видалена чернетка — знову 404.

Що видно:
- **Без захисту** в БД дійшла лише половина потоку, а не весь: одночасні промахи того самого id уже об'єднуються single-flight і lock (404 теж спільний). З негативним кешем у БД іде ≈ одне звернення на id за TTL (100 id × ~1.7 періоду ≈ 171), пропускна здатність удвічі вища.
- **Межа методу — унікальні id.** Кожен id новий, маркер ніколи не спрацьовує: у БД так само 100 %, а Redis росте на ключ (~106 байт) на кожен запит. Пам'ять ≈ частота різних неіснуючих id × TTL: тут 14 тис. ключів ≈ 1.5 МіБ, при 10 тис. запитів/с — ≈ 300 тис. ключів ≈ 32 МіБ. `maxmemory` у Redis не задано, тож обмежує лише TTL. Від такого потоку захищає Bloom filter перед кешем (у нас дешевша заміна — `id > last_value` послідовності `poll_ids` точно не існує) і rate limiting; не реалізовано — теорія до захисту.

### Матриця: без захисту проти захисту (2.7)

Рішення — [ADR 0064](docs/ai/decisions/0064-lab8-comparison-series.md). Усі числа нижче — з однієї серії [`load-tests/series-lab8.sh`](load-tests/series-lab8.sh) (≈ 30 хв): свіжий стек на стенді лаби 8, кожен режим тричі, повтори по колу, щоб дрейф машини розподілився між режимами. Формат — **медіана [min–max]**, звіт — [`series-lab8-report.py`](load-tests/series-lab8-report.py). 0 % помилок у кожному прогоні.

```bash
bash load-tests/series-lab8.sh            # стек перестворюється (down -v), наприкінці — звичайний стек і звіт
python load-tests/series-lab8-report.py   # звіт ще раз
```

**Cache Stampede:** 500 VU читають гаряче опитування 30 с, ключ скидається кожні 200 мс (як голоси), агрегат + 50 мс:

| Режим / Показник | Кількість запитів до СУБД (на інвалідацію) | Throughput (RPS) | p95 Latency | p99 Latency | Error Rate (%) |
|---|---|---|---|---|---|
| **Unprotected (Stampede)** | 123.7 [121.1–131.9] | 1075 [917–1312] | 1485 мс [1477–1535] | 1662 мс [1634–1778] | 0.00 |
| **Protected: Single-flight** | 2.2 [2.2–2.2] | 3765 [3742–3868] | 294 мс [290–301] | 387 мс [365–401] | 0.00 |
| **Protected: Distributed Lock** | **1.0 [1.0–1.0]** | 3420 [3276–3467] | 257 мс [255–259] | 397 мс [379–400] | 0.00 |

Те саме на справжньому агрегаті (1–2 мс):

| Режим / Показник | Кількість запитів до СУБД (на інвалідацію) | Throughput (RPS) | p95 Latency | p99 Latency | Error Rate (%) |
|---|---|---|---|---|---|
| **Unprotected (Stampede)** | 79.5 [76.6–97.2] | 2487 [2302–2513] | 706 мс [702–763] | 1139 мс [1124–1149] | 0.00 |
| **Protected: Single-flight** | 2.0 [2.0–2.0] | 3791 [3744–3837] | 290 мс [290–297] | 404 мс [396–432] | 0.00 |
| **Protected: Distributed Lock** | **1.0 [1.0–1.0]** | 3740 [3672–3908] | 289 мс [279–295] | 393 мс [392–426] | 0.00 |

Burst — 500 VU одночасно після кожної з 5 інвалідацій, агрегат + 50 мс (один прогін, кількість звернень детермінована): **485.8 → 2.2 → 1.0** звернення на інвалідацію, p95 1207 → 272 → 322 мс.

**Cache Penetration:** 200 VU 30 с по колу зі 100 неіснуючих опитувань, справжній агрегат:

| Режим / Показник | Кількість запитів до СУБД (% від усіх) | Throughput (RPS) | p95 Latency | p99 Latency | Error Rate (%) |
|---|---|---|---|---|---|
| **Unprotected** (без lock і без негативного кешу) | 100.00 | 953 [949–1000] | 515 мс [466–549] | 675 мс [640–780] | 0.00 |
| Lock без негативного кешу | 55.98 [55.91–56.73] | 1259 [1250–1264] | 288 мс [275–297] | 409 мс [383–424] | 0.00 |
| **Protected: Lock + Negative Caching** | **0.15 [0.14–0.15]** | 3217 [3200–3218] | 137 мс [137–141] | 198 мс [186–199] | 0.00 |

**Контроль: чи не сповільнилось звичайне читання.** Сценарій A лаби 5 (60 % результати, 25 % деталі, 15 % каталог), 30 с на ступінь, по два повтори:

| Поведінка | VU | RPS | p95 | p99 | Помилки |
|---|---|---|---|---|---|
| до лаби 8: SingleFlight, без негативного кешу | 50 | 1357 [1315–1398] | 87 мс | 116 мс | 0 % |
| лаба 8: Lock + негативний кеш | 50 | 1267 [1248–1286] | 95 мс | 123 мс | 0 % |
| до лаби 8: SingleFlight, без негативного кешу | 200 | 1763 [1728–1798] | 568 мс | 745 мс | 0 % |
| лаба 8: Lock + негативний кеш | 200 | 1804 [1788–1821] | 562 мс | 739 мс | 0 % |

Висновки:
- **Будь-який захист від stampede окупається**, навіть на дешевому агрегаті: під потоком інвалідацій +50 % RPS і в 2.4 раза нижчий p95. На важкому агрегаті — у 3.5 раза більше RPS і в 5 разів нижчий p95.
- **Lock доводить звернення до 1, але не швидший за single-flight**: на двох інстансах 1 чи 2 звернення для БД однаково, а очікування lock коштує запитів у Redis (−9 % RPS, зате −13 % p95). Lock потрібен, коли інстансів багато: тоді single-flight дає N звернень, а lock — одне.
- **Negative Caching** скорочує запити до БД з 100 % до 0.15 % і піднімає пропускну здатність у 3.4 раза. Lock без нього вже відсікає майже половину, бо одночасні промахи того самого id об'єднуються.
- **Ціна для звичайного читання** — близько 7 % RPS на 50 VU (зайві запити в Redis на промах), на 200 VU різниці немає.
- Ці числа з одиночних прогонів у розділах вище розходилися з серією на 30–50 % для RPS і p95, тому порівнюємо лише серію. Різницю менше ~10 % не вважаємо доведеною.

**Failure Modes** (ризики самих механізмів: deadlock і сплив lease, пам'ять негативного кешу, застарілість при SWR) і **Resilience Profile** системи за лаби 2–8 — [`docs/lab8/resilience-profile.md`](docs/lab8/resilience-profile.md).

### Підсумок лаби 8

| Вимога | Де і чим підтверджено |
|---|---|
| 2.1 Ресурсоємний кешований об'єкт | `GET /api/polls/{id}/results` гарячого опитування; дешевий агрегат + чесна імітація важкого (`RESULTS_LOAD_DELAY_MS`), [ADR 0060](docs/ai/decisions/0060-stampede-experiment.md) |
| 2.2 Відтворення Stampede / Thundering Herd, 500+ VU | `load-tests/scenario-stampede.js` + `stampede.sh`: 486 звернень до БД на одне скидання ключа, `pg_stat_statements` |
| 2.3 Cache Avalanche | `load-tests/avalanche.sh`: 832 ключі, хвилі до 269 звернень/с і 26 сесій кожні 10 с |
| 2.4 Механізм координації | single-flight + distributed lock (`Results/ResultsDistributedLock.cs`): 1.0 звернення на інвалідацію; `scripts/lock-check.py`, [ADR 0061](docs/ai/decisions/0061-distributed-lock-for-results-miss.md) |
| 2.5 TTL Jitter | `TTL = Base × (1 ± 0.2)`, `RESULTS_TTL_JITTER`: пік 269 → 162, рівно з третього циклу, [ADR 0062](docs/ai/decisions/0062-avalanche-and-ttl-jitter.md) |
| 2.6 Negative Caching | маркер `not-found`, інвалідація при створенні: 100 % → 0.15 % запитів до БД; `scripts/negative-cache-check.py`, [ADR 0063](docs/ai/decisions/0063-negative-caching.md) |
| 2.7 Матриця і Failure Modes | `load-tests/series-lab8.sh` (× 3 повтори): 124 / 1075 RPS → 1.0 / 3420 RPS; [`docs/lab8/resilience-profile.md`](docs/lab8/resilience-profile.md), [ADR 0064](docs/ai/decisions/0064-lab8-comparison-series.md) |
| §3 Код, звіт, Resilience Profile | цей розділ, `docs/lab8/`, `load-tests/`, `scripts/` |
| §4 Процедура захисту | [`docs/lab8-guide.md`](docs/lab8-guide.md), [`docs/about/lab8.md`](docs/about/lab8.md) |

Регресії попередніх лаб у режимі за замовчуванням (`Lock`, негативний кеш, jitter ± 20 %) проходять: смоук, `cache-race-check.py` (0 з 60), `cache-stampede-check.py` (1.0 звернення в кожному раунді), `cache-demo.py`, `results-cache-demo.py`, `concurrency-checks.py`, `redis-outage-check.py`.

## Лабораторна 9: Профілювання і діагностика вузьких місць

> Лабу виконує Учасник 2. Формальний цикл і артефакти — [`profiling/README.md`](profiling/README.md), до / після — [`profiling/ab-report.md`](profiling/ab-report.md), посібник до захисту — [`docs/lab9-guide.md`](docs/lab9-guide.md), сторінка для викладача — [`docs/about/lab9.md`](docs/about/lab9.md), рішення — ADR [0065](docs/ai/decisions/0065-lab9-symptom-and-db-instrumentation.md)–[0070](docs/ai/decisions/0070-migration-advisory-lock.md).

```mermaid
flowchart LR
    S["<b>Symptom</b><br/>каталог: репліки на 100 %<br/>при ≈ 410 RPS"] --> H["<b>Hypotheses</b><br/>H1 план · H2 N+1<br/>H3 планування · H4 пул · H5 backend"]
    H --> I["<b>Instrumentation</b><br/>pg_stat_statements, EXPLAIN,<br/>dotnet-trace / counters / gcdump,<br/>Jaeger, pgbench"]
    I --> E["<b>Evidence</b><br/>планування ≈ виконання,<br/>prepared_ratio 0,<br/>pgbench ×2.1–2.5 з prepared"]
    E --> R["<b>Root Cause</b><br/>кожен оператор щоразу<br/>розбирається й планується"]
    R --> O["<b>Optimization</b><br/>Max Auto Prepare=20"]
    O --> V["<b>A/B</b><br/>каталог ≈ +41 % RPS<br/>(не менше +35 %),<br/>p95 −17…−35 %"]
```

### Симптом і гіпотези (2.1)

У лабі 7 каталог `GET /api/polls` (fan-out на обидва шарди) насичувався вже на 10 VU при ≈ 410 RPS: обидві репліки на 98–101 % свого ядра, другий шард дав лише ×1.1. На кожному шарді кілька десятків опитувань, а репліка витрачала ≈ 2.3 мс CPU на запит — забагато для таких даних. Гіпотези: **H1** неефективний план (повне сканування, сортування), **H2** N+1 у SQL (підзапит кількості варіантів на кожен рядок), **H3** кожен оператор щоразу розбирається й планується (запити не підготовлені), **H4** пул з'єднань (churn або очікування), **H5** сам backend (CPU, GC, серіалізація).

### Інструменти і докази (2.2)

Усе знімається одним скриптом [`profiling/collect.sh`](profiling/collect.sh) під тим самим навантаженням (каталог, 50 VU, одне ядро на вузол БД): `pg_stat_statements` з окремим часом планування на всіх чотирьох вузлах, EXPLAIN (ANALYZE, BUFFERS), `dotnet-trace` (flame graph), `dotnet-counters` (GC, алокації, пул Npgsql), два знімки купи `dotnet-gcdump`, `docker stats`; окремо — траси Jaeger (OpenTelemetry) і контрольний експеримент `pgbench`.

| Гіпотеза | Доказ | Висновок |
|---|---|---|
| H1 план | EXPLAIN: `Index Scan` по `ix_polls_status_created_at`, виконання 0.50 мс | спростовано |
| H2 N+1 | `SubPlan` виконується на кожен рядок, але по 0.017–0.020 мс | є, але дешево |
| H3 планування | `pg_stat_statements`: планування 0.38–0.44 мс на виклик сторінки на обох репліках — 48 % часу оператора на A і 19 % на B (там виконання дорожче), 56–61 % для підрахунку; Npgsql `prepared_ratio` 0 %; `pgbench` на репліці кожного шарду, 3 повтори: 3749 → **9194** запитів/с з prepared на A (×2.45), 3055 → **6443** на B (×2.1) | **Root Cause** |
| H4 пул | ≈ 24 з 30 з'єднань зайняті, бо репліка відповідає повільно; нових сесій лише від монітора | наслідок |
| H5 backend | GC-паузи 0.94 %, купа 10.2 → 10.7 МБ (витоку немає), лише 10.9 % часу потоків — код на CPU, решта — очікування БД | спростовано |

Трасування (Jaeger): під навантаженням 50 VU з 34.9 мс запиту каталогу 34.3 мс — SQL, і передусім репліка B (оператор 16.4 мс проти 1.6 мс на A), backend поза SQL — 0.7 мс; складову кешу видно на запиті результатів (Redis ≈ 0.4 мс). Траса показує, де витрачається час, але не відділяє планування від виконання всередині оператора — це робить `pg_stat_statements`; так само flame graph профілює backend, а планування відбувається в процесі PostgreSQL. Чому Shard B дорожчий (повна сторінка з 20 рядків проти 12, тож B першою виходить на стелю ядра і її оператори стоять у черзі на CPU) — [`profiling/README.md`](profiling/README.md), розділ «Чому Shard B дорожчий». Артефакти: [`profiling/baseline/`](profiling/baseline/summary.md) (flame graph, EXPLAIN, `pg_stat_statements`, знімки купи, траса), [`profiling/pgbench/results.txt`](profiling/pgbench/results.txt).

### Оптимізація (2.3)

Один параметр рядка підключення Npgsql — `Max Auto Prepare=20` у чотирьох рядках `ConnectionStrings__*` ([`docker-compose.yml`](docker-compose.yml), рядки 10–23; код застосунку не змінювався; вимикач `DB_MAX_AUTO_PREPARE=0`, ADR [0068](docs/ai/decisions/0068-auto-prepare-root-cause.md)). Npgsql сам готує найчастіші оператори кожного з'єднання і зберігає їх між поверненнями в пул; PostgreSQL перестає їх щоразу розбирати й планувати. Після зміни `prepared_ratio` 100 %, планування сторінки — 0.001 мс на виклик замість 0.378 мс на A і 0.000 замість 0.438 на B, `DISCARD ALL` зник.

### Повторний експеримент (2.4)

[`profiling/ab-series.sh`](profiling/ab-series.sh): стенд лаби 7, чистий стек на кожен прогін, каталог 3 рази «до» і 3 рази «після» через один, регресія — по одному прогону запису й читання (менш надійно). Сирі зведення k6 і заміри ресурсів кожного прогону — [`profiling/ab-results/`](profiling/ab-results/). Каталог, 100 VU — ступінь із найменшим розкидом серед насичених, середнє з трьох повторів (у дужках — min–max):

| Метрика / Показник | До оптимізації (Baseline) | Після оптимізації (Optimized) | Дельта (Зміна %) |
|---|---|---|---|
| Throughput (RPS) | 404 (395–410) | 569 (557–581) | +40.9 % |
| p95 Latency | 391.9 мс | 275.4 мс | −29.7 % |
| p99 Latency | 458.4 мс | 323.6 мс | −29.4 % |
| Error Rate (%) | 0.00 | 0.00 | — |
| CPU реплік A / B, % ядра | 97 / 101 | 96 / 102 | та сама стеля, на 41 % більше запитів |
| CPU / пам'ять backend | 115 % / 156 МіБ | 139 % / 156 МіБ | CPU росте з RPS, пам'ять та сама |

```mermaid
%%{init: {"themeVariables": {"xyChart": {"plotColorPalette": "#dc2626, #2563eb"}}}}%%
xychart-beta
    title "Каталог, RPS, середнє з трьох повторів. Червона — до, синя — після"
    x-axis "VUs" [10, 25, 50, 100, 200]
    y-axis "RPS" 0 --> 700
    line [391, 395, 362, 404, 405]
    line [553, 556, 570, 569, 580]
```

На всіх ступенях ефект ≈ +41 % RPS; навіть у найгіршому поєднанні повторів (найслабший «після» проти найкращого «до») не менше +35 %, тобто більший за розкид. +58 % на 50 VU роздуте одним слабким прогоном «до» (307 RPS). p95 −17 … −35 %, p99 −17 … −36 %, помилок 0. CPU з `docker stats` знімається раз на ≈ 13 с (1–3 заміри на ступінь), тож показує стелю, а не точний відсоток. Регресії немає: запис голосів +31 … +81 % RPS, деталі опитування +44 … +136 % — підготовка допомагає кожному повторюваному запиту. Побічний ефект: на деталях опитування вузьке місце перемістилося з реплік на backend (≈ 200 % з двох ядер). Компроміси: чотири легкі команди скидання з'єднання замість `DISCARD ALL`, пам'ять під плани в кожному процесі БД, generic plan для всіх значень параметра, несумісність з PgBouncer у transaction mode. Повні таблиці — [`profiling/ab-report.md`](profiling/ab-report.md). В інший день (2026-11-23) уся машина була в 3–5 разів швидшою, але ефект той самий (+49…+53 %), а відсутність статистики планувальника на свіжому стеку дає лише 6–9 % — [`profiling/stats-check.md`](profiling/stats-check.md).

### Підсумок лаби 9

| Вимога | Де і чим підтверджено |
|---|---|
| 2.1 Симптом, гіпотези H1–H5 | [`profiling/README.md`](profiling/README.md), ADR 0065 |
| 2.2 CPU, пам'ять, БД, трасування | `profiling/collect.sh`, `traces.py`, `pgbench/`; артефакти в `profiling/baseline/`, ADR 0066, 0067 |
| 2.3 Точкова оптимізація | `Max Auto Prepare=20` у `docker-compose.yml`, ADR 0068 |
| 2.4 A/B і регресія | `profiling/ab-series.sh`, [`profiling/ab-report.md`](profiling/ab-report.md), ADR 0069 |
| §3 Артефакти, цикл, коміт, звіт | `/profiling`, цей розділ |

Попутно виправлено старт: два backend-и інколи одночасно застосовували міграції лаби 7, і один падав — тепер міграції кожного шарду йдуть під advisory lock (ADR [0070](docs/ai/decisions/0070-migration-advisory-lock.md)).

## Лабораторна 10: Фінальна оптимізація та архітектурний огляд

> Лабу виконує Учасник 1 (за домовленістю з Учасником 2). План по етапах — [`docs/lab10/plan.md`](docs/lab10/plan.md), посібник до захисту — [`docs/lab10-guide.md`](docs/lab10-guide.md), сторінка для викладача — [`docs/about/lab10.md`](docs/about/lab10.md), метод baseline — ADR [0071](docs/ai/decisions/0071-lab10-baseline-method.md). Усі вимірювання — на одній машині на 8 потоків, по одному потоку на backend і на вузол БД.

### Final System Engineering Summary (2.5)

```text
=== FINAL SYSTEM ENGINEERING SUMMARY ===
Architecture Style:    Stateless modular monolith (ASP.NET Core, 2 instances) behind HAProxy; Cache-Aside in Redis;
                       application-level sharding of the poll aggregate by poll_id (2 shards, 64 buckets);
                       each shard = Primary + async streaming Replica with read/write separation
Primary Workload Type: Mixed workflow, read-heavy (scenario C: catalog, details, vote, results; 20 % of iterations
                       also create / publish / close a poll); a single hot poll is write-heavy
Stable Throughput:     C: 968 RPS at 200 VUs (lab 5 code: 769); reads A: 2317 RPS at saturation, 2655 at 200 VUs;
                       votes into one hot poll: 370 RPS
p95 / p99 Latencies:   C at 200 VUs: 177 / 270 ms (lab 5 code: 376 / 591); C at 100 VUs: 38 / 80 ms
Saturation Point:      C: 200 VUs (×2 / ×5 load: RPS flat 880-970, latency grows, 0 % errors); A: 25 VUs; B: 10 VUs
Main Bottleneck:       CPU of the application instances (2 × 1 thread at 97-100 %, DBs ~50 %); next — shard Primaries;
                       for one poll — the hot row options.vote_count (saturates at 10 VUs on any topology)
Resilience Strategy:   HAProxy health checks + observe layer4 + retries / redispatch (safe vote retry);
                       Primary Fallback and Read-Only Mode (DbNodeMonitor); Redis down -> results from the Primary
                       (BYPASS); single-flight + distributed lock with lease, TTL jitter, negative caching;
                       partial catalog when a shard is down; EF retry strategy
Consistency Model:     Strong for transactional writes (Primary); Read-Your-Own-Writes for results for everyone
                       (cache generations) and for the author's reads (sticky 5 s); Eventual for anonymous catalog /
                       details (replication lag 1.4-2.4 ms average)
Identified SPOFs:      HAProxy; the Primary of each shard (no automatic failover, Read-Only Mode instead);
                       Shard A as the owner of users and poll_ids; the single host / virtual disk of the stand
Next Scaling Step:     more application instances with N+1 headroom and warm-up before /health = 200;
                       then split the hot vote counter (counter rows per poll or asynchronous vote aggregation);
                       then Patroni / etcd for automatic Primary failover
```

### Фінальна архітектура і Request Flow (2.1)

C4 Container-діаграма (лише реалізовані компоненти) і крок за кроком шлях «проголосувати → побачити результати» з затримками з трас Jaeger під навантаженням, точками відмови й fallback-ами — [`docs/lab10/architecture.md`](docs/lab10/architecture.md). Коротко:

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
    wrappingWidth: 400
---
flowchart LR
    C["Client / k6"] --> LB["HAProxy"]
    subgraph app["Application Instances"]
        B1["backend-1"]
        B2["backend-2"]
        SR["Shard Router<br/>(у кожному backend)"]
    end
    R["Redis<br/>кеш, lock, sticky"]
    subgraph shardA["Shard A"]
        PA["Primary A<br/>users, poll_ids"]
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
    SR --> PA
    SR --> PB
    SR -. "eventual-читання" .-> RA
    SR -. "eventual-читання" .-> RB
    PA -->|"WAL"| RA
    PB -->|"WAL"| RB
```

Голос під навантаженням (C, 100 VU): клієнт бачить 13.2 / 94 мс (медіана / p95), сервер — 9.7 / 43 мс. З них ≈ 5 SQL-запитів у шарді по ≈ 0.6 мс, ≈ 1 мс Redis (інвалідація покоління й sticky-позначка), решта — BEGIN / COMMIT і черги. Результати: 63 % читань у змішаному сценарії — промах кешу, бо голоси постійно інвалідують ті самі опитування.

### Baseline vs Final (2.2)

Код лаби 5 (коміт `09ddfda`, окремий образ) проти фінального на тому самому стенді, профіль лаби 5 (10 / 25 / 50 / 100 / 200 VU × 40 с; C ще й 400 / 800 VU), 3 повтори по колу, медіана. Saturation Threshold — останній ступінь, після якого RPS росте менше ніж на 10 %. Повні таблиці — [`docs/lab10/comparison-tables.md`](docs/lab10/comparison-tables.md), висновки — [`docs/lab10/comparison.md`](docs/lab10/comparison.md).

| Метрика | A читання: Lab 5 → Final | B запис у гаряче опитування: Lab 5 → Final | C повний сценарій: Lab 5 → Final |
|---|---|---|---|
| Stable Throughput, RPS | 2045 → 2317 (**+13 %**) | 464 → 370 (−20 %) | 769 → 968 (**+26 %**) |
| p50, мс | 4.6 → 9.4 | 18.7 → 21.3 | 83.5 → 57.4 (−31 %) |
| p95, мс | 40.1 → 23.5 (**−41 %**) | 42.8 → 66.5 | 376.3 → 176.7 (**−53 %**) |
| p99, мс | 62.1 → 35.7 (**−43 %**) | 59.1 → 103.1 | 590.9 → 269.7 (**−54 %**) |
| Error Rate at Saturation, % | 0 → 0 | 0 → 0 | 0 → 0 |
| Saturation Threshold, VUs | 25 → 25 | 10 → 10 | 200 → 200 |

- **Читання і змішане навантаження** на тих самих VU обробляють більше запитів, а хвіст удвічі коротший. На 200 VU читання +27 % RPS.
- **Вузьке місце перемістилося** з єдиного PostgreSQL (94–97 %) на backend-и (97–100 %).
- **Чому p50 читання вищий.** Затримка, вирахувана за законом Літтла, у Final нижча: 10.8 проти 12.2 мс. Змінилася лише форма розподілу: у лабі 5 читання з кешу проходили повз чергу до БД, а тепер усі запити чекають CPU backend-а.
- **Запис гірший:** +10 % CPU на голос; чотири PostgreSQL ділять один віртуальний диск стенду, і повільний fsync одного коміту з гарячим рядком зупиняє всі голоси. З одним PostgreSQL p99 запису такий самий, як у лаби 5 (31–33 проти 34–42 мс), тож це обмеження стенду, а не архітектури.

### Атрибуція покращень і межі масштабованості (2.3)

Драбина на поточному коді: L0 (усе вимкнено) → + репліка → + шард B → + lock / jitter / негативний кеш → + auto-prepare. Сценарії A / B / C, 2 повтори. Кеш і горизонтальне масштабування старші за baseline, тож їхній внесок узято з лаби 5 (перші два рядки). Повні таблиці — [`docs/lab10/attribution-tables.md`](docs/lab10/attribution-tables.md), висновки — [`docs/lab10/attribution.md`](docs/lab10/attribution.md).

| Покращення | Механізм | Доказ |
|---|---|---|
| Читання +38 % RPS, −35 % транзакцій PostgreSQL | Кеш результатів у Redis (лаби 2, 4) — уже в baseline | Лаба 5, A на 200 VU: кеш вимкнено → увімкнено, 3054 → 4213 RPS, p95 133 → 84 мс (інший стенд — лише відносний ефект) |
| Читання +72 % RPS від другого інстансу (E = 0.86); запис гіршає | Горизонтальне масштабування за HAProxy (лаби 2–3) — уже в baseline | Лаба 5: A 2444 → 4213 → 5243 RPS на 1 / 2 / 3 інстансах; B 365 → 276 → 229 RPS |
| Читання +26 % ще до будь-якого перемикача | Денормалізація імені автора (лаба 7): без JOIN з `users` | L0 проти коду лаби 5: та сама стеля CPU PostgreSQL, на 26 % більше RPS |
| Змішане навантаження +20 % RPS, p95 −53 % | Другий шард (лаба 7) | C на 200 VU: 787 → 947 RPS; черга на Primary A — 21.5 → 0.5 сесії, 8.5 → 0 сесій у `Lock` |
| Хвіст читання вдвічі коротший | Дві репліки замість однієї (лаба 7) | A на 200 VU: p95 330 → 182 мс |
| Хвіст читання ще −13…−21 % | Lock і TTL jitter (лаба 8) | A на 200 VU: p99 295 → 234 мс. Ціна: у C `results` p95 136 → 225 мс (очікування lock після інвалідацій) |
| CPU БД −20 %, RPS +4–6 % | Auto-prepare (лаба 9) | C: Primary A 70 → 56 %, B 89 → 69 % |
| Читання знято з Primary, але RPS не додано | Репліка (лаба 6) | A: Primary 96 → 2 %, репліка 97 %, RPS той самий. У C через sticky Read-After-Write репліки майже не працюють |
| Голоси в одне опитування — без змін | — | Насичення на 10 VU на кожній сходинці: черга на рядку `options.vote_count` |

**Межі масштабованості:** Final у C при ×2 і ×5 від насичення (400 і 1000 VU) — RPS стоїть (879–893), затримка росте з VU, помилок 0 %. Першими насичуються backend-и (98–100 %), бази даних — на 47–56 %, Redis — 10 %, HAProxy — 19 %. Далі — Primary шардів (запас ≈ 1.4×); для чистого читання — репліки (≈ 1.6×). Найдовший хвіст на перевантаженні мають записи: голос p95 5.1 с проти 1.8–1.9 с у читань.

### Відмови, SPOF, консистентність, вартість складності (2.4)

Відмови під навантаженням (C на 100 VU; репліка ще й під читанням A): 60 с до, 60 с без компонента, 60 с після його повернення, 2 повтори — [`docs/lab10/failure-scenarios.md`](docs/lab10/failure-scenarios.md), таблиці — [`failure-tables.md`](docs/lab10/failure-tables.md).

| Відмова | Помилки | RPS | p95 до → під час | Як вижила система |
|---|---|---|---|---|
| kill backend-1 | 0; 1–3 не-GET запити, що були в самому процесі | −10 % | 43 → 91 мс | HAProxy виключив вузол за 0.3 с; обірвані голоси повторено на backend-2 |
| stop Redis | 0 | −4 % | 54 → 47 мс | Результати з Primary (`BYPASS`); sticky веде всіх на Primary |
| stop репліки A (C / A) | 0 | −10 % / −19 % | 39 → 48 / 23 → 24 мс | Primary Fallback за ≤ 1 с (`DbNodeMonitor`) |

Знахідка: **повернення backend-а гірше за саму відмову.** Перезапущений інстанс 1–2 хв у 3–5 разів дорожчий на кожну задачу, бо працює на холодному JIT і ще не має профілю PGO, а під насиченням йому не вистачає CPU, щоб прогрітися (`dotnet-counters`). У результаті RPS −30 % на хвилину після повернення. Перевірено чотири засоби: HAProxy `slowstart`, ReadyToRun, `TieredCompilation=0`, `TC_CallCountingDelayMs=0`. Жоден не прибирає прогрів без втрати вдвічі швидшого «теплого» коду, тож справжній засіб — запас потужності N+1.

SPOF, класифікація консистентності кожної операції та вартість складності («що прибрати при навантаженні / 10») — [`docs/lab10/architecture-review.md`](docs/lab10/architecture-review.md):

- **SPOF.** Неусунені SPOF — HAProxy, Primary кожного шарду (Read-Only Mode замість автоматичного failover), Shard A як власник `users` і `poll_ids`. Redis і backend-и відмову переживають без помилок.
- **Консистентність.** Strong — усі записи. Read-Your-Own-Writes — результати для всіх (покоління кешу) і читання автора протягом 5 с (sticky). Eventual — анонімний каталог і деталі (відставання реплікації ≈ 2 мс).
- **Вартість складності.** +3 контейнери PostgreSQL, +63 % коду застосунку. На малому навантаженні Final повільніший за код лаби 5: читання −11 %, запис −20 % на 10 VU. При навантаженні / 10 варто прибрати шард B, маршрутизацію на репліки й розподілений lock. Лишити HAProxy з двома backend-ами (заради доступності), кеш з поколіннями, негативний кеш, jitter і auto-prepare.

### Відповідність вимогам

| Вимога | Де |
|---|---|
| 2.1 C4 Container, Request Flow з затримками, Failure Modes і Fallbacks | [`docs/lab10/architecture.md`](docs/lab10/architecture.md), траси — [`docs/lab10/traces/`](docs/lab10/traces/) |
| 2.2 Baseline vs Final | `load-tests/series-lab10.sh`, [`comparison.md`](docs/lab10/comparison.md) |
| 2.3 Attribution, Scaling Limits | `load-tests/series-lab10-ladder.sh`, [`attribution.md`](docs/lab10/attribution.md) |
| 2.4 Failure Scenarios, SPOF, Consistency, Cost of Complexity | `load-tests/failure-under-load.sh`, [`failure-scenarios.md`](docs/lab10/failure-scenarios.md), [`architecture-review.md`](docs/lab10/architecture-review.md) |
| 2.5 Final Engineering Summary | цей розділ, вище |
| §4 Live Load Testing і Live Failure | [`docs/lab10-guide.md`](docs/lab10-guide.md), розділ «Сценарій захисту» |
