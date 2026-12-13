"""Borda e central em dois bancos separados, ligados por um transporte em memória."""

import io
import json
import zipfile

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.db import Base
from app.edge_models import PackageRecord, SyncConflict
from app.models import Entity, EntityType
from app.platform_models import ActionLog
from app.services import packages, security, sync
from app.services.store import upsert_entity

BOX = [-52.0, -31.0, -50.0, -29.0]


def _wire(data):
    return json.loads(json.dumps(data, default=str))


def transport(central, node_id):
    def call(path, body):
        node = central.get(sync.EdgeNode, node_id)
        body = _wire(body)
        if path == "push":
            return _wire(sync.accept_push(central, node, body["registros"]))
        return _wire(sync.build_pull(central, node, body["cursor"], body["modo"]))

    return call


@pytest.fixture
def nodes(tmp_path):
    sync.install()
    made = []
    for name in ("central", "posto"):
        engine = create_engine(f"sqlite:///{tmp_path}/{name}.db")
        Base.metadata.create_all(engine)
        db = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
        security.seed_markings(db)
        db.add(EntityType(key="abrigo_t", label="Abrigo"))
        db.commit()
        made.append(db)
    central, posto = made
    sync.configure(central, role="central", node_id="central", node_name="Central")
    upsert_entity(central, "abrigo_t:a", "abrigo_t", "Ginásio", lat=-29.9, lon=-51.2,
                  properties={"ocupacao": 50, "capacidade": 100})
    upsert_entity(central, "abrigo_t:fora", "abrigo_t", "Abrigo em Goiás", lat=-15.0, lon=-48.0)
    upsert_entity(central, "abrigo_t:secreto", "abrigo_t", "Base reservada", lat=-29.8, lon=-51.1,
                  markings=["SECRETO"])
    central.commit()
    node, token = sync.register_node(central, "posto", "Posto Canoas", [], {"tipos": ["abrigo_t"], "caixa": BOX},
                                     packages.public_pem(packages.private_key("posto")), "admin")
    sync.configure(posto, role="borda", node_id="posto", node_name="Posto Canoas", central_url="http://central",
                   token=token)
    yield central, posto, transport(central, "posto")
    for db in made:
        db.close()


def _ocup(db, eid):
    db.expire_all()
    e = db.get(Entity, eid)
    return e.properties.get("ocupacao") if e else None


def test_initial_load_respects_scope_and_clearance(nodes):
    central, posto, t = nodes
    out = sync.synchronize(posto, t)
    assert out["recebidos"] >= 1
    assert posto.get(Entity, "abrigo_t:a").name == "Ginásio"
    assert posto.get(Entity, "abrigo_t:fora") is None  # fora da área de operação
    assert posto.get(Entity, "abrigo_t:secreto") is None  # a borda não tem habilitação
    assert out["retidos_pela_central"] >= 2


def test_central_refuses_edge_changes_outside_scope_or_clearance(nodes):
    central, posto, t = nodes
    sync.synchronize(posto, t)

    def forged(eid, fields, seq):
        return {"uid": f"forjado-{seq}", "origin": "posto", "hlc": f"{9_999_999_999_999:013d}.{seq:05d}.posto",
                "base_hlc": "", "kind": "entity", "object_id": eid, "op": "upsert", "fields": fields,
                "markings": [], "seq": seq}

    node = central.get(sync.EdgeNode, "posto")
    out = sync.accept_push(central, node, [
        forged("abrigo_t:secreto", {"name": "Alterado"}, 101),                   # sem habilitação
        forged("abrigo_t:fora", {"properties.ocupacao": 9}, 102),               # fora da área
        forged("abrigo_t:a", {"markings": ["SECRETO"]}, 103),                   # marcação acima da borda
        forged("abrigo_t:nova", {"type_key": "abrigo_t", "name": "Escola nova", "lat": -29.95, "lon": -51.15}, 104),
    ])
    assert out["recusados"] == 3 and out["aplicados"] == 1
    assert set(out["recusados_ids"]) == {"entity:abrigo_t:secreto", "entity:abrigo_t:fora", "entity:abrigo_t:a"}
    central.expire_all()
    assert central.get(Entity, "abrigo_t:secreto").name == "Base reservada"
    assert central.get(Entity, "abrigo_t:fora").properties.get("ocupacao") is None
    assert not central.get(Entity, "abrigo_t:a").markings
    assert central.get(Entity, "abrigo_t:nova").name == "Escola nova"


