"""Прогон полёта по участкам. Раздел 7 описания модели.

Система уравнений одна, но на участках меняются режим двигателя и ступень.
Каждый участок решается отдельно, его конец находится событием решателя,
конечное состояние участка служит начальным для следующего.
"""
import math
import numpy as np
from scipy.integrate import solve_ivp

from .dynamics import ASCENT, COAST, CIRC, rhs, thrust_force, drag_force, mass_flow
from .guidance import pitch_program
from .orbit import orbit_elements, surface_velocity, vertical_horizontal
from .atmosphere import density
from .params import start_mass

COLUMNS = ["t", "h", "v_surf", "v_vert", "v_hor", "v_orb", "m", "thrust", "drag", "q",
           "pitch_deg", "apo", "peri", "inc_deg", "stage", "phase"]


def initial_state(p):
    """Ракета стоит на старте на экваторе и движется вместе с поверхностью."""
    body = p["body"]
    r0 = np.array([body["radius"] + p["rocket"]["start_altitude"], 0.0, 0.0])
    v0 = np.array([0.0, body["omega"] * r0[0], 0.0])
    return np.concatenate([r0, v0, [start_mass(p)]])


class Flight:
    """Состояние полёта: время, вектор состояния, номер ступени, накопленный журнал."""

    def __init__(self, p):
        self.p = p
        self.t = 0.0
        self.y = initial_state(p)
        self.k = 0                               # номер текущей ступени
        self.fuel = p["rocket"]["stages"][0]["fuel_mass"]   # остаток топлива в ней
        self.rows = []                           # журнал для CSV
        self.events = []                         # (время, описание)

    @property
    def stage(self):
        return self.p["rocket"]["stages"][self.k]

    def log_event(self, text):
        self.events.append((self.t, text))

    # ---------- один участок ----------
    def segment(self, mode, events, t_max, max_step):
        """Интегрирует один участок до первого сработавшего события.

        events - список (функция, направление). Возвращает номер сработавшего события или None.
        При работающем двигателе событие "кончилось топливо" добавляется автоматически последним.
        """
        p, stage = self.p, self.stage
        funcs = []
        for fn, direction in events:
            f = (lambda t, y, fn=fn: fn(t, y))
            f.terminal, f.direction = True, direction
            funcs.append(f)
        if mode != COAST:
            m_empty = self.y[6] - self.fuel
            f = (lambda t, y: y[6] - m_empty)
            f.terminal, f.direction = True, -1
            funcs.append(f)

        s = p["solver"]
        sol = solve_ivp(lambda t, y: rhs(t, y, p, stage, mode), (self.t, self.t + t_max), self.y,
                        events=funcs, rtol=s["rtol"], atol=s["atol"], max_step=max_step,
                        dense_output=True)
        # журнал с равномерным шагом
        ts = np.arange(self.t, sol.t[-1], s["dt_out"])
        for t in ts:
            self.rows.append(self.record(t, sol.sol(t), mode))
        if mode != COAST:
            self.fuel -= self.y[6] - sol.y[6, -1]
        self.t, self.y = sol.t[-1], sol.y[:, -1].copy()
        self.rows.append(self.record(self.t, self.y, mode))

        fired = [i for i, te in enumerate(sol.t_events) if len(te) > 0]
        return fired[0] if fired else None

    def drop_stage(self):
        """Сброс отработавшей ступени: вычитаем сухую массу, переходим к следующей."""
        self.y[6] -= self.stage["dry_mass"] + max(self.fuel, 0.0)
        self.log_event(f"отделение ступени {self.stage['name']}")
        self.k += 1
        if self.k >= len(self.p["rocket"]["stages"]):
            return False
        self.fuel = self.stage["fuel_mass"]
        return True

    def burn(self, mode, event, t_max=3000.0):
        """Активный участок до события event, со сменой ступеней по мере выгорания.

        Возвращает True, если событие достигнуто, False - если топливо кончилось совсем.
        """
        while True:
            fired = self.segment(mode, [event], t_max, max_step=1.0)
            if fired == 0:
                return True
            if not self.drop_stage():
                return False

    # ---------- запись строки журнала ----------
    def record(self, t, y, mode):
        p, body, stage = self.p, self.p["body"], self.stage
        r, v, m = y[0:3], y[3:6], y[6]
        h = np.linalg.norm(r) - body["radius"]
        v_rel = surface_velocity(r, v, body)
        v_vert, v_hor = vertical_horizontal(r, v_rel)
        apo, peri, inc = orbit_elements(r, v, body)
        thrust = thrust_force(h, stage, p) if mode != COAST else 0.0
        drag = float(np.linalg.norm(drag_force(r, v, h, stage, p)))
        q = 0.5 * density(h, p) * float(np.dot(v_rel, v_rel))
        pitch = math.degrees(pitch_program(h, p["control"])) if mode == ASCENT else float("nan")
        return [t, h, float(np.linalg.norm(v_rel)), v_vert, v_hor, float(np.linalg.norm(v)), m,
                thrust, drag, q, pitch, apo, peri, inc, self.k + 1, mode]


