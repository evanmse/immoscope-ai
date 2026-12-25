// Vidéo de démonstration (moins de 10 minutes) : navigation enregistrée par Playwright,
// voix off française (synthèse vocale macOS `say`), montage ffmpeg.
//   node video.mjs                 -> video/ImmoScope_AI_demo.mp4
// Airflow et Kibana sont filmés si une session existe (.session.json, créée par login.mjs),
// sinon remplacés par une diapositive. Les chiffres cités sont lus dans l'API en ligne.
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, renameSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import { launch, sessionValide, APP, AIRFLOW, KIBANA } from './browser.mjs';

const OUT = 'video';
const VOICE = process.env.VOICE ?? 'Thomas';
const RATE = process.env.RATE ?? '182';
const W = 1280;
const H = 720;
rmSync(OUT, { recursive: true, force: true });
mkdirSync(join(OUT, 'voix'), { recursive: true });

const api = async (p) => (await fetch(`${APP}${p}`)).json();
const meta = await api('/api/meta');
const stats = await api('/api/stats');
const browser = await launch();
const session = await sessionValide(browser); // sinon : captures d'écran déjà prises, sinon diapositives
const res = existsSync('resultats.json') ? JSON.parse(readFileSync('resultats.json', 'utf8')) : {};

// Espaces fines insécables -> espaces simples (rendues partout, lues correctement par `say`).
const fr = (v, d = 0) => Number(v).toLocaleString('fr-FR', { maximumFractionDigits: d, minimumFractionDigits: d })
  .replace(/[\u202f\u00a0]/g, ' ');
const millions = (v) => `${fr(v / 1e6, 1)} millions`;
const m = meta.modele;
const vv = (meta.valeur_verte ?? []).filter((l) => l.type_local === 'Appartement');
const ecart = (e) => {
  const v = vv.find((l) => l.etiquette_dpe === e)?.ecart_prix_median_pct;
  return v === undefined ? null : `${v > 0 ? 'plus' : 'moins'} ${fr(Math.abs(v), 0)} pour cent`;
};
const a = meta.appariement ?? {};

// ------------------------------------------------------------------ diapositives

const svg = existsSync('architecture.svg') ? readFileSync('architecture.svg', 'utf8') : '';
const slide = (titre, corps, sur = 'ImmoScope AI') => `<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><style>
  body{margin:0;width:${W}px;height:${H}px;display:flex;flex-direction:column;justify-content:center;padding:0 90px;box-sizing:border-box;
       font-family:Inter,"Helvetica Neue",Arial,sans-serif;background:#f4f5f8;color:#1a2130}
  .sur{text-transform:uppercase;letter-spacing:2px;color:#7f8797;font-size:15px;margin:0 0 12px}
  h1{font-size:46px;margin:0 0 22px;color:#2f3c8f;letter-spacing:-0.5px} h1.grand{font-size:72px}
  p,li{font-size:25px;line-height:1.45;margin:0 0 10px} ul{padding-left:28px;margin:0}
  .chiffres{display:flex;gap:18px;margin-top:20px}.chiffres div{flex:1;background:#fff;border:1px solid #e3e6ec;border-radius:12px;padding:16px 18px}
  .chiffres b{display:block;font-size:32px;color:#2f3c8f}.chiffres span{font-size:16px;color:#566072}
  .svg svg{width:100%;height:auto;background:#fff;border-radius:10px}
  table{border-collapse:collapse;font-size:21px;width:100%}td,th{padding:7px 12px;border-bottom:1px solid #e3e6ec;text-align:left}
  .r{text-align:right} code{font-family:Menlo,monospace;font-size:20px;background:#eef0fa;padding:2px 6px;border-radius:4px}
</style></head><body><p class="sur">${sur}</p>${titre ? `<h1>${titre}</h1>` : ''}${corps}</body></html>`;