def test_offline_edits_queue_then_merge_with_conflict(nodes):
    central, posto, t = nodes
    sync.synchronize(posto, t)
    sync.set_link(posto, False)
    a = posto.get(Entity, "abrigo_t:a")
    a.properties = {**a.properties, "ocupacao": 70}
    a.description = "Recebendo famílias do bairro Mathias Velho"
    posto.commit()
    assert sync.config_dict(posto)["pendentes"] == 1
    with pytest.raises(HTTPException) as exc:
        sync.synchronize(posto, t)
    assert exc.value.status_code == 409

    c = central.get(Entity, "abrigo_t:a")
    c.properties = {**c.properties, "ocupacao": 60}
    central.commit()

    sync.set_link(posto, True)
    out = sync.synchronize(posto, t)
    assert out["enviados"] == 1 and out["conflitos"] == 1 and out["conflitos_na_central"] == 1
    # Os dois lados convergem para a mudança mais recente; a descrição, mudada só na borda, chega à central.
    assert _ocup(posto, "abrigo_t:a") == 60 and _ocup(central, "abrigo_t:a") == 60
    assert central.get(Entity, "abrigo_t:a").description.startswith("Recebendo famílias")
    conflict = posto.query(SyncConflict).filter_by(status="aberto").one()
    assert conflict.field == "properties.ocupacao" and conflict.local_value == 70 and conflict.winner == "remoto"

    # A coordenação do posto confere e fica com o próprio valor: vira mudança nova e chega à central.
    sync.resolve_conflict(posto, conflict.id, "trocar", "coordenador")
    sync.synchronize(posto, t)
    assert _ocup(posto, "abrigo_t:a") == 70 and _ocup(central, "abrigo_t:a") == 70


def test_new_marking_removes_object_from_edge(nodes):
    central, posto, t = nodes
    sync.synchronize(posto, t)
    security.apply_markings(central.get(Entity, "abrigo_t:a"), ["SECRETO"])
    central.commit()
    sync.synchronize(posto, t)
    posto.expire_all()
    assert posto.get(Entity, "abrigo_t:a") is None


def test_edge_audit_goes_up_append_only(nodes):
    central, posto, t = nodes
    sync.synchronize(posto, t)
    posto.add(ActionLog(action_key="realocar", action_version=1, username="coord", parameters={"n": 1},
                        edited=["abrigo_t:a"], justification="Ginásio lotado"))
    posto.commit()
    sync.synchronize(posto, t)
    logs = central.query(ActionLog).filter_by(username="coord@posto").all()
    assert len(logs) == 1 and logs[0].justification == "Ginásio lotado"
    sync.synchronize(posto, t)  # reenvio não duplica
    assert central.query(ActionLog).filter_by(username="coord@posto").count() == 1


def test_low_bandwidth_sends_metadata_first(nodes):
    central, posto, t = nodes
    sync.synchronize(posto, t)
    upsert_entity(central, "abrigo_t:novo", "abrigo_t", "Escola Novo Abrigo", lat=-29.95, lon=-51.15,
                  description="Texto longo com a lista de necessidades e contatos", properties={"ocupacao": 5})
    central.commit()
    sync.set_link(posto, True, low_bandwidth=True)
    out = sync.synchronize(posto, t)
    assert out["modo"] == "metadados"
    novo = posto.get(Entity, "abrigo_t:novo")
    assert novo.properties["ocupacao"] == 5 and novo.description == ""
    sync.set_link(posto, True, low_bandwidth=False)
    sync.synchronize(posto, t)
    posto.expire_all()
    assert posto.get(Entity, "abrigo_t:novo").description.startswith("Texto longo")


