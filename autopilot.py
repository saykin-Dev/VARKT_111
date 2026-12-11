"""Автопилот выведения TIROS-1 в KSP и запись телеметрии.

Запуск (ракета на стартовом столе, сервер kRPC включён, скрипт лежит в корне проекта рядом с params.json):
    python autopilot.py [params.json] [out/ksp.csv]

Закон управления тот же, что в модели: программа тангажа и курс берутся из params.json
и считаются той же функцией pitch_program из tiros/guidance.py. Участки полёта те же:
выведение до апоцентра target_altitude, пассивный полёт, доразгон до круговой скорости.

Телеметрия пишется в CSV со столбцами модели (t, h, v_surf, v_vert, v_hor, v_orb, m, thrust,
drag, q, apo, peri, inc_deg, stage, phase) плюс фактические тангаж и курс, заданный тангаж,
плотность и давление воздуха, удельный импульс.
"""
import csv
import json
import math
import os
import sys
import time

import krpc

from tiros.guidance import pitch_program

DT = 0.1   # период записи телеметрии, с


def ap_engage(ap):
    """Включить автопилот: в kRPC до 0.5 это метод engage(), в 0.6 свойство engaged."""
    if hasattr(ap, "engage"):
        ap.engage()
    else:
        ap.engaged = True


def ap_disengage(ap):
    if hasattr(ap, "disengage"):
        ap.disengage()
    else:
        ap.engaged = False


def ap_wait(ap, timeout=60.0):
    """Подождать, пока ракета довернётся до заданного направления."""
    if hasattr(ap, "wait"):
        ap.wait()
        return
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if ap.error < 2.0:
                return
        except Exception:
            pass
        time.sleep(0.2)


