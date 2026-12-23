"""Rapprochement vente DVF <-> DPE au niveau du logement (Spark).

Entrées :
- formatted/real_estate/transactions/<dv> : ventes d'un seul logement (adresse FANTOIR) ;
- formatted/energy/dpe/<dv> (12 derniers mois) et formatted/energy/dpe_archive/<av>
  (années closes depuis 2021) : DPE avec adresse BAN.

Méthode (pas d'identifiant commun entre les deux sources) :
1. clé d'adresse : code INSEE + numéro + nom de voie normalisé (majuscules, sans accents,
   sans le type de voie ni les mots outils, abréviations FANTOIR : SAINT -> ST, GENERAL -> GAL…) ;
2. même type de logement (appartement / maison) ;
3. surface habitable du DPE à ± 7 % (au moins ± 2 m²) de la surface DVF ;
4. DPE établi entre 4 ans avant et 1 an après la vente ; on préfère le DPE le plus proche
   en surface, puis le plus récent avant la vente (le DPE est obligatoire pour vendre).

Un immeuble peut compter plusieurs logements de même surface : le nombre de candidats est
gardé et l'appariement n'est dit « sûr » que si tous les candidats ont la même étiquette.

Sorties :
- usage/real_estate/sales_dpe/<dv> : une ligne par vente appariée ;
- usage/real_estate/green_value/<dv> : « valeur verte », écart de prix médian de chaque
  étiquette par rapport aux ventes comparables (même commune, même type, même année).
"""

from __future__ import annotations

from pyspark.sql import Column, DataFrame, Window
from pyspark.sql import functions as F

from immoscope import datalake, quality
from immoscope.jobs.combine import clean_sales
from immoscope.jobs.spark import read_parquet, session, write_parquet
from immoscope.sources.common import departments
from immoscope.sources.dpe import archive_version

SURFACE_TOLERANCE = 0.07
SURFACE_MIN_TOLERANCE = 2.0
DAYS_BEFORE, DAYS_AFTER = 4 * 365, 365
LABELS = "ABCDEFG"

ACCENTS = "ÀÁÂÃÄÅÇÈÉÊËÌÍÎÏÑÒÓÔÕÖÙÚÛÜÝàáâãäåçèéêëìíîïñòóôõöùúûüýÿŒœÆæ"
PLAIN = "AAAAAACEEEEIIIINOOOOOUUUUYaaaaaaceeeeiiiinooooouuuuyyOoAa"
# Type de voie en tête de nom, en toutes lettres (BAN) ou abrégé (FANTOIR, DVF).
VOIE_TYPES = (
    "RUE", "R", "AVENUE", "AV", "AVE", "BOULEVARD", "BD", "BLD", "BOUL", "CHEMIN", "CHE", "CHEM",
    "ALLEE", "ALLEES", "ALL", "IMPASSE", "IMP", "PLACE", "PL", "ROUTE", "RTE", "QUAI", "QUA",
    "SQUARE", "SQ", "COURS", "CRS", "PASSAGE", "PAS", "VILLA", "VLA", "CITE", "CTE", "RESIDENCE",
    "RES", "SENTIER", "SEN", "SENTE", "PROMENADE", "PROM", "HAMEAU", "HAM", "LOTISSEMENT", "LOT",
    "RUELLE", "RLE", "FAUBOURG", "FG", "FBG", "PARVIS", "PRV", "ESPLANADE", "ESP", "VOIE", "CHAUSSEE",
    "CHS", "MAIL", "ROND POINT", "RPT", "CARREFOUR", "CAR", "PORTE", "PTE", "CLOS", "DOMAINE", "DOM",
    "TRAVERSE", "TRA", "GALERIE", "GAL", "QUARTIER", "QUART", "PASSERELLE", "PONT", "PARC",
)
# Mots abrégés par FANTOIR : on ramène la forme longue (BAN) à l'abréviation.
WORDS = {
    "SAINT": "ST", "SAINTE": "STE", "GENERAL": "GAL", "MARECHAL": "MAL", "PRESIDENT": "PDT",
    "DOCTEUR": "DR", "PROFESSEUR": "PR", "COMMANDANT": "CDT", "LIEUTENANT": "LT", "COLONEL": "COL",
    "CAPITAINE": "CNE", "NOTRE": "N", "MONSIEUR": "M",
}
STOP_WORDS = ("DE", "DU", "DES", "LA", "LE", "LES", "L", "D", "AU", "AUX", "ET", "A", "EN", "SUR", "SOUS")


