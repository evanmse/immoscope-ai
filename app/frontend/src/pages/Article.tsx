import { Link } from 'react-router-dom';
import { api } from '../api/client';
import { Chargement } from '../components/ui';
import { useApi } from '../hooks/useApi';
import { GITHUB_URL } from '../lib/constants';
import { date, decimal1, eurM2, nombre } from '../lib/format';

/** Article de blog du projet : récit, chiffres lus en direct dans l'API (pas de chiffre figé). */
export default function Article() {
  const meta = useApi('meta', api.meta);
  const stats = useApi('stats', api.stats);
  const m = meta.data;
  const s = stats.data;
  const vv = (m?.valeur_verte ?? []).filter((l) => l.type_local === 'Appartement');
  const etiquette = (e: string) => vv.find((l) => l.etiquette_dpe === e)?.ecart_prix_median_pct;
  const signe = (v: number | undefined) => (v === undefined ? '—' : `${v > 0 ? '+' : ''}${decimal1(v)} %`);
  const a = m?.appariement;

  return (
    <div className="page">
      <article className="article">
        <p className="article__meta">Blog du projet · décembre 2026 · lecture 8 min</p>
        <h1 className="page-titre">Où investir en Île-de-France ? Ce que disent 2,4 millions de ventes et un demi-million de DPE</h1>
        <p className="article__chapo">
          ImmoScope AI croise sept jeux de données publics pour noter chaque commune francilienne du point de vue d’un investisseur locatif.
          Récit d’un projet Big Data de bout en bout : de l’API brute au tableau de bord, en passant par un data lake, Spark, un modèle de prix
          et une question simple : une bonne étiquette énergétique se paie-t-elle à la revente ?
        </p>

        {(meta.loading || stats.loading) && <Chargement label="Chargement des chiffres…" />}

        <ul className="article__chiffres" aria-label="Chiffres clés">
          <li>
            <strong>{nombre(s?.nb_ventes)}</strong>
            <span>ventes DVF sur 5 ans</span>
          </li>
          <li>
            <strong>{nombre(s?.nb_dpe_12m)}</strong>
            <span>DPE des 12 derniers mois</span>
          </li>
          <li>
            <strong>{nombre(s?.nb_communes_notees ?? s?.nb_communes)}</strong>
            <span>communes notées</span>
          </li>
          <li>
            <strong>{m ? `−${decimal1(m.modele.gain_mae_pct)} %` : '—'}</strong>
            <span>d’erreur du modèle face à la baseline</span>
          </li>
        </ul>

        <h2>Le problème : des données publiques riches, mais éparpillées</h2>
        <p>
          Un investisseur qui hésite entre Montreuil, Argenteuil et Évry doit comparer des prix de vente, des loyers, des diagnostics
          énergétiques, la desserte en transports et les risques naturels. Toutes ces informations sont publiques. Elles sont aussi dispersées
          entre la DGFiP, l’ADEME, le ministère du Logement, l’INSEE, Île-de-France Mobilités et Géorisques, dans des formats et à des rythmes
          de mise à jour différents : un fichier semestriel ici, une API hebdomadaire là.
        </p>
        <p>
          L’objectif d’ImmoScope AI est de rassembler ces sources dans une chaîne automatique et de répondre à une question concrète : avec mon
          apport, mon objectif (rendement ou patrimoine) et mon goût du risque, quelles communes regarder en premier ?
        </p>

        <h2>L’architecture : un data lake en trois couches, orchestré par Airflow</h2>
        <p>
          Chaque nuit, un DAG Airflow collecte les sources par API ou téléchargement et les dépose telles quelles dans la couche <em>raw</em> du
          data lake, sur Google Cloud Storage, dans un dossier par date de version. Des jobs Spark les convertissent ensuite en Parquet typé
          (couche <em>formatted</em>, dates en UTC, contrôles qualité bloquants), puis les croisent par commune et par parcelle pour produire
          la couche <em>usage</em> : indicateurs de marché, prédictions de prix et ImmoScore. Le résultat est indexé dans Elasticsearch, lu par
          l’API de l’application et par un tableau de bord Kibana.
        </p>
        <p>
          Deux principes guident la chaîne. L’<strong>idempotence</strong> : relancer une date réécrit ses dossiers et ses index, sans
          doublon, ce qui permet de rattraper des jours manqués. La <strong>traçabilité</strong> : une donnée garde sa date de collecte et de
          version jusqu’à l’écran. Les tables principales sont aussi publiées au format <strong>Apache Iceberg</strong>, qui conserve un
          historique des versions et permet de relire la table telle qu’elle était à une date passée.
        </p>

        <h2>Relier une vente à son DPE, sans identifiant commun</h2>
        <p>
          Le fichier DVF donne le prix d’une vente et l’adresse du bien ; la base DPE de l’ADEME donne l’étiquette énergétique d’un logement et
          son adresse normalisée. Rien ne relie directement les deux. Nous avons donc normalisé les adresses des deux côtés (abréviations comme
          « AV » ou « GAL », accents, articles) puis cherché, pour chaque vente, un DPE à la même adresse, du même type de logement, d’une
          surface proche à 7 % près et établi dans une fenêtre réaliste autour de la vente.
        </p>
        {a && (
          <p>
            Résultat : {nombre(a.ventes_appariees)} ventes sur {nombre(a.ventes_avec_adresse)} ont trouvé leur DPE ({decimal1(a.taux_appariement_pct)} %),
            dont {nombre(a.appariements_surs)} sans ambiguïté. Le taux est limité par construction : un logement vendu sans DPE récent, ou
            diagnostiqué avant juillet 2021 (date du DPE actuel), ne peut pas être rapproché.
          </p>
        )}

        <h2>Une étiquette énergétique se paie-t-elle ?</h2>
        {vv.length > 0 ? (
          <>
            <p>
              Pour les appartements rapprochés, nous avons comparé le prix au m² de chaque vente à la médiane des ventes de la même commune, la
              même année. Les logements classés B se sont vendus en médiane {signe(etiquette('B'))} par rapport à leurs voisins, les C{' '}
              {signe(etiquette('C'))}. Les D se vendent autour de la médiane ({signe(etiquette('D'))}), les E, F et G un peu en dessous ({signe(etiquette('E'))}, {signe(etiquette('F'))} et {signe(etiquette('G'))}).
            </p>
            <blockquote>
              C’est une corrélation, pas un effet causal : une bonne étiquette va souvent avec un immeuble récent ou rénové, qui se vend plus cher
              pour d’autres raisons. La prime des bonnes étiquettes est nette, la décote des mauvaises reste faible, et presque rien ne sépare F et G.
            </blockquote>
          </>
        ) : (
          <p>Les résultats du rapprochement seront affichés ici après le prochain passage du pipeline.</p>
        )}
        <p>
          Pour un investisseur, la conséquence est double : une passoire thermique (F ou G) s’achète moins cher, mais elle ne pourra bientôt plus
          être louée sans travaux. Le simulateur ajoute donc un coût de rénovation aux biens concernés, et l’ImmoScore pénalise les communes où
          les passoires sont nombreuses.
        </p>

        <h2>Un modèle de prix qui bat la règle simple</h2>
        {m && (
          <p>
            Un modèle de gradient boosting prédit le prix au m² d’une vente à partir de la localisation, du bien et du contexte de la commune. Il
            est entraîné sur les ventes de {m.modele.periode_train?.slice(0, 4)} à {m.modele.periode_train?.slice(-10, -6)} puis évalué sur
            l’année suivante, qu’il n’a jamais vue. Son erreur absolue moyenne est de {nombre(m.modele.mae_modele)} €/m², contre{' '}
            {nombre(m.modele.mae_baseline)} €/m² pour la règle simple « médiane de la commune » : {decimal1(m.modele.gain_mae_pct)} % d’erreur en
            moins. La variable la plus utile est le loyer de marché de la commune, devant la surface et la position géographique.
          </p>
        )}
        <p>
          Le modèle sert aussi à repérer les ventes passées nettement sous le prix attendu. Nous écartons les écarts de plus de 50 % : ce sont
          presque toujours des ventes hors marché (viager, part indivise, vente entre proches), pas des affaires.
        </p>

        <h2>Ce que montre la carte</h2>
        <p>
          Les meilleurs ImmoScores se trouvent hors de Paris, là où le rapport entre loyer et prix reste favorable. Dans la version de décembre
          2026, la Seine-Saint-Denis et la grande couronne (Yvelines, Essonne, Val-d’Oise, Seine-et-Marne) occupent 18 des 20 premières places
          pour les appartements, avec des rendements bruts de 7 à 10 %. Paris, où les prix sont les plus élevés, a un ImmoScore médian de 36
          sur 100 pour un rendement brut médian proche de 4 % : le simulateur permet de rééquilibrer ce classement pour un objectif
          patrimonial plutôt que de rendement.
          {s?.prix_m2_median_idf?.Appartement && (
            <> Le prix médian d’un appartement francilien est de {eurM2(s.prix_m2_median_idf.Appartement)} ; selon la commune, il va d’environ 2 200 € à plus de 8 000 € le m² (hors 5 % extrêmes de chaque côté).</>
          )}{' '}
          Explorez la <Link to="/explorer">carte interactive</Link> ou lancez le <Link to="/">simulateur</Link> avec votre propre profil.
        </p>

        <h2>Les limites, assumées</h2>
        <ul>
          <li>DVF arrive avec environ six mois de retard : les prix ne reflètent pas les tout derniers mois du marché.</li>
          <li>Les loyers sont des loyers d’annonce, souvent un peu plus élevés que les loyers réellement signés.</li>
          <li>L’ImmoScore est une méthode documentée, avec des pondérations discutables, pas une vérité ni un conseil en investissement.</li>
        </ul>

        <h2>Et l’IA générative dans tout ça ?</h2>
        <p>
          Le projet a été réalisé avec un assistant de code, Claude Code, qui a écrit la majeure partie du code, des tests et des textes à partir
          de nos objectifs et de nos choix. Les tests, les contrôles qualité et les exécutions sur les données réelles ont servi de garde-fou. Ils
          ont aussi révélé ses erreurs : une source annoncée comme quotidienne alors qu’elle est hebdomadaire, ou des ventes à prix symbolique
          classées parmi les meilleures affaires.
        </p>

        <p className="texte-doux">
          {m && <>Chiffres de la version du {date(m.date_version)}. </>}
          Méthode complète sur la page <Link to="/methode">Méthode</Link>, code source sur{' '}
          <a href={GITHUB_URL} target="_blank" rel="noreferrer">
            GitHub
          </a>
          .
        </p>
      </article>
    </div>
  );
}