def test_signed_data_package_by_physical_media(nodes):
    central, posto, t = nodes
    sync.synchronize(posto, t)
    a = posto.get(Entity, "abrigo_t:a")
    a.properties = {**a.properties, "ocupacao": 99}
    posto.commit()

    pkg_id, data = packages.export_data(posto, "coord")
    result = packages.import_package(central, data, "admin")
    assert result["status"] == "aplicado" and _ocup(central, "abrigo_t:a") == 99
    with pytest.raises(HTTPException) as exc:
        packages.import_package(central, data, "admin")
    assert exc.value.status_code == 409  # o mesmo pacote não entra duas vezes

    # Pacote alterado no caminho: a assinatura não confere.
    _, data = packages.export_data(posto, "coord")
    zin = zipfile.ZipFile(io.BytesIO(data))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zout:
        for item in zin.infolist():
            content = zin.read(item.filename)
            if item.filename == "manifesto.json":
                content = content.replace(b'"destino": ""', b'"destino": "outro"')
            zout.writestr(item, content)
    with pytest.raises(HTTPException) as exc:
        packages.import_package(central, buf.getvalue(), "admin")
    assert exc.value.status_code == 403

    # Da central para a borda: a borda precisa confiar na chave da central.
    central_pem = packages.public_pem(packages.node_key(central))
    c = central.get(Entity, "abrigo_t:a")
    c.properties = {**c.properties, "ocupacao": 12}
    central.commit()
    _, data = packages.export_data(central, "admin", "posto")
    with pytest.raises(HTTPException) as exc:
        packages.import_package(posto, data, "coord")
    assert exc.value.status_code == 403
    packages.trust(posto, "Central", central_pem, "coord")
    posto.commit()
    assert packages.import_package(posto, data, "coord")["status"] == "aplicado"
    assert _ocup(posto, "abrigo_t:a") == 12
    assert central.get(PackageRecord, pkg_id).direction == "importado"


def test_update_package_installs_or_rolls_back(nodes, monkeypatch, tmp_path):
    central, posto, _ = nodes
    packages.trust(posto, "Central", packages.public_pem(packages.node_key(central)), "coord")
    posto.commit()
    settings = get_settings()
    marker = tmp_path / "instalado.txt"
    script = tmp_path / "instalar.sh"
    script.write_text(f'#!/bin/sh\ntest -f "$1/release.json" && echo ok > {marker}\n')
    script.chmod(0o755)
    monkeypatch.setattr(settings, "comando_atualizacao", str(script))
    monkeypatch.setattr(settings, "comando_reversao", "true")

    _, data = packages.build_update(central, "0.2.0", "Correções do quadro operacional", {"app.tar": b"x" * 64},
                                    "admin")
    staged = packages.import_package(posto, data, "coord")
    assert staged["status"] == "preparado"
    done = packages.install_update(posto, staged["id"], "coord")
    assert done["status"] == "instalado" and marker.exists()

    monkeypatch.setattr(settings, "comando_atualizacao", "false")
    _, data = packages.build_update(central, "0.2.1", "Versão com defeito", {"app.tar": b"y"}, "admin")
    staged = packages.import_package(posto, data, "coord")
    done = packages.install_update(posto, staged["id"], "coord")
    assert done["status"] == "revertido" and done["detalhe"]["etapas"]["reversao"]["codigo"] == 0


def test_sync_endpoints_require_node_token(client):
    r = client.post("/api/sync/pull", json={"cursor": 0}, headers={"X-Mirante-No": "x", "Authorization": "Bearer y"})
    assert r.status_code in {401, 409}
