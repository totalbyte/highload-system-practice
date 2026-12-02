# Decomposition of `GET api/polls` (traces, load-100vu), 3000 traces of requests in the window, this script's and k6's

| part | median ms | p95 ms |
|---|---|---|
| whole request (server span) | 5.26 | 19.14 |
| SQL, wall time (shards in parallel) | 3.29 | 11.35 |
| Redis, wall time | 0.40 | 2.66 |
| backend outside SQL and Redis | 1.16 | 5.86 |
| one SQL statement on postgres | 1.05 | 4.83 |
| one SQL statement on postgres-shard-b | 1.13 | 4.83 |

Steps (every SQL statement / Redis command; per request = how many such spans one request has on average):

| step | per request | median ms | p95 ms |
|---|---|---|---|
| SQL postgres: SELECT | 2.00 | 1.05 | 4.83 |
| SQL postgres-shard-b: SELECT | 2.00 | 1.13 | 4.83 |
| Redis: EXISTS | 2.00 | 0.38 | 2.62 |

Requests that reached PostgreSQL: 3000 of 3000; SQL statements per request: 4.0.
An SQL span covers the whole statement round trip (send, parse, plan, execute, receive): the trace cannot split
planning from execution — that split comes from pg_stat_statements.
One full trace: trace-catalog-load-100vu.json (open in Jaeger: Search → JSON File).
