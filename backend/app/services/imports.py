"""Leitura limitada de tabelas. O cliente só seleciona fontes que o operador publicou."""

import base64
import csv
import hashlib
import io
import json
import math
import re
import zipfile
from datetime import date, datetime
from urllib.parse import urlsplit

import httpx
from openpyxl import load_workbook
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from ..config import get_settings
from ..connectors.base import br_float

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
MAX_COLS = 40
BCB = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados/ultimos/10?formato=json"


def apis() -> dict[str, str]:
    return {**get_settings().import_apis, "BCB · Selic (10 registros)": BCB}


def _api(alias: str):
    url = apis().get(alias, "")
    if urlsplit(url).scheme != "https" or not urlsplit(url).hostname:
        raise ValueError("API HTTPS não cadastrada.")
    data = bytearray()
    try:
        with httpx.stream("GET", url, timeout=15, follow_redirects=False) as response:
            response.raise_for_status()
            for part in response.iter_bytes():
                if len(data) + len(part) > MAX_BYTES:
                    raise ValueError("Resposta maior que 2 MiB.")
                data.extend(part)
    except httpx.HTTPError:
        raise ValueError("A API cadastrada não respondeu com sucesso.") from None
    items = json.loads(data)
    if isinstance(items, dict):
        items = items.get("items", items.get("data"))
    if not isinstance(items, list) or not items or not isinstance(items[0], dict):
        raise ValueError("Esperava uma lista de objetos JSON ou a chave items ou data.")
    header = list(items[0])
    yield header
    for row in items:
        if not isinstance(row, dict) or set(row) != set(header):
            raise ValueError("A API retornou colunas inconsistentes.")
        yield [row[c] for c in header]


def _database(alias: str):
    source = get_settings().import_databases.get(alias, {})
    table = source.get("table", "")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", table):
        raise ValueError("Tabela não cadastrada.")
    engine = None
    try:
        url = make_url(source["url"])
        if url.drivername == "sqlite":
            if not url.database or not url.database.startswith("/"):
                raise ValueError("Use caminho absoluto para a base SQLite.")
            url = url.set(database="file:" + url.database, query={"mode": "ro", "uri": "true"})
        elif url.drivername != "postgresql+psycopg":
            raise ValueError("Use SQLite ou PostgreSQL com psycopg.")
        engine = create_engine(url, connect_args={"connect_timeout": 8} if url.drivername != "sqlite" else {})
        with engine.connect() as conn:
            if url.drivername == "sqlite":
                conn.exec_driver_sql("PRAGMA query_only=ON")
                conn.exec_driver_sql("PRAGMA trusted_schema=OFF")
            else:
                conn.exec_driver_sql("SET TRANSACTION READ ONLY")
                conn.exec_driver_sql("SET LOCAL statement_timeout = '10s'")
            result = conn.execute(text(f'SELECT * FROM "{table}" LIMIT {MAX_ROWS + 1}'))
            yield list(result.keys())
            yield from result
    except (KeyError, SQLAlchemyError):
        raise ValueError("Não foi possível ler a tabela configurada.") from None
    finally:
        if engine is not None:
            engine.dispose()


def _file(kind: str, encoded: str):
    raw = base64.b64decode(encoded, validate=True)
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("Selecione um arquivo de até 2 MiB.")
    if kind == "csv":
        data = raw.decode("utf-8-sig")
        delimiter = ";" if data.splitlines()[0].count(";") > data.splitlines()[0].count(",") else ","
        yield from csv.reader(io.StringIO(data), delimiter=delimiter, strict=True)
        return
    stream = io.BytesIO(raw)
    with zipfile.ZipFile(stream) as package:
        if len(package.infolist()) > 500 or sum(i.file_size for i in package.infolist()) > 12 * 1024 * 1024:
            raise ValueError("Planilha muito grande após descompactação.")
    book = load_workbook(stream, read_only=True, data_only=False, keep_links=False)
    try:
        sheet = book.worksheets[0]
        if (sheet.max_column or 0) > MAX_COLS or (sheet.max_row or 0) > MAX_ROWS + 1:
            raise ValueError("Planilha excede os limites de linhas ou colunas.")
        for row in sheet.iter_rows():
            if any(cell.data_type == "f" for cell in row):
                raise ValueError("Exporte a planilha com valores, sem fórmulas.")
            yield [cell.value for cell in row]
    finally:
        book.close()


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, dict | list | bytes) or len(str(value)) > 500 or "\0" in str(value):
        raise ValueError("Use apenas células simples de até 500 caracteres.")
    return str(value).strip()


def read(kind: str, source: str, content: str) -> tuple[list[str], list[list[str]], str]:
    origin = _api(source) if kind == "api" else _database(source) if kind == "database" else _file(kind, content)
    rows = []
    size = 0
    try:
        for number, row in enumerate(origin):
            if number > MAX_ROWS:
                raise ValueError("Máximo de 5.000 linhas.")
            if len(row) > MAX_COLS:
                raise ValueError("Máximo de 40 colunas.")
            values = [_cell(v) for v in row]
            size += sum(len(v.encode()) for v in values)
            if size > MAX_BYTES:
                raise ValueError("Conteúdo acima de 2 MiB.")
            if any(values):
                rows.append(values)
    except (UnicodeError, json.JSONDecodeError, csv.Error, zipfile.BadZipFile, IndexError, OSError, KeyError):
        raise ValueError("Formato ilegível. Confira a fonte, a codificação UTF-8 ou a primeira aba.") from None
    finally:
        origin.close()
    if not 2 <= len(rows) <= MAX_ROWS + 1:
        raise ValueError("Informe um cabeçalho e entre 1 e 5.000 linhas.")
    header = rows[0]
    if not all(header) or len(set(header)) != len(header) or any(len(row) != len(header) for row in rows):
        raise ValueError("Confira nomes de colunas, duplicatas e larguras das linhas.")
    digest = hashlib.sha256(json.dumps([kind, source, rows], ensure_ascii=False).encode()).hexdigest()
    return header, rows[1:], digest


def observations(header: list[str], rows: list[list[str]], mapping, allowed: set[str]):
    cols = [mapping.date_column, mapping.value_column]
    if mapping.entity_column:
        cols.append(mapping.entity_column)
    if len(set(cols)) != len(cols) or not set(cols).issubset(header):
        raise ValueError("Selecione colunas distintas e existentes.")
    seen, output = set(), []
    for i, values in enumerate(rows, start=2):
        row = dict(zip(header, values, strict=True))
        raw = row[mapping.date_column]
        try:
            day = datetime.strptime(raw, "%d/%m/%Y").date() if "/" in raw else date.fromisoformat(raw)
        except ValueError:
            raise ValueError(f"Linha {i} com data inválida. Use DD/MM/AAAA ou AAAA-MM-DD.") from None
        amount = br_float(row[mapping.value_column])
        if amount is None or not math.isfinite(amount):
            raise ValueError(f"Linha {i} com valor numérico inválido.")
        entity = row[mapping.entity_column] if mapping.entity_column else "pais:BR"
        if len(entity) == 2:
            entity = "pais:BR" if entity.upper() == "BR" else f"uf:{entity.upper()}"
        if entity not in allowed:
            raise ValueError(f"Entidade desconhecida na linha {i}. Use BR, a sigla da UF ou um ID da ontologia.")
        if (entity, day) in seen:
            raise ValueError(f"Linha {i} repete entidade e data no mesmo arquivo.")
        seen.add((entity, day))
        output.append((entity, day, amount))
    return output
