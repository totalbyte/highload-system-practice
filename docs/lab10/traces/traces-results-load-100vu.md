# Decomposition of `GET api/polls/{id:long}/results` (traces, load-100vu), 3000 traces of requests in the window, this script's and k6's

| part | median ms | p95 ms |
|---|---|---|
| whole request (server span) | 3.65 | 38.50 |
| SQL, wall time (shards in parallel) | 0.45 | 3.47 |
| Redis, wall time | 1.52 | 15.51 |
| backend outside SQL and Redis | 1.30 | 22.74 |
| one SQL statement on postgres | 0.73 | 4.29 |
| one SQL statement on postgres-shard-b | 0.74 | 4.29 |

Steps (every SQL statement / Redis command; per request = how many such spans one request has on average):

| step | per request | median ms | p95 ms |
|---|---|---|---|
| Redis: EVAL | 1.63 | 0.39 | 3.25 |
| Redis: GET | 1.31 | 0.26 | 3.39 |
| Redis: SET | 0.65 | 0.27 | 3.31 |
| Redis: PSETEX | 0.63 | 0.50 | 5.47 |
| SQL postgres-shard-b: SELECT | 0.38 | 0.74 | 4.29 |
| SQL postgres: SELECT | 0.25 | 0.73 | 4.28 |
| Redis: SETEX | 0.00 | 0.40 | 0.72 |
| SQL postgres: no statement (connection open) | 0.00 | 18.53 | 18.53 |

Requests that reached PostgreSQL: 1889 of 3000; SQL statements per request: 0.6.
An SQL span covers the whole statement round trip (send, parse, plan, execute, receive): the trace cannot split
planning from execution — that split comes from pg_stat_statements.
One full trace: trace-results-load-100vu.json (open in Jaeger: Search → JSON File).
