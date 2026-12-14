"""Triagem de cenas do INPE. O percentual do bloco não substitui a medição na área."""

from __future__ import annotations

import base64
import hashlib
import math
import re
from threading import BoundedSemaphore
from typing import Any

import httpx
import numpy as np
import rasterio
from fastapi import HTTPException
from rasterio.errors import RasterioError
from rasterio.io import MemoryFile
from rasterio.mask import mask
from rasterio.transform import from_bounds
from rasterio.warp import reproject, transform_geom
from shapely.errors import GEOSException
from shapely.geometry import MultiPolygon, mapping, shape

from ..config import get_settings
from . import scene_rgb

SENTINEL = "S2_L2A-1"
MAX_BYTES = 16 * 1024 * 1024
# Limita o consumo de memória por processo mesmo quando há vários analistas.
_slots = BoundedSemaphore(2)


def percent(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        n = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return n if 0 <= n <= 100 else None


def coverage(area: dict, footprint: dict | None) -> tuple[float | None, dict | None]:
    """Área da interseção, em projeção equivalente. Preserva furos e multipolígonos."""
    if not footprint:
        return None, None
    try:
        region, scene = shape(area), shape(footprint)
        for g in (region, scene):
            if g.geom_type not in ("Polygon", "MultiPolygon") or g.is_empty or not g.is_valid:
                return None, None
        if scene.covers(region):
            return 100.0, None
        part = region.intersection(scene)
        if part.area == 0:
            return 0.0, None
        if part.geom_type == "GeometryCollection":
            part = MultiPolygon([p for p in part.geoms if p.geom_type == "Polygon"])

        # Projeta depois de recortar para evitar discretizar a cena inteira.
        def size(g):
            return shape(transform_geom("EPSG:4326", "EPSG:6933", g.segmentize(0.02))).area

        ratio = size(part) / size(region)
        if not math.isfinite(ratio):
            return None, None
        return min(100.0, 100 * ratio), mapping(part)
    except (GEOSException, RasterioError, KeyError, TypeError, ValueError, AttributeError, ZeroDivisionError):
        return None, None


def classify(scene: dict, minimum: float, maximum: float) -> dict:
    """'util' indica somente que passou na triagem. O parecer é sempre humano."""
    coverage_pct = scene.get("cobertura")
    local = scene.get("scl")
    if coverage_pct is None:
        state, reason = "incerta", "Cobertura desconhecida"
    elif coverage_pct <= 0 or coverage_pct < minimum:
        state, reason = "parcial", "Cobertura insuficiente"
    elif scene["tipo"] == "radar":
        state, reason = "revisar", "Radar · conferir a imagem"
    elif local:
        if local["dados_pct"] < minimum:
            state, reason = "parcial", "Poucos dados no recorte"
        elif local["nuvens"] > maximum:
            state, reason = "nuvens", "Nuvens acima do limite no recorte"
        else:
            state, reason = "revisar", "Recorte dentro dos limites"
    elif scene.get("tem_scl"):
        state, reason = "incerta", "Falta medir as nuvens no recorte"
    elif scene["nuvens"] is None:
        state, reason = "incerta", "Nuvens desconhecidas"
    elif scene["nuvens"] > maximum:
        state, reason = "nuvens", "Nuvens acima do limite no bloco"
    else:
        state, reason = "revisar", "Triagem pelo bloco · conferir o recorte"
    return {**scene, "triagem": state, "motivo": reason, "util": state == "revisar"}


def _preview(image, transform, crs, area: dict) -> str:
    """PNG indexado para o retângulo WGS84 da área. As métricas usam a grade original."""
    size = 320
    pixels = np.zeros((size, size), dtype=np.uint8)
    grid = from_bounds(*shape(area).bounds, size, size)
    reproject(image, pixels, src_transform=transform, src_crs=crs, dst_transform=grid, dst_crs="EPSG:4326")
    # SCL de 0 (sem dados) a 11 (neve). Classe 0 transparente, incluindo os furos do polígono.
    colors = ["00000000", "6d7081", "55586f", "f0964a", "258a74", "a8b699",
              "175c9f", "756e81", "cedae6", "ffffff", "cedae6", "acebf8"]
    with MemoryFile() as png:
        with png.open(driver="PNG", width=size, height=size, count=1, dtype="uint8", transform=grid) as dst:
            dst.write(pixels, 1)
            dst.write_colormap(1, {i: tuple(bytes.fromhex(c)) for i, c in enumerate(colors)})
        return base64.b64encode(png.read()).decode("ascii")


def measure(content: bytes, area: dict) -> dict:
    """Sentinel-2 L2A. Classes SCL 8, 9 e 10 são nuvens e cirros. Classe 3 é sombra."""
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), MemoryFile(content) as mem, \
            mem.open(driver="GTiff") as ds:
        if (not ds.crs or ds.count != 1 or ds.dtypes[0] != "uint8"
                or ds.width > 5500 or ds.height > 5500 or ds.driver != "GTiff"):
            raise ValueError("Máscara incompatível.")
        # Mede a fração de pixels com dados em relação à área inteira, inclusive fora do bloco.
        region = transform_geom("EPSG:4326", ds.crs, shape(area).segmentize(0.002))
        image, transform = mask(ds, [region], indexes=1, crop=True, nodata=0)
        counts = np.bincount(image.ravel(), minlength=12)
        total = int(counts[1:].sum())
        if len(counts) > 12 or total == 0:
            raise ValueError("Sem classificação válida na área.")
        pixels_area = shape(region).area / abs(ds.transform.determinant)
        cloud = int(counts[8:11].sum())
        return {"previa_png": _preview(image, transform, ds.crs, area),
                "pixels": total, "pixels_nuvens": cloud, "nuvens": 100 * cloud / total,
                "sombra": 100 * int(counts[3]) / total, "dados_pct": min(100.0, 100 * total / pixels_area)}


