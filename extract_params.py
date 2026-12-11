"""Снятие параметров из KSP через kRPC и запись в params.json.

Запуск (ракета стоит на стартовом столе, сервер kRPC включён):
    python extract_params.py [params.json]

Что делает:
- читает константы Кербина (радиус, mu, период вращения, высота атмосферы);
- снимает таблицу давления и плотности воздуха от 0 до 70 км с шагом 250 м;
- делит ракету на ступени по тому, в каком стейдже отделяется каждая деталь,
  и для каждой ступени считает массу топлива, сухую массу, тягу и удельные импульсы;
- обновляет в params.json разделы body, atmosphere и rocket.
  Раздел control (программа тангажа) и solver не трогает.
"""
import json
import math
import os
import sys

import krpc

G0 = 9.80665


def load(path):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "params.json"
    p = load(path)

    conn = krpc.connect(name="TIROS-1: снятие параметров")
    sc = conn.space_center
    v = sc.active_vessel
    if v is None:
        sys.exit("Нет активного корабля. Поставь ракету на стартовый стол (в цехе кнопка «Запуск») "
                 "и запусти скрипт снова.")
    body = v.orbit.body
    print(f"Корабль: {v.name}, тело: {body.name}")

    # ---------- константы планеты ----------
    atm_h = body.atmosphere_depth
    p0 = body.pressure_at(0.0)
    rho0 = body.density_at(0.0)
    # шкала высот по двум точкам таблицы: p(h) = p0 * exp(-h/H)
    h_ref = 5000.0
    H = h_ref / math.log(p0 / body.pressure_at(h_ref))
    p["body"] = {
        "radius": body.equatorial_radius,
        "mu": body.gravitational_parameter,
        "rotation_period": body.rotational_period,
        "atmosphere_height": atm_h,
        "p0": p0,
        "rho0": rho0,
        "scale_height": H,
        "g0": G0,
    }

    # ---------- таблица атмосферы ----------
    hs, ps, rhos = [], [], []
    h = 0.0
    while h <= atm_h:
        hs.append(h)
        ps.append(body.pressure_at(h))
        rhos.append(body.density_at(h))
        h += 250.0
    atm = p.get("atmosphere", {})
    atm["mode"] = "table"
    atm["table"] = {"h": hs, "p": ps, "rho": rhos}
    p["atmosphere"] = atm

    # ---------- ступени ----------
    groups = {}
    for part in v.parts.all:
        groups.setdefault(part.decouple_stage, []).append(part)

    old_stages = p.get("rocket", {}).get("stages", [])
    stages = []
    keys = sorted((k for k in groups if k >= 0), reverse=True)   # первая ступень отделяется последней по номеру
    for i, k in enumerate(keys):
        parts = groups[k]
        engines = [pt.engine for pt in parts if pt.engine is not None]
        if not engines:
            print(f"  предупреждение: в группе стейджа {k} нет двигателя, её масса добавлена к сухой массе следующей ступени")
            continue
        dry = sum(pt.dry_mass for pt in parts)
        wet = sum(pt.mass for pt in parts)
        thrust_vac = sum(e.max_vacuum_thrust for e in engines)
        # удельный импульс нескольких двигателей: тяга, делённая на суммарный расход
        flow_vac = sum(e.max_vacuum_thrust / (e.vacuum_specific_impulse * G0) for e in engines)
        isp_vac = thrust_vac / (flow_vac * G0)
        thrust_asl = sum(e.max_vacuum_thrust * e.kerbin_sea_level_specific_impulse / e.vacuum_specific_impulse
                         for e in engines)
        isp_asl = thrust_asl / (flow_vac * G0)
        cds = old_stages[i]["cds"] if i < len(old_stages) and "cds" in old_stages[i] else 0.4
        stages.append({
            "name": f"{i + 1} ({engines[0].part.title})",
            "fuel_mass": wet - dry,
            "dry_mass": dry,
            "thrust_vac": thrust_vac,
            "isp_vac": isp_vac,
            "isp_asl": isp_asl,
            "cds": cds,
        })

    # последняя ступень никогда не отделяется (decouple_stage = -1) и лежит в одной группе со спутником:
    # двигатели и баки с топливом относим к ступени, остальное к полезной нагрузке
    never = groups.get(-1, [])
    last = [pt for pt in never if pt.engine is not None or pt.mass - pt.dry_mass > 1e-6]
    engines = [pt.engine for pt in last if pt.engine is not None]
    if engines:
        thrust_vac = sum(e.max_vacuum_thrust for e in engines)
        flow_vac = sum(e.max_vacuum_thrust / (e.vacuum_specific_impulse * G0) for e in engines)
        thrust_asl = sum(e.max_vacuum_thrust * e.kerbin_sea_level_specific_impulse / e.vacuum_specific_impulse
                         for e in engines)
        i = len(stages)
        cds = old_stages[i]["cds"] if i < len(old_stages) and "cds" in old_stages[i] else 0.2
        stages.append({
            "name": f"{i + 1} ({engines[0].part.title})",
            "fuel_mass": sum(pt.mass - pt.dry_mass for pt in last),
            "dry_mass": sum(pt.dry_mass for pt in last),
            "thrust_vac": thrust_vac,
            "isp_vac": thrust_vac / (flow_vac * G0),
            "isp_asl": thrust_asl / (flow_vac * G0),
            "cds": cds,
        })
    else:
        last = []
    payload = sum(pt.mass for pt in never if pt not in last)
    rocket = p.get("rocket", {})
    rocket["payload_mass"] = payload
    rocket["start_altitude"] = v.flight().mean_altitude
    rocket["stages"] = stages
    p["rocket"] = rocket

    p.setdefault("control", {
        "target_altitude": 100000.0, "heading_deg": 38.0, "turn_start_alt": 1000.0,
        "turn_end_alt": 45000.0, "turn_shape": 0.5, "circ_lead": True,
    })
    p.setdefault("solver", {"rtol": 1e-8, "atol": 1e-6, "dt_out": 0.5})

    with open(path, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=2)

    # ---------- отчёт и проверка ----------
    total = payload + sum(s["fuel_mass"] + s["dry_mass"] for s in stages)
    print(f"Радиус {p['body']['radius']:.0f} м, mu {p['body']['mu']:.4e}, "
          f"период вращения {p['body']['rotation_period']:.3f} с")
    print(f"Атмосфера: {atm_h:.0f} м, p0 = {p0:.0f} Па, rho0 = {rho0:.4f} кг/м3, шкала высот {H:.0f} м")
    for s in stages:
        print(f"  ступень {s['name']}: топливо {s['fuel_mass']:.0f} кг, сухая {s['dry_mass']:.0f} кг, "
              f"тяга {s['thrust_vac'] / 1000:.1f} кН, Isp {s['isp_asl']:.0f}/{s['isp_vac']:.0f} с")
    print(f"Полезная нагрузка {payload:.0f} кг")
    print(f"Масса по ступеням {total:.0f} кг, масса в игре {v.mass:.0f} кг "
          f"({'сходится' if abs(total - v.mass) < 1 else 'НЕ СХОДИТСЯ, проверь стейджинг'})")
    print(f"Записано в {path}")


if __name__ == "__main__":
    main()
