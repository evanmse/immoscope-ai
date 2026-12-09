# Application ImmoScope (à venir)

- `api/` : FastAPI. Lit l'index Elasticsearch, calcule la simulation financière
  (frais de notaire, mensualité, cash-flow, rendements brut et net) et l'ImmoScore
  pondéré selon le profil.
- `web/` : React. Saisie du profil investisseur, classement des opportunités,
  justification chiffrée (sources, dates, hypothèses).

Les profils investisseurs restent dans la base de l'application, jamais dans le data lake.
