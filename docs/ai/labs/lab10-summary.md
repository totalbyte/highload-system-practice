# Lab 10 summary — Final optimization and architecture review

**Status:** work done, **not yet defended**. Participant 1 alone, by agreement. Branch `lab10/final`, not yet merged into
`main`. Defense guide (Ukrainian): [`docs/lab10-guide.md`](../../lab10-guide.md); lecturer page:
[`docs/about/lab10.md`](../../about/lab10.md); README «Лабораторна 10»; reports in [`docs/lab10/`](../../lab10/plan.md).
After the defense, add how it went and what was asked.

## What was built
Lab 10 changes no application code. It adds measurement scripts and reports only.
- **Baseline method (ADR 0071):**
  - The "Lab 5 Baseline" is the code of `09ddfda` in the worktree `../highload-lab5-baseline`, with the image
    `backend:lab5`.
  - Attribution uses a switch ladder L0 → L4 on the current code.
  - Overlays: `load-tests/docker-compose.loadtest-lab10.yml` and `-lab5.yml`, one thread per backend and per DB node,
    k6 on thread 7.
- **Series** (all resumable; each run on a fresh stack; repeats interleaved; reports are medians [min–max]):
  - `series-lab10.sh` + `series-lab10-report.py` → `comparison-tables.md` (2.2);
  - `series-lab10-ladder.sh` + `series-lab10-ladder-report.py` → `attribution-tables.md` (2.3, incl. ×2 / ×5 "limits");
  - `series-lab10-failures.sh` + `series-lab10-failures-report.py` → `failure-tables.md` (2.4).
- **Failures under load (ADR 0072):** `failure-under-load.sh` + `scenario-failure.js`. Continuous load, requests
  tagged with phase and 5 s window. The same script is the live defense demo.
- **Tooling:**
  - `lib.js`: `BY_NAME` adds per-request-type latencies;
  - `profiling/traces.py`: `--kind vote`, `--window N` (takes k6's traces), a per-step table. Used for the Request Flow
    latencies (`docs/lab10/traces/`).

## Key numbers
| What | Result |
|---|---|
| 2.2 C (full workflow), lab 5 code → final | 769 → 968 RPS (+26 %), p95 376 → 177 ms, p99 591 → 270 ms, saturation 200 VUs both, 0 % errors |
| 2.2 A (reads) / B (hot-poll votes) | +13 % (+27 % at 200 VUs), p95 −41 % / −20 % RPS (stand: 4 PostgreSQL on one virtual disk; single PostgreSQL p99 = lab 5) |
| 2.3 biggest gain | shard B: C +20 % RPS, p95 −53 %; lab 7 denormalization +26 % reads already at L0; auto-prepare −20 % DB CPU; lock / jitter −13…−21 % read tail but slower `results` in C; replica alone adds no RPS; hot-row writes nothing |
| 2.3 limits | ×2 / ×5 (400 / 1000 VUs): RPS 879–893, 0 % errors; backends 98–100 %, DBs 47–56 % → app instances saturate first, then shard Primaries |
| 2.4 failures (C 100 VUs) | backend kill 0 errors (1–3 in-flight non-GET), −10 %, out in 0.3 s; Redis −4 %; replica −10 % (A: −19 %); 0 errors |
| Cold restart | restarted backend 3–5× CPU per work item for 1–2 min (JIT / PGO); four knobs tried, none adopted (N+1 instead) |
| Rehearsal (cold start, 2026-12-02) | stack 16 s; live load 970 RPS / p95 177 ms at 200 VUs; live failure as in the series |

## Known leftovers
- **Defense roles:** the responsibility table in the guide is a draft — agree it with Participant 2 before the defense.
- **Stand:** the write tail of the final system depends on the shared virtual disk (Docker Desktop). State this as a
  stand limitation.
- **Minor redundancy:** the catalog checks the sticky mark twice, once per shard (0.4 ms of 5.3 ms). Not fixed.
