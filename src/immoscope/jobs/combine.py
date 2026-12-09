"""formatted/* -> usage : indicateurs de marché par commune x type de bien (Spark).

Croise les 7 sources formatées du jour :
- DVF : prix au m² (médiane 12 mois, quartiles), volumes, évolution sur 1 et 3 ans ;
- Carte des loyers : loyer d'annonce au m² -> rendement brut ;
- DPE ADEME : part de passoires thermiques, consommation, âge du bâti ;
- INSEE : croissance démographique, niveau de vie, vacance, part de locataires, emplois ;
- geo.api.gouv.fr : centre et population des communes ;
- IDF Mobilités : gare la plus proche, nombre de gares à moins de 1,5 km ;
- Géorisques : familles de risques recensées.

Sorties (usage) :
- real_estate/market_indicators : une ligne par commune x type (Appartement, Maison) ;
- real_estate/price_history : médiane annuelle du prix au m² ;
- energy/dpe_daily : DPE par jour, commune et étiquette (suivi quotidien du tableau de bord).
"""

from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from immoscope import datalake, quality
from immoscope.jobs.spark import read_parquet, session, write_parquet
from immoscope.sources.common import departments

TYPES = ("Appartement", "Maison")
PRICE_M2_BOUNDS = (500, 40_000)
STATION_RADIUS_KM = 1.5
MIN_SALES = 5


def _fmt(spark, group: str, entity: str, dv: str) -> DataFrame:
    return read_parquet(spark, datalake.path("formatted", group, entity, dv))


def haversine_km(lat1, lon1, lat2, lon2):
    """Distance orthodromique en km entre deux colonnes de coordonnées en degrés."""
    dlat = F.radians(lat2 - lat1)
    dlon = F.radians(lon2 - lon1)
    a = F.pow(F.sin(dlat / 2), 2) + F.cos(F.radians(lat1)) * F.cos(F.radians(lat2)) * F.pow(F.sin(dlon / 2), 2)
    return F.lit(2 * 6371.0) * F.asin(F.sqrt(a))


def clean_sales(tx: DataFrame) -> DataFrame:
    """Ventes d'un seul logement avec un prix au m² plausible."""
    lo, hi = PRICE_M2_BOUNDS
    return tx.where(
        F.col("prix_m2").isNotNull() & F.col("type_local").isin(*TYPES) & F.col("prix_m2").between(lo, hi)
    )


def sales_indicators(sales: DataFrame, ref_date) -> DataFrame:
    """Statistiques de prix par commune x type sur des fenêtres glissantes de 12 mois."""
    days = F.datediff(F.lit(ref_date), F.col("date_mutation_utc"))
    w12, w24 = days < 365, days < 730
    prev12 = (days >= 365) & (days < 730)
    ago3 = (days >= 3 * 365) & (days < 4 * 365)

    def med(cond):
        return F.percentile_approx(F.when(cond, F.col("prix_m2")), 0.5, 1000)

    agg = sales.groupBy("code_insee", "type_local").agg(
        F.count(F.when(w12, 1)).alias("nb_ventes_12m"),
        F.count(F.when(w24, 1)).alias("nb_ventes_24m"),
        F.count(F.lit(1)).alias("nb_ventes_total"),
        med(w12).alias("_med12"),
        med(w24).alias("_med24"),
        F.percentile_approx(F.when(w12, F.col("prix_m2")), [0.25, 0.75], 1000).alias("_q12"),
        F.percentile_approx(F.when(w24, F.col("prix_m2")), [0.25, 0.75], 1000).alias("_q24"),
        F.percentile_approx(F.when(w24, F.col("surface_reelle_bati")), 0.5, 1000).alias("surface_mediane"),
        med(prev12).alias("_med_prev12"),
        F.count(F.when(prev12, 1)).alias("_n_prev12"),
        med(ago3).alias("_med_ago3"),
        F.count(F.when(ago3, 1)).alias("_n_ago3"),
    )
    enough12 = F.col("nb_ventes_12m") >= MIN_SALES
    enough24 = F.col("nb_ventes_24m") >= MIN_SALES
    out = agg.select(
        "code_insee", "type_local", "nb_ventes_12m", "nb_ventes_24m", "nb_ventes_total", "surface_mediane",
        F.round(F.when(enough12, F.col("_med12")).when(enough24, F.col("_med24")), 0).alias("prix_m2_median"),
        F.round(F.when(enough12, F.col("_q12")[0]).when(enough24, F.col("_q24")[0]), 0).alias("prix_m2_p25"),
        F.round(F.when(enough12, F.col("_q12")[1]).when(enough24, F.col("_q24")[1]), 0).alias("prix_m2_p75"),
        F.when(enough12, F.lit("12 mois")).when(enough24, F.lit("24 mois")).alias("fenetre_prix"),
        F.when(enough12 & (F.col("_n_prev12") >= MIN_SALES),
               F.round((F.col("_med12") / F.col("_med_prev12") - 1) * 100, 1)).alias("evolution_prix_1an_pct"),
        F.when(enough12 & (F.col("_n_ago3") >= MIN_SALES),
               F.round((F.pow(F.col("_med12") / F.col("_med_ago3"), 1 / 3) - 1) * 100, 2))
        .alias("evolution_prix_annuelle_pct"),
    )
    return out


