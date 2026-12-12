"""Cliente HTTP do Mirante. Cada instância seleciona um projeto."""

from typing import Any
from urllib.parse import quote

import httpx

Data = dict[str, Any]


def _key(value: str) -> str:
    if not value or not value.isascii() or not value.replace("_", "").isalnum():
        raise ValueError("Chave inválida")
    return quote(value, safe="")


class Mirante:
    def __init__(self, url: str, project: int, token: str | None = None, *, transport=None):
        self.root = f"/projects/{int(project)}"
        self.http = httpx.Client(
            base_url=url.rstrip("/") + "/api/",
            headers={"Authorization": "Bearer " + token} if token else {},
            timeout=30,
            transport=transport,
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.http.close()

    def _send(self, path: str, data: Data | None = None, *, method=None, **params):
        response = self.http.request(
            method or ("GET" if data is None else "POST"),
            path.lstrip("/"),
            params=params,
            json=data,
        )
        response.raise_for_status()
        return response.json()

    def solutions(self) -> list[Data]:
        return self._send(self.root + "/solutions")

    def validate(self, manifest: Data) -> Data:
        return self._send(self.root + "/solutions/validate", manifest)

    def install(self, manifest: Data) -> Data:
        return self._send(self.root + "/solutions", manifest)

    def create_app(self, sector: str) -> Data:
        return self._send(self.root + "/solutions/" + _key(sector) + "/app", {})

    def save_view(self, template: Data, *, shared=False) -> Data:
        """Salva sem executar. Pipelines são sempre compartilhados no projeto."""
        return self._send(self.root + "/views", {**template, "shared": shared})

    def create_type(self, definition: Data) -> Data:
        """Operação de administrador no catálogo global. Recusa substituição."""
        return self._send("/ontology/types/" + _key(definition["key"]), definition, method="PUT", create=True)

    def create_link_type(self, definition: Data) -> Data:
        return self._send("/ontology/links", definition)

    def sector_data(self, sector: str, **filters) -> Data:
        return self._send(self.root + "/sector-data/" + _key(sector), **filters)

    def import_health(self, source: str, period: str, csv: str, *, commit=False) -> Data:
        return self._send(
            self.root + "/health-batches", dict(source=source, period=period, csv=csv), commit=commit
        )

    def twins(self, sector: str = "") -> list[Data]:
        return self._send(self.root + "/twins", sector=sector)

    def create_twin(self, **fields) -> Data:
        return self._send(self.root + "/twins", fields)

    def action(self, twin: Data, action: str, note: str, *, commit=False, **fields) -> Data:
        body = {**fields, "action": action, "version": twin["version"], "note": note}
        return self._send(self.root + f"/twins/{int(twin['id'])}/actions", body, commit=commit)

    def simulate(
        self, twin: Data, *, days=14, growth=0, outage=0, addition=0, start=1, name="", save=False
    ) -> Data:
        body = dict(
            version=twin["version"],
            days=days,
            growth=growth,
            outage=outage,
            addition=addition,
            start=start,
            name=name,
        )
        return self._send(self.root + f"/twins/{int(twin['id'])}/simulate", body, save=save)

    def records(self, twin: Data, **filters) -> list[Data]:
        return self._send(self.root + f"/twins/{int(twin['id'])}/records", **filters)
