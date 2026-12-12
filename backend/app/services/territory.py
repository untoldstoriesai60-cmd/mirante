"""Filtros comuns a recortes salvos, linha do tempo e GeoJSON."""

from datetime import UTC, date, datetime, time, timedelta

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..models import Event, utcnow
from ..seed.base_data import UFS

STATES = {code: name for code, _, name, *_ in UFS}


class EventScope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field("", max_length=40)
    uf: str = Field("", max_length=2)
    start: date | None = None
    end: date | None = None
    days: int | None = None

    @model_validator(mode="after")
    def validate_scope(self):
        if self.uf and self.uf not in STATES:
            raise ValueError("Selecione uma UF válida.")
        if self.start and self.end and self.start > self.end:
            raise ValueError("A data inicial deve vir antes da data final.")
        if self.days is not None and (self.start or self.end or self.days not in (7, 30, 90)):
            raise ValueError("Escolha datas fixas ou uma janela de 7, 30 ou 90 dias.")
        return self

    def resolve(self):
        start, end = self.start, self.end
        if self.days:
            end = utcnow().date()
            start = end - timedelta(days=self.days - 1)
        filters = []
        if self.kind:
            filters.append(Event.kind == self.kind)
        if self.uf:
            filters.append(Event.entity_id == f"uf:{self.uf}")
        if start:
            filters.append(Event.occurred_at >= datetime.combine(start, time.min, UTC))
        if end:
            filters.append(Event.occurred_at <= datetime.combine(end, time.max, UTC))
        return filters, {"start": start, "end": end}
