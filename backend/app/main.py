"""Mirante — plataforma open source de inteligência estratégica, 100% local."""

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import (
    ai_gov,
    cases,
    center,
    cop,
    core,
    data,
    defense,
    edge,
    explorer,
    governance,
    hospital,
    imports,
    intel,
    investigation,
    operations,
    plans,
    processes,
    readiness,
    research,
    sector_data,
    shelters,
    solutions,
    studio,
    workspaces,
)
from .auth import AuditMiddleware
from .config import get_settings
from .db import SessionLocal, init_db
from .seed.loader import seed_all
from .services import edition, ingest, process_mining, sync

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if get_settings().seed_on_startup:
        with SessionLocal() as db:
            seed_all(db)
    sync.install()
    process_mining.install()
    with SessionLocal() as db:
        sync.refresh_state(db)
    with ingest.worker(get_settings().ingest_worker) as worker:
        app.state.ingest_worker = worker
        yield


def create_app() -> FastAPI:
    s = get_settings()
    edition.current()  # recusa a partida com edição, produto ou módulo desconhecido
    app = FastAPI(
        title="Mirante API",
        version="0.1.0",
        description="Plataforma open source de inteligência estratégica: ontologia, grafo de conhecimento, "
                    "dados públicos, IA local, cenários e governança.",
        lifespan=lifespan,
    )
    app.add_middleware(AuditMiddleware)

    @app.middleware("http")
    async def edition_gate(request, call_next):
        """Rotas de módulos fora da edição desta instalação respondem 403, antes de qualquer outra regra."""
        path = request.url.path
        if path.startswith("/api/"):
            blocked = edition.current().blocked_module(path)
            if blocked:
                return JSONResponse({"detail": f"O módulo {blocked.name} não faz parte desta instalação."},
                                    status_code=403)
        return await call_next(request)

    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])
    app.include_router(core.router)
    app.include_router(intel.router)
    app.include_router(ai_gov.router)
    app.include_router(edge.router)
    app.include_router(edge.sync_router)
    app.include_router(edge.posto_router)
    app.include_router(cases.router)
    app.include_router(center.router)
    app.include_router(defense.router)
    app.include_router(shelters.router)
    app.include_router(imports.router)
    app.include_router(operations.router)
    app.include_router(plans.router)
    app.include_router(readiness.router)
    app.include_router(research.router)
    app.include_router(studio.router)
    app.include_router(solutions.router)
    app.include_router(sector_data.router)
    app.include_router(workspaces.router)
    app.include_router(governance.router)
    app.include_router(investigation.router)
    app.include_router(data.router)
    app.include_router(cop.router)
    app.include_router(hospital.router)
    app.include_router(hospital.network_router)
    app.include_router(explorer.router)
    app.include_router(processes.router)

    # Serve o frontend compilado (modo "tudo em um" sem Node.js em produção)
    dist = (Path(os.environ["MIRANTE_STATIC_DIR"]) if os.environ.get("MIRANTE_STATIC_DIR")
            else Path(__file__).resolve().parent.parent / "static").resolve()
    if dist.is_dir():
        if (dist / "assets").is_dir():
            app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            f = (dist / path).resolve()
            if path and f.is_file() and f.is_relative_to(dist):
                return FileResponse(f)
            if path.startswith("api/"):
                raise HTTPException(404, "Rota não encontrada")
            return FileResponse(dist / "index.html")

    return app


app = create_app()
