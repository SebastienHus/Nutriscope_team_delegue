"""L'accès à la base : création de l'``Engine`` SQLAlchemy.

L'``Engine`` garde un réservoir de connexions. Il est créé **une fois**, dans le cycle de vie
de l'application (``main.py``), et rangé dans ``app.state.engine`` ; chaque requête emprunte
ensuite une connexion, par une ``Session`` ORM ouverte pour la durée de la requête HTTP
(``api/deps.py``).

Pas de ``create_all`` : le schéma appartient à ``schema_nutriscope.sql`` et la base est remplie
par le pipeline (``nutriscope.create_database``). L'API ne fait que **lire**, à travers les
classes ORM de ``db/models.py`` (une description des tables, pas leur définition).

Créer l'``Engine`` n'ouvre aucune connexion : l'API démarre même si la base est arrêtée, et
répond 503 aux routes qui en ont besoin (``core/errors.py``).
"""

from __future__ import annotations

from sqlalchemy import URL, create_engine
from sqlalchemy.engine import Engine


def create_db_engine(database_url: str | URL, *, connect_timeout_s: int = 5, echo: bool = False) -> Engine:
    """``pool_pre_ping`` : une connexion coupée (redémarrage de PostgreSQL) est remplacée au lieu d'échouer."""
    return create_engine(database_url, echo=echo, pool_pre_ping=True,
                         connect_args={"connect_timeout": connect_timeout_s})
