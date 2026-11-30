"""Service des substituts : le moteur ``nutriscope.substitution.SubstitutionEngine``, traduit pour l'API.

Le moteur est ajusté **une fois**, au démarrage (``main.py``), sur le même CSV que l'outil
``substituer`` de l'assistant (``settings.substitution_catalog_path``) : l'API et l'assistant
proposent donc les mêmes substituts.

Ses erreurs deviennent des erreurs métier :
- ``ProductNotFoundError`` → ``NotFoundError`` (404) ;
- ``NotSubstitutableError`` (boisson alcoolisée, pas de Nutri-Score, valeurs incohérentes) →
  ``BusinessRuleError`` (422) ;
- moteur absent (CSV introuvable au démarrage) → ``ServiceUnavailableError`` (503).
"""

from __future__ import annotations

import math
from typing import Any

from nutriscope.catalog import code_variants
from nutriscope.substitution import (BRANDS_COL, CODE_COL, GRADE_COL, NAME_COL, NotSubstitutableError,
                                     ProductNotFoundError, SubstitutionEngine)
from nutriscope.tools.substitutes import load_engine
from nutriscope_api.core.errors import BusinessRuleError, NotFoundError, ServiceUnavailableError


def build_engine(path) -> SubstitutionEngine | None:
    """Le moteur ajusté sur le CSV ``path``, ou ``None`` si le fichier manque (les routes répondront 503)."""
    return load_engine(path)


def _clean(value: Any) -> Any:
    """NaN (pandas) → None, pour que le JSON dise ``null``."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return value


def suggest(engine: SubstitutionEngine | None, code: str, n: int) -> dict[str, Any]:
    """Jusqu'à ``n`` substituts mieux notés pour ``code`` (champs de ``SubstitutesDTO``)."""
    if engine is None:
        raise ServiceUnavailableError("Moteur de substitution indisponible (catalogue non chargé au démarrage)")
    table = None
    # La base stocke un UPC-A sous sa forme EAN-13 (« 0 » devant), le CSV du moteur le garde à 12 chiffres :
    # on essaie les deux formes, comme pour la fiche (code_variants)
    for variant in code_variants(code):
        try:
            table = engine.suggest(variant, n=n)
            break
        except ProductNotFoundError:
            continue
        except NotSubstitutableError as error:
            raise BusinessRuleError(f"Pas de substitution possible pour {code} : {error}") from None
    if table is None:
        raise NotFoundError(f"Produit {code} absent du catalogue de substitution")

    substitutes = []
    for row in table.to_dict("records"):
        grade = _clean(row[GRADE_COL])
        labels = _clean(row["labels"]) or ""
        substitutes.append({
            "rang": int(row["rank"]),
            "code": str(row[CODE_COL]),
            "nom": _clean(row[NAME_COL]),
            "marque": _clean(row[BRANDS_COL]),
            "nutriscore": grade.upper() if isinstance(grade, str) else None,
            "distance": round(float(row["distance"]), 3),
            "labels": [label.strip() for label in labels.split(",") if label.strip()],
            "labels_partages": int(row["shared_labels"]),
        })
    return {"code": code, "substituts": substitutes}