def simulate(p, orbit_check=True):
    """Полный полёт: выведение, пассивный участок, доразгон, виток по орбите.

    Возвращает объект Flight с журналом rows, списком событий events и итогом result.
    """
    body, ctl = p["body"], p["control"]
    mu, h_target = body["mu"], ctl["target_altitude"]
    fl = Flight(p)

    apo_of = lambda y: orbit_elements(y[0:3], y[3:6], body)[0]

    # 1-2. Выведение: двигатель работает, пока апоцентр не дойдёт до цели
    ok = fl.burn(ASCENT, (lambda t, y: min(apo_of(y), 10 * h_target) - h_target, 1))
    if not ok:
        fl.result = {"success": False, "reason": "топливо кончилось до достижения апоцентра"}
        return fl
    fl.log_event("отсечка: апоцентр достиг цели")

    # 3. Пассивный участок. Сначала находим момент прохождения апоцентра
    t0, y0, n_rows = fl.t, fl.y.copy(), len(fl.rows)
    fl.segment(COAST, [(lambda t, y: float(np.dot(y[0:3], y[3:6])), -1)], 20000.0, max_step=5.0)
    t_apo = fl.t
    if ctl.get("circ_lead", False):
        # оценка времени доразгона по формуле Циолковского и включение заранее
        r_a, v_a = np.linalg.norm(fl.y[0:3]), np.linalg.norm(fl.y[3:6])
        dv = math.sqrt(mu / r_a) - v_a
        ve = fl.stage["isp_vac"] * body["g0"]
        t_burn = fl.y[6] * ve / fl.stage["thrust_vac"] * (1.0 - math.exp(-dv / ve))
        t_start = max(t0, t_apo - t_burn / 2.0)
        # возвращаемся к началу пассивного участка и летим только до момента включения
        fl.t, fl.y = t0, y0
        del fl.rows[n_rows:]
        fl.segment(COAST, [(lambda t, y: t - t_start, 1)], 20000.0, max_step=5.0)
    fl.log_event("включение доразгона")

    # 4. Доразгон до круговой скорости
    ok = fl.burn(CIRC, (lambda t, y: float(np.dot(y[3:6], y[3:6])) - mu / np.linalg.norm(y[0:3]), 1))
    fl.log_event("конец доразгона" if ok else "топливо кончилось при доразгоне")

    apo, peri, inc = orbit_elements(fl.y[0:3], fl.y[3:6], body)
    fl.result = {"success": bool(ok and peri > body["atmosphere_height"]),
                 "apo": apo, "peri": peri, "inc_deg": inc, "t_end": fl.t,
                 "mass_end": float(fl.y[6]), "fuel_left": float(max(fl.fuel, 0.0)), "stage_end": fl.k + 1}

    # 5. Один виток по орбите для проверки
    if orbit_check and peri > 0:
        a = body["radius"] + (apo + peri) / 2.0
        period = 2.0 * math.pi * math.sqrt(a ** 3 / mu)
        fl.segment(COAST, [], period, max_step=10.0)
    return fl
