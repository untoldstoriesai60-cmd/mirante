"""Geometria esférica e plana sem dependências: distâncias, rumos, polígonos, buffers, geohash e simplificação.

Coordenadas em graus decimais (lat, lon). Distâncias em km. Suficiente para alertas, rotas e cruzamentos
espaciais na escala de um país; para cartografia oficial use PostGIS.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from typing import Any

R = 6371.0088  # raio médio da Terra (km)
BASE32 = "0123456789bcdefghjkmnpqrstuvwxyz"
Point = tuple[float, float]  # (lat, lon)


def haversine(a: Point, b: Point) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(min(1.0, math.sqrt(h)))


def bearing(a: Point, b: Point) -> float:
    la1, la2 = math.radians(a[0]), math.radians(b[0])
    dl = math.radians(b[1] - a[1])
    y = math.sin(dl) * math.cos(la2)
    x = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def destination(p: Point, bearing_deg: float, km: float) -> Point:
    la, lo, th, d = math.radians(p[0]), math.radians(p[1]), math.radians(bearing_deg), km / R
    la2 = math.asin(math.sin(la) * math.cos(d) + math.cos(la) * math.sin(d) * math.cos(th))
    lo2 = lo + math.atan2(math.sin(th) * math.sin(d) * math.cos(la), math.cos(d) - math.sin(la) * math.sin(la2))
    return math.degrees(la2), (math.degrees(lo2) + 540) % 360 - 180


def great_circle(a: Point, b: Point, step_km: float = 50) -> list[Point]:
    """Pontos intermediários do arco de círculo máximo entre a e b."""
    d = haversine(a, b)
    n = max(1, int(d // step_km))
    if d == 0:
        return [a, b]
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    delta = d / R
    out = []
    for i in range(n + 1):
        f = i / n
        A = math.sin((1 - f) * delta) / math.sin(delta)
        B = math.sin(f * delta) / math.sin(delta)
        x = A * math.cos(la1) * math.cos(lo1) + B * math.cos(la2) * math.cos(lo2)
        y = A * math.cos(la1) * math.sin(lo1) + B * math.cos(la2) * math.sin(lo2)
        z = A * math.sin(la1) + B * math.sin(la2)
        out.append((math.degrees(math.atan2(z, math.hypot(x, y))), math.degrees(math.atan2(y, x))))
    return out


def interpolate(a: Point, b: Point, f: float) -> Point:
    d = haversine(a, b)
    return a if d == 0 else destination(a, bearing(a, b), d * f)


def cross_track(p: Point, a: Point, b: Point) -> float:
    """Distância (km) do ponto p ao segmento a–b, considerando as pontas."""
    d13 = haversine(a, p) / R
    if haversine(a, b) == 0:
        return d13 * R
    th13, th12 = math.radians(bearing(a, p)), math.radians(bearing(a, b))
    xt = math.asin(math.sin(d13) * math.sin(th13 - th12))
    along = math.acos(max(-1.0, min(1.0, math.cos(d13) / max(math.cos(xt), 1e-12))))
    if math.cos(th13 - th12) < 0:
        return haversine(a, p)
    if along * R > haversine(a, b):
        return haversine(b, p)
    return abs(xt) * R


def distance_to_line(p: Point, line: Sequence[Point]) -> float:
    if len(line) == 1:
        return haversine(p, line[0])
    return min(cross_track(p, line[i], line[i + 1]) for i in range(len(line) - 1))


# --------------------------------------------------------------------------- GeoJSON
def rings(geometry: dict[str, Any]) -> list[list[list[list[float]]]]:
    """Lista de polígonos; cada polígono é uma lista de anéis [lon, lat] (o primeiro é o externo)."""
    t, c = geometry.get("type"), geometry.get("coordinates")
    if t == "Polygon":
        return [c]
    if t == "MultiPolygon":
        return list(c)
    if t == "Feature":
        return rings(geometry["geometry"])
    if t == "FeatureCollection":
        return [p for f in geometry["features"] for p in rings(f["geometry"])]
    raise ValueError("Use Polygon ou MultiPolygon")


def bbox(geometry: dict[str, Any]) -> list[float]:
    """[min_lon, min_lat, max_lon, max_lat]"""
    xs, ys = [], []
    t = geometry.get("type")
    if t == "Point":
        x, y = geometry["coordinates"][:2]
        return [x, y, x, y]
    if t == "LineString":
        pts = geometry["coordinates"]
    else:
        pts = [pt for poly in rings(geometry) for ring in poly for pt in ring]
    for x, y, *_ in pts:
        xs.append(x)
        ys.append(y)
    return [min(xs), min(ys), max(xs), max(ys)]


def _in_ring(lon: float, lat: float, ring: Sequence[Sequence[float]]) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-15) + xi:
            inside = not inside
        j = i
    return inside


def contains(geometry: dict[str, Any], lat: float, lon: float, box: Sequence[float] | None = None) -> bool:
    box = box or bbox(geometry)
    if not (box[0] <= lon <= box[2] and box[1] <= lat <= box[3]):
        return False
    for poly in rings(geometry):
        if _in_ring(lon, lat, poly[0]) and not any(_in_ring(lon, lat, hole) for hole in poly[1:]):
            return True
    return False


def centroid(geometry: dict[str, Any]) -> Point:
    """Centroide de área do maior polígono (suficiente para posicionar rótulos e entidades)."""
    best, best_area = None, -1.0
    for poly in rings(geometry):
        ring = poly[0]
        a = cx = cy = 0.0
        for i in range(len(ring) - 1):
            x0, y0, x1, y1 = ring[i][0], ring[i][1], ring[i + 1][0], ring[i + 1][1]
            cross = x0 * y1 - x1 * y0
            a += cross
            cx += (x0 + x1) * cross
            cy += (y0 + y1) * cross
        if abs(a) > best_area and a != 0:
            best_area, best = abs(a), (cy / (3 * a), cx / (3 * a))
    if best is None:
        b = bbox(geometry)
        return (b[1] + b[3]) / 2, (b[0] + b[2]) / 2
    return best


def area_km2(geometry: dict[str, Any]) -> float:
    """Área aproximada por projeção equiretangular local (erro < 1% para áreas de até ~500 km)."""
    total = 0.0
    for poly in rings(geometry):
        for k, ring in enumerate(poly):
            lat0 = math.radians(sum(p[1] for p in ring) / len(ring))
            pts = [(math.radians(p[0]) * R * math.cos(lat0), math.radians(p[1]) * R) for p in ring]
            a = abs(sum(pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1] for i in range(len(pts) - 1))) / 2
            total += a if k == 0 else -a
    return total


def circle(center: Point, km: float, n: int = 48) -> dict[str, Any]:
    ring = [list(reversed(destination(center, 360 * i / n, km))) for i in range(n)]
    return {"type": "Polygon", "coordinates": [[*ring, ring[0]]]}


def corridor(line: Sequence[Point], km: float) -> dict[str, Any]:
    """Polígono aproximado do corredor de largura 2·km ao redor da linha (para exibição)."""
    left, right = [], []
    for i, p in enumerate(line):
        a, b = line[max(0, i - 1)], line[min(len(line) - 1, i + 1)]
        brg = bearing(a, b) if a != b else 0.0
        left.append(list(reversed(destination(p, brg - 90, km))))
        right.append(list(reversed(destination(p, brg + 90, km))))
    ring = left + right[::-1]
    return {"type": "Polygon", "coordinates": [[*ring, ring[0]]]}


def polygons_intersect(g1: dict[str, Any], g2: dict[str, Any]) -> bool:
    """Teste aproximado: caixas se sobrepõem e algum vértice de um está dentro do outro."""
    b1, b2 = bbox(g1), bbox(g2)
    if b1[2] < b2[0] or b2[2] < b1[0] or b1[3] < b2[1] or b2[3] < b1[1]:
        return False
    for ga, gb, bb in ((g1, g2, b2), (g2, g1, b1)):
        for poly in rings(ga):
            if any(contains(gb, y, x, bb) for x, y, *_ in poly[0]):
                return True
    c = centroid(g1)
    return contains(g2, c[0], c[1], b2)


# --------------------------------------------------------------------------- geohash e simplificação
def geohash(lat: float, lon: float, precision: int = 7) -> str:
    lat_r, lon_r = [-90.0, 90.0], [-180.0, 180.0]
    out, bits, ch, even = [], 0, 0, True
    while len(out) < precision:
        rng, val = (lon_r, lon) if even else (lat_r, lat)
        mid = (rng[0] + rng[1]) / 2
        if val >= mid:
            ch |= 1 << (4 - bits)
            rng[0] = mid
        else:
            rng[1] = mid
        even = not even
        bits += 1
        if bits == 5:
            out.append(BASE32[ch])
            bits, ch = 0, 0
    return "".join(out)


def simplify(points: Sequence[Point], tolerance_km: float) -> list[Point]:
    """Douglas–Peucker sobre a distância ao segmento."""
    if len(points) < 3:
        return list(points)
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        s, e = stack.pop()
        best, idx = 0.0, -1
        for i in range(s + 1, e):
            d = cross_track(points[i], points[s], points[e])
            if d > best:
                best, idx = d, i
        if idx >= 0 and best > tolerance_km:
            keep[idx] = True
            stack += [(s, idx), (idx, e)]
    return [p for p, k in zip(points, keep, strict=True) if k]


def validate_polygon(geometry: dict[str, Any], max_vertices: int = 20000) -> dict[str, Any]:
    if geometry.get("type") == "Feature":
        geometry = geometry["geometry"]
    if geometry.get("type") not in {"Polygon", "MultiPolygon"}:
        raise ValueError("A geometria deve ser Polygon ou MultiPolygon (GeoJSON).")
    count = 0
    for poly in rings(geometry):
        for ring in poly:
            if len(ring) < 4 or ring[0][:2] != ring[-1][:2]:
                raise ValueError("Cada anel precisa de 4 pontos ou mais e deve ser fechado.")
            for x, y, *_ in ring:
                if not (-180 <= x <= 180 and -90 <= y <= 90):
                    raise ValueError("Coordenadas fora dos limites (use [lon, lat]).")
            count += len(ring)
    if count > max_vertices:
        raise ValueError(f"Polígono com mais de {max_vertices} vértices. Simplifique antes de enviar.")
    return geometry


def points_in(geometry: dict[str, Any], items: Iterable[Any], key=lambda i: (i.lat, i.lon)) -> list[Any]:
    box = bbox(geometry)
    out = []
    for item in items:
        lat, lon = key(item)
        if lat is not None and lon is not None and contains(geometry, lat, lon, box):
            out.append(item)
    return out


def simplify_geometry(geometry: dict[str, Any], tolerance_km: float) -> dict[str, Any]:
    """Simplifica cada anel de um Polygon/MultiPolygon mantendo anéis válidos (≥ 4 pontos e fechados)."""
    polys = []
    for poly in rings(geometry):
        out = []
        for ring in poly:
            pts = simplify([(p[1], p[0]) for p in ring], tolerance_km)
            if len(pts) < 4:
                pts = [(p[1], p[0]) for p in ring] if len(ring) < 8 else \
                    [(p[1], p[0]) for p in ring[:: max(1, len(ring) // 4)]][:4]
            coords = [[round(lon, 5), round(lat, 5)] for lat, lon in pts]
            if coords[0] != coords[-1]:
                coords.append(coords[0])
            if len(coords) >= 4:
                out.append(coords)
        if out:
            polys.append(out)
    if len(polys) == 1:
        return {"type": "Polygon", "coordinates": polys[0]}
    return {"type": "MultiPolygon", "coordinates": polys}
