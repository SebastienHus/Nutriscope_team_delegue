# TODO

## Pipeline / base PostgreSQL

- [ ] **Tables `brands` et `products_brands` vides** : le champ `marque` des fiches (API, assistant) vaut toujours `null`.
  - Cause : `prepare_tables` ([src/nutriscope/create_database.py](src/nutriscope/create_database.py)) construit les marques
    à partir de `brands_tags` et ignore sans prévenir une colonne de tags absente. L'échantillon partagé
    `data/clean/echantillon_france.csv` n'a que `brands` (noms bruts), pas `brands_tags`
    (voir `data/echantillon_france/db/load_database_20261116.json` : aucune table `brands`).
  - Les données existent : 4 378 produits sur 5 316 ont une valeur `brands` dans le nettoyé.
  - Correction proposée : si `brands_tags` manque mais que `brands` est présent, dériver les tags des noms avec
    `brand_tag()` ([src/nutriscope/load_lot.py](src/nutriscope/load_lot.py), « Bonne Maman » → « bonne-maman »),
    puis relancer `python -m nutriscope.pipeline load_database`. Rien à changer côté API.
  - Même cause pour `food_groups`, `additives` et `traces` (vides, non utilisées par l'API).
