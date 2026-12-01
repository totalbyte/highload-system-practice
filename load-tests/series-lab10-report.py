"""Звіт лаби 10, 2.2: Lab 5 Baseline проти Final Architecture за прогонами series-lab10.sh (ADR 0071).

Для кожного сценарію — таблиця з методички (Stable RPS, p50, p95, p99, Error Rate at Saturation, Saturation Threshold,
зміна %), таблиця по ступенях (обидві конфігурації при однаковій кількості VU) і CPU компонентів по ступенях.
Кожна комірка — медіана [min–max] повторів (ADR 0064). Метрики ступенів і ресурсів рахує report.py лаби 5.
  - Saturation Threshold — останній ступінь, після якого RPS виріс менше ніж на 10 % (правило лаб 7 / 9);
  - Stable RPS, p50 / p95 / p99 — на цьому ступені кожного прогону;
  - Error Rate at Saturation — найбільша частка помилок на ступенях від точки насичення і вище.
Сценарій C зводиться з прогону C (10–200 VU) і C розширеного (400 / 800 VU, SEED_USERS=800) того самого повтору.
  python load-tests/series-lab10-report.py > docs/lab10/comparison-tables.md
Лише стандартна бібліотека Python.
"""
import glob
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from report import load, resources  # noqa: E402

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
CONFIGS = [("lab5", "Lab 5 Baseline"), ("final", "Final Architecture")]
SCENARIOS = [("a", "scenario-a-read", "A — читання (каталог, деталі, результати)"),
             ("b", "scenario-b-write", "B — запис (голоси, гаряче опитування)"),
             ("c", "scenario-c-workflow", "C — повний сценарій користувача (до 800 VU)")]


def runs(scenario, rid, cfg):
    """{повтор: (ступені, CPU по ступенях)} для однієї конфігурації; ступені — список словників report.load."""
    out = {}
    for path in sorted(glob.glob(os.path.join(RESULTS, f"{scenario}-l10-{rid}-{cfg}-r*-*.json"))):
        rep = int(re.search(rf"-l10-{re.escape(rid)}-{cfg}-r(\d+)-", path).group(1))
        steps, windows = load(path)
        cpu, _ = resources(path, windows) if windows else (None, None)
        out[rep] = ([s for s in steps if s["vus"] is not None], cpu or {})
    return out


def combined(rid, scenario, cfg):
    base = runs(scenario, rid, cfg)
    if rid != "c":
        return base
    ext = runs(scenario, "c-ext", cfg)
    for rep, (steps, cpu) in base.items():
        if rep in ext:
            top = max(s["vus"] for s in steps)
            extra = [s for s in ext[rep][0] if s["vus"] > top]
            steps.extend(extra)
            cpu.update({s["name"]: ext[rep][1][s["name"]] for s in extra if s["name"] in ext[rep][1]})
    return base


def saturation(steps):
    for current, following in zip(steps, steps[1:]):
        if following["rps"] < current["rps"] * 1.1:
            return current
    return steps[-1]


def mmm(values, digits=0):
    values = [v for v in values if v is not None]
    if not values:
        return "—"
    f = lambda v: f"{v:.{digits}f}"
    med = statistics.median(values)
    return f(med) if len(values) == 1 else f"{f(med)} [{f(min(values))}–{f(max(values))}]"


def summary(per_rep):
    """Показники 2.2 кожного повтору: медіани по повторах рахуються потім."""
    rows = []
    for steps, _ in per_rep.values():
        sat = saturation(steps)
        above = [s for s in steps if s["vus"] >= sat["vus"]]
        rows.append({"rps": sat["rps"], "p50": sat["med"], "p95": sat["p(95)"], "p99": sat["p(99)"],
                     "err": max(s["failed"] for s in above) * 100, "vus": sat["vus"]})
    return rows


def change(before, after, higher_is_better):
    if not before or before == 0 or after is None:
        return "—"
    pct = (after / before - 1) * 100
    better = (pct > 0) == higher_is_better
    word = "краще" if better else "гірше"
    return f"{pct:+.0f} % ({word})" if abs(pct) >= 1 else "≈ 0 %"


