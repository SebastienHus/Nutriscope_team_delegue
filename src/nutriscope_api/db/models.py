"""Les tables lues par l'API, décrites en classes SQLAlchemy ORM.

Description **en lecture seule** : le schéma appartient à ``schema_nutriscope.sql`` et la base est
remplie par le pipeline (``nutriscope.create_database``). L'API n'appelle jamais
``Base.metadata.create_all`` ; seuls les tests le font, sur une base SQLite en mémoire.

Seules les colonnes utilisées par l'API sont déclarées : en ajouter une ici ne la crée pas en base,
elle doit d'abord exister dans ``schema_nutriscope.sql``.

Chargement des relations, choisi pour qu'une fiche coûte un nombre fixe de requêtes :
- ``nutrition`` et ``score`` (au plus une ligne par produit) : ``LEFT JOIN`` dans la requête du produit ;
- ``brands`` et ``labels`` (relations n-n) : une requête ``IN`` par relation pour toute la page.

Exemple ::

    product = session.get(Product, "3017620422003")
    product.score.nutriscore_grade                 # 'e'
    [brand.name for brand in product.brands]       # ['ferrero']
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Column, ForeignKey, Integer, Numeric, SmallInteger, String, Table, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from nutriscope.catalog import EXTRA_NUTRIENTS, SHEET_NUTRIENTS


class Base(DeclarativeBase):
    pass


# Tables de relation n-n : pas de classe, elles ne portent que les deux clés
products_brands = Table(
    "products_brands", Base.metadata,
    Column("product_code", ForeignKey("products.code"), primary_key=True),
    Column("brand_id", ForeignKey("brands.id"), primary_key=True),
)
products_labels = Table(
    "products_labels", Base.metadata,
    Column("product_code", ForeignKey("products.code"), primary_key=True),
    Column("label_id", ForeignKey("labels.id"), primary_key=True),
)


class Brand(Base):
    __tablename__ = "brands"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255))


class Label(Base):
    __tablename__ = "labels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255))


# NUMERIC(12,4) en base, lu en float : la fiche n'a pas besoin de la précision décimale
Nutrient = Numeric(12, 4, asdecimal=False)


class Nutrition(Base):
    """Valeurs nutritionnelles pour 100 g. Une valeur inconnue vaut ``None``, jamais 0."""

    __tablename__ = "nutrition"

    product_code: Mapped[str] = mapped_column(ForeignKey("products.code"), primary_key=True)
    energy_100g: Mapped[float | None] = mapped_column(Nutrient)
    energy_kcal_100g: Mapped[float | None] = mapped_column(Nutrient)
    fat_100g: Mapped[float | None] = mapped_column(Nutrient)
    saturated_fat_100g: Mapped[float | None] = mapped_column(Nutrient)
    carbohydrates_100g: Mapped[float | None] = mapped_column(Nutrient)
    sugars_100g: Mapped[float | None] = mapped_column(Nutrient)
    fiber_100g: Mapped[float | None] = mapped_column(Nutrient)
    proteins_100g: Mapped[float | None] = mapped_column(Nutrient)
    salt_100g: Mapped[float | None] = mapped_column(Nutrient)
    fruits_vegetables_legumes_100g: Mapped[float | None] = mapped_column(Nutrient)


class Score(Base):
    __tablename__ = "score"

    product_code: Mapped[str] = mapped_column(ForeignKey("products.code"), primary_key=True)
    nutriscore: Mapped[int | None] = mapped_column(Integer)
    nutriscore_grade: Mapped[str | None] = mapped_column(String(16))        # 'a'…'e', 'not-applicable'
    nova_group: Mapped[int | None] = mapped_column(SmallInteger)
    environmental_score_grade: Mapped[str | None] = mapped_column(String(16))


class Product(Base):
    __tablename__ = "products"

    code: Mapped[str] = mapped_column(String(50), primary_key=True)
    name: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[str | None] = mapped_column(String(100))
    pnns_group_1: Mapped[str] = mapped_column(String(64))                     # le rayon
    pnns_group_2: Mapped[str | None] = mapped_column(String(255))

    nutrition: Mapped[Nutrition | None] = relationship(lazy="joined")
    score: Mapped[Score | None] = relationship(lazy="joined")
    brands: Mapped[list[Brand]] = relationship(secondary=products_brands, order_by=Brand.name, lazy="selectin")
    labels: Mapped[list[Label]] = relationship(secondary=products_labels, order_by=Label.name, lazy="selectin")

    def to_row(self) -> dict[str, Any]:
        """Le produit à plat, sous les noms de colonnes de la base : la forme qu'attend ``build_fiche``.

        ``build_fiche`` est partagée avec les outils de l'assistant, qui lisent des lignes brutes :
        c'est ici, et pas dans ``build_fiche``, que l'objet est ramené à cette forme.
        """
        row: dict[str, Any] = {
            "code": self.code, "name": self.name, "quantity": self.quantity,
            "pnns_group_1": self.pnns_group_1, "pnns_group_2": self.pnns_group_2,
            "brands": [brand.name for brand in self.brands],
            "labels": [label.name for label in self.labels],
        }
        for column in (*SHEET_NUTRIENTS.values(), *EXTRA_NUTRIENTS.values()):
            row[column] = getattr(self.nutrition, column) if self.nutrition else None
        for column in ("nutriscore", "nutriscore_grade", "nova_group", "environmental_score_grade"):
            row[column] = getattr(self.score, column) if self.score else None
        return row
