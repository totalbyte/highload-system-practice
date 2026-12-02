"""Звіт лаби 10, 2.3: драбина атрибуції L0 → L4 і межі масштабованості за прогонами series-lab10-ladder.sh (ADR 0071).

Для сценаріїв A / B / C:
  - по ступенях: RPS · p95 · p99 кожної сходинки, поруч — код лаби 5 і Final з серії 2.2 (series-lab10.sh) для
    перевірки, що L0 ≈ лаба 5 і L4 ≈ Final;
  - затримки за типом запиту (тег `name`, BY_NAME) на вибраних ступенях — що саме прискорила кожна сходинка;
  - CPU компонентів і сесії PostgreSQL (Primary Shard A) на верхньому ступені.
«Limits» — Final при навантаженні ×2 і ×5 від свого насичення в C: ступені, типи запитів, CPU, сесії PostgreSQL.
Клітинка — медіана [min–max] повторів (ADR 0064). Метрики ступенів і ресурсів рахує report.py лаби 5.
  python load-tests/series-lab10-ladder-report.py > docs/lab10/attribution-tables.md
Лише стандартна бібліотека Python.
"""
import glob
import json
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from report import load, resources  # noqa: E402

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
LADDER = [("L0", "L0 — нічого"), ("L1", "L1 + репліка"), ("L2", "L2 + шард B"), ("L3", "L3 + lock / neg. cache"),
          ("L4", "L4 = Final")]
SCENARIOS = [("a", "scenario-a-read", "A — читання", [25, 200]),
             ("b", "scenario-b-write", "B — запис у гаряче опитування", []),
             ("c", "scenario-c-workflow", "C — повний сценарій", [100, 200])]
CONTAINERS = ["backend-1", "backend-2", "lb", "redis", "postgres", "postgres-replica", "postgres-shard-b",
              "postgres-shard-b-replica"]


def runs(scenario, rid, cfg):
    """[(ступені, CPU, сесії БД, затримки за типом запиту)] — по одному на повтор."""
    out = []
    for path in sorted(glob.glob(os.path.join(RESULTS, f"{scenario}-l10-{rid}-{cfg}-r*-*.json"))):
        steps, windows = load(path)
        cpu, db = resources(path, windows) if windows else (None, None)
        with open(path, encoding="utf8") as f:
            metrics = json.load(f)["metrics"]
        names = {}
        for key, metric in metrics.items():
            m = re.fullmatch(r"http_req_duration\{scenario:([^,]+),name:(.+)\}", key)
            if m and m.group(1) != "warmup":
                names[(int(m.group(1)[4:]), m.group(2))] = metric["values"]
        out.append(([s for s in steps if s["vus"] is not None], cpu or {}, db or {}, names))
    return out


def mmm(values, digits=0):
    values = [v for v in values if v is not None]
    if not values:
        return "—"
    f = lambda v: f"{v:.{digits}f}"
    med = statistics.median(values)
    return f(med) if len(values) == 1 else f"{f(med)} [{f(min(values))}–{f(max(values))}]"


def at(rs, vus):
    """Ступінь з цією кількістю VU кожного повтору (там, де він є)."""
    return [s for steps, *_ in rs for s in steps if s["vus"] == vus]


def step_cell(rs, vus):
    st = at(rs, vus)
    if not st:
        return "—"
    return f"{mmm([s['rps'] for s in st])} · {mmm([s['p(95)'] for s in st], 1)} · {mmm([s['p(99)'] for s in st], 1)}"


def name_cell(rs, vus, name, stat="p(95)"):
    vals = [names[(vus, name)].get(stat) for *_, names in rs if (vus, name) in names]
    return mmm(vals, 1)


def cpu_cell(rs, vus, container):
    vals = []
    for steps, cpu, _, _ in rs:
        s = next((x for x in steps if x["vus"] == vus), None)
        if s and s["name"] in cpu and cpu[s["name"]].get(container) is not None:
            vals.append(cpu[s["name"]][container])
    return mmm(vals)


def db_cell(rs, vus, key, digits=1):
    vals = []
    for steps, _, db, _ in rs:
        s = next((x for x in steps if x["vus"] == vus), None)
        if s and s["name"] in db:
            vals.append(db[s["name"]].get(key))
    return mmm(vals, digits)


def all_names(rs):
    return sorted({n for *_, names in rs for (_, n) in names})


