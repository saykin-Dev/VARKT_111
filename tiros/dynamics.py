"""Правая часть системы ОДУ в нормальной форме Коши. Разделы 4 и 6 описания модели.

Состояние y = (x, y, z, vx, vy, vz, m) в инерциальной системе с началом в центре планеты.
"""
import numpy as np

from .atmosphere import density, pressure
from .guidance import thrust_dir_ascent, thrust_dir_circ
from .orbit import surface_velocity

# режимы участка полёта
ASCENT = "ascent"   # двигатель работает, ось по программе тангажа
COAST = "coast"     # двигатель выключен
CIRC = "circ"       # двигатель работает, ось по горизонтальной скорости


def thrust_force(h, stage, p):
    """Тяга ступени на высоте h, Н. Растёт с высотой через удельный импульс."""
    body = p["body"]
    isp = stage["isp_vac"] + (stage["isp_asl"] - stage["isp_vac"]) * pressure(h, p) / body["p0"]
    return stage["thrust_vac"] * isp / stage["isp_vac"]


def mass_flow(stage, p):
    """Секундный расход массы ступени, кг/с. При полном газе постоянный."""
    return stage["thrust_vac"] / (stage["isp_vac"] * p["body"]["g0"])


def drag_force(r, v, h, stage, p):
    """Сила сопротивления, Н (вектор). Направлена против скорости относительно воздуха."""
    v_rel = surface_velocity(r, v, p["body"])
    return -0.5 * density(h, p) * stage["cds"] * np.linalg.norm(v_rel) * v_rel


def rhs(t, y, p, stage, mode):
    """Производные состояния: dy/dt = f(t, y)."""
    body = p["body"]
    r, v, m = y[0:3], y[3:6], y[6]
    rn = np.linalg.norm(r)
    h = rn - body["radius"]

    acc = -body["mu"] / rn ** 3 * r                      # гравитация
    acc = acc + drag_force(r, v, h, stage, p) / m        # сопротивление

    dm = 0.0
    if mode != COAST:
        if mode == ASCENT:
            d = thrust_dir_ascent(r, h, p["control"])
        else:
            d = thrust_dir_circ(r, v)
        acc = acc + thrust_force(h, stage, p) / m * d    # тяга
        dm = -mass_flow(stage, p)                        # расход топлива

    return np.concatenate([v, acc, [dm]])