def price_history(sales: DataFrame) -> DataFrame:
    return (
        sales.withColumn("annee", F.year("date_mutation_utc"))
        .groupBy("code_insee", "type_local", "annee")
        .agg(F.round(F.percentile_approx("prix_m2", 0.5, 1000), 0).alias("prix_m2_median"),
             F.count(F.lit(1)).alias("nb_ventes"))
        .where(F.col("nb_ventes") >= MIN_SALES)
    )


def rent_indicators(rents: DataFrame) -> DataFrame:
    """Loyer pertinent par type : 'appartement' pour Appartement, 'maison' pour Maison."""
    base = rents.where(F.col("type_bien").isin("appartement", "maison")).select(
        "code_insee",
        F.when(F.col("type_bien") == "appartement", "Appartement").otherwise("Maison").alias("type_local"),
        "loyer_m2", "loyer_m2_bas", "loyer_m2_haut",
        F.col("niveau_prediction").alias("loyer_precision"),
        F.col("nb_annonces_commune").alias("loyer_nb_annonces"),
    )
    by_size = rents.groupBy("code_insee").agg(
        F.max(F.when(F.col("type_bien") == "appartement_1_2_pieces", F.col("loyer_m2"))).alias("loyer_m2_t1_t2"),
        F.max(F.when(F.col("type_bien") == "appartement_3_pieces_plus", F.col("loyer_m2"))).alias("loyer_m2_t3_plus"),
    ).withColumn("type_local", F.lit("Appartement"))
    return base.join(by_size, ["code_insee", "type_local"], "left")


def dpe_indicators(dpe: DataFrame) -> DataFrame:
    """Profil énergétique par commune et par type (repli sur tous types si < 20 DPE)."""
    typed = dpe.where(F.col("type_batiment").isin("appartement", "maison")).withColumn(
        "type_local", F.when(F.col("type_batiment") == "appartement", "Appartement").otherwise("Maison"))
    everything = dpe.withColumn("type_local", F.lit("*"))

    def stats(df):
        aggs = [
            F.count(F.lit(1)).alias("nb_dpe_12m"),
            F.round(F.avg(F.col("passoire_thermique").cast("double")) * 100, 1).alias("part_passoires_pct"),
            F.round(F.avg(F.col("etiquette_dpe").isin("A", "B").cast("double")) * 100, 1).alias("part_dpe_ab_pct"),
            F.percentile_approx("conso_ep_m2", 0.5, 1000).alias("conso_m2_mediane"),
            F.percentile_approx("annee_construction", 0.5, 1000).alias("annee_construction_mediane"),
        ]
        aggs += [
            F.round(F.avg((F.col("etiquette_dpe") == lab).cast("double")) * 100, 1).alias(f"dpe_{lab.lower()}_pct")
            for lab in "ABCDEFG"
        ]
        return df.groupBy("code_insee", "type_local").agg(*aggs)

    typed_stats = stats(typed)
    all_stats = stats(everything).drop("type_local")
    cols = [c for c in all_stats.columns if c != "code_insee"]
    grid = typed_stats.select("code_insee", "type_local")
    for t in TYPES:
        grid = grid.unionByName(all_stats.select("code_insee").withColumn("type_local", F.lit(t)))
    grid = grid.distinct()
    joined = grid.join(typed_stats, ["code_insee", "type_local"], "left").join(
        all_stats.select("code_insee", *[F.col(c).alias(f"_all_{c}") for c in cols]), "code_insee", "left")
    use_typed = F.col("nb_dpe_12m") >= 20
    return joined.select(
        "code_insee", "type_local",
        *[F.when(use_typed, F.col(c)).otherwise(F.col(f"_all_{c}")).alias(c) for c in cols],
        F.when(use_typed, F.lit("type de bien")).otherwise(F.lit("tous logements")).alias("dpe_perimetre"),
    )


