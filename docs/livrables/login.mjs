// Ouvre Airflow et Kibana dans une fenêtre : vous vous connectez vous-même (compte jury ou
// immoscope), puis la session est gardée dans .session.json (non commité) pour les captures
// et la vidéo. Aucun mot de passe ne passe par ce script.
//   node login.mjs
import { existsSync } from 'node:fs';
import { launch, AIRFLOW, KIBANA } from './browser.mjs';

const browser = await launch({ headless: false });
const context = await browser.newContext({ viewport: { width: 1280, height: 800 },
  storageState: existsSync('.session.json') ? '.session.json' : undefined }); // une session encore valide est gardée;
const airflow = await context.newPage();
await airflow.goto(`${AIRFLOW}/login/`);
const kibana = await context.newPage();
await kibana.goto(`${KIBANA}/login`);
console.log('Connectez-vous dans les deux onglets ; la fenêtre se ferme toute seule ensuite.');
try {
  await Promise.all([
    airflow.waitForURL((u) => !u.pathname.startsWith('/login'), { timeout: 0 }),
    kibana.waitForURL((u) => u.pathname.startsWith('/app'), { timeout: 0 }),
  ]);
} catch {
  console.log('Fenêtre fermée avant la fin des deux connexions : rien n\'a été enregistré.');
  process.exit(1);
}
await context.storageState({ path: '.session.json' });
console.log('Session enregistrée dans .session.json');
await browser.close();