// Capture réelle affichée plein cadre : zone [x, y, largeur, hauteur] en pixels CSS d'une page large de 1440.
const capture = (nom) => (existsSync(`captures/${nom}.png`) ? `data:image/png;base64,${readFileSync(`captures/${nom}.png`).toString('base64')}` : null);
const vue = (src, [x, y, w, h], cible = Math.min(W / w, H / h)) => `<!DOCTYPE html><html><body style="margin:0;background:#f4f5f8;height:${H}px;display:grid;place-items:center">
  <div style="width:${w * cible}px;height:${h * cible}px;overflow:hidden;position:relative"><img id="i" src="${src}" style="position:absolute;width:${1440 * cible}px;left:${-x * cible}px;top:${-y * cible}px"></div></body></html>`;
const imgAirflow = capture('airflow-graphe');
const imgKibana = capture('kibana-dashboard-long');

const lignesVV = vv.map((l) => `<tr><td>${l.etiquette_dpe}</td><td class="r">${fr(l.nb_ventes)}</td>`
  + `<td class="r">${l.ecart_prix_median_pct > 0 ? '+' : ''}${fr(l.ecart_prix_median_pct, 1)} %</td></tr>`).join('');

// ------------------------------------------------------------------ scènes

const pause = (p, ms) => p.waitForTimeout(ms);
const defile = async (p, total, pas = 6, delai = 700) => {
  for (let i = 0; i < pas; i++) { await p.mouse.wheel(0, total / pas); await pause(p, delai); }
};
// Chargement d'une page : fait dans `avant`, donc coupé au montage (pas d'écran vide).
const aller = (p, url, until = 'networkidle') => p.goto(url, { waitUntil: until, timeout: 60_000 }).catch(() => {});
const vers = (p, ancre) => p.locator(ancre).evaluate((e) => e.scrollIntoView({ block: 'start' })).catch(() => {});