def territory_indicators(insee: DataFrame) -> DataFrame:
    years = F.col("annee_population") - F.col("annee_population_base")
    return insee.select(
        "code_insee",
        F.col("population").alias("population_insee"),
        F.round((F.pow(F.col("population") / F.col("population_base"), 1 / years) - 1) * 100, 2)
        .alias("croissance_pop_annuelle_pct"),
        F.col("niveau_vie_median"),
        F.col("taux_pauvrete_pct"),
        F.round(F.col("logements_vacants") / F.col("logements") * 100, 1).alias("taux_vacance_pct"),
        F.round((1 - F.col("residences_principales_proprietaires") / F.col("residences_principales")) * 100, 1)
        .alias("part_locataires_pct"),
        F.round(F.col("population") / F.col("superficie_km2"), 0).alias("densite_hab_km2"),
        F.round(F.col("emplois_salaries") / F.col("population_15_64"), 2).alias("emplois_par_actif"),
    )


def transport_indicators(communes: DataFrame, stations: DataFrame) -> DataFrame:
    zones = stations.groupBy("zone_id").agg(
        F.first("nom_station").alias("nom_station"), F.avg("latitude").alias("s_lat"),
        F.avg("longitude").alias("s_lon"), F.collect_set("mode").alias("modes"),
    )
    pairs = communes.select("code_insee", "latitude", "longitude").crossJoin(F.broadcast(zones)).withColumn(
        "d", haversine_km(F.col("latitude"), F.col("longitude"), F.col("s_lat"), F.col("s_lon")))
    nearest = pairs.groupBy("code_insee").agg(
        F.min_by("nom_station", "d").alias("gare_proche"),
        F.round(F.min("d"), 2).alias("distance_gare_km"),
        F.count(F.when(F.col("d") <= STATION_RADIUS_KM, 1)).alias("nb_gares_1500m"),
        F.max(F.when(F.col("d") <= STATION_RADIUS_KM,
                     F.array_contains("modes", "METRO") | F.array_contains("modes", "RER"))
              .cast("int")).alias("_heavy"),
    )
    return nearest.withColumn("metro_rer_1500m", F.coalesce(F.col("_heavy"), F.lit(0)).cast("boolean")).drop("_heavy")


def risk_indicators(risks: DataFrame, codes: DataFrame) -> DataFrame:
    """Paris : les risques sont déclarés sur 75056, recopiés sur chaque arrondissement."""
    keyed = codes.select("code_insee").withColumn(
        "_risk_code", F.when(F.col("code_insee").startswith("751"), F.lit("75056")).otherwise(F.col("code_insee")))
    own = keyed.join(risks.withColumnRenamed("code_insee", "_own"), keyed.code_insee == F.col("_own"), "left")
    has_own = F.col("_own").isNotNull()
    paris = risks.select(*[F.col(c).alias(f"_p_{c}") for c in risks.columns])
    joined = own.join(paris, F.col("_risk_code") == F.col("_p_code_insee"), "left")
    cols = [c for c in risks.columns if c != "code_insee"]
    return joined.select(
        "code_insee", *[F.when(has_own, F.col(c)).otherwise(F.col(f"_p_{c}")).alias(c) for c in cols])


