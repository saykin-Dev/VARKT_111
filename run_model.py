"""Запуск модели: python run_model.py [params.json]

Пишет out/model.csv и out/model.png, печатает события и итоговую орбиту.
"""
import csv
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from tiros.flight import COLUMNS, simulate
from tiros.params import load_params, start_mass


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "params.json"
    p = load_params(path)
    fl = simulate(p)

    with open("out/model.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        w.writerows(fl.rows)

    print(f"Стартовая масса: {start_mass(p):.0f} кг")
    for t, text in fl.events:
        print(f"  t = {t:7.1f} с  {text}")
    res = fl.result
    if "apo" in res:
        print(f"Орбита: {res['apo']/1000:.1f} x {res['peri']/1000:.1f} км, наклонение {res['inc_deg']:.2f} град")
        print(f"Конечная масса {res['mass_end']:.0f} кг, остаток топлива в ступени {res['stage_end']}: {res['fuel_left']:.0f} кг")
    print("Выход на орбиту:", "да" if res["success"] else "нет", res.get("reason", ""))

    # графики активного участка (до конца доразгона)
    col = {name: i for i, name in enumerate(COLUMNS)}
    rows = [r for r in fl.rows if r[0] <= res.get("t_end", fl.t)]
    t = [r[0] for r in rows]
    plots = [("h", "Высота, м"), ("v_vert", "Вертикальная скорость, м/с"),
             ("v_hor", "Горизонтальная скорость, м/с"), ("m", "Масса, кг"),
             ("drag", "Сопротивление, Н"), ("thrust", "Тяга, Н")]
    fig, axes = plt.subplots(3, 2, figsize=(12, 11))
    for ax, (name, label) in zip(axes.flat, plots):
        ax.plot(t, [r[col[name]] for r in rows])
        ax.set_xlabel("Время, с")
        ax.set_ylabel(label)
        ax.grid(True, alpha=0.3)
        for te, _ in fl.events:
            ax.axvline(te, color="gray", lw=0.7, ls="--")
    fig.tight_layout()
    fig.savefig("out/model.png", dpi=110)


if __name__ == "__main__":
    main()
