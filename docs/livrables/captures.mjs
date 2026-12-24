// Captures d'écran des livrables (rapport, article) : application publique, et Airflow / Kibana
// si une session existe (.session.json, créée par login.mjs).
//   node captures.mjs
import { existsSync, mkdirSync } from 'node:fs';
import { launch, APP, AIRFLOW, KIBANA } from './browser.mjs';

const OUT = 'captures';
mkdirSync(OUT, { recursive: true });
const state = existsSync('.session.json') ? '.session.json' : undefined;
const browser = await launch();
const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2,
                                           storageState: state, locale: 'fr-FR' });
const page = await context.newPage();

async function shot(name, url, { wait = 1500, full = false, until = 'networkidle', clip, prepare } = {}) {
  await page.goto(url, { waitUntil: until, timeout: 90_000 });
  if (prepare) await prepare(page);
  await page.waitForTimeout(wait);
  await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: full, clip });
  console.log(`${name}.png`);
}

await shot('app-simulateur', `${APP}/`);
await shot('app-explorer', `${APP}/explorer`, { wait: 4000 });
await shot('app-commune', `${APP}/commune/93008`, { wait: 3000 });
await shot('app-methode-dpe', `${APP}/methode`, {
  prepare: (p) => p.locator('#dpe-dvf').evaluate((e) => e.scrollIntoView({ block: 'start' })),
});
await shot('app-article', `${APP}/article`);
await shot('app-api-docs', `${APP}/api/docs`, { wait: 2500 });

if (state) {
  await shot('airflow-graphe', `${AIRFLOW}/dags/immoscope_pipeline/grid?tab=graph`, {
    wait: 4000,
    clip: { x: 0, y: 335, width: 1440, height: 565 }, // historique et graphe, sans l'en-tête
    prepare: async (p) => {
      await p.getByLabel(/expand all task groups/i).first().click({ timeout: 8000 }).catch(() => console.log('groupes non dépliés'));
      await p.waitForTimeout(2500);
      await p.getByLabel(/fit view/i).first().click({ timeout: 5000 }).catch(() => {});
    },
  });
  await shot('airflow-grille', `${AIRFLOW}/dags/immoscope_pipeline/grid`, { wait: 4000 });
  await shot('kibana-dashboard', `${KIBANA}/app/dashboards#/view/immoscope-dashboard`, { until: 'load', wait: 20000 });
  await page.setViewportSize({ width: 1440, height: 1800 });
  await shot('kibana-dashboard-long', `${KIBANA}/app/dashboards#/view/immoscope-dashboard`, { until: 'load', wait: 20000 });
} else {
  console.log('Pas de .session.json : captures Airflow et Kibana ignorées (lancer login.mjs).');
}
await browser.close();