def main():
    print("<!-- Згенеровано load-tests/series-lab10-ladder-report.py; не редагувати вручну. -->\n")
    print("Клітинка — медіана [min–max] повторів. Сходинки: " +
          "; ".join(label for _, label in LADDER) + ". «Lab 5» і «Final (2.2)» — серія 2.2 (3 повтори).\n")
    for rid, scenario, title, focus in SCENARIOS:
        data = {cfg: runs(scenario, f"ladder-{rid}", cfg) for cfg, _ in LADDER}
        if not any(data.values()):
            print(f"## {title}\n\nНемає прогонів драбини.\n")
            continue
        ref = {"lab5": runs(scenario, rid, "lab5"), "final": runs(scenario, rid, "final")}
        print(f"## {title}\n")
        print("Повтори: " + ", ".join(f"{cfg} — {len(data[cfg])}" for cfg, _ in LADDER) + ".\n")
        levels = sorted({s["vus"] for rs in data.values() for steps, *_ in rs for s in steps})
        print("По ступенях (RPS · p95, мс · p99, мс):\n")
        print("| VUs | Lab 5 | " + " | ".join(cfg for cfg, _ in LADDER) + " | Final (2.2) |")
        print("|---|" + "---|" * (len(LADDER) + 2))
        for v in levels:
            cells = [step_cell(ref["lab5"], v)] + [step_cell(data[cfg], v) for cfg, _ in LADDER] + \
                    [step_cell(ref["final"], v)]
            print(f"| {v} | " + " | ".join(cells) + " |")
        print()

        names = all_names([r for rs in data.values() for r in rs])
        for v in focus:
            print(f"За типом запиту на {v} VU (p50 / p95, мс):\n")
            print("| Запит | " + " | ".join(cfg for cfg, _ in LADDER) + " |")
            print("|---|" + "---|" * len(LADDER))
            for n in names:
                cells = [f"{name_cell(data[cfg], v, n, 'med')} / {name_cell(data[cfg], v, n)}" for cfg, _ in LADDER]
                print(f"| {n} | " + " | ".join(cells) + " |")
            print()

        top = levels[-1] if rid != "b" else 10
        print(f"CPU компонентів на {top} VU (% одного потоку) і сесії Primary Shard A (active / чекають Lock):\n")
        print("| Компонент | " + " | ".join(cfg for cfg, _ in LADDER) + " |")
        print("|---|" + "---|" * len(LADDER))
        for c in CONTAINERS:
            print(f"| {c} | " + " | ".join(cpu_cell(data[cfg], top, c) for cfg, _ in LADDER) + " |")
        print("| Primary A: active | " + " | ".join(db_cell(data[cfg], top, "active") for cfg, _ in LADDER) + " |")
        print("| Primary A: Lock | " + " | ".join(db_cell(data[cfg], top, "waiting_lock") for cfg, _ in LADDER) + " |")
        print("| Primary A: транзакцій/с | " +
              " | ".join(db_cell(data[cfg], top, "tps", 0) for cfg, _ in LADDER) + " |")
        print()

    rs = runs("scenario-c-workflow", "limits", "L4")
    print("## Limits — Final, сценарій C при ×2 і ×5 від насичення (200 VU)\n")
    if not rs:
        print("Немає прогонів.\n")
        return
    print(f"Повторів: {len(rs)}. 1000 VU — 1000 різних користувачів (SEED_USERS=1000).\n")
    levels = sorted({s["vus"] for steps, *_ in rs for s in steps})
    print("| VUs | RPS | p50, мс | p95, мс | p99, мс | помилки, % |")
    print("|---|---|---|---|---|---|")
    for v in levels:
        st = at(rs, v)
        print(f"| {v} | {mmm([s['rps'] for s in st])} | {mmm([s['med'] for s in st], 1)} | "
              f"{mmm([s['p(95)'] for s in st], 1)} | {mmm([s['p(99)'] for s in st], 1)} | "
              f"{mmm([s['failed'] * 100 for s in st], 2)} |")
    print("\nЗа типом запиту (p50 / p95 / p99, мс):\n")
    print("| Запит | " + " | ".join(f"{v} VU" for v in levels) + " |")
    print("|---|" + "---|" * len(levels))
    for n in all_names(rs):
        print(f"| {n} | " + " | ".join(f"{name_cell(rs, v, n, 'med')} / {name_cell(rs, v, n)} / "
                                       f"{name_cell(rs, v, n, 'p(99)')}" for v in levels) + " |")
    print("\nCPU компонентів (% одного потоку) і сесії Primary Shard A:\n")
    print("| Компонент | " + " | ".join(f"{v} VU" for v in levels) + " |")
    print("|---|" + "---|" * len(levels))
    for c in CONTAINERS:
        print(f"| {c} | " + " | ".join(cpu_cell(rs, v, c) for v in levels) + " |")
    print("| Primary A: active | " + " | ".join(db_cell(rs, v, "active") for v in levels) + " |")
    print("| Primary A: Lock | " + " | ".join(db_cell(rs, v, "waiting_lock") for v in levels) + " |")
    print("| Primary A: з'єднань | " + " | ".join(db_cell(rs, v, "client_conns", 0) for v in levels) + " |")
    print()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
