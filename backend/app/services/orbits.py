"""Satélites: propagação SGP4 a partir dos elementos GP (CelesTrak), traço no solo, faixa imageada e passagens.

Os elementos ficam em Track.static["omm"]. A posição é calculada na hora: não há trilha gravada para satélites.
Conversão TEME → terrestre pela rotação do tempo sideral (GMST), sem movimento do polo: erro de poucos km,
adequado para planejamento de imagem e visualização.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from typing import Any

from sgp4 import omm
from sgp4.api import Satrec, jday

from . import geo

WGS84_A, WGS84_F = 6378.137, 1 / 298.257223563

# Satélites de interesse para o Brasil, com largura aproximada da faixa imageada (km) e resolução espacial
# aproximada (m) do sensor principal. "termico" marca sensores com bandas que detectam focos de calor à noite.
CATALOG: dict[int, dict[str, Any]] = {
    47699: {"nome": "Amazonia-1", "operador": "INPE", "sensor": "WFI", "faixa_km": 850, "tipo": "optico", "resolucao_m": 64},
    44883: {"nome": "CBERS-4A", "operador": "INPE/CAST", "sensor": "WFI", "faixa_km": 684, "tipo": "optico", "resolucao_m": 55},
    40336: {"nome": "CBERS-4", "operador": "INPE/CAST", "sensor": "WFI", "faixa_km": 866, "tipo": "optico", "resolucao_m": 64},
    42692: {"nome": "SGDC-1", "operador": "Telebras/Defesa", "sensor": "comunicações", "faixa_km": 0,
            "tipo": "geoestacionario"},
    39084: {"nome": "Landsat 8", "operador": "USGS/NASA", "sensor": "OLI", "faixa_km": 185, "tipo": "optico", "resolucao_m": 30},
    49260: {"nome": "Landsat 9", "operador": "USGS/NASA", "sensor": "OLI-2", "faixa_km": 185, "tipo": "optico", "resolucao_m": 30},
    40697: {"nome": "Sentinel-2A", "operador": "ESA", "sensor": "MSI", "faixa_km": 290, "tipo": "optico", "resolucao_m": 10},
    42063: {"nome": "Sentinel-2B", "operador": "ESA", "sensor": "MSI", "faixa_km": 290, "tipo": "optico", "resolucao_m": 10},
    39634: {"nome": "Sentinel-1A", "operador": "ESA", "sensor": "C-SAR (IW)", "faixa_km": 250, "tipo": "radar", "resolucao_m": 20},
    25994: {"nome": "Terra", "operador": "NASA", "sensor": "MODIS", "faixa_km": 2330, "tipo": "optico", "resolucao_m": 250,
            "termico": True},
    27424: {"nome": "Aqua", "operador": "NASA", "sensor": "MODIS", "faixa_km": 2330, "tipo": "optico", "resolucao_m": 250,
            "termico": True},
    37849: {"nome": "Suomi NPP", "operador": "NASA/NOAA", "sensor": "VIIRS", "faixa_km": 3060, "tipo": "optico", "resolucao_m": 375,
            "termico": True},
    43013: {"nome": "NOAA-20", "operador": "NOAA", "sensor": "VIIRS", "faixa_km": 3060, "tipo": "optico", "resolucao_m": 375,
            "termico": True},
    25544: {"nome": "ISS", "operador": "Internacional", "sensor": "—", "faixa_km": 0, "tipo": "tripulado"},
}


# Perfis por nome do objeto no catálogo NORAD, para satélites pedidos por nome (ex.: SENTINEL-2C).
PROFILES: list[tuple[str, dict[str, Any]]] = [
    ("SENTINEL-1B", {"operador": "ESA", "sensor": "C-SAR (fora de operação)", "faixa_km": 0, "tipo": "inativo"}),
    ("SENTINEL-1", {"operador": "ESA", "sensor": "C-SAR (IW)", "faixa_km": 250, "tipo": "radar", "resolucao_m": 20}),
    ("SENTINEL-2", {"operador": "ESA", "sensor": "MSI", "faixa_km": 290, "tipo": "optico", "resolucao_m": 10}),
    ("LANDSAT", {"operador": "USGS/NASA", "sensor": "OLI", "faixa_km": 185, "tipo": "optico", "resolucao_m": 30}),
    ("CBERS", {"operador": "INPE/CAST", "sensor": "WFI", "faixa_km": 684, "tipo": "optico", "resolucao_m": 55}),
    ("AMAZONIA", {"operador": "INPE", "sensor": "WFI", "faixa_km": 850, "tipo": "optico", "resolucao_m": 64}),
    ("NOAA 2", {"operador": "NOAA", "sensor": "VIIRS", "faixa_km": 3060, "tipo": "optico", "resolucao_m": 375,
                "termico": True}),
]


def describe(norad: int, object_name: str) -> dict[str, Any]:
    """Ficha do satélite: catálogo conhecido, perfil pelo nome ou, sem perfil, só o nome."""
    if norad in CATALOG:
        return CATALOG[norad]
    name = object_name.upper()
    for prefix, profile in PROFILES:
        if name.startswith(prefix):
            return {"nome": object_name, **profile}
    return {"nome": object_name or str(norad), "faixa_km": 0, "tipo": "outro"}


def satrec(omm_fields: dict[str, Any]) -> Satrec:
    sat = Satrec()
    omm.initialize(sat, {k: str(v) for k, v in omm_fields.items()})
    return sat


def _jd(t: datetime) -> tuple[float, float]:
    t = t.astimezone(UTC)
    return jday(t.year, t.month, t.day, t.hour, t.minute, t.second + t.microsecond / 1e6)


def gmst(jd: float, fr: float) -> float:
    """Tempo sideral médio de Greenwich (rad), IAU 1982."""
    tut1 = (jd - 2451545.0 + fr) / 36525.0
    sec = (67310.54841 + (876600.0 * 3600 + 8640184.812866) * tut1 + 0.093104 * tut1 ** 2
           - 6.2e-6 * tut1 ** 3)
    return math.radians((sec % 86400) / 240.0) % (2 * math.pi)


def geodetic(x: float, y: float, z: float) -> tuple[float, float, float]:
    lon = math.atan2(y, x)
    p = math.hypot(x, y)
    e2 = WGS84_F * (2 - WGS84_F)
    lat = math.atan2(z, p * (1 - e2))
    for _ in range(5):
        n = WGS84_A / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        h = p / math.cos(lat) - n
        lat = math.atan2(z, p * (1 - e2 * n / (n + h)))
    n = WGS84_A / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    h = p / math.cos(lat) - n
    return math.degrees(lat), (math.degrees(lon) + 540) % 360 - 180, h


def position(sat: Satrec, t: datetime) -> dict[str, float] | None:
    jd, fr = _jd(t)
    err, r, v = sat.sgp4(jd, fr)
    if err != 0:
        return None
    th = gmst(jd, fr)
    x = r[0] * math.cos(th) + r[1] * math.sin(th)
    y = -r[0] * math.sin(th) + r[1] * math.cos(th)
    lat, lon, alt = geodetic(x, y, r[2])
    speed = math.sqrt(sum(c * c for c in v))
    return {"lat": lat, "lon": lon, "alt_km": alt, "vel_kms": speed}


def horizon_radius_km(alt_km: float, min_elevation_deg: float = 0.0) -> float:
    """Raio no solo da área que enxerga o satélite acima da elevação mínima."""
    R = geo.R
    el = math.radians(min_elevation_deg)
    lam = math.acos(R / (R + alt_km) * math.cos(el)) - el
    return R * lam


def ground_track(sat: Satrec, start: datetime, minutes: int = 95, step_s: int = 30) -> list[list[float]]:
    out = []
    for i in range(0, minutes * 60 + 1, step_s):
        p = position(sat, start + timedelta(seconds=i))
        if p:
            out.append([round(p["lon"], 4), round(p["lat"], 4), round(p["alt_km"] * 1000)])
    return out


def sun_elevation(lat: float, lon: float, t: datetime) -> float:
    """Elevação do Sol em graus (algoritmo simplificado da NOAA, erro < 1°)."""
    t = t.astimezone(UTC)
    doy = t.timetuple().tm_yday
    hour = t.hour + t.minute / 60 + t.second / 3600
    g = 2 * math.pi / 365 * (doy - 1 + (hour - 12) / 24)
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g)
                    - 0.040849 * math.sin(2 * g))
    tst = hour * 60 + eqt + 4 * lon
    ha = math.radians(tst / 4 - 180)
    la = math.radians(lat)
    cos_zen = math.sin(la) * math.sin(decl) + math.cos(la) * math.cos(decl) * math.cos(ha)
    return 90 - math.degrees(math.acos(max(-1.0, min(1.0, cos_zen))))


def passes(sat: Satrec, info: dict[str, Any], target: tuple[float, float], start: datetime, hours: int = 48,
           step_s: int = 20, target_radius_km: float = 0.0) -> list[dict[str, Any]]:
    """Janelas em que o alvo cai dentro da faixa imageada (ou do horizonte, para satélites sem sensor)."""
    swath = float(info.get("faixa_km") or 0)
    out, current = [], None
    t = start
    end = start + timedelta(hours=hours)
    while t <= end:
        p = position(sat, t)
        if p:
            d = geo.haversine((p["lat"], p["lon"]), target)
            reach = swath / 2 if swath else horizon_radius_km(p["alt_km"], 10)
            if d <= reach + target_radius_km:
                if current is None:
                    current = {"inicio": t, "fim": t, "dist_min_km": d, "ponto": p, "momento": t}
                current["fim"] = t
                if d < current["dist_min_km"]:
                    current.update(dist_min_km=d, ponto=p, momento=t)
            elif current is not None:
                out.append(current)
                current = None
        t += timedelta(seconds=step_s)
    if current is not None:
        out.append(current)
    result = []
    for c in out:
        sun = sun_elevation(target[0], target[1], c["momento"])
        optical = info.get("tipo") == "optico"
        result.append({
            "inicio": c["inicio"].isoformat(), "fim": c["fim"].isoformat(), "melhor_momento": c["momento"].isoformat(),
            "distancia_nadir_km": round(c["dist_min_km"], 1), "altitude_km": round(c["ponto"]["alt_km"], 1),
            "elevacao_sol": round(sun, 1),
            "imagem_util": (sun > 10) if optical else True,
            "observacao": ("Passagem noturna: sensor óptico não forma imagem útil." if optical and sun <= 10
                           else "Radar imageia de dia, à noite e com nuvens." if info.get("tipo") == "radar" else ""),
        })
    return result


def footprint(p: dict[str, float], info: dict[str, Any]) -> dict[str, Any] | None:
    """Círculo de cobertura: faixa imageada para sensores ou horizonte de 10° para comunicação."""
    swath = float(info.get("faixa_km") or 0)
    radius = swath / 2 if swath else horizon_radius_km(p["alt_km"], 10)
    if radius <= 0:
        return None
    return geo.circle((p["lat"], p["lon"]), min(radius, 9000), 72)
