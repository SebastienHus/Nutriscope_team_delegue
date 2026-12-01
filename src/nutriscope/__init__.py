"""
NutriScope : du CSV Open Food Facts brut aux données prêtes pour le machine learning.

Modules :
- `reader`, `cleaning`, `schema`, `report` : lecture et nettoyage (TP 9) ;
- `create_database` : base PostgreSQL (TP 4) ; schéma et migrations Alembic dans `db` ;
- `eda`, `figures` : analyse exploratoire (TP 10) ;
- `storage` : Parquet partitionné et export d'entraînement figé (TP 12, TP 13) ;
- `pipeline` : orchestration bout-en-bout (TP 13) ;
- `classification` : préparation, plis et métriques communs de la phase 4 (TP 14, TP 15) ;
- `clustering` : segmentation du catalogue (TP 16, matinée) ;
- `substitution` : moteur de substitution v1 (TP 16, après-midi).
- `image` : classifieur d'images, photo → rayon + confiance (TP 17, appelé par l'API du TP 23).

Données : © Open Food Facts contributors — ODbL.
"""
