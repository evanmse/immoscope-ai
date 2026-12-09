# Application ImmoScope

Une seule image Docker (`app/Dockerfile`) : le front React est compilé puis servi
par l'API FastAPI à la racine `/` ; l'API répond sous `/api` (contrat : [API.md](API.md),
documentation interactive : `/api/docs`).

- `backend/main.py` : routes en lecture seule sur les index Elasticsearch alimentés
  par le DAG (`immoscope-communes`, `immoscope-ventes`, `immoscope-prix-historique`,
  `immoscope-meta`).
- `backend/finance.py` : simulation d'achat-location (frais de notaire, provision
  travaux selon la part de passoires thermiques, crédit amortissable + assurance,
  vacance, charges, taxe foncière, rendements brut et net, cash-flow, taux
  d'endettement HCSF) et classement personnalisé (poids selon l'objectif
  rendement / équilibré / patrimoine, pénalités selon le risque accepté).
- `frontend/` : React 18 + Vite + TypeScript, Leaflet, Recharts. Pages Simulateur,
  Explorer (carte de l'ImmoScore), fiche Commune, Méthode (sources, modèle, hypothèses).

Le profil investisseur est envoyé à chaque requête et n'est jamais enregistré.

## Développement

```bash
cd app/frontend && npm install
npm run dev:mock        # données de maquette, sans backend
npm run dev             # /api relayé vers http://localhost:8000
cd ../backend && ELASTICSEARCH_URL=http://localhost:9200 uvicorn main:app --reload
```
