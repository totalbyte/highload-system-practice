# Decomposition of `POST api/polls/{id:long}/vote` (traces, load-100vu), 3000 traces of requests in the window, this script's and k6's

| part | median ms | p95 ms |
|---|---|---|
| whole request (server span) | 9.73 | 43.49 |
| SQL, wall time (shards in parallel) | 3.66 | 17.51 |
| Redis, wall time | 1.24 | 8.85 |
| backend outside SQL and Redis | 4.47 | 18.62 |
| one SQL statement on postgres | 0.59 | 3.82 |
| one SQL statement on postgres-shard-b | 0.64 | 3.82 |

Steps (every SQL statement / Redis command; per request = how many such spans one request has on average):

| step | per request | median ms | p95 ms |
|---|---|---|---|
| SQL postgres-shard-b: SELECT | 2.01 | 0.68 | 3.87 |
| SQL postgres-shard-b: UPDATE | 1.34 | 0.58 | 3.73 |
| Redis: SETEX | 1.00 | 0.41 | 3.19 |
| Redis: EVAL | 1.00 | 0.65 | 5.88 |
| SQL postgres: SELECT | 0.99 | 0.62 | 3.91 |
| SQL postgres: UPDATE | 0.72 | 0.55 | 3.72 |

Requests that reached PostgreSQL: 3000 of 3000; SQL statements per request: 5.1.
An SQL span covers the whole statement round trip (send, parse, plan, execute, receive): the trace cannot split
planning from execution — that split comes from pg_stat_statements.
One full trace: trace-vote-load-100vu.json (open in Jaeger: Search → JSON File).
