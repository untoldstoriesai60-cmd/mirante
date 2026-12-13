import pytest

from app.config import get_settings
from app.services import edition


@pytest.fixture
def setup(monkeypatch):
    def apply(edicao="completa", produtos="", modulos_desligados="", cliente=""):
        s = get_settings()
        monkeypatch.setattr(s, "edicao", edicao)
        monkeypatch.setattr(s, "produtos", produtos)
        monkeypatch.setattr(s, "modulos_desligados", modulos_desligados)
        monkeypatch.setattr(s, "cliente", cliente)
    return apply


def test_complete_edition_is_the_default(client):
    data = client.get("/api/instalacao").json()
    assert data["edicao"] == "completa" and data["segmento"] == "governo"
    assert data["produtos"] == ["atlas", "nucleo", "ia", "infra", "defesa", "saude"]
    assert all(m["ligado"] for m in data["modulos"]) and data["telas_desligadas"] == []
    assert client.get("/api/cop/camadas").status_code == 200


def test_companies_edition_blocks_government_modules_and_bases(client, setup):
    setup("empresas", cliente="Distribuidora Exemplo")
    data = client.get("/api/instalacao").json()
    assert data["segmento"] == "empresas" and data["cliente"] == "Distribuidora Exemplo"
    assert "defesa" not in data["produtos"]
    assert {"/defesa/cop", "/nucleo/precos", "/ia/laboratorio"} <= set(data["telas_desligadas"])

    r = client.get("/api/cop/camadas")
    assert r.status_code == 403 and "Quadro operacional" in r.json()["detail"]
    assert client.get("/api/projects/1/research").status_code == 403
    assert client.get("/api/projects/1/relief-exercises").status_code == 403
    assert client.get("/api/posto-demo").status_code == 403

    gov = client.get("/api/governanca/marcacoes").json()
    assert "integridade_terceiros" in gov["purposes"] and "seguranca_publica" not in gov["purposes"]
    assert "lgpd_7_ix" in gov["legal_bases"] and "lgpd_4_iii" not in gov["legal_bases"]
    assert "lgpd_7_iii" not in gov["legal_bases"] and "lgpd_23" not in gov["legal_bases"]

    body = {"marking": "DADOS_PESSOAIS", "purpose": "investigacao", "legal_basis": "lgpd_4_iii",
            "justification": "Apuração de fraude em fornecedor, processo interno 12/2026."}
    r = client.post("/api/governanca/checkpoints", json=body)
    assert r.status_code == 422 and "§ 2º" in r.json()["detail"]
    r = client.post("/api/governanca/checkpoints", json={**body, "legal_basis": "lgpd_7_ix"})
    assert r.status_code == 422 and "desta instalação" in r.json()["detail"]
    r = client.post("/api/governanca/checkpoints",
                    json={**body, "purpose": "integridade_terceiros", "legal_basis": "lgpd_7_ix"})
    assert r.status_code == 201, r.text
    client.post(f"/api/governanca/checkpoints/{r.json()['id']}/encerrar")


def test_government_edition_without_defense(client, setup):
    setup("governo")
    data = client.get("/api/instalacao").json()
    assert data["produtos"] == ["atlas", "nucleo", "ia", "infra"]
    assert client.get("/api/cop/camadas").status_code == 403
    assert client.get("/api/projects/1/research").status_code != 403
    gov = client.get("/api/governanca/marcacoes").json()
    assert "seguranca_publica" in gov["purposes"] and "integridade_terceiros" not in gov["purposes"]


def test_defense_edition_with_a_module_switched_off(client, setup):
    setup("defesa", modulos_desligados="cop")
    data = client.get("/api/instalacao").json()
    on = {m["chave"]: m["ligado"] for m in data["modulos"]}
    assert on == {"cop": False, "abrigos": True, "exercicios": True, "prontidao": True, "precos": True,
                  "posto": True, "hospital": False, "rede_saude": False}
    assert client.get("/api/cop/camadas").status_code == 403
    assert client.get("/api/posto-demo").status_code != 403
    assert client.get("/api/projects/1/relief-exercises").status_code != 403


def test_custom_products_are_checked():
    inst = edition.resolve("governo", products="atlas, Defesa")
    assert inst.products == ("atlas", "defesa") and inst.module_on("cop") and not inst.module_on("precos")
    with pytest.raises(edition.EditionError, match="segmento governo"):
        edition.resolve("empresas", products="atlas,defesa")
    with pytest.raises(edition.EditionError, match="Edição desconhecida"):
        edition.resolve("premium")
    with pytest.raises(edition.EditionError, match="Módulo desconhecido"):
        edition.resolve("governo", modules_off="radar")
    with pytest.raises(edition.EditionError, match="Produto desconhecido"):
        edition.resolve("governo", products="atlas,gotham")
