"""Параметры орбиты и величины для сравнения с KSP. Раздел 8 описания модели."""
import math
import numpy as np


def orbit_elements(r, v, body):
    """Высоты апоцентра и перицентра (м) и наклонение (град) текущей орбиты.

    Для незамкнутой траектории (энергия >= 0) апоцентр считается бесконечным.
    """
    mu, R = body["mu"], body["radius"]
    rn = np.linalg.norm(r)
    eps = np.dot(v, v) / 2.0 - mu / rn          # удельная энергия
    c = np.cross(r, v)                           # удельный момент импульса
    cn = np.linalg.norm(c)
    inc = math.degrees(math.acos(max(-1.0, min(1.0, c[2] / cn)))) if cn > 0 else 0.0
    if eps >= 0:
        return math.inf, -R, inc
    a = -mu / (2.0 * eps)                        # большая полуось
    e = math.sqrt(max(0.0, 1.0 + 2.0 * eps * cn * cn / mu ** 2))  # эксцентриситет
    return a * (1 + e) - R, a * (1 - e) - R, inc


def surface_velocity(r, v, body):
    """Скорость относительно вращающейся поверхности (и воздуха)."""
    w = body["omega"]
    return np.array([v[0] + w * r[1], v[1] - w * r[0], v[2]])


def vertical_horizontal(r, v_rel):
    """Вертикальная и горизонтальная составляющие скорости."""
    up = r / np.linalg.norm(r)
    v_vert = float(np.dot(v_rel, up))
    v_hor = float(np.linalg.norm(v_rel - v_vert * up))
    return v_vert, v_hor
