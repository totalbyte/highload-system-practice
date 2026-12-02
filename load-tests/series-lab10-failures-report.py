"""Звіт лаби 10, 2.4: відмови Final під навантаженням за прогонами series-lab10-failures.sh.

Для кожної відмови (backend / Redis / репліка під C, репліка під A):
  - фази «до / відмова / після»: RPS, p50, p95, p99, max, помилки — Graceful Degradation;
  - типи запитів у фазі відмови проти фази «до» (p95, помилки) — кого саме зачепило;
  - хронологія по 5-секундних вікнах навколо відмови і повернення — яма і час відновлення;
  - події (kill / stop, HAProxy DOWN / UP, start) відносно початку фази відмови;
  - CPU компонентів по фазах — куди перейшло навантаження.
Клітинка — медіана [min–max] повторів (ADR 0064).
  python load-tests/series-lab10-failures-report.py > docs/lab10/failure-tables.md
Лише стандартна бібліотека Python.
"""
import csv
import glob
import json
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from report import resources  # noqa: E402

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
CASES = [("backend", "c", "Падіння backend-1 (kill) під сценарієм C"),
         ("redis", "c", "Недоступність Redis (stop) під сценарієм C"),
         ("replica", "c", "Втрата репліки Shard A (stop) під сценарієм C"),
         ("replica", "a", "Втрата репліки Shard A (stop) під читанням A")]
PHASES = [("before", "до"), ("failure", "відмова"), ("after", "після повернення")]
CONTAINERS = ["backend-1", "backend-2", "redis", "postgres", "postgres-replica", "postgres-shard-b",
              "postgres-shard-b-replica"]


def mmm(values, digits=0):
    values = [v for v in values if v is not None]
    if not values:
        return "—"
    f = lambda v: f"{v:.{digits}f}"
    med = statistics.median(values)
    return f(med) if len(values) == 1 else f"{f(med)} [{f(min(values))}–{f(max(values))}]"


def runs(target, scenario):
    out = []
    for path in sorted(glob.glob(os.path.join(RESULTS, f"scenario-failure-l10-fail-{target}-{scenario}-r*-2*.json"))):
        with open(path, encoding="utf8") as f:
            data = json.load(f)
        prefix = re.sub(r"-\d{4}-\d\d-\d\dT[\d-]+Z\.json$", "", path)
        events = []
        if os.path.exists(f"{prefix}-events.tsv"):
            with open(f"{prefix}-events.tsv", encoding="utf8") as f:
                events = [(float(r["epoch_s"]), r["event"]) for r in csv.DictReader(f, delimiter="\t")]
        sch = data["schedule"]
        t0 = data["setup_data"]["startedAt"] / 1000
        windows = {p: (t0 + sch["warmup"] + i * sch["phase"], t0 + sch["warmup"] + (i + 1) * sch["phase"])
                   for i, (p, _) in enumerate(PHASES)}
        cpu, _ = resources(path, windows)
        out.append({"metrics": data["metrics"], "schedule": sch, "t0": t0, "events": events, "cpu": cpu or {}})
    return out


def val(run, metric, selector, stat):
    return (run["metrics"].get(f"{metric}{{{selector}}}") or {}).get("values", {}).get(stat)


def main():
    print("<!-- Згенеровано load-tests/series-lab10-failures-report.py; не редагувати вручну. -->\n")
    for target, scenario, title in CASES:
        rs = runs(target, scenario)
        print(f"## {title}\n")
        if not rs:
            print("Немає прогонів.\n")
            continue
        sch = rs[0]["schedule"]
        print(f"Повторів: {len(rs)}; {sch['vus']} VU, розігрів {sch['warmup']} с, фази по {sch['phase']} с.\n")
        print("| Фаза | RPS | p50, мс | p95, мс | p99, мс | max, мс | помилки, % |")
        print("|---|---|---|---|---|---|---|")
        for p, label in PHASES:
            sel = f"phase:{p}"
            rps = [(val(r, "http_reqs", sel, "count") or 0) / sch["phase"] for r in rs]
            cells = [mmm(rps)] + [mmm([val(r, "http_req_duration", sel, s) for r in rs], 1)
                                  for s in ("med", "p(95)", "p(99)", "max")]
            cells.append(mmm([(val(r, "http_req_failed", sel, "rate") or 0) * 100 for r in rs], 2))
            print(f"| {label} | " + " | ".join(cells) + " |")

        names = sorted({m.group(1) for k in rs[0]["metrics"]
                        for m in [re.fullmatch(r"http_req_duration\{phase:before,name:(.+)\}", k)] if m})
        print("\nЗа типом запиту (p95, мс · помилки, %):\n")
        print("| Запит | " + " | ".join(label for _, label in PHASES) + " |")
        print("|---|---|---|---|")
        for n in names:
            cells = []
            for p, _ in PHASES:
                sel = f"phase:{p},name:{n}"
                cells.append(f"{mmm([val(r, 'http_req_duration', sel, 'p(95)') for r in rs], 1)} · "
                             f"{mmm([(val(r, 'http_req_failed', sel, 'rate') or 0) * 100 for r in rs], 2)}")
            print(f"| {n} | " + " | ".join(cells) + " |")

        print("\nПодії відносно початку фази відмови, с (медіана повторів):\n")
        fail_at = sch["warmup"] + sch["phase"]
        rel = {}
        for r in rs:
            for t, e in r["events"]:
                if not e.startswith("load"):
                    rel.setdefault(e, []).append(t - r["t0"] - fail_at)
        print("| Подія | t, с |")
        print("|---|---|")
        for e, ts in rel.items():
            print(f"| {e} | {mmm(ts, 1)} |")

        win = sch.get("window", 5)
        first = (fail_at - 10) // win
        last = (fail_at + sch["phase"] + 30) // win
        print(f"\nХронологія по {win}-секундних вікнах (t — від початку фази відмови; RPS · p95, мс · помилки, %):\n")
        print("| t, с | RPS | p95, мс | помилки, % |")
        print("|---|---|---|---|")
        for w in range(int(first), int(last)):
            sel = f"w:{w:03d}"
            rps = [(val(r, "http_reqs", sel, "count") or 0) / win for r in rs]
            mark = " (відмова)" if w * win == fail_at else " (повернення)" if w * win == fail_at + sch["phase"] else ""
            print(f"| {w * win - fail_at:+d}{mark} | {mmm(rps)} | {mmm([val(r, 'http_req_duration', sel, 'p(95)') for r in rs], 1)} | "
                  f"{mmm([(val(r, 'http_req_failed', sel, 'rate') or 0) * 100 for r in rs], 2)} |")

        print("\nCPU компонентів по фазах (% одного потоку):\n")
        print("| Компонент | " + " | ".join(label for _, label in PHASES) + " |")
        print("|---|---|---|---|")
        for c in CONTAINERS:
            cells = [mmm([r["cpu"].get(p, {}).get(c) for r in rs]) for p, _ in PHASES]
            print(f"| {c} | " + " | ".join(cells) + " |")
        print()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
