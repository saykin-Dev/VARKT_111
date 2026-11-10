"""Проверки модели из раздела 11 описания. Запуск: python -m pytest -q"""
import copy
import math

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from tiros.dynamics import ASCENT, COAST, rhs, drag_force, mass_flow
from tiros.flight import Flight, initial_state, simulate
from tiros.orbit import orbit_elements, surface_velocity
from tiros.params import load_params, start_mass


@pytest.fixture
def p():
    return load_params("params.json")


def test_circular_orbit_is_kept(p):
    """Орбита без тяги выше атмосферы: высота и энергия сохраняются, период верный."""
    body = p["body"]
    r = body["radius"] + 100e3
    v = math.sqrt(body["mu"] / r)
    assert v == pytest.approx(2246.1, abs=0.1)
    y0 = np.array([r, 0, 0, 0, v, 0, 1000.0])
    period = 2 * math.pi * math.sqrt(r ** 3 / body["mu"])
    assert period == pytest.approx(1958.1, abs=0.1)
    sol = solve_ivp(rhs, (0, period), y0, args=(p, p["rocket"]["stages"][0], COAST), rtol=1e-10, atol=1e-6)
    y1 = sol.y[:, -1]
    assert np.linalg.norm(y1[0:3]) == pytest.approx(r, rel=1e-6)
    assert np.linalg.norm(y1[0:3] - y0[0:3]) < 50.0          # вернулись в ту же точку
    apo, peri, inc = orbit_elements(y1[0:3], y1[3:6], body)
    assert apo == pytest.approx(100e3, abs=10) and peri == pytest.approx(100e3, abs=10)


def test_rocket_on_pad_has_no_airspeed(p):
    """На старте скорость относительно воздуха нулевая, сопротивления нет."""
    y = initial_state(p)
    assert np.linalg.norm(surface_velocity(y[0:3], y[3:6], p["body"])) < 1e-9
    assert np.linalg.norm(y[3:6]) == pytest.approx(174.94, abs=0.1)
    stage = p["rocket"]["stages"][0]
    assert np.linalg.norm(drag_force(y[0:3], y[3:6], 0.0, stage, p)) < 1e-9


def test_tsiolkovsky(p):
    """Без гравитации и атмосферы набор скорости совпадает с формулой Циолковского."""
    p = copy.deepcopy(p)
    p["body"]["mu"] = 0.0
    p["body"]["rho0"] = 0.0
    p["body"]["p0_real"] = p["body"]["p0"]
    p["control"]["turn_start_alt"] = 1e12        # всё время летим вертикально
    stage = p["rocket"]["stages"][0]
    stage["isp_asl"] = stage["isp_vac"]          # постоянный удельный импульс
    y0 = np.array([p["body"]["radius"], 0, 0, 0, 0, 0, 5000.0])
    t_burn = 2000.0 / mass_flow(stage, p)        # сжигаем 2000 кг
    sol = solve_ivp(rhs, (0, t_burn), y0, args=(p, stage, ASCENT), rtol=1e-10, atol=1e-8)
    dv = np.linalg.norm(sol.y[3:6, -1])
    assert sol.y[6, -1] == pytest.approx(3000.0, rel=1e-9)
    assert dv == pytest.approx(stage["isp_vac"] * p["body"]["g0"] * math.log(5000 / 3000), rel=1e-6)


def test_mass_balance_and_orbit(p):
    """Полный полёт: баланс массы сходится, ракета выходит на орбиту около целевой."""
    fl = simulate(p, orbit_check=False)
    res = fl.result
    assert res["success"]
    stages = p["rocket"]["stages"]
    k = res["stage_end"] - 1
    expected = p["rocket"]["payload_mass"] + sum(s["fuel_mass"] + s["dry_mass"] for s in stages[k + 1:]) \
        + stages[k]["dry_mass"] + res["fuel_left"]
    assert res["mass_end"] == pytest.approx(expected, abs=0.5)
    target = p["control"]["target_altitude"]
    assert abs(res["apo"] - target) < 0.1 * target
    assert abs(res["peri"] - target) < 0.1 * target


def test_solver_tolerance(p):
    """Ужесточение допуска решателя в 10 раз почти не меняет итоговую орбиту."""
    a = simulate(p, orbit_check=False).result
    p2 = copy.deepcopy(p)
    p2["solver"]["rtol"] /= 10
    b = simulate(p2, orbit_check=False).result
    assert abs(a["apo"] - b["apo"]) < 50 and abs(a["peri"] - b["peri"]) < 50


def test_terminal_velocity(p):
    """Падение в атмосфере без тяги: сопротивление уравновешивает вес."""
    body, stage = p["body"], p["rocket"]["stages"][0]
    fl = Flight(p)
    r = body["radius"] + 8000.0
    w = body["omega"]
    fl.y = np.array([r, 0, 0, 0, w * r, 0, 50.0])          # неподвижно относительно воздуха
    fl.segment(COAST, [(lambda t, y: np.linalg.norm(y[0:3]) - (body["radius"] + 1000.0), -1)], 2000.0, 1.0)
    y = fl.y
    h = np.linalg.norm(y[0:3]) - body["radius"]
    drag = np.linalg.norm(drag_force(y[0:3], y[3:6], h, stage, p))
    weight = y[6] * body["mu"] / np.linalg.norm(y[0:3]) ** 2
    assert drag == pytest.approx(weight, rel=0.05)