def read_scl(asset: dict, area: dict, client: httpx.Client) -> dict:
    """Baixa só o GeoTIFF oficial, sem redirecionar, enviar geometria ou aceitar URL do navegador."""
    url = str(asset.get("href", ""))
    if not re.fullmatch(r"https://data\.inpe\.br/bdc/data/S2_L2A/[\w/-]+\.tif", url):
        raise ValueError("Endereço de máscara inválido.")
    with client.stream("GET", url, follow_redirects=False) as response:
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_bytes(65536):
            if len(data) + len(chunk) > MAX_BYTES:
                raise ValueError("Máscara grande demais.")
            data.extend(chunk)
    digest = hashlib.sha256(data).hexdigest()
    if asset.get("checksum:multihash") and asset["checksum:multihash"] != "1220" + digest:
        raise ValueError("Arquivo divergente.")
    return {**measure(bytes(data), area), "sha256": digest}


def supports_scl() -> bool:
    return get_settings().stac_url.rstrip("/") == "https://data.inpe.br/bdc/stac/v1"


def local_scene(item_id: str, area: dict, client: httpx.Client, with_rgb: bool = False) -> tuple[dict, dict]:
    base = get_settings().stac_url.rstrip("/")
    if not supports_scl():
        raise HTTPException(409, "A medição SCL só está disponível no catálogo oficial do INPE.")
    if not _slots.acquire(blocking=False):
        raise HTTPException(429, "Há medições em andamento. Tente novamente em instantes.")
    try:
        response = client.get(f"{base}/collections/{SENTINEL}/items/{item_id}")
        response.raise_for_status()
        item = response.json()
        if item["id"] != item_id or item["collection"] != SENTINEL:
            raise ValueError("Cena divergente.")
        scl = read_scl(item["assets"]["SCL"], area, client)
        if with_rgb:
            try:
                scl["rgb"] = scene_rgb.preview(item["assets"]["TCI"], area, client)
            except (httpx.HTTPError, RasterioError, GEOSException, KeyError, TypeError, ValueError, OSError):
                scl["rgb_error"] = "Cor natural indisponível. A classificação SCL continua disponível."
        return item, scl
    except (httpx.HTTPError, RasterioError, GEOSException, KeyError, AttributeError, TypeError, ValueError, ZeroDivisionError) as exc:
        raise HTTPException(502, "Não foi possível medir a máscara SCL. Confira a cobertura e tente novamente.") from exc
    finally:
        _slots.release()
