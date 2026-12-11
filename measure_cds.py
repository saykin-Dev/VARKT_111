"""Измерение C_d*S каждой ступени по телеметрии KSP и запись в params.json.

Запуск после полёта:
    python measure_cds.py [out/ksp.csv] [params.json]

Из формулы сопротивления D = 1/2 * rho * v^2 * CdS в каждый момент полёта
CdS = 2 * D / (rho * v^2), где v - скорость относительно воздуха (поверхности).
Берётся медиана по точкам ниже 40 км, где сопротивление заметно.
Выводится и зависимость CdS от числа Маха в виде таблицы, чтобы было видно, насколько он не постоянный.
"""
import json
import sys

import numpy as np
import pandas as pd


def main():
    csv_path = sys.argv[1] if len(sys.argv) > 1 else "out/ksp.csv"
    p_path = sys.argv[2] if len(sys.argv) > 2 else "params.json"
    d = pd.read_csv(csv_path)
    with open(p_path, encoding="utf-8") as f:
        p = json.load(f)

    ok = (d["h"] < 40000) & (d["rho"] > 1e-4) & (d["v_surf"] > 30) & (d["drag"] > 1)
    d = d[ok].copy()
    d["cds"] = 2 * d["drag"] / (d["rho"] * d["v_surf"] ** 2)

    stages = p["rocket"]["stages"]
    for k, g in d.groupby("stage"):
        med = float(np.median(g["cds"]))
        print(f"ступень {k}: CdS = {med:.3f} м2 (по {len(g)} точкам, от {g['cds'].min():.3f} до {g['cds'].max():.3f})")
        if 1 <= k <= len(stages):
            stages[k - 1]["cds"] = med
        # как CdS меняется со скоростью
        bins = pd.cut(g["v_surf"], [0, 200, 300, 400, 600, 1000, 3000])
        print(g.groupby(bins, observed=True)["cds"].median().round(3).to_string())

    with open(p_path, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=2)
    print(f"Записано в {p_path}")


if __name__ == "__main__":
    main()
