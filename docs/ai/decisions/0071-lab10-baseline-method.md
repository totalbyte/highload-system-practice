# 0071. Lab 10: baseline re-measured on the defense machine — lab 5 code for the comparison, a switch ladder for attribution
**Status:** Accepted · **Date:** 2026-11-24 · **Author:** Participant 1

## Context
Lab 10 (2.2) asks for a final run "on an identical test environment, keeping the lab 5 load profile", compared with the
lab 5 baseline, and (2.3) for attributing every improvement to a concrete mechanism. The lab 5 baseline was measured on
Participant 2's 24 vCPU machine (`docker-compose.loadtest.yml`, ADR 0045); lab 10 is measured and defended live on
Participant 1's machine (8 logical threads, ≈ 7.7 GB for Docker). Labs 6 and 8 already showed that absolute numbers of
different machines (and even different days) are not comparable, so the lab 5 tables cannot be the "before" column.

Two ways to get a "before" system on this machine:
- the current code with every later improvement switched off (`SHARD_COUNT=1`, `READ_REPLICA_ENABLED=false`,
  `STICKY_TTL_SECONDS=0`, `RESULTS_STAMPEDE_PROTECTION=SingleFlight`, `RESULTS_NEGATIVE_CACHING=false`,
  `DB_MAX_AUTO_PREPARE=0`) — still runs through the Shard Router, keeps the Shard B and replica containers running,
  `pg_stat_statements` with `track_planning`, and the lab 7 schema, so it is not literally the lab 5 system;
- the code of the lab 5 merge `09ddfda` — literally the defended lab 5 system, but it has none of the later mechanisms,
  so it cannot show which of them gave what.

## Decision
- **The "Lab 5 Baseline" column of the 2.2 table is the code of `09ddfda`,** run from a separate `git worktree` outside the
  repository, with its own backend image tag `polling-platform/backend:lab5` (both compose files name the image
  `backend:latest`, so building one would overwrite the other). The lab 5 k6 scenarios (`scenario-a/b/c`, `lib.js`) are
  unchanged since `09ddfda`.
- **Attribution (2.3) is a ladder on the current code:** L0 everything off → L1 + replica (lab 6) → L2 + second shard
  (lab 7) → L3 + lock and negative caching (lab 8) → L4 = final (+ auto-prepare, lab 9). L0 close to `09ddfda` shows the
  switches are honest; the difference between them is the cost of the dormant mechanisms.
- **One machine, one series:** both baselines and the final system run in the same series on the defense machine, a fresh
  stack per run (ADR 0047), interleaved repeats (ADR 0064); the same CPU / memory limits on the components both systems
  have; the extra database nodes of the final system get threads the baseline does not use — a difference of the
  architectures, written into the report. The layout is fixed after a pilot run (the generator must not saturate).

- **Layout on 8 threads** (pilot 2026-11-24): `0` backend-1 · `1` backend-2 · `2` Primary A · `3` Replica A ·
  `4` Primary B · `5` Replica B · `6` lb, Redis, web, pgadmin · `7` k6, one CPU per component;
  `load-tests/docker-compose.loadtest-lab10.yml` (final / ladder) and `docker-compose.loadtest-lab10-lab5.yml` (lab 5
  code, threads 3–5 idle). k6 used ≤ 62 % of its thread at ≈ 2.4k RPS, so the generator is not the limit.

## Consequences
- With one thread per backend the backends are the ceiling of the final system on this machine (90–100 % from 10 VUs,
  replicas at 40–60 %), so the gain of the scaled data tier shows only partly; this is reported as a scaling limit,
  not hidden by a different layout.
- The comparison is defensible: "the same code we defended in lab 5, re-measured on the same hardware as the final system".
- Cost: a second worktree, a second image and an 8-thread overlay for the old compose file; the series takes longer
  (lab 5 + final × 3 repeats, plus the ladder).
- The lab 5 numbers stay in the README as they were; lab 10 reports only its own series.
