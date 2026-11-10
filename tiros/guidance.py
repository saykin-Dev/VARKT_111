"""Управление: программа тангажа и направление тяги. Раздел 5 описания модели.

Этот же файл должен использовать автопилот KSP, чтобы закон управления
в модели и в игре был один и тот же.
"""
import math
import numpy as np

AXIS_Z = np.array([0.0, 0.0, 1.0])


def local_basis(r):
    """Местные направления в точке r: вверх, на восток, на север."""
    up = r / np.linalg.norm(r)
    east = np.cross(AXIS_Z, up)
    east /= np.linalg.norm(east)
    north = np.cross(up, east)
    return up, east, north


def pitch_program(h, control):
    """Тангаж (рад) как функция высоты на активном участке."""
    h0 = control["turn_start_alt"]
    h1 = control["turn_end_alt"]
    n = control["turn_shape"]
    if h < h0:
        return math.pi / 2
    if h > h1:
        return 0.0
    return math.pi / 2 * (1.0 - ((h - h0) / (h1 - h0)) ** n)


def thrust_dir_ascent(r, h, control):
    """Направление оси ракеты при выведении: по тангажу и курсу."""
    up, east, north = local_basis(r)
    theta = pitch_program(h, control)
    a = math.radians(control["heading_deg"])
    return math.sin(theta) * up + math.cos(theta) * (math.sin(a) * east + math.cos(a) * north)


def thrust_dir_circ(r, v):
    """Направление оси ракеты при доразгоне: по горизонтальной составляющей скорости."""
    up = r / np.linalg.norm(r)
    v_hor = v - np.dot(v, up) * up
    return v_hor / np.linalg.norm(v_hor)
