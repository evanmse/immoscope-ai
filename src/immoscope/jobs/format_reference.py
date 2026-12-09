"""Formatage Spark des sources de référence : loyers, INSEE, communes, gares, risques.

Chaque fonction `transform_*` est pure (DataFrame -> DataFrame) et testée ;
`run_*` lit la couche raw du jour, contrôle la qualité et écrit en Parquet.
"""

from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from immoscope import datalake, quality
from immoscope.jobs.spark import session, to_spark_uri, write_parquet


def _decimal(col: str):
    """Décimales à la française ("20,97") -> double."""
    return F.regexp_replace(F.col(f"`{col}`").cast("string"), ",", ".").cast("double")


# ---------------------------------------------------------------- loyers

def transform_rents(df: DataFrame) -> DataFrame:
    return df.select(
        F.lpad(F.col("INSEE_C").cast("string"), 5, "0").alias("code_insee"),
        F.col("LIBGEO").alias("nom_commune"),
        F.col("DEP").cast("string").alias("code_departement"),
        F.col("type_bien"),
        F.round(_decimal("loypredm2"), 2).alias("loyer_m2"),
        F.round(_decimal("lwr.IPm2"), 2).alias("loyer_m2_bas"),
        F.round(_decimal("upr.IPm2"), 2).alias("loyer_m2_haut"),
        F.col("TYPPRED").alias("niveau_prediction"),
        F.col("nbobs_com").cast("int").alias("nb_annonces_commune"),
        F.col("nbobs_mail").cast("int").alias("nb_annonces_maille"),
        F.round(_decimal("R2_adj"), 3).alias("r2_ajuste"),
        F.lit(2025).alias("millesime"),
    )


def run_rents(date_version: str) -> dict:
    spark = session("immoscope-format-rents")
    base = to_spark_uri(datalake.path("raw", "real_estate", "rents", date_version))
    raw = (spark.read.option("header", True).option("sep", ";").option("encoding", "ISO-8859-1")
           .option("basePath", base).csv(base + "/type_bien=*/*.csv"))
    df = transform_rents(raw).cache()
    rows = quality.check_table(
        df, "loyers", key=["code_insee", "type_bien"], not_null=("loyer_m2",),
        ranges={"loyer_m2": (2, 80)}, min_rows=1000,
    )
    dst = datalake.path("formatted", "real_estate", "rents", date_version)
    write_parquet(df, dst, partition_by="type_bien")
    df.unpersist()
    return {"path": dst, "rows": rows}


# ---------------------------------------------------------------- INSEE

# (jeu Melodi, mesure) -> colonne ; l'année retenue est la plus récente disponible.
INSEE_MEASURES = {
    ("DS_RP_SERIE_HISTORIQUE", "POP"): "population",
    ("DS_RP_SERIE_HISTORIQUE", "SUP"): "superficie_km2",
    ("DS_FILOSOFI_CC", "MED_SL"): "niveau_vie_median",
    ("DS_FILOSOFI_CC", "PR_MD60"): "taux_pauvrete_pct",
    ("DS_RP_LOGEMENT_PRINC", "DWELLINGS"): "logements",
    ("DS_RP_LOGEMENT_PRINC", "DWELLINGS_OCS_DW_VAC"): "logements_vacants",
    ("DS_RP_LOGEMENT_PRINC", "DWELLINGS_OCS_DW_MAIN"): "residences_principales",
    ("DS_RP_LOGEMENT_PRINC", "DWELLINGS_OCS_DW_MAIN_TSH_100"): "residences_principales_proprietaires",
    ("DS_RP_EMPLOI_LT_PRINC", "NBEMP_EMPFORM_2"): "emplois_salaries",
    ("DS_RP_EMPLOI_LR_PRINC", "POP_AGE_Y15T64"): "population_15_64",
}
POPULATION_BASE_GAP = 10  # croissance mesurée sur ~10 ans (2012 -> 2023 au millésime 2026)


def transform_insee(df: DataFrame) -> DataFrame:
    """Format long Melodi (une ligne par mesure x année) -> une ligne par commune."""
    obs = df.where(F.col("GEO_OBJECT").isin("COM", "ARM")).select(
        F.col("GEO").alias("code_insee"), F.col("DS"), F.col("TAB_MEASURE"),
        F.col("TIME_PERIOD").cast("int").alias("annee"), _decimal("OBS_VALUE").alias("valeur"),
    )
    wanted = F.lit(False)
    for ds, measure in INSEE_MEASURES:
        wanted = wanted | ((F.col("DS") == ds) & (F.col("TAB_MEASURE") == measure))
    obs = obs.where(wanted)

    latest_years = {
        (r["DS"], r["TAB_MEASURE"]): r["annee"]
        for r in obs.groupBy("DS", "TAB_MEASURE").agg(F.max("annee").alias("annee")).collect()
    }
    exprs = []
    for (ds, measure), name in INSEE_MEASURES.items():
        year = latest_years.get((ds, measure))
        if year is None:
            continue
        match = (F.col("DS") == ds) & (F.col("TAB_MEASURE") == measure) & (F.col("annee") == year)
        exprs.append(F.max(F.when(match, F.col("valeur"))).alias(name))
    pop_year = latest_years.get(("DS_RP_SERIE_HISTORIQUE", "POP"))
    pop_years = sorted(
        r["annee"] for r in obs.where(F.col("TAB_MEASURE") == "POP").select("annee").distinct().collect()
    )
    base_candidates = [y for y in pop_years if pop_year and y <= pop_year - POPULATION_BASE_GAP]
    base_year = base_candidates[-1] if base_candidates else None
    if base_year:
        exprs.append(F.max(F.when((F.col("TAB_MEASURE") == "POP") & (F.col("annee") == base_year),
                                  F.col("valeur"))).alias("population_base"))
    out = obs.groupBy("code_insee").agg(*exprs)
    return out.withColumn("annee_population", F.lit(pop_year)).withColumn("annee_population_base", F.lit(base_year))


