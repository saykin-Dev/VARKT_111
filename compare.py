"""Сравнение модели с телеметрией KSP: python compare.py out/model.csv out/ksp.csv

Оба файла должны иметь столбец t и одинаково названные столбцы величин
(см. COLUMNS в tiros/flight.py). Сравниваются те столбцы, которые есть в обоих файлах.
Данные модели интерполируются на моменты времени телеметрии.
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

NAMES = {"h": "Высота, м", "v_surf": "Скорость отн. поверхности, м/с", "v_vert": "Вертикальная скорость, м/с",
         "v_hor": "Горизонтальная скорость, м/с", "v_orb": "Орбитальная скорость, м/с", "m": "Масса, кг",
         "thrust": "Тяга, Н", "drag": "Сопротивление, Н", "apo": "Апоцентр, м", "peri": "Перицентр, м"}


def main():
    model, ksp = pd.read_csv(sys.argv[1]), pd.read_csv(sys.argv[2])
    t = ksp["t"].to_numpy()
    t = t[t <= model["t"].max()]
    cols = [c for c in NAMES if c in model.columns and c in ksp.columns]

    fig, axes = plt.subplots(len(cols), 2, figsize=(13, 3.2 * len(cols)), squeeze=False)
    print(f"{'величина':10s} {'макс. абс. погр.':>18s} {'средняя отн. погр., %':>24s}")
    for i, c in enumerate(cols):
        ym = np.interp(t, model["t"], model[c])
        yk = np.interp(t, ksp["t"], ksp[c])
        err = ym - yk
        scale = np.max(np.abs(yk)) or 1.0
        rel = 100.0 * np.abs(err) / scale        # погрешность в процентах от максимума величины
        axes[i, 0].plot(t, ym, label="модель")
        axes[i, 0].plot(t, yk, label="KSP")
        axes[i, 0].set_ylabel(NAMES[c]); axes[i, 0].legend(); axes[i, 0].grid(True, alpha=0.3)
        axes[i, 1].plot(t, err, color="tab:red")
        axes[i, 1].set_ylabel("модель - KSP"); axes[i, 1].grid(True, alpha=0.3)
        print(f"{c:10s} {np.max(np.abs(err)):18.2f} {np.mean(rel):24.2f}")
    for ax in axes[-1]:
        ax.set_xlabel("Время, с")
    fig.tight_layout()
    fig.savefig("out/compare.png", dpi=110)


if __name__ == "__main__":
    main()