const scenes = [
  {
    voix: `Bonjour. Voici ImmoScope AI, un projet Big Data qui répond à une question simple : où investir dans l'immobilier locatif en Île-de-France ? `
      + `Nous croisons sept jeux de données publics, ${millions(stats.nb_ventes)} de ventes et un demi-million de diagnostics énergétiques, pour noter chaque commune.`,
    run: (p) => p.setContent(slide('', `<h1 class="grand">ImmoScope AI</h1><p>Où investir dans l’immobilier locatif en Île-de-France ?</p>
      <div class="chiffres"><div><b>${fr(stats.nb_ventes)}</b><span>ventes DVF sur 5 ans</span></div>
      <div><b>${fr(stats.nb_dpe_12m)}</b><span>DPE des 12 derniers mois</span></div>
      <div><b>${fr(stats.nb_communes_notees)}</b><span>communes notées</span></div>
      <div><b>7</b><span>sources ouvertes</span></div></div>`, 'Projet Big Data · démonstration')),
  },
  {
    voix: `L'architecture suit le modèle du data lake. Un DAG Airflow quotidien collecte les sources par API et les dépose telles quelles dans la couche raw, sur Google Cloud Storage. `
      + `Des jobs Spark les convertissent en Parquet typé, avec des dates en UTC et des contrôles qualité bloquants : c'est la couche formatted. `
      + `Ils les croisent ensuite pour produire la couche usage : indicateurs par commune, rapprochement des ventes avec les diagnostics, prédictions de prix et ImmoScore. `
      + `Le résultat est indexé dans Elasticsearch, puis exposé dans Kibana et dans une application web.`,
    run: (p) => p.setContent(slide('Architecture', `<div class="svg">${svg}</div>`)),
  },
  session ? {
    voix: `Voici le DAG dans Airflow. On retrouve les cinq étapes : ingestion, formatage, usage, publication en tables Iceberg, puis exposition. `
      + `Les jobs Spark partagent un pool de deux places pour tenir en mémoire, chaque tâche a deux reprises, et un échec envoie une notification avec le lien vers le journal.`,
    avant: async (p) => {
      await aller(p, `${AIRFLOW}/dags/immoscope_pipeline/grid?tab=graph`);
      await p.getByLabel(/expand all task groups/i).first().click({ timeout: 8000 }).catch(() => {});
      await pause(p, 2500);
      await p.getByLabel(/fit view/i).first().click({ timeout: 5000 }).catch(() => {});
      await pause(p, 1000);
    },
    run: (p) => pause(p, 3000),
  } : {
    voix: `Le DAG Airflow enchaîne cinq étapes : ingestion, formatage, usage, publication en tables Iceberg, puis exposition. `
      + `Les jobs Spark partagent un pool de deux places, chaque tâche a deux reprises, et un échec envoie une notification avec le lien vers le journal.`,
    run: (p) => p.setContent(imgAirflow ? vue(imgAirflow, [500, 0, 940, 565]) : slide('Le DAG Airflow', `<ul><li><b>Ingestion</b> : DVF, DPE ADEME, loyers, INSEE, communes, gares, Géorisques</li>
      <li><b>Formatage</b> Spark : Parquet, UTC, contrôles qualité</li><li><b>Usage</b> : combinaison, ventes x DPE, modèle de prix, ImmoScore</li>
      <li><b>Lakehouse</b> : tables Apache Iceberg</li><li><b>Exposition</b> : Elasticsearch puis Kibana</li></ul>`)),
  },
  (session || imgAirflow) && {
    voix: `La vue en grille montre l'historique des exécutions. Chaque run utilise sa date comme version : relancer ou rattraper une date réécrit ses dossiers et ses index, sans doublon. `
      + (res.rattrapage ? `Nous l'avons vérifié en rattrapant deux dates passées, puis en relançant l'une d'elles une seconde fois : les tables sont identiques, valeur par valeur.` : ''),
    avant: async (p) => { if (session) { await aller(p, `${AIRFLOW}/dags/immoscope_pipeline/grid`); await pause(p, 2000); } },
    run: async (p) => {
      if (!session) return p.setContent(vue(imgAirflow, [0, 0, 500, 565]));
      await pause(p, 4000); await defile(p, 500, 3, 1200);
    },
  },
  {
    voix: `Dans le data lake, chaque fichier suit la convention data, couche, groupe, entité, date de version, puis partition. `
      + `Les tables principales sont aussi publiées au format Apache Iceberg, qui garde un historique des versions et permet de relire une table telle qu'elle était lors d'un run passé.`,
    run: (p) => p.setContent(slide('Data lake sur GCS', `<p><code>gs://immoscope-ai-datalake/data/&lt;couche&gt;/&lt;groupe&gt;/&lt;entité&gt;/&lt;dateVersion&gt;/&lt;partition&gt;</code></p>
      <ul><li><code>data/raw/energy/dpe/2026-12-23/code_departement=93/</code></li>
      <li><code>data/formatted/real_estate/transactions/2026-12-23/code_departement=75/</code></li>
      <li><code>data/usage/real_estate/opportunity_scores/2026-12-23/</code></li>
      <li><code>iceberg/usage/opportunity_scores/</code> : snapshots, time travel</li></ul>`)),
  },
  (session || imgKibana) ? {
    voix: `Le tableau de bord Kibana est importé automatiquement par le DAG. Il montre les indicateurs clés, la carte de l'ImmoScore, le classement des communes, `
      + (session ? `le nombre de diagnostics établis par jour, la comparaison du modèle avec la baseline, et la valeur verte par étiquette énergétique.`
        : `puis le nombre de diagnostics établis par jour, la répartition des étiquettes énergétiques, et les rendements par département.`),
    avant: async (p) => {
      if (session) { await aller(p, `${KIBANA}/app/dashboards#/view/immoscope-dashboard`, 'load'); await pause(p, 18_000); }
      else { await p.setContent(vue(imgKibana, [0, 0, 1440, 810])); await pause(p, 800); }
    },
    run: async (p) => {
      await pause(p, 6000);
      if (!session) { // capture de 1440 x 1800 : glissement lent jusqu'en bas
        await p.evaluate((k) => { const i = document.getElementById('i'); i.style.transition = 'top 9s ease-in-out'; i.style.top = `${-990 * k}px`; }, W / 1440);
        return;
      }
      await p.mouse.move(W - 8, H / 2); await defile(p, 2400, 8, 1200);
    },
  } : null,
  {
    voix: `Passons à l'application. Le simulateur part du profil de l'investisseur : apport, revenus, objectif et tolérance au risque. `
      + `Il classe les communes et calcule pour chacune la mensualité, le cash-flow, le rendement net et le taux d'endettement.`,
    avant: async (p) => { await aller(p, `${APP}/`); await pause(p, 1000); },
    run: async (p) => {
      await pause(p, 2500);
      await defile(p, 900, 4, 900);
      await p.getByRole('radio', { name: 'Patrimoine' }).first().click().catch(() => {});
      await pause(p, 2500);
    },
  },
  {
    voix: `L'explorateur affiche l'ImmoScore de chaque commune sur une carte. En vert, les communes où le loyer est élevé par rapport au prix, avec une bonne desserte et peu de risques.`,
    avant: async (p) => { await aller(p, `${APP}/explorer`); await pause(p, 2500); },
    run: async (p) => {
      await pause(p, 3000);
      await p.mouse.move(W / 2 + 120, H / 2 + 40);
      await pause(p, 2500);
      await p.mouse.move(W / 2 + 40, H / 2 - 20, { steps: 25 });
    },
  },
  {
    voix: `Chaque commune a sa fiche. Ici Bobigny : les six composantes du score, l'évolution des prix, les loyers, la gare la plus proche, `
      + `et les ventes passées nettement sous le prix prédit par le modèle.`,
    avant: async (p) => { await aller(p, `${APP}/commune/93008`); await pause(p, 1000); },
    run: async (p) => { await pause(p, 3000); await defile(p, 1800, 6, 1100); },
  },
  {
    voix: `Le résultat le plus original vient du rapprochement entre ventes et diagnostics. Aucun identifiant ne relie les deux bases : nous normalisons les adresses `
      + `puis cherchons, pour chaque vente, le diagnostic du même logement, à surface proche et à une date cohérente. `
      + `${a.ventes_appariees ? `${fr(a.ventes_appariees)} ventes ont ainsi trouvé leur diagnostic.` : ''}`,
    avant: async (p) => { await aller(p, `${APP}/methode`); await vers(p, '#dpe-dvf'); await pause(p, 800); },
    run: async (p) => { await pause(p, 6000); await defile(p, 500, 3, 1500); },
  },
  {
    voix: vv.length
      ? `Résultat : à commune, type et année égaux, un appartement classé B se vend ${ecart('B')} par rapport aux ventes comparables, un appartement classé C ${ecart('C')}, `
        + `tandis qu'un appartement classé F se vend ${ecart('F')}. C'est une corrélation et non un effet causal : les bonnes étiquettes vont souvent avec des immeubles récents.`
      : `Les résultats de la valeur verte seront affichés après le prochain passage du pipeline.`,
    run: (p) => p.setContent(slide('Valeur verte des appartements', `<table><tr><th>Étiquette</th><th class="r">Ventes rapprochées</th>
      <th class="r">Écart au prix médian de la commune</th></tr>${lignesVV}</table>`)),
  },
  {
    voix: `Côté machine learning, un modèle de gradient boosting prédit le prix au mètre carré. Évalué sur l'année ${m.periode_test?.slice(0, 4)}, qu'il n'a jamais vue, `
      + `il se trompe en moyenne de ${fr(m.mae_modele)} euros par mètre carré, contre ${fr(m.mae_baseline)} pour la médiane de la commune : ${fr(m.gain_mae_pct, 0)} pour cent d'erreur en moins.`,
    avant: async (p) => { await aller(p, `${APP}/methode`); await vers(p, '#modele'); await pause(p, 800); },
    run: async (p) => { await pause(p, 5000); await defile(p, 400, 3, 1500); },
  },
  {
    voix: `Le projet est déployé sur Google Cloud : une machine virtuelle fait tourner la stack Docker, et les adresses publiques en web point app passent par Firebase Hosting. `
      + `Kibana et Airflow sont protégés par des comptes, dont un compte de démonstration en lecture seule. La machine coûte environ quinze centimes de l'heure.`,
    run: (p) => p.setContent(slide('Déploiement et exploitation', `<ul><li><b>Une commande</b> : <code>docker compose up</code></li>
      <li><b>Cloud</b> : VM Compute Engine, data lake GCS, Firebase Hosting + Cloud Run</li>
      <li><b>Qualité</b> : contrôles bloquants entre les couches</li><li><b>Idempotence</b> : réécriture par date, alias Elasticsearch</li>
      <li><b>Alertes</b> : échec ou SLA dépassé vers une notification push</li><li><b>Coût</b> : environ 0,15 €/h, VM arrêtable entre deux démos</li></ul>`)),
  },
  {
    voix: `Enfin, l'article de blog raconte le projet et ses résultats pour un public non technique. `
      + `Une grande partie du code a été écrite avec un assistant, Claude Code, puis contrôlée par des tests et des exécutions sur les données réelles. Merci de votre attention.`,
    avant: async (p) => { await aller(p, `${APP}/article`); await pause(p, 1000); },
    run: async (p) => { await pause(p, 2500); await defile(p, 1600, 5, 1100); },
  },
].filter(Boolean);