def street_key(col: str | Column) -> Column:
    """Nom de voie réduit à ses mots porteurs, identique côté DVF et côté BAN."""
    s = F.upper(F.translate(F.coalesce(F.col(col) if isinstance(col, str) else col, F.lit("")),
                            ACCENTS, PLAIN))
    s = F.regexp_replace(s, r"[^A-Z0-9]+", " ")
    s = F.trim(F.regexp_replace(s, r"\s+", " "))
    s = F.regexp_replace(s, r"^(" + "|".join(VOIE_TYPES) + r") ", "")
    for long, short in WORDS.items():
        s = F.regexp_replace(s, rf"\b{long}\b", short)
    s = F.regexp_replace(s, r"\b(" + "|".join(STOP_WORDS) + r")\b", " ")
    return F.trim(F.regexp_replace(s, r"\s+", " "))


def prepare_sales(tx: DataFrame) -> DataFrame:
    return (
        clean_sales(tx)
        .where(F.col("adresse_numero").isNotNull() & F.col("adresse_nom_voie").isNotNull())
        .select(
            "id_mutation", "date_mutation_utc", "code_insee", "nom_commune", "code_departement", "type_local",
            "surface_reelle_bati", "nombre_pieces_principales", "prix_m2", "valeur_fonciere",
            F.col("adresse_numero").alias("numero"), street_key("adresse_nom_voie").alias("voie"),
        )
        .where(F.length("voie") > 0)
    )


def prepare_dpe(dpe: DataFrame) -> DataFrame:
    return (
        dpe.where(F.col("type_batiment").isin("appartement", "maison") & F.col("surface_habitable").isNotNull())
        .select(
            "numero_dpe", "date_etablissement_utc", "etiquette_dpe", "conso_ep_m2", "annee_construction",
            "surface_habitable", "code_insee",
            F.when(F.col("type_batiment") == "appartement", "Appartement").otherwise("Maison").alias("type_local"),
            F.regexp_extract("numero_voie", r"^(\d+)", 1).cast("int").alias("numero"),
            street_key("nom_rue").alias("voie"),
        )
        .where(F.col("numero").isNotNull() & (F.length("voie") > 0))
    )


def match(sales: DataFrame, dpe: DataFrame) -> DataFrame:
    """Meilleur DPE candidat pour chaque vente (ou rien)."""
    s, d = sales.alias("s"), dpe.alias("d")
    days = F.datediff(F.col("d.date_etablissement_utc"), F.col("s.date_mutation_utc"))
    tolerance = F.greatest(F.lit(SURFACE_MIN_TOLERANCE), F.col("s.surface_reelle_bati") * SURFACE_TOLERANCE)
    pairs = (
        s.join(d, ["code_insee", "type_local", "numero", "voie"])
        .where((F.abs(F.col("d.surface_habitable") - F.col("s.surface_reelle_bati")) <= tolerance)
               & days.between(-DAYS_BEFORE, DAYS_AFTER))
        .withColumn("ecart_jours", days)
        .withColumn("ecart_surface_pct", F.round(
            (F.col("d.surface_habitable") / F.col("s.surface_reelle_bati") - 1) * 100, 1))
    )
    # Surface d'abord, puis DPE avant la vente plutôt qu'après, puis le plus proche dans le temps.
    order = Window.partitionBy("id_mutation").orderBy(
        F.abs("ecart_surface_pct"), (F.col("ecart_jours") > 0).cast("int"), F.abs("ecart_jours"), "numero_dpe")
    per_sale = Window.partitionBy("id_mutation")
    return (
        pairs.withColumn("nb_candidats", F.count(F.lit(1)).over(per_sale))
        .withColumn("nb_etiquettes", F.size(F.collect_set("etiquette_dpe").over(per_sale)))
        .withColumn("_rn", F.row_number().over(order))
        .where("_rn = 1")
        .select(
            "id_mutation", "date_mutation_utc", "code_insee", "nom_commune", "code_departement", "type_local",
            "surface_reelle_bati", "nombre_pieces_principales", "prix_m2", "valeur_fonciere",
            "numero_dpe", "date_etablissement_utc", "etiquette_dpe", "conso_ep_m2", "annee_construction",
            "surface_habitable", "ecart_surface_pct", "ecart_jours", "nb_candidats",
            (F.col("nb_etiquettes") == 1).alias("appariement_sur"),
            (F.col("ecart_jours") <= 0).alias("dpe_avant_vente"),
        )
    )


