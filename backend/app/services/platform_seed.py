"""Configurações iniciais da plataforma: tipos de ação e políticas de retenção padrão."""

from sqlalchemy.orm import Session


def seed(db: Session) -> None:
    from . import actions

    actions.seed_defaults(db)