def run_insee(date_version: str) -> dict:
    spark = session("immoscope-format-insee")
    src = to_spark_uri(datalake.path("raw", "territory", "insee", date_version, filename="comparateur.csv.gz"))
    raw = spark.read.option("header", True).option("sep", ";").csv(src)
    df = transform_insee(raw).cache()
    rows = quality.check_table(
        df, "insee", key=["code_insee"], not_null=("population",),
        ranges={"population": (0, 3_000_000)}, min_rows=30_000,
    )
    dst = datalake.path("formatted", "territory", "insee_indicators", date_version)
    write_parquet(df, dst)
    df.unpersist()
    return {"path": dst, "rows": rows}


# ---------------------------------------------------------------- communes

def transform_communes(df: DataFrame) -> DataFrame:
    return df.select(
        F.col("code").alias("code_insee"),
        F.col("nom").alias("nom_commune"),
        F.col("codeDepartement").alias("code_departement"),
        F.col("population").cast("long"),
        F.col("surface").cast("double").alias("surface_ha"),
        F.col("centre.coordinates").getItem(0).cast("double").alias("longitude"),
        F.col("centre.coordinates").getItem(1).cast("double").alias("latitude"),
        F.concat_ws(",", "codesPostaux").alias("codes_postaux"),
    )


def run_communes(date_version: str) -> dict:
    spark = session("immoscope-format-communes")
    src = to_spark_uri(datalake.path("raw", "territory", "communes", date_version)) + "/*/*.json"
    df = transform_communes(spark.read.option("multiLine", True).json(src)).cache()
    rows = quality.check_table(
        df, "communes", key=["code_insee"], not_null=("nom_commune", "latitude", "longitude"),
        ranges={"latitude": (41, 52), "longitude": (-6, 10)},
    )
    dst = datalake.path("formatted", "territory", "communes", date_version)
    write_parquet(df, dst)
    df.unpersist()
    return {"path": dst, "rows": rows}


# ---------------------------------------------------------------- gares

def transform_stations(df: DataFrame) -> DataFrame:
    """Une ligne par arrêt x ligne ; `zone_id` regroupe les quais d'une même gare."""
    return df.select(
        F.col("id_gares").cast("string").alias("station_id"),
        F.coalesce(F.col("id_ref_zdc"), F.col("id_gares")).cast("string").alias("zone_id"),
        F.coalesce(F.col("nom_zdc"), F.col("nom_gares")).alias("nom_station"),
        F.upper(F.col("mode")).alias("mode"),
        F.col("res_com").alias("ligne"),
        F.col("exploitant"),
        F.col("geo_point_2d.lat").cast("double").alias("latitude"),
        F.col("geo_point_2d.lon").cast("double").alias("longitude"),
        F.when(F.year(F.to_timestamp("date_mise")) >= 1830, F.to_timestamp("date_mise"))
        .alias("date_mise_service_utc"),
    ).dropDuplicates(["station_id"])


def run_stations(date_version: str) -> dict:
    spark = session("immoscope-format-stations")
    src = to_spark_uri(datalake.path("raw", "mobility", "stations", date_version, filename="gares_idf.json"))
    df = transform_stations(spark.read.option("multiLine", True).json(src)).cache()
    rows = quality.check_table(
        df, "gares", key=["station_id"], not_null=("latitude", "longitude", "mode"),
        ranges={"latitude": (41, 52), "longitude": (-6, 10)}, min_rows=100,
    )
    dst = datalake.path("formatted", "mobility", "stations", date_version)
    write_parquet(df, dst)
    df.unpersist()
    return {"path": dst, "rows": rows}


# ---------------------------------------------------------------- risques

def transform_risks(df: DataFrame) -> DataFrame:
    """Risques GASPAR : numéros à 2 chiffres = familles (11 inondation, 12 mouvement
    de terrain, 13 séisme, 2x risques technologiques), 3 chiffres = sous-types."""
    detail = df.select(F.col("code_insee"), F.explode_outer("risques_detail").alias("r")).select(
        "code_insee", F.col("r.num_risque").alias("num"), F.col("r.libelle_risque_long").alias("libelle"),
    )
    family = F.length("num") == 2
    return detail.groupBy("code_insee").agg(
        F.count(F.when(family, 1)).alias("nb_risques"),
        F.sort_array(F.collect_set(F.when(family, F.col("libelle")))).alias("risques"),
        F.max(F.col("num").startswith("11").cast("int")).cast("boolean").alias("risque_inondation"),
        F.max(F.col("num").startswith("12").cast("int")).cast("boolean").alias("risque_mouvement_terrain"),
        F.max(F.col("num").startswith("2").cast("int")).cast("boolean").alias("risque_technologique"),
    ).fillna({"nb_risques": 0, "risque_inondation": False, "risque_mouvement_terrain": False,
              "risque_technologique": False})


def run_risks(date_version: str) -> dict:
    spark = session("immoscope-format-risks")
    src = to_spark_uri(datalake.path("raw", "territory", "risks", date_version, filename="gaspar_risques.json"))
    df = transform_risks(spark.read.option("multiLine", True).json(src)).cache()
    rows = quality.check_table(df, "risques", key=["code_insee"], ranges={"nb_risques": (0, 20)})
    dst = datalake.path("formatted", "territory", "risks", date_version)
    write_parquet(df, dst)
    df.unpersist()
    return {"path": dst, "rows": rows}
