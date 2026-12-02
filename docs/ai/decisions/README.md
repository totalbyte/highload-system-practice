# Architecture Decision Records

One decision per file, `NNNN-short-title.md`, numbered sequentially. Never delete or rewrite an accepted ADR —
if a decision changes, add a new ADR and set the old one's status to `Superseded by NNNN`.

| # | Decision | Status |
|---|---|---|
| [0001](0001-tech-stack.md) | Tech stack: C# / ASP.NET Core 10 + EF Core + PostgreSQL | Accepted |
| [0002](0002-poll-lifecycle-publish.md) | Poll lifecycle Draft → Active → Closed with an explicit `publish` endpoint | Accepted |
| [0003](0003-visibility-rules.md) | Visibility: foreign drafts → 404, unlisted polls, 403 for management | Accepted |
| [0004](0004-atomic-status-transitions.md) | Status changes via conditional UPDATE/DELETE | Accepted |
| [0005](0005-error-handling.md) | 400 vs 422, `AppException` hierarchy, ProblemDetails | Accepted |
| [0006](0006-stateless-jwt-auth.md) | Stateless JWT auth, PBKDF2 passwords | Accepted |
| [0007](0007-database-conventions.md) | bigint ids, snake_case, status as string, batched inserts | Accepted |
| [0008](0008-ef-retry-strategy.md) | EF retry strategy; transactions inside the execution strategy | Accepted |
| [0009](0009-startup-migrations-and-seed-locking.md) | Migrations + seed on startup, seed under an advisory lock | Accepted, amended by 0022 |
| [0010](0010-seed-data.md) | Deterministic seed data with a user pool and a hot poll | Accepted |
| [0011](0011-local-environment.md) | Host port 5433, GSS off, Swagger in Production | Accepted |
| [0012](0012-instance-id-and-health.md) | `X-Instance-ID` header and `/health` from lab 1 | Accepted, amended by 0019 |
| [0013](0013-lab1-in-process-results-cache.md) | Lab 1 results cache in process memory, on purpose | Superseded by 0026 |
| [0014](0014-vote-transaction-and-counter.md) | Vote in one transaction; unique index as source of truth; SQL-level counter | Accepted, amended by 0017 |
| [0015](0015-vote-and-results-api-shape.md) | Vote and results API shape | Accepted |
| [0016](0016-transient-db-errors-503.md) | Transient database errors map to 503 | Accepted, extended by 0027 |
| [0017](0017-serialize-vote-changes.md) | Vote changes serialized with `FOR UPDATE`; option rows locked in id order | Accepted |
| [0018](0018-connection-pool-budget.md) | `Maximum Pool Size` 30 per instance; instances × pool ≤ `max_connections` | Accepted, amended by 0032 |
| [0019](0019-health-check-timeout.md) | `/health` uses its own PostgreSQL probe with a 2 s timeout | Accepted, amended by 0052 |
| [0020](0020-pgadmin-pinned.md) | pgAdmin 4 pinned to `9.17.0`, server pre-registered (starts with the stack since the amendment) | Accepted, amended |
| [0021](0021-redis-and-two-backend-instances.md) | Lab 2: Redis + `backend-1`/`backend-2` from one image, ports 8080/8082, one shared `IConnectionMultiplexer` | Accepted, amended by 0031 |
| [0022](0022-concurrent-startup-verified.md) | Concurrent startup of several instances on an empty DB verified safe; no separate migrator | Accepted |
| [0023](0023-dataprotection-keys-in-redis.md) | DataProtection keys in Redis with one application name — one key ring for all instances | Accepted |
| [0026](0026-results-cache-in-redis.md) | Lab 2: results cache in Redis (`results:{pollId}`, JSON, TTL 10 s, `DEL` on invalidation), async `ResultsCache` | Accepted (supersedes 0013), amended by 0041 |
| [0027](0027-redis-unavailable.md) | Lab 2: Redis down → reads 503; invalidation and cache writes best-effort, committed changes still succeed | Superseded by 0043 |
| [0033](0033-health-checks-and-retries.md) | Lab 3: active `/health` checks (`inter 2s fastinter 500ms fall 2 rise 2`), passive `observe layer4` mark-down, `retries 2` + `redispatch 1`, L7 retries only for GET; no layer-7 observation / 5xx retries (503 trap) | Accepted, amended by 0052 |
| [0034](0034-balancing-algorithms-and-live-switch.md) | Lab 3: `roundrobin` by default; `scripts/lb-algorithm.sh` switches roundrobin / leastconn / weighted / source live (validate + SIGUSR2); `lb-distribution.py` | Accepted |
| [0037](0037-vote-backend-retries.md) | Lab 3: `be_vote` backend for `POST …/vote` — in-flight retries on another node (safe: one transaction + `UNIQUE`), own `/health` checks + `observe layer4` instead of `track`; 5xx not retried | Accepted (extends 0033) |
| [0036](0036-artificial-delay-middleware.md) | Lab 3: artificial delay on one instance via middleware (`Diagnostics:ArtificialDelayMs`, `/health` not delayed) | Accepted |
| [0041](0041-results-cache-target-keys-and-ttl.md) | Lab 4: cache only `GET /results`; keys `polling:results:v1:{pollId}:g{gen}` + generation counter (invalidation = `INCR`, fixes the lab 2 race); TTL by status (active / draft 10 s, closed 1 h) + 0–20 % jitter; verified with `cache-race-check.py` | Accepted (amends 0026), jitter amended by 0062 |
| [0042](0042-x-cache-header-and-cache-logs.md) | Lab 4: `X-Cache: HIT \| MISS` on `GET /results`, captured in the HAProxy log (`{HIT}`); cache operations logged at Debug, switched by `CACHE_LOG_LEVEL` | Accepted |
| [0043](0043-redis-down-fallback-to-db.md) | Lab 4: Redis down → results from PostgreSQL with `X-Cache: BYPASS` (200, ~70 ms instead of 503 after 5 s); fail-fast client (`BacklogPolicy.FailFast`, 1 s timeouts); Redis without persistence (`--save ""`) | Accepted (supersedes 0027) |
| [0044](0044-single-flight-against-cache-stampede.md) | Lab 4: single-flight per instance against Cache Stampede — concurrent misses for one (poll, generation) share one DB load in its own scope; not for BYPASS; 6.7–14.4 → ≈ 2 DB loads per invalidation | Accepted, amended by 0061 |
| [0045](0045-load-test-environment.md) | Lab 5: k6 `grafana/k6:1.3.0` in Docker inside `app-network` (targets `lb:8080`), every component pinned to its own cores (`cpuset` + limits), k6 on cores 16–23; overlay `load-tests/docker-compose.loadtest.yml` | Accepted |
| [0046](0046-results-cache-switch.md) | Lab 5: `ResultsCache:Enabled=false` → results read straight from the DB, `X-Cache: DISABLED`; invalidation keeps running | Accepted |
| [0047](0047-fresh-stack-per-load-run.md) | Lab 5: every measured run on a fresh stack (`down -v` → `up`, same seed) — the first series drifted (C grew `polls` 50 → 17k, B ≈ 833k hot-row updates) | Accepted |