def green_value(sales: DataFrame, matched: DataFrame) -> DataFrame:
    """Écart de prix au m² de chaque étiquette par rapport aux ventes comparables.

    Référence : médiane des ventes de la même commune, du même type et de la même année
    (toutes ventes, appariées ou non). On ne garde que les appariements sûrs.
    """
    year = F.year("date_mutation_utc")
    ref = (sales.groupBy("code_insee", "type_local", year.alias("annee"))
           .agg(F.percentile_approx("prix_m2", 0.5, 1000).alias("prix_ref"), F.count(F.lit(1)).alias("n_ref"))
           .where(F.col("n_ref") >= 10))
    rel = (matched.where("appariement_sur").withColumn("annee", year)
           .join(ref, ["code_insee", "type_local", "annee"])
           .withColumn("ecart", F.col("prix_m2") / F.col("prix_ref") - 1))

    def agg(df, scope_cols, scope_name):
        out = df.groupBy(*scope_cols, "type_local", "etiquette_dpe").agg(
            F.count(F.lit(1)).alias("nb_ventes"),
            F.round(F.percentile_approx("ecart", 0.5, 1000) * 100, 1).alias("ecart_prix_median_pct"),
            F.round(F.percentile_approx("prix_m2", 0.5, 1000), 0).alias("prix_m2_median"),
        )
        if not scope_cols:
            out = out.withColumn("code_departement", F.lit("IDF"))
        return out.withColumn("perimetre", F.lit(scope_name))

    return agg(rel, [], "Île-de-France").unionByName(agg(rel, ["code_departement"], "département")) \
        .where(F.col("nb_ventes") >= 30)


def build(spark, dv: str) -> dict[str, DataFrame]:
    av = archive_version(dv)
    if av is None:
        raise quality.DataQualityError("archive DPE introuvable : ingest_dpe_archive doit passer avant")
    deps = departments()
    tx = read_parquet(spark, datalake.path("formatted", "real_estate", "transactions", dv)) \
        .where(F.col("code_departement").isin(*deps))
    current = read_parquet(spark, datalake.path("formatted", "energy", "dpe", dv))
    archive = read_parquet(spark, datalake.path("formatted", "energy", "dpe_archive", av))
    cols = [c for c in current.columns if c in set(archive.columns)]
    # Un DPE de l'archive peut réapparaître dans la fenêtre (modifié) : on garde la version récente.
    latest = Window.partitionBy("numero_dpe").orderBy(F.col("date_modification_utc").desc_nulls_last())
    dpe = (current.select(cols).unionByName(archive.select(cols))
           .withColumn("_rn", F.row_number().over(latest)).where("_rn = 1").drop("_rn"))
    sales = prepare_sales(tx).cache()
    matched = match(sales, prepare_dpe(dpe)).cache()
    return {"sales": sales, "sales_dpe": matched, "green_value": green_value(sales, matched),
            "archive_version": av}


def run(date_version: str) -> dict:
    spark = session("immoscope-match-dvf-dpe")
    t = build(spark, date_version)
    matched, sales = t["sales_dpe"], t["sales"]
    n_sales = sales.count()
    rows = quality.check_table(
        matched, "sales_dpe", key=["id_mutation"], not_null=("numero_dpe", "etiquette_dpe", "prix_m2"),
        ranges={"ecart_surface_pct": (-30, 30)}, min_rows=100,
    )
    rate = rows / n_sales if n_sales else 0
    if rate < 0.05:
        raise quality.DataQualityError(f"sales_dpe : {rows}/{n_sales} ventes appariées seulement ({rate:.1%})")
    sure = matched.where("appariement_sur").count()
    before = matched.where("dpe_avant_vente").count()
    dst = datalake.path("usage", "real_estate", "sales_dpe", date_version)
    write_parquet(matched.repartition("code_departement"), dst, partition_by="code_departement")
    gv = datalake.path("usage", "real_estate", "green_value", date_version)
    write_parquet(t["green_value"].coalesce(1), gv)
    summary = {
        "date_version": date_version, "archive_dpe": t["archive_version"],
        "ventes_avec_adresse": n_sales, "ventes_appariees": rows, "taux_appariement_pct": round(rate * 100, 1),
        "appariements_surs": sure, "dpe_avant_vente": before,
        "methode": "adresse normalisée (code INSEE, numéro, voie) + type + surface ± 7 % + DPE de -4 ans à +1 an",
    }
    datalake.write_json(f"{gv}/_summary.json", summary)
    matched.unpersist()
    sales.unpersist()
    return {"path": dst, **summary}
