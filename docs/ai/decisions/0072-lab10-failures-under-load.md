# 0072. Lab 10: failures under continuous load with phase-tagged requests; cold restart documented, no runtime knob adopted
**Status:** Accepted · **Date:** 2026-12-02 · **Author:** Participant 1

## Context
Lab 10 (2.4) asks to demonstrate the final system under simulated failures (one backend instance, Redis, a read replica)
and to record the level of Graceful Degradation; the defense (§4, item 3) repeats it live under load. Earlier labs had
failure checks (`kill-test.py`, `redis-outage-check.py`, `db-failure-check.py`), but they check correctness with a few
threads of requests, not the behaviour under the lab 5 load profile.

First dry runs showed two things: a freshly started stack under 100 VUs reaches its plateau only after ≈ 2 minutes,
and the return of a killed backend is worse than the failure itself.

## Decision
- **One script for the measurement and the live demo:** `load-tests/failure-under-load.sh <backend|redis|replica>` runs
  `scenario-failure.js`. It is one continuous `constant-vus` load (C at 100 VUs or A at 25 VUs, below saturation). Every
  request carries two tags, set per iteration through `exec.vu.metrics.tags`:
  - the phase (`warmup / before / failure / after`);
  - a 5-second window.

  k6 thus gives both the per-phase averages and the timeline of the dip, with no raw-output files.
- **Phase timing:** the shell script waits for `LOAD STARTED <epoch>` from k6 setup and counts the phase boundaries from
  that epoch. It does `kill` (backend, a crash) or `stop` (Redis, replica), then `start`, and logs the HAProxy DOWN / UP
  moments from the stats CSV.
- **Durations:** warm-up 120 s by default (a cold stack would otherwise contaminate "before"), phases 60 s. The series
  (`series-lab10-failures.sh`) runs 2 repeats on a fresh stack each. The live demo uses `WARMUP=60 PHASE=30` after the
  live load test has warmed the stack.
- **Cold restart:** the killed backend after `start` costs 3–5× more CPU per work item for 1–2 minutes (cold JIT and
  dynamic PGO, `dotnet-counters`). It is recorded as a Failure Mode, and **no runtime or balancer knob is adopted**.
  One run each:
  - HAProxy `slowstart 30s`: p95 after return 251 ms vs 275–303;
  - ReadyToRun: 303 ms;
  - `DOTNET_TieredCompilation=0`: no warm-up, but steady state 2× worse, RPS 568 vs 670;
  - `DOTNET_TC_CallCountingDelayMs=0`: 246 ms.

  None removes the warm-up without losing the 2× faster PGO-optimised steady state. The remedy is architectural: N+1
  capacity headroom, or warming an instance with its own requests before `/health` returns 200. It goes into the Next
  Scaling Step.

## Consequences
- **Measured degradation:**
  - 0 errors for all three failures, except 1–3 in-flight non-GET requests of the killed process (HAProxy deliberately
    does not retry them, ADR 0033);
  - −4…−19 % RPS;
  - backend excluded 0.3 s after the kill.
- **Comparability:** the "after" phase of the backend case is not comparable with "before". It measures the cold
  instance, which the report states.
- **Coverage:** the failures the assignment does not list (HAProxy, a shard Primary) are covered by the SPOF analysis
  in `docs/lab10/architecture-review.md` and by the lab 6 / 7 checks, not by this script.
