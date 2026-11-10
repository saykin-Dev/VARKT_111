"""Загрузка параметров из JSON. Все числа модели берутся только отсюда."""
import json
import math


def load_params(path):
    with open(path, encoding="utf-8") as f:
        p = json.load(f)
    # угловая скорость вращения планеты, рад/с
    p["body"]["omega"] = 2.0 * math.pi / p["body"]["rotation_period"]
    return p


def start_mass(p):
    """Стартовая масса: все ступени целиком плюс полезная нагрузка."""
    r = p["rocket"]
    return r["payload_mass"] + sum(s["fuel_mass"] + s["dry_mass"] for s in r["stages"])
