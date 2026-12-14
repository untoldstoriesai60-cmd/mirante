"""Prévia em cor natural do Sentinel-2. Lê somente blocos necessários do GeoTIFF de cor (TCI)."""

import base64
import hashlib
import io
import re
import time

import httpx
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.io import MemoryFile
from rasterio.transform import from_bounds
from rasterio.warp import reproject, transform_bounds
from rasterio.windows import from_bounds as source_window
from shapely.geometry import shape

BLOCK = 256 * 1024
SIZE = 512


class _Ranges:
    """Cache por requisição, compartilhado pelos leitores do GDAL. Sem redirects ou download integral."""

    def __init__(self, url: str, client: httpx.Client):
        if not re.fullmatch(r"https://data\.inpe\.br/bdc/data/S2_L2A/[\w/-]+_TCI_[\w-]+\.tif", url):
            raise ValueError("TCI fora do catálogo.")
        self.client = client
        self.url = url
        self.blocks: dict[int, bytes] = {}
        self.length = 0
        self.failed = False
        self.deadline = time.monotonic() + 24
        self.get(0)

    def get(self, index: int) -> bytes:
        if index not in self.blocks:
            if len(self.blocks) >= 48 or time.monotonic() > self.deadline:
                raise ValueError("Limite de leitura do TCI.")
            start = index * BLOCK
            end = min(start + BLOCK, self.length or BLOCK) - 1
            headers = {"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"}
            with self.client.stream("GET", self.url, headers=headers, follow_redirects=False, timeout=8) as r:
                m = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", r.headers.get("content-range", ""))
                if r.status_code != 206 or not m:
                    raise ValueError("Intervalo de dados indisponível.")
                first, last, length = map(int, m.groups())
                if (length > 512 * 1024**2 or (self.length and self.length != length)
                        or first != start or last != min(length - 1, end) or last < first):
                    raise ValueError("Intervalo de dados inválido.")
                value = bytearray()
                for chunk in r.iter_bytes(65536):
                    value.extend(chunk)
                    if len(value) > BLOCK:
                        raise ValueError("Resposta maior que o intervalo.")
                if len(value) != last - first + 1:
                    raise ValueError("Intervalo incompleto.")
                self.length = length
                self.blocks[index] = bytes(value)
        return self.blocks[index]

    def open(self, path, mode="rb"):
        if not str(path).endswith("scene.tif"):
            raise FileNotFoundError(path)
        return _Reader(self)


class _Reader(io.RawIOBase):
    def __init__(self, source):
        self.source = source
        self.pos = 0

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = [0, self.pos, self.source.length][whence] + offset
        return self.pos

    def read(self, size=-1):
        if self.pos < 0 or size < 0 or size > 12 * 1024**2:
            raise ValueError("Leitura fora dos limites.")
        end = min(self.source.length, self.pos + size)
        data = bytearray()
        while self.pos < end:
            index, skip = divmod(self.pos, BLOCK)
            try:
                piece = self.source.get(index)[skip:skip + end - self.pos]
            except Exception:
                # O GDAL pode capturar erros do leitor e ainda assim retornar um bloco vazio.
                self.source.failed = True
                raise
            if not piece:
                raise ValueError("Leitura incompleta.")
            self.pos += len(piece)
            data.extend(piece)
        return bytes(data)


def preview(asset: dict, area: dict, client: httpx.Client) -> dict:
    ranges = _Ranges(asset["href"], client)
    bounds = shape(area).bounds
    grid = from_bounds(*bounds, SIZE, SIZE)
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), rasterio.open(
            "scene.tif", driver="GTiff", opener=ranges.open) as src:
        if src.dtypes != ("uint8",) * 3 or not src.crs or max(src.shape) > 10980:
            raise ValueError("TCI incompatível.")
        w = source_window(*transform_bounds("EPSG:4326", src.crs, *bounds), transform=src.transform)
        w = w.intersection(rasterio.windows.Window(0, 0, src.width, src.height))
        h, width = max(1, min(SIZE, round(w.height))), max(1, min(SIZE, round(w.width)))
        original = src.read(window=w, out_shape=(3, h, width), resampling=Resampling.bilinear)
        if ranges.failed:
            raise ValueError("Leitura incompleta.")
        transform = src.window_transform(w) @ rasterio.Affine.scale(w.width / width, w.height / h)
        rgba = np.zeros((4, SIZE, SIZE), dtype="uint8")
        reproject(original, rgba[:3], src_transform=transform, src_crs=src.crs,
                  dst_transform=grid, dst_crs="EPSG:4326", resampling=Resampling.bilinear)
    inside = geometry_mask([area], out_shape=(SIZE, SIZE), transform=grid, invert=True)
    rgba[:3, ~inside] = 0
    rgba[3] = np.any(rgba[:3], axis=0) * 255
    if not rgba[3].any():
        raise ValueError("Sem cor natural neste recorte.")
    with MemoryFile() as mem:
        with mem.open(driver="PNG", width=SIZE, height=SIZE, count=4, dtype="uint8", transform=grid) as dst:
            dst.write(rgba)
        data = mem.read()
    return {"png": base64.b64encode(data).decode("ascii"), "sha256": hashlib.sha256(data).hexdigest()}