def main():
    print("<!-- Згенеровано load-tests/series-lab10-report.py; не редагувати вручну. -->\n")
    for rid, scenario, title in SCENARIOS:
        data = {cfg: combined(rid, scenario, cfg) for cfg, _ in CONFIGS}
        if not all(data.values()):
            print(f"## {title}\n\nНемає прогонів для обох конфігурацій.\n")
            continue
        print(f"## {title}\n")
        reps = {cfg: sorted(d) for cfg, d in data.items()}
        print("Повтори: " + ", ".join(f"{label} — {len(reps[cfg])}" for cfg, label in CONFIGS) + ".\n")

        sums = {cfg: summary(data[cfg]) for cfg, _ in CONFIGS}
        med = {cfg: {k: statistics.median(r[k] for r in sums[cfg]) for k in sums[cfg][0]} for cfg, _ in CONFIGS}
        print("| Метрика продуктивності | Lab 5 Baseline | Final Architecture | Зміна |")
        print("|---|---|---|---|")
        for key, label, digits, higher in [("rps", "Stable Throughput (RPS)", 0, True),
                                           ("p50", "p50 Latency, мс", 1, False),
                                           ("p95", "p95 Latency, мс", 1, False),
                                           ("p99", "p99 Tail Latency, мс", 1, False),
                                           ("err", "Error Rate at Saturation, %", 2, False),
                                           ("vus", "Saturation Threshold, VUs", 0, True)]:
            cells = [mmm([r[key] for r in sums[cfg]], digits) for cfg, _ in CONFIGS]
            print(f"| {label} | {cells[0]} | {cells[1]} | {change(med['lab5'][key], med['final'][key], higher)} |")
        print("\nStable RPS і затримки — на ступені насичення кожного прогону, тож для різних конфігурацій це може бути "
              "різна кількість VU; рівне порівняння — у таблиці по ступенях нижче.\n")

        print("По ступенях (RPS · p95 · p99, мс · помилки, %):\n")
        print("| VUs | Lab 5 Baseline | Final Architecture | RPS, зміна |")
        print("|---|---|---|---|")
        levels = sorted({s["vus"] for d in data.values() for steps, _ in d.values() for s in steps})
        for v in levels:
            cells, rps_med = [], {}
            for cfg, _ in CONFIGS:
                at = [next((s for s in steps if s["vus"] == v), None) for steps, _ in data[cfg].values()]
                at = [s for s in at if s]
                rps_med[cfg] = statistics.median(s["rps"] for s in at) if at else None
                cells.append("—" if not at else
                             f"{mmm([s['rps'] for s in at])} · {mmm([s['p(95)'] for s in at], 1)} · "
                             f"{mmm([s['p(99)'] for s in at], 1)} · {mmm([s['failed'] * 100 for s in at], 2)}")
            print(f"| {v} | {cells[0]} | {cells[1]} | {change(rps_med['lab5'], rps_med['final'], True)} |")
        print()

        for cfg, label in CONFIGS:
            containers = sorted({c for _, cpu in data[cfg].values() for step in cpu.values() for c in step})
            if not containers:
                continue
            print(f"CPU компонентів, {label} (% одного потоку, медіана повторів, середнє по плато ступеня):\n")
            print("| VUs | " + " | ".join(containers) + " |")
            print("|---|" + "---|" * len(containers))
            for v in levels:
                cells = []
                for c in containers:
                    vals = []
                    for steps, cpu in data[cfg].values():
                        s = next((x for x in steps if x["vus"] == v), None)
                        if s and s["name"] in cpu and cpu[s["name"]].get(c) is not None:
                            vals.append(cpu[s["name"]][c])
                    cells.append(f"{statistics.median(vals):.0f}" if vals else "—")
                print(f"| {v} | " + " | ".join(cells) + " |")
            print()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
