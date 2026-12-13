"""Pedidos de observação: uma pergunta sobre uma área vira um plano de passagens e uma lista de cenas entregues.

Segue a ideia descrita pela Palantir para o MetaConstellation (a pessoa pergunta sobre um lugar e o sistema escolhe a
combinação de sensores), mas só com o que é público: o Mirante não comanda satélites. Ele calcula quando cada
satélite de observação da Terra passa sobre a área, descarta passagens que não respondem à pergunta (óptico à noite,
por exemplo), mostra o que já existe de evidência no banco e procura as cenas que os catálogos STAC do INPE
publicaram depois do pedido.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import User
from ..config import get_settings
from ..platform_models import AreaOfInterest, ObservationRequest, Track
from . import cop, geo, orbits

log = logging.getLogger(__name__)

OPTICAL_COLLECTIONS = ["S2_L2A-1", "CB4A-WPM-L2-DN-1", "CB4A-WFI-L2-DN-1", "CB4-MUX-L2-DN-1", "AMZ1-WFI-L2-DN-1",
                       "landsat-2"]
RADAR_COLLECTIONS = ["sentinel-1-grd-bundle-1"]

# Coleções do catálogo STAC do INPE (data.inpe.br/bdc/stac/v1) com cenas individuais atualizadas.
COLLECTIONS: dict[str, dict[str, Any]] = {
    "S2_L2A-1": {"satelite": "Sentinel-2", "sensor": "MSI", "tipo": "optico", "resolucao_m": 10},
    "CB4A-WPM-L2-DN-1": {"satelite": "CBERS-4A", "sensor": "WPM", "tipo": "optico", "resolucao_m": 8},
    "CB4A-WFI-L2-DN-1": {"satelite": "CBERS-4A", "sensor": "WFI", "tipo": "optico", "resolucao_m": 55},
    "CB4-MUX-L2-DN-1": {"satelite": "CBERS-4", "sensor": "MUX", "tipo": "optico", "resolucao_m": 20},
    "AMZ1-WFI-L2-DN-1": {"satelite": "Amazonia-1", "sensor": "WFI", "tipo": "optico", "resolucao_m": 64},
    "landsat-2": {"satelite": "Landsat", "sensor": "OLI", "tipo": "optico", "resolucao_m": 30},
    "sentinel-1-grd-bundle-1": {"satelite": "Sentinel-1", "sensor": "C-SAR (IW)", "tipo": "radar", "resolucao_m": 20},
}

QUESTIONS: dict[str, dict[str, Any]] = {
    "desmatamento": {
        "rotulo": "Desmatamento ou degradação florestal",
        "sensores": ["optico", "radar"], "eventos": ["deter"], "colecoes": OPTICAL_COLLECTIONS + RADAR_COLLECTIONS,
        "dica": "O DETER do INPE já publica alertas diários na Amazônia e no Cerrado. A imagem óptica confirma o "
                "corte; o radar enxerga sob nuvens na estação chuvosa.",
    },
    "fogo": {
        "rotulo": "Focos de calor e queimadas",
        "sensores": ["termico", "optico"], "eventos": ["fire"], "colecoes": OPTICAL_COLLECTIONS,
        "dica": "MODIS e VIIRS detectam focos de dia e de noite. O Programa Queimadas do INPE e a NASA FIRMS publicam "
                "os focos em poucas horas. As imagens de média resolução medem a área queimada depois.",
    },
    "alagamento": {
        "rotulo": "Áreas alagadas e cheias",
        "sensores": ["radar", "optico"], "eventos": ["natural"], "colecoes": RADAR_COLLECTIONS + OPTICAL_COLLECTIONS,
        "dica": "O radar do Sentinel-1 separa água de terra mesmo com a cobertura de nuvens típica de uma cheia.",
    },
    "embarcacoes": {
        "rotulo": "Embarcações, inclusive as que não transmitem AIS",
        "sensores": ["radar", "optico"], "trilhas": "embarcacao", "colecoes": RADAR_COLLECTIONS + OPTICAL_COLLECTIONS,
        "dica": "Compare as embarcações com AIS na área com os alvos que aparecem no radar ou na imagem de alta "
                "resolução. Um alvo sem AIS correspondente merece análise.",
    },
    "mudanca": {
        "rotulo": "Mudança geral na área (obras, mineração, estradas)",
        "sensores": ["optico", "radar"], "eventos": [], "colecoes": OPTICAL_COLLECTIONS + RADAR_COLLECTIONS,
        "dica": "Compare duas cenas do mesmo sensor em datas diferentes. Prefira a mesma órbita e pouca nuvem.",
    },
}

CATALOGS = [
    {"nome": "INPE — catálogo STAC (CBERS, Amazonia-1, Sentinel, Landsat)", "url": "https://data.inpe.br/stac/browser/"},
    {"nome": "Copernicus Browser (Sentinel-1 e Sentinel-2)", "url": "https://browser.dataspace.copernicus.eu/"},
    {"nome": "USGS EarthExplorer (Landsat)", "url": "https://earthexplorer.usgs.gov/"},
    {"nome": "NASA FIRMS (focos MODIS e VIIRS)", "url": "https://firms.modaps.eosdis.nasa.gov/map/"},
    {"nome": "NASA Worldview (imagem diária MODIS e VIIRS)", "url": "https://worldview.earthdata.nasa.gov/"},
]

FLOW = {"planejado": {"atendido", "cancelado"}, "atendido": {"encerrado", "planejado"},
        "encerrado": {"planejado"}, "cancelado": {"planejado"}}


def capabilities(info: dict[str, Any]) -> set[str]:
    kind = info.get("tipo")
    caps = {"optico"} if kind == "optico" else {"radar"} if kind == "radar" else set()
    if info.get("termico"):
        caps.add("termico")
    return caps


def _target(aoi: AreaOfInterest) -> tuple[tuple[float, float], float]:
    lat, lon = geo.centroid(aoi.geometry)
    b = aoi.bbox
    return (lat, lon), geo.haversine((b[1], b[0]), (b[3], b[2])) / 2


def plan(db: Session, user: User, aoi: AreaOfInterest, question: str, hours: int = 72,
         start: datetime | None = None) -> dict[str, Any]:
    """Passagens dos satélites de observação sobre a área, com a utilidade de cada uma para a pergunta."""
    if question not in QUESTIONS:
        raise HTTPException(422, "Pergunta desconhecida.")
    q = QUESTIONS[question]
    start = start or cop.now()
    target, radius = _target(aoi)
    wanted = set(q["sensores"])
    ops: list[dict[str, Any]] = []
    considered = 0
    for tr in db.scalars(select(Track).where(Track.kind == "satelite")):
        info = tr.static or {}
        caps = capabilities(info)
        if not info.get("omm") or not caps & wanted:
            continue
        considered += 1
        sat = orbits.satrec(info["omm"])
        step = 20 if (info.get("faixa_km") or 0) < 1000 else 60
        for p in orbits.passes(sat, info, target, start, hours, step, radius):
            day = bool(p["imagem_util"])
            # À noite o sensor óptico não forma imagem; só as bandas térmicas (focos de calor) continuam valendo.
            effective = (caps if day or "radar" in caps else caps - {"optico"}) & wanted
            useful = bool(effective)
            reason = p["observacao"]
            if useful and not day and "termico" in effective:
                reason = "Passagem noturna: as bandas térmicas detectam focos de calor."
            ops.append({"satelite": tr.label, "norad": info.get("norad"), "operador": info.get("operador"),
                        "sensor": info.get("sensor"), "capacidades": sorted(effective or caps & wanted),
                        "resolucao_m": info.get("resolucao_m"), "inicio": p["inicio"], "fim": p["fim"],
                        "melhor_momento": p["melhor_momento"], "distancia_nadir_km": p["distancia_nadir_km"],
                        "elevacao_sol": p["elevacao_sol"], "util": useful, "motivo": reason})
    ops.sort(key=lambda o: o["inicio"])
    useful = [o for o in ops if o["util"]]
    first = {k: next((o for o in useful if k in o["capacidades"]), None) for k in q["sensores"]}
    gaps = [(datetime.fromisoformat(b["inicio"]) - datetime.fromisoformat(a["inicio"])).total_seconds() / 3600
            for a, b in zip(useful, useful[1:], strict=False)]
    evidence = _evidence(db, user, aoi, q, start)
    warning = ""
    if not considered:
        warning = ("Nenhum satélite com elementos orbitais para esta pergunta. Rode a coleta do CelesTrak "
                   "(aba Fontes do quadro operacional).")
    elif not useful:
        warning = "Nenhuma passagem útil na janela. Aumente a janela ou inclua radar."
    return {
        "pergunta": question, "rotulo": q["rotulo"], "dica": q["dica"],
        "area": {"id": aoi.id, "name": aoi.name, "raio_km": round(radius, 1), "lat": target[0], "lon": target[1]},
        "janela": {"inicio": cop.iso(start), "fim": cop.iso(start + timedelta(hours=hours)), "horas": hours},
        "satelites_considerados": considered, "oportunidades": ops[:300], "uteis": len(useful),
        "primeira_util": first,
        "revisita_media_h": round(sum(gaps) / len(gaps), 1) if gaps else None,
        "evidencias": evidence, "catalogos": CATALOGS, "aviso": warning,
        "limite": "Satélites públicos não aceitam pedidos de apontamento. O plano mostra quando cada sensor já vai "
                  "passar; nuvens podem tornar uma passagem óptica inútil.",
    }


def _evidence(db: Session, user: User, aoi: AreaOfInterest, q: dict[str, Any], at: datetime) -> dict[str, Any]:
    content = cop.inside_aoi(db, user, aoi, at - timedelta(days=30), at)
    kinds = q.get("eventos") or []
    events = [e for e in content["eventos"] if e["kind"] in kinds]
    out: dict[str, Any] = {"periodo_dias": 30, "eventos": {k: content["eventos_por_tipo"].get(k, 0) for k in kinds},
                           "ultimo_evento": max(events, key=lambda e: e["at"] or "") if events else None}
    if q.get("trilhas"):
        tracks = [t for t in content["trilhas"] if t["kind"] == q["trilhas"]]
        out["trilhas"] = {"tipo": q["trilhas"], "total": len(tracks),
                          "simuladas": sum(1 for t in tracks if t["simulated"])}
    return out


# --------------------------------------------------------------------------- catálogo STAC
def _platform(item_id: str, default: str) -> str:
    head = item_id.split("_")[0].upper()
    if head[:2] in {"S1", "S2"} and len(head) == 3:
        return f"Sentinel-{head[1]}{head[2]}"
    return default


def search_scenes(aoi: AreaOfInterest, collections: list[str], since: datetime, until: datetime,
                  max_cloud: float, client: httpx.Client | None = None) -> dict[str, Any]:
    """Cenas publicadas no STAC do INPE que tocam o polígono da área no período."""
    s = get_settings()
    body = {"collections": collections, "intersects": aoi.geometry, "limit": 100,
            "datetime": f"{since.strftime('%Y-%m-%dT%H:%M:%SZ')}/{until.strftime('%Y-%m-%dT%H:%M:%SZ')}"}
    own = client is None
    client = client or httpx.Client(timeout=s.http_timeout, headers={"User-Agent": s.user_agent})
    try:
        r = client.post(f"{s.stac_url.rstrip('/')}/search", json=body)
        r.raise_for_status()
        data = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, f"O catálogo STAC do INPE não respondeu: {exc}") from exc
    finally:
        if own:
            client.close()
    scenes = []
    for f in data.get("features") or []:
        meta = COLLECTIONS.get(f.get("collection"), {})
        props = f.get("properties") or {}
        cloud = props.get("eo:cloud_cover")
        radar = meta.get("tipo") == "radar"
        thumb = ((f.get("assets") or {}).get("thumbnail") or {}).get("href")
        link = next((lnk.get("href") for lnk in f.get("links") or [] if lnk.get("rel") == "self"), None)
        scenes.append({
            "id": f.get("id"), "colecao": f.get("collection"), "satelite": _platform(str(f.get("id")), meta.get(
                "satelite", f.get("collection"))), "sensor": meta.get("sensor"), "tipo": meta.get("tipo"),
            "resolucao_m": meta.get("resolucao_m"), "data": props.get("datetime"),
            "nuvens": round(float(cloud), 1) if cloud is not None else None,
            "util": radar or cloud is None or float(cloud) <= max_cloud,
            "miniatura": thumb if thumb and thumb.startswith("https://") else None,
            "link": link if link and link.startswith("https://") else None, "fonte": "INPE STAC",
        })
    scenes.sort(key=lambda x: x["data"] or "", reverse=True)
    ctx = data.get("context") or {}
    return {"cenas": scenes, "encontradas": ctx.get("matched", data.get("numberMatched", len(scenes))),
            "colecoes": collections}


# --------------------------------------------------------------------------- pedidos
def request_dict(r: ObservationRequest, area_name: str | None = None) -> dict[str, Any]:
    q = QUESTIONS.get(r.question, {})
    return {"id": r.id, "area_id": r.area_id, "area": area_name, "pergunta": r.question, "rotulo": q.get("rotulo"),
            "prioridade": r.priority, "horas": r.window_hours, "nuvens_max": r.max_cloud, "status": r.status,
            "nota": r.note, "plano": r.plan, "entregas": r.deliveries, "markings": r.markings, "history": r.history,
            "created_by": r.created_by, "created_at": cop.iso(r.created_at), "checked_at": cop.iso(r.checked_at),
            "updated_at": cop.iso(r.updated_at), "version": r.version}


def _log(r: ObservationRequest, who: str, action: str, note: str = "") -> None:
    r.history = [*(r.history or []), {"em": cop.iso(cop.now()), "por": who, "acao": action, "nota": note}]
    r.updated_at = cop.now()


def create(db: Session, user: User, aoi: AreaOfInterest, question: str, priority: str, hours: int,
           max_cloud: float, note: str) -> ObservationRequest:
    r = ObservationRequest(area_id=aoi.id, question=question, priority=priority, window_hours=hours,
                           max_cloud=max_cloud, note=note.strip(), status="planejado", deliveries=[],
                           markings=list(aoi.markings or []), history=[], created_by=user.username)
    r.plan = plan(db, user, aoi, question, hours)
    _log(r, user.username, "criado", note.strip())
    db.add(r)
    db.commit()
    return r


def replan(db: Session, user: User, r: ObservationRequest, aoi: AreaOfInterest) -> ObservationRequest:
    r.plan = plan(db, user, aoi, r.question, r.window_hours)
    _log(r, user.username, "replanejado")
    db.commit()
    return r


def _add_deliveries(r: ObservationRequest, scenes: list[dict[str, Any]], who: str) -> int:
    known = {d.get("id") for d in r.deliveries or []}
    new = [{**s, "registrada_em": cop.iso(cop.now()), "por": who} for s in scenes if s["id"] not in known]
    if new:
        r.deliveries = [*(r.deliveries or []), *new]
        if r.status == "planejado" and any(s["util"] for s in new):
            r.status = "atendido"
            _log(r, who, "atendido", f"{sum(1 for s in new if s['util'])} cena(s) útil(eis) publicada(s).")
    return len(new)


def check(db: Session, user: User | None, r: ObservationRequest, aoi: AreaOfInterest,
          client: httpx.Client | None = None) -> dict[str, Any]:
    """Procura no catálogo as cenas adquiridas desde a criação do pedido e registra as novas."""
    q = QUESTIONS[r.question]
    since = cop._aware(r.created_at) - timedelta(hours=6)
    found = search_scenes(aoi, q["colecoes"], since, cop.now(), r.max_cloud, client)
    added = _add_deliveries(r, found["cenas"], user.username if user else "sistema")
    r.checked_at = cop.now()
    db.commit()
    return {"novas": added, "encontradas": found["encontradas"], "pedido": request_dict(r, aoi.name)}


def deliver(db: Session, user: User, r: ObservationRequest, data: dict[str, Any]) -> ObservationRequest:
    """Entrega registrada à mão: imagem comercial, voo de drone, sobrevoo ou relatório de campo."""
    scene = {"id": f"manual:{len(r.deliveries or []) + 1}", "colecao": None, "satelite": data["satelite"],
             "sensor": data.get("sensor") or "", "tipo": data.get("tipo") or "outro", "resolucao_m": data.get(
                 "resolucao_m"), "data": cop.iso(cop.parse_time(data["data"])), "nuvens": data.get("nuvens"),
             "util": bool(data.get("util", True)), "miniatura": None, "link": data.get("link") or None,
             "nota": (data.get("nota") or "").strip(), "fonte": "registro manual"}
    _add_deliveries(r, [scene], user.username)
    db.commit()
    return r


def transition(db: Session, user: User, r: ObservationRequest, status: str, version: int, note: str
               ) -> ObservationRequest:
    if r.version != version:
        raise HTTPException(409, "O pedido foi alterado por outra pessoa. Recarregue.")
    if status not in FLOW.get(r.status, set()):
        raise HTTPException(422, f"Não é possível passar de {r.status} para {status}.")
    if status == "cancelado" and len(note.strip()) < 5:
        raise HTTPException(422, "Explique por que o pedido foi cancelado.")
    r.status = status
    _log(r, user.username, status, note.strip())
    db.commit()
    return r


def check_open(db: Session, client: httpx.Client | None = None) -> int:
    """Rotina periódica: confere os pedidos planejados cuja janela ainda não acabou há mais de dois dias."""
    total = 0
    for r in db.scalars(select(ObservationRequest).where(ObservationRequest.status == "planejado")):
        end = cop._aware(r.created_at) + timedelta(hours=r.window_hours + 48)
        aoi = db.get(AreaOfInterest, r.area_id)
        if aoi is None or cop.now() > end:
            continue
        try:
            total += check(db, None, r, aoi, client)["novas"]
        except HTTPException as exc:
            log.warning("Pedido de observação %s: %s", r.id, exc.detail)
            db.rollback()
    return total