Template:

```markdown
# NNNN. Title
**Status:** Proposed | Accepted | Superseded by NNNN · **Date:** YYYY-MM-DD · **Author:** Participant N
## Context
## Decision
## Consequences
```
| [0048](0048-web-ui.md) | Web UI: React + Vite + TS in an nginx container behind HAProxy (same origin, no CORS); favorites in localStorage; `GET /api/polls/{id}/vote` | Accepted |
| [0049](0049-primary-replica-topology.md) | Lab 6: `postgres` (Primary) + `postgres-replica`, asynchronous physical streaming, `pg_basebackup` on an empty volume, slot `replica_1` with a 1 GB WAL limit, no automatic failover | Accepted |
| [0050](0050-read-write-separation.md) | Lab 6: read/write separation in the application: Primary by default, `ReadDb.Eventual` for catalog and details; results MISS stays on the Primary (no stale aggregate in the shared cache); `X-DB-Node` from an EF connection interceptor; `READ_REPLICA_ENABLED` switch | Accepted, amended by 0051 |
| [0051](0051-read-after-write-sticky-routing.md) | Lab 6: Read-After-Write through Session Sticky Routing: mark in Redis per user with a 5 s TTL, set before the response, checked only for authenticated database reads; Redis down → Primary; lag above the TTL is the known limit | Accepted, amended by 0052 |
| [0052](0052-db-node-failures.md) | Lab 6: `DbNodeMonitor` (unpooled probe every 1 s + passive signal), replica lost → Primary Fallback, Primary lost → 503 `Read-Only Mode` in one interceptor; only Primary data goes into the results cache; `/health` 503 only when both nodes are down | Accepted (amends 0019, 0033, 0051) |
| [0053](0053-replica-load-comparison.md) | Lab 6: comparison stand on 8 threads, Single Primary without the slot (a stale slot slowed writes 1.6 times), mixed run A + writers; sticky TTL stays 5 s, lag above it above saturation is the known limit | Accepted |
| [0054](0054-shard-dataset-and-key.md) | Lab 7: shard the poll aggregate (`polls`, `options`, `votes`) by `poll_id` — every hot operation hits one shard, `UNIQUE (poll_id, user_id)` stays local; `users` unsharded on Shard A; FKs to `users` dropped, `creator_username` denormalized, poll ids from a global sequence | Accepted |
| [0055](0055-shard-topology-and-router.md) | Lab 7: Shard A = `postgres` + replica (+ `users`, `poll_ids`), Shard B = `postgres-shard-b` + replica; application-level `ShardRouter` (`Range` / `Modulo` / `Hash` / default `Buckets`, `fmix64`), `SHARD_COUNT=1` = Single Node; per-shard `ReadDb` and monitor; catalog scatter-gather; `X-Shard`; `/health` 503 only when every node is down | Accepted |
| [0056](0056-hot-shard-experiment.md) | Lab 7: distribution matrix (model + live, write share by `X-Shard` and PostgreSQL); Hot Shard = `Range` with the seed as "archive" on A and new polls on B, levelled with `Buckets`; one core per shard Primary (`docker-compose.loadtest-shards.yml`); ≈ 520 → ≈ 1000 RPS | Accepted |
| [0057](0057-cross-shard-operations.md) | Lab 7: catalog skips a dead shard (`X-Shard-Unavailable`), 503 `Shard Unavailable` only when all are down; `ReadDb` fails fast when the shard monitor sees no node; fan-out costs ≈ 3× database work; no 2PC — voting is a shard-local aggregate, account deletion documented as a Saga | Accepted |
| [0058](0058-resharding-model.md) | Lab 7: resharding model (`scripts/resharding-model.py`): modulo moves N/(N+1), ring with 100 vnodes and 64 buckets ≈ (M−N)/M; buckets stay the default; bucket migration procedure documented, not built | Accepted |
| [0059](0059-sharding-load-comparison.md) | Lab 7: Single Node (`SHARD_COUNT=1`) vs two shards, `scenario-shards.js` with pure modes write / read / catalog, `series-lab7.sh` + `shards-report.py`; shard-local ×1.9, fan-out ×1.1 | Accepted |
| [0060](0060-stampede-experiment.md) | Lab 8: `RESULTS_STAMPEDE_PROTECTION` switch (`None` / `SingleFlight`), DB loads counted by `pg_stat_statements` (tag `results-load`, migration `EnablePgStatStatements`), simulated expensive aggregate `RESULTS_LOAD_DELAY_MS` (`pg_sleep`, off by default), `scenario-stampede.js` burst / sustained + `stampede.sh`; 434 → 2.0 DB loads per invalidation with 500 VUs | Accepted, numbers corrected by 0064 |
| [0061](0061-distributed-lock-for-results-miss.md) | Lab 8: `Lock` mode (default) — single-flight per instance + `SET lock:{poll}:g{gen} token NX PX 1000` in Redis, value checked before and after the lock, own-token Lua release, 2 s max wait, Redis down → load without the lock; 1.0 DB load per invalidation; dead owner → answers after the lease, load > lease → 2 loads, no errors | Accepted (amends 0044), numbers corrected by 0064 |
| [0062](0062-avalanche-and-ttl-jitter.md) | Lab 8: symmetric TTL jitter `Base × (1 ± U·j)`, `RESULTS_TTL_JITTER` (default 0.2, 0 = off for the demo); avalanche experiment `avalanche.sh` + `scenario-avalanche.js` + `avalanche-report.py` (`SEED_POLLS=1000`, 832 keys, per-second DB loads / sessions by psql `\watch`); jitter 0 → waves up to 269 loads/s, ±20 % → 162 and flat from the third cycle | Accepted (amends 0041) |
| [0063](0063-negative-caching.md) | Lab 8: Negative Caching — `not-found` in the same generation value key, TTL 30 s ± jitter, Primary answers only; poll creation invalidates its id (predictable ids from `poll_ids`); `RESULTS_NEGATIVE_CACHING` switch; no Bloom filter; 100 missing ids: 53.8 % → 0.39 % of requests reach the DB, unique ids: no help, Redis grows by rate × TTL | Accepted |
| [0064](0064-lab8-comparison-series.md) | Lab 8: the 2.7 matrix from one series (`series-lab8.sh`, 3 interleaved repeats, median [min–max]); stampede delay 50: None 124 / 1075 RPS → SingleFlight 2.2 / 3765 → Lock 1.0 / 3420; real aggregate: protection +50 % RPS; penetration 100 % → 0.15 %; scenario A control −7 % at 50 VUs; corrects single-run claims of 0060 / 0061 | Accepted |
| [0065](0065-lab9-symptom-and-db-instrumentation.md) | Lab 9: symptom = catalog fan-out saturating the replicas (lab 7); hypotheses H1–H5; `pg_stat_statements` on all four nodes with `track_planning` | Accepted |
| [0066](0066-opentelemetry-jaeger.md) | Lab 9: OpenTelemetry (ASP.NET Core, Npgsql, Redis) → Jaeger 2.12 in profile `tracing`, off by default, traces start only from HTTP spans; `profiling/traces.py` decomposition | Accepted |
| [0067](0067-profiling-tools-and-evidence.md) | Lab 9: dotnet-trace / counters / gcdump in the backend image, `profiling/collect.sh` under the same load, flame graph from `CPU_TIME` samples, `pgbench` isolation of H3; raw traces git-ignored | Accepted |
| [0068](0068-auto-prepare-root-cause.md) | Lab 9: root cause — catalog statements parsed and planned on every call; fix `Max Auto Prepare=20` (`DB_MAX_AUTO_PREPARE`, 0 = before); trade-offs listed | Accepted |
| [0069](0069-lab9-ab-verification.md) | Lab 9: A/B of `Max Auto Prepare` — `profiling/ab-series.sh` (3 interleaved catalog repeats + write / read regression, fresh stacks), `ab-report.py`; catalog +41 … +58 % RPS, p95 −17 … −35 %, writes and reads faster too, 0 % errors | Accepted |
| [0070](0070-migration-advisory-lock.md) | Startup migrations of each shard under `pg_advisory_lock` (two backends both ran `ShardPollAggregate` on a cold start) — amends 0009 | Accepted |
| [0071](0071-lab10-baseline-method.md) | Lab 10: lab 5 baseline re-measured on the defense machine (8 threads) — code of `09ddfda` (worktree, image `backend:lab5`) for the 2.2 comparison, a switch ladder L0–L4 on the current code for attribution, one series | Accepted |
| [0072](0072-lab10-failures-under-load.md) | Lab 10: failures under continuous load — `failure-under-load.sh` + `scenario-failure.js` (phase and 5 s window tags, warm-up 120 s, kill / stop then start, HAProxy DOWN / UP logged), one script for the series and the live demo; cold restart of a backend (3–5× CPU per work item for 1–2 min, JIT / PGO) documented, `slowstart` / ReadyToRun / `TieredCompilation=0` / `TC_CallCountingDelayMs=0` tried and not adopted — remedy is N+1 headroom | Accepted |
