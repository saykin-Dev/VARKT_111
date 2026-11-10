"""Атмосфера: плотность rho(h) и давление p(h). Раздел 4.3 описания модели."""
import math
import numpy as np


def pressure(h, p):
    """Давление на высоте h, Па."""
    body = p["body"]
    if h >= body["atmosphere_height"]:
        return 0.0
    h = max(h, 0.0)
    if p["atmosphere"]["mode"] == "table":
        t = p["atmosphere"]["table"]
        return float(np.interp(h, t["h"], t["p"]))
    return body["p0"] * math.exp(-h / body["scale_height"])


def density(h, p):
    """Плотность на высоте h, кг/м^3."""
    body = p["body"]
    if h >= body["atmosphere_height"]:
        return 0.0
    h = max(h, 0.0)
    if p["atmosphere"]["mode"] == "table":
        t = p["atmosphere"]["table"]
        return float(np.interp(h, t["h"], t["rho"]))
    return body["rho0"] * math.exp(-h / body["scale_height"])
