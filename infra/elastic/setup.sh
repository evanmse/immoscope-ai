#!/bin/bash
# Comptes et rôles Elasticsearch / Kibana (service es-setup, relancé à chaque `up`, idempotent).
#   kibana_system   : compte technique de Kibana
#   immoscope_app   : API de l'application, lecture seule sur immoscope-*
#   immoscope       : administrateur (Kibana complet)
#   jury            : démonstration, lecture seule (tableaux de bord, Discover, cartes)
# Les mots de passe viennent du .env (8 caractères minimum), échappés avant d'entrer dans le JSON.
set -euo pipefail
ES=http://elasticsearch:9200
AUTH=(-u "elastic:${ELASTIC_PASSWORD}")

json() { printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'; }
for v in KIBANA_SYSTEM_PASSWORD ES_APP_PASSWORD DEMO_PASSWORD JURY_PASSWORD; do
  val=${!v}; [ "${#val}" -ge 8 ] || { echo "$v : 8 caractères minimum" >&2; exit 1; }
done
until curl -fs "${AUTH[@]}" "$ES/_cluster/health?wait_for_status=yellow&timeout=5s" >/dev/null; do sleep 3; done

call() {  # méthode chemin corps
  curl -fsS "${AUTH[@]}" -X "$1" "$ES$2" -H 'Content-Type: application/json' -d "$3" -o /dev/null \
    || { echo "échec : $1 $2" >&2; exit 1; }
}

call POST /_security/user/kibana_system/_password "{\"password\":\"$(json "$KIBANA_SYSTEM_PASSWORD")\"}"
call PUT /_security/role/immoscope_api \
  '{"cluster":["monitor"],"indices":[{"names":["immoscope-*"],"privileges":["read","view_index_metadata"]}]}'
call PUT /_security/role/immoscope_lecture '{
  "indices":[{"names":["immoscope-*"],"privileges":["read","view_index_metadata"]}],
  "applications":[{"application":"kibana-.kibana","resources":["space:default"],
    "privileges":["feature_dashboard.read","feature_discover.read","feature_visualize.read","feature_maps.read"]}]}'

user() {  # nom mot_de_passe rôles nom_complet
  call PUT "/_security/user/$1" "{\"password\":\"$(json "$2")\",\"roles\":$3,\"full_name\":\"$4\"}"
}
user immoscope_app "$ES_APP_PASSWORD" '["immoscope_api"]' "API ImmoScope"
user immoscope "$DEMO_PASSWORD" '["superuser"]' "Administrateur ImmoScope"
user jury "$JURY_PASSWORD" '["immoscope_lecture"]' "Jury (lecture seule)"
echo "comptes Elasticsearch / Kibana à jour"