def main():
    p_path = sys.argv[1] if len(sys.argv) > 1 else "params.json"
    out_path = sys.argv[2] if len(sys.argv) > 2 else os.path.join("out", "ksp.csv")
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(p_path, encoding="utf-8") as f:
        p = json.load(f)
    ctl = p["control"]
    target = ctl["target_altitude"]
    heading = ctl["heading_deg"]

    conn = krpc.connect(name="TIROS-1: автопилот")
    sc = conn.space_center
    v = sc.active_vessel
    if v is None:
        sys.exit("Нет активного корабля. Поставь ракету на стартовый стол (в цехе кнопка «Запуск») "
                 "и запусти скрипт снова.")
    body = v.orbit.body
    mu = body.gravitational_parameter
    atm_h = body.atmosphere_depth

    surf = v.flight(body.reference_frame)          # скорости относительно поверхности
    att = v.flight(v.surface_reference_frame)      # тангаж и курс
    orbit = v.orbit

    s = {
        "ut": conn.add_stream(getattr, sc, "ut"),
        "h": conn.add_stream(getattr, surf, "mean_altitude"),
        "v_surf": conn.add_stream(getattr, surf, "speed"),
        "v_vert": conn.add_stream(getattr, surf, "vertical_speed"),
        "v_hor": conn.add_stream(getattr, surf, "horizontal_speed"),
        "drag": conn.add_stream(getattr, surf, "drag"),
        "q": conn.add_stream(getattr, surf, "dynamic_pressure"),
        "rho": conn.add_stream(getattr, surf, "atmosphere_density"),
        "p_air": conn.add_stream(getattr, surf, "static_pressure"),
        "pitch": conn.add_stream(getattr, att, "pitch"),
        "heading": conn.add_stream(getattr, att, "heading"),
        "v_orb": conn.add_stream(getattr, orbit, "speed"),
        "r": conn.add_stream(getattr, orbit, "radius"),
        "apo": conn.add_stream(getattr, orbit, "apoapsis_altitude"),
        "peri": conn.add_stream(getattr, orbit, "periapsis_altitude"),
        "inc": conn.add_stream(getattr, orbit, "inclination"),
        "t_apo": conn.add_stream(getattr, orbit, "time_to_apoapsis"),
        "sma": conn.add_stream(getattr, orbit, "semi_major_axis"),
        "m": conn.add_stream(getattr, v, "mass"),
        "thrust": conn.add_stream(getattr, v, "thrust"),
        "avail": conn.add_stream(getattr, v, "available_thrust"),
        "isp": conn.add_stream(getattr, v, "specific_impulse"),
    }

    cols = ["t", "h", "v_surf", "v_vert", "v_hor", "v_orb", "m", "thrust", "drag", "q",
            "pitch_deg", "pitch_cmd_deg", "heading_deg", "apo", "peri", "inc_deg",
            "rho", "p_air", "isp", "stage", "phase"]
    rows, events = [], []
    state = {"stage": 1, "phase": "ascent", "cmd": 90.0, "t0": None}

    def t_now():
        return s["ut"]() - state["t0"]

    def log():
        d = s["drag"]()
        rows.append([t_now(), s["h"](), s["v_surf"](), s["v_vert"](), s["v_hor"](), s["v_orb"](),
                     s["m"](), s["thrust"](), math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2), s["q"](),
                     s["pitch"](), state["cmd"], s["heading"](), s["apo"](), s["peri"](),
                     math.degrees(s["inc"]()), s["rho"](), s["p_air"](), s["isp"](),
                     state["stage"], state["phase"]])

    def event(text):
        events.append((t_now(), text))
        print(f"  t = {t_now():7.1f} с  {text}")

    def stage_if_empty():
        """Если двигатели текущей ступени выработали топливо - сброс и включение следующей."""
        if s["avail"]() > 1e-3:
            return True
        for _ in range(3):
            if v.control.current_stage <= 0:
                return False
            v.control.activate_next_stage()
            time.sleep(0.3)
            if s["avail"]() > 1e-3:
                state["stage"] += 1
                event(f"отделение ступени, работает ступень {state['stage']}")
                return True
        return False

    # ---------- старт ----------
    ap = v.auto_pilot
    ap.reference_frame = v.surface_reference_frame
    ap.target_pitch_and_heading(90.0, heading)
    ap.target_roll = float("nan")
    ap_engage(ap)
    v.control.sas = False
    v.control.rcs = False
    v.control.throttle = 1.0
    print("Старт через 3 с")
    time.sleep(3)
    state["t0"] = s["ut"]()
    v.control.activate_next_stage()
    event("старт")

    # ---------- 1-2. выведение до апоцентра target ----------
    while s["apo"]() < target:
        h = s["h"]()
        state["cmd"] = math.degrees(pitch_program(h, ctl))
        ap.target_pitch_and_heading(state["cmd"], heading)
        if not stage_if_empty():
            event("топливо кончилось до достижения апоцентра")
            break
        log()
        time.sleep(DT)
    v.control.throttle = 0.0
    event("отсечка: апоцентр достиг цели")

    # ---------- 3. пассивный полёт ----------
    state["phase"] = "coast"
    ap.reference_frame = v.orbital_reference_frame
    ap.target_direction = (0.0, 1.0, 0.0)   # по орбитальной скорости, в апоцентре она горизонтальна
    state["cmd"] = float("nan")

    def burn_time():
        r_a = s["apo"]() + body.equatorial_radius
        v_a = math.sqrt(mu * (2.0 / r_a - 1.0 / s["sma"]()))
        dv = math.sqrt(mu / r_a) - v_a
        isp = v.vacuum_specific_impulse
        ve = isp * 9.80665
        F = s["avail"]()
        if F <= 0 or ve <= 0:
            return 0.0
        return s["m"]() * ve / F * (1.0 - math.exp(-dv / ve))

    # выходим из атмосферы с записью телеметрии
    while s["h"]() < atm_h:
        log()
        time.sleep(DT)

    # если ступень пустая, включаем следующую заранее, чтобы знать её тягу
    if s["avail"]() <= 1e-3:
        stage_if_empty()
    t_burn = burn_time()
    lead = t_burn / 2.0 if ctl.get("circ_lead", False) else 0.0
    start_ut = s["ut"]() + s["t_apo"]() - lead
    event(f"доразгон займёт около {t_burn:.1f} с, включение за {lead:.1f} с до апоцентра")

    ap_wait(ap)
    if start_ut - s["ut"]() > 30:
        sc.warp_to(start_ut - 20)
        ap_engage(ap)
    while s["ut"]() < start_ut:
        log()
        time.sleep(DT)

    # ---------- 4. доразгон ----------
    state["phase"] = "circ"
    event("включение доразгона")
    v.control.throttle = 1.0
    while s["v_orb"]() ** 2 < mu / s["r"]():
        if not stage_if_empty():
            event("топливо кончилось при доразгоне")
            break
        log()
        time.sleep(DT)
    v.control.throttle = 0.0
    event("конец доразгона")

    state["phase"] = "coast"
    t_end = s["ut"]() + 10
    while s["ut"]() < t_end:
        log()
        time.sleep(DT)
    ap_disengage(ap)

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)
    with open(os.path.splitext(out_path)[0] + "_events.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["t", "event"])
        w.writerows(events)

    print(f"Орбита: {s['apo']() / 1000:.1f} x {s['peri']() / 1000:.1f} км, "
          f"наклонение {math.degrees(s['inc']()):.2f} град")
    print(f"Телеметрия: {out_path} ({len(rows)} строк)")


if __name__ == "__main__":
    main()