def dpe_daily(dpe: DataFrame, communes: DataFrame) -> DataFrame:
    return (
        dpe.groupBy(F.to_date("date_etablissement_utc").alias("date"), "code_insee", "code_departement",
                    "etiquette_dpe", "type_batiment")
        .agg(F.count(F.lit(1)).alias("nb_dpe"))
        .join(communes.select("code_insee", "nom_commune", "latitude", "longitude"), "code_insee", "left")
    )


def build(spark, dv: str) -> dict[str, DataFrame]:
    deps = departments()
    tx = _fmt(spark, "real_estate", "transactions", dv).where(F.col("code_departement").isin(*deps))
    sales = clean_sales(tx).cache()
    ref_date = sales.agg(F.max("date_mutation_utc")).first()[0]
    if ref_date is None:
        raise quality.DataQualityError("combinaison : aucune vente exploitable")

    # Paris 75056 n'a pas de ventes : DVF, loyers et DPE raisonnent par arrondissement.
    communes = _fmt(spark, "territory", "communes", dv).where(
        F.col("code_departement").isin(*deps) & (F.col("code_insee") != "75056")).cache()
    grid = communes.crossJoin(spark.createDataFrame([(t,) for t in TYPES], ["type_local"]))

    indicators = (
        grid.join(sales_indicators(sales, ref_date), ["code_insee", "type_local"], "left")
        .join(rent_indicators(_fmt(spark, "real_estate", "rents", dv)), ["code_insee", "type_local"], "left")
        .join(dpe_indicators(_fmt(spark, "energy", "dpe", dv)), ["code_insee", "type_local"], "left")
        .join(territory_indicators(_fmt(spark, "territory", "insee_indicators", dv)), "code_insee", "left")
        .join(transport_indicators(communes, _fmt(spark, "mobility", "stations", dv)), "code_insee", "left")
        .join(risk_indicators(_fmt(spark, "territory", "risks", dv), communes), "code_insee", "left")
        .withColumn("rendement_brut_pct",
                    F.round(F.col("loyer_m2") * 12 / F.col("prix_m2_median") * 100, 2))
        .withColumn("date_reference_ventes", F.lit(ref_date).cast("date"))
        .withColumn("date_version", F.lit(dv))
    )
    return {
        "market_indicators": indicators,
        "price_history": price_history(sales).join(
            communes.select("code_insee", "nom_commune", "code_departement"), "code_insee", "inner"),
        "dpe_daily": dpe_daily(_fmt(spark, "energy", "dpe", dv), communes),
    }


def run(date_version: str) -> dict:
    spark = session("immoscope-combine")
    tables = build(spark, date_version)
    ind = tables["market_indicators"].cache()
    rows = quality.check_table(
        ind, "market_indicators", key=["code_insee", "type_local"],
        not_null=("nom_commune", "latitude", "longitude"),
        ranges={"rendement_brut_pct": (0.5, 20), "prix_m2_median": PRICE_M2_BOUNDS}, max_out_of_range=0.01,
    )
    with_price = ind.where(F.col("prix_m2_median").isNotNull()).count()
    if with_price < rows * 0.3:
        raise quality.DataQualityError(f"market_indicators : prix connu pour {with_price}/{rows} lignes seulement")
    out = {"rows": rows, "with_price": with_price}
    targets = {
        "market_indicators": ("real_estate", "market_indicators"),
        "price_history": ("real_estate", "price_history"),
        "dpe_daily": ("energy", "dpe_daily"),
    }
    for name, (group, entity) in targets.items():
        dst = datalake.path("usage", group, entity, date_version)
        write_parquet(tables[name].coalesce(4), dst)
        out[name] = dst
    ind.unpersist()
    return out