// ------------------------------------------------------------------ voix off

const duree = (f) => Number(execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', f]).toString());
scenes.forEach((s, i) => {
  s.audio = join(OUT, 'voix', `${String(i).padStart(2, '0')}.aiff`);
  execFileSync('say', ['-v', VOICE, '-r', RATE, '-o', s.audio, s.voix]);
  s.duree = duree(s.audio);
});
const totalVoix = scenes.reduce((t, s) => t + s.duree, 0);
console.log(`${scenes.length} scènes, voix off ${fr(totalVoix / 60, 1)} min`);

// ------------------------------------------------------------------ enregistrement

const context = await browser.newContext({
  viewport: { width: W, height: H }, storageState: session, locale: 'fr-FR',
  recordVideo: { dir: OUT, size: { width: W, height: H } },
});
const page = await context.newPage();
const t0 = Date.now();
for (const s of scenes) {
  if (s.avant) await s.avant(page);
  s.debut = (Date.now() - t0) / 1000;
  const fin = Date.now() + s.duree * 1000 + 700;
  await s.run(page);
  const reste = fin - Date.now();
  if (reste > 0) await page.waitForTimeout(reste);
  s.fin = (Date.now() - t0) / 1000;
}
const brut = await page.video().path();
await context.close();
await browser.close();
renameSync(brut, join(OUT, 'brut.webm'));

// ------------------------------------------------------------------ montage

// Seul l'intervalle [debut, fin] de chaque scène est gardé ; la voix suit la position après coupe.
let position = 0;
for (const s of scenes) { s.position = position; position += s.fin - s.debut; }
const entrees = scenes.flatMap((s) => ['-i', s.audio]);
const images = scenes.map((s, i) => `[0:v]trim=start=${s.debut.toFixed(3)}:end=${s.fin.toFixed(3)},setpts=PTS-STARTPTS[v${i}]`).join(';')
  + `;${scenes.map((_, i) => `[v${i}]`).join('')}concat=n=${scenes.length}:v=1:a=0,fps=25[film]`;
const delais = scenes.map((s, i) => `[${i + 1}:a]adelay=${Math.round(s.position * 1000 + 250)}:all=1[a${i}]`).join(';');
const mix = `${delais};${scenes.map((_, i) => `[a${i}]`).join('')}amix=inputs=${scenes.length}:normalize=0[voix]`;
execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', join(OUT, 'brut.webm'), ...entrees, '-filter_complex', `${images};${mix}`,
  '-map', '[film]', '-map', '[voix]', '-c:v', 'libx264', '-preset', 'medium', '-crf', '22', '-pix_fmt', 'yuv420p',
  '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', join(OUT, 'ImmoScope_AI_demo.mp4')]);
const total = duree(join(OUT, 'ImmoScope_AI_demo.mp4'));
console.log(`video/ImmoScope_AI_demo.mp4 : ${fr(total / 60, 1)} min${total > 600 ? ' (au-delà de 10 min !)' : ''}`);
