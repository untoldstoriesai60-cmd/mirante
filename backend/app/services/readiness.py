"""Ontologia de continuidade por projeto, cortes de evidência e avaliação de informes."""

import json
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import Field, ValidationError, model_validator
from sqlalchemy import select

from ..models import Twin, utcnow
from . import llm, ontology
from .provenance import iso
from .twins import Strict

# Somente o servidor carrega o roteiro. Cada corte liberado permanece no banco.
EXERCISES = {
    "health": {
        "name": "Saúde militar · interrupção regional",
        "units": [
            ("Regulação hospitalar", "solicitações", "Central de regulação"),
            ("Atendimento ambulatorial", "consultas", "Coordenação clínica"),
            ("Farmácia hospitalar", "prescrições", "Consolidação da farmácia"),
            ("Arquivo clínico", "prontuários", "Serviço de registro"),
        ],
        "stages": [
            (
                "06h",
                "Três hospitais da rede militar comunicam indisponibilidade dos prontuários digitais. O arquivo ainda não confirmou o volume pendente.",
                [(80, 104), (190, 221), (360, 340), (120, None)],
            ),
            (
                "09h",
                "O arquivo consolidou as pendências. A coordenação clínica retirou uma contagem duplicada e a farmácia não confirmou sua capacidade.",
                [(92, 115), (190, 180), (None, 395), (120, 310)],
            ),
            (
                "12h",
                "O atendimento foi parcialmente retomado. A fila de prontuários segue alta, mesmo com aumento da capacidade de conferência.",
                [(108, 105), (200, 216), (380, 395), (190, 300)],
            ),
            (
                "18h",
                "A rede voltou a registrar atendimentos. Verifique qual pendência continua aberta antes de encerrar o exercício.",
                [(110, 95), (220, 219), (395, 392), (245, 270)],
            ),
        ],
    },
    "industry": {
        "name": "Indústria estratégica · continuidade contratual",
        "units": [
            ("Contratos de fornecimento", "contratos", "Controle contratual"),
            ("Garantia da qualidade", "certificados", "Comitê de qualidade"),
            ("Auditoria de fornecedores", "processos", "Auditoria interna"),
            ("Liquidação de despesas", "notas fiscais", "Financeiro"),
        ],
        "stages": [
            (
                "Dia 1",
                "Uma suspensão administrativa afeta a renovação dos contratos da base industrial. A auditoria não entregou a contagem de processos.",
                [(26, 38), (55, 52), (12, None), (82, 108)],
            ),
            (
                "Dia 2",
                "A auditoria revisou a carteira. A qualidade ainda precisa confirmar a capacidade de certificação.",
                [(32, 45), (None, 71), (15, 32), (98, 96)],
            ),
            (
                "Dia 3",
                "A fila financeira voltou a crescer. A controladoria solicita um informe consolidado com a origem de cada número.",
                [(38, 36), (66, 71), (21, 28), (95, 150)],
            ),
            (
                "Dia 5",
                "O comitê recebeu novas contagens. Registre as pendências residuais antes de encerrar.",
                [(44, 31), (78, 74), (26, 25), (120, 124)],
            ),
        ],
    },
}

# Tipos locais restritos ao projeto. O catálogo global não recebe registros privados.
TYPES = {
    "service": "Serviço",
    "source": "Fonte",
    "reading": "Medição",
    "report": "Relatório",
    "note": "Comentário",
    "review": "Parecer",
}
EDGES = {
    "mede": ("reading", "service"),
    "provém de": ("reading", "source"),
    "avalia": ("report", "reading"),
    "comenta": ("note", "reading"),
    "revisa": ("review", "report"),
}
READING = {"capacity": {"type": "integer"}, "demand": {"type": "integer"}}


def reading(key, name, unit, source, capacity, demand, **extra):
    quantities = ontology.validate_properties(READING, dict(capacity=capacity, demand=demand))
    gap = None if None in (capacity, demand) else max(0, demand - capacity)
    return dict(
        key=key,
        name=name,
        unit=unit,
        source=source,
        gap=gap,
        state="unknown" if gap is None else "gap" if gap else "ok",
        **quantities,
        **extra,
    )


def snapshot(db, project_id, mode, position, ids):
    if mode == "project":
        records = db.scalars(
            select(Twin).where(Twin.project_id == project_id, Twin.id.in_(ids)).order_by(Twin.id)
        ).all()
        if not ids or len(records) != len(ids) or any(u.context.get("exercise") for u in records):
            raise HTTPException(422, "Escolha unidades distintas do projeto, sem modelos de treinamento.")
        rows = [
            reading(
                f"u{u.id}",
                u.name,
                u.context["unit"],
                f"Núcleo · unidade #{u.id} · v{u.version}",
                u.capacity if u.active else 0,
                u.demand,
                twin=u.id,
                version=u.version,
                sector=u.sector,
                active=u.active,
                measured=iso(u.updated_at),
            )
            for u in records
        ]
        label = f"Corte {position + 1}"
        message = "Posição das unidades do Núcleo. Confira a data de cada medição. Unidades pausadas têm capacidade efetiva zero."
    else:
        exercise = EXERCISES[mode]
        if position >= len(exercise["stages"]):
            raise HTTPException(409, "Último informe já liberado.")
        label, message, values = exercise["stages"][position]
        rows = [
            reading(f"s{i}", name, unit, source, *values[i])
            for i, (name, unit, source) in enumerate(exercise["units"])
        ]
    for i, row in enumerate(rows):
        row["ref"] = f"C{position + 1}.{i + 1}"
    return dict(number=position + 1, at=iso(utcnow()), label=label, message=message, rows=rows)


def graph(frame, events):
    """Projeção de um corte. Uma chave de serviço permanece estável ao longo da sala."""
    nodes, links = {}, []

    def node(kind, key, label):
        nodes[key] = dict(id=key, kind=kind, label=label)
        return key

    def link(a, verb, b):
        if (nodes[a]["kind"], nodes[b]["kind"]) != EDGES[verb]:
            raise ValueError("Relação incompatível.")
        links.append(dict(start=a, verb=verb, end=b))

    for row in frame["rows"]:
        service = node("service", row["key"], row["name"])
        source = node("source", "src-" + row["ref"], row["source"])
        fact = node("reading", row["ref"], row["ref"] + " · " + row["name"])
        link(fact, "mede", service)
        link(fact, "provém de", source)
    for e in events:
        if e["frame"] != frame["number"] or e["kind"] not in ("report", "note", "review"):
            continue
        key = node(e["kind"], f"e{e['id']}", f"{TYPES[e['kind']]} #{e['id']} · {e['author']}")
        if e["kind"] == "report":
            for row in frame["rows"]:
                link(key, "avalia", row["ref"])
        elif e["kind"] == "note":
            link(key, "comenta", e["ref"])
        else:
            link(key, "revisa", f"e{e['report']}")
    return dict(nodes=list(nodes.values()), links=links)


Code = Annotated[str, Field(pattern=r"^[su][0-9]{1,12}$")]


class Claim(Strict):
    key: Code
    ref: str = Field(pattern=r"^C[0-9]{1,2}\.[0-9]{1,2}$")
    state: Literal["ok", "gap", "unknown"]
    gap: int | None = Field(strict=True, ge=0, le=100_000_000)


class Claims(Strict):
    rows: list[Claim] = Field(max_length=12)

    @model_validator(mode="after")
    def unique(self):
        if len({r.key for r in self.rows}) != len(self.rows):
            raise ValueError("Inclua uma única conclusão por serviço.")
        return self


def grade(frame, claims):
    submitted = {c.key: c for c in claims.rows}
    if set(submitted) - {f["key"] for f in frame["rows"]}:
        raise HTTPException(422, "Serviço alheio ao corte.")
    checks = []
    for f in frame["rows"]:
        c = submitted.get(f["key"])
        errors = []
        if c is None:
            errors.append("Serviço omitido")
        else:
            if c.ref != f["ref"]:
                errors.append("Referência incorreta")
            if c.state != f["state"]:
                errors.append("Situação divergente")
            if c.gap != f["gap"]:
                errors.append("Falta divergente" if f["gap"] is not None else "Quantidade sem evidência")
        checks.append(dict(key=f["key"], errors=errors))
    right = sum(not c["errors"] for c in checks)
    return dict(
        score=100 * right // len(checks),
        correct=right,
        total=len(checks),
        checks=checks,
        rule="continuidade/v1",
    )


def propose(frame):
    # O modelo só vê identificadores opacos, referências e grandezas agregadas.
    facts = [{k: r[k] for k in ("key", "ref", "capacity", "demand")} for r in frame["rows"]]
    prompt = (
        'Responda somente JSON {"rows":[{"key":"s0","ref":"C1.1","state":"ok","gap":0}]}. '
        "Inclua cada key e ref fornecida uma única vez. Se capacity ou demand for null, state é "
        "unknown e gap null. Caso contrário gap é max(0, demand menos capacity). "
        "Use state gap se faltar e ok nos demais casos. Não gere texto ou sugestões."
    )
    try:
        msg = llm.chat(
            [{"role": "system", "content": prompt}, {"role": "user", "content": json.dumps(facts)}],
            temperature=0,
            json_mode=True,
        )
        result = Claims.model_validate_json(msg["content"])
        if set(c.key for c in result.rows) - {r["key"] for r in facts}:
            raise ValueError()
        return dict(**result.model_dump(), evaluation=grade(frame, result))
    except llm.LLMUnavailable as exc:
        raise HTTPException(503, "Ollama indisponível. Use o cálculo local ou preencha o relatório.") from exc
    except (KeyError, TypeError, ValueError, ValidationError) as exc:
        raise HTTPException(502, "A resposta do modelo não segue o formato do relatório.") from exc
