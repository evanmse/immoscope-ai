"""URL publiques *.web.app (Firebase Hosting, gratuit) devant la VM.

    python3 infra/gcp/firebase/deploy_public_urls.py      # idempotent, depuis le poste (gcloud connecté)

Chaîne : navigateur -> Firebase Hosting (immoscope-ai.web.app…, certificat Google)
-> relais Cloud Run (Caddy, image publique caddy:2.8-alpine, rien à construire)
-> Caddy de la VM (https://<service>.<ip>.sslip.io) -> application / Airflow / Kibana.

Le relais ajoute X-Proxy-Key (secret immoscope-proxy-key) et X-Public-Host : seule une requête
portant la clé peut imposer l'hôte public vu par Airflow et Kibana (liens et redirections).
Firebase Hosting ne transmet que le cookie « __session » : Airflow et Kibana l'utilisent.
"""

from __future__ import annotations

import json
import os
import secrets
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

PROJECT = "immoscope-ai"
REGION = "europe-west1"
ZONE = "europe-west1-b"
VM = "immoscope-vm"
RELAY_SA = f"immoscope-relais@{PROJECT}.iam.gserviceaccount.com"
SECRET = "immoscope-proxy-key"
# site Firebase -> (service Cloud Run, sous-domaine sslip.io de la VM)
SITES = {
    "immoscope-ai": ("immoscope-relais-app", "immoscope"),
    "immoscope-airflow": ("immoscope-relais-airflow", "airflow"),
    "immoscope-kibana": ("immoscope-relais-kibana", "kibana"),
}
CADDYFILE = """{
\tadmin off
\tauto_https off
\tpersist_config off
}
:8080 {
\treverse_proxy https://UPSTREAM {
\t\theader_up Host UPSTREAM
\t\theader_up X-Proxy-Key {$PROXY_KEY}
\t\theader_up X-Public-Host PUBLIC
\t\ttransport http {
\t\t\tdial_timeout 10s
\t\t\tresponse_header_timeout 120s
\t\t}
\t}
}
"""


def gcloud(*args: str, check: bool = True, stdin: str | None = None) -> str:
    res = subprocess.run(["gcloud", *args, f"--project={PROJECT}"], capture_output=True, text=True,
                         input=stdin)
    if check and res.returncode:
        sys.exit(f"gcloud {' '.join(args[:3])} : {res.stderr.strip()[-800:]}")
    return res.stdout.strip() if not res.returncode else ""


def tls_context():
    """Python de python.org sur macOS n'a pas de certificats racine : repli sur ceux du système."""
    ctx = ssl.create_default_context()
    if not ctx.cert_store_stats()["x509_ca"] and os.path.exists("/etc/ssl/cert.pem"):
        ctx.load_verify_locations("/etc/ssl/cert.pem")
    return ctx


def api(method: str, url: str, body: dict | None = None, ok404: bool = False) -> dict:
    token = subprocess.run(["gcloud", "auth", "print-access-token"], capture_output=True, text=True,
                           check=True).stdout.strip()
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                                          "x-goog-user-project": PROJECT})
    try:
        with urllib.request.urlopen(req, timeout=60, context=tls_context()) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        detail = e.read().decode()[:1500]
        if ok404 and e.code in (404, 409):
            return {"_status": e.code, "_detail": detail}
        sys.exit(f"{method} {url} -> {e.code} {detail}")


def wait_operation(op: dict, base: str) -> None:
    import time

    while not op.get("done"):
        time.sleep(3)
        op = api("GET", f"{base}/{op['name']}")
    if "error" in op:
        sys.exit(f"opération en échec : {op['error']}")


def ensure_secret() -> None:
    if not gcloud("secrets", "describe", SECRET, "--format=value(name)", check=False):
        gcloud("secrets", "create", SECRET, "--replication-policy=automatic", "--labels=app=immoscope")
        gcloud("secrets", "versions", "add", SECRET, "--data-file=-", stdin=secrets.token_hex(24))
        print("secret immoscope-proxy-key créé")
    if not gcloud("iam", "service-accounts", "describe", RELAY_SA, "--format=value(email)", check=False):
        gcloud("iam", "service-accounts", "create", "immoscope-relais",
               "--display-name=ImmoScope relais Cloud Run (lit immoscope-proxy-key)")
    gcloud("secrets", "add-iam-policy-binding", SECRET, f"--member=serviceAccount:{RELAY_SA}",
           "--role=roles/secretmanager.secretAccessor", "--condition=None")


def deploy_relay(service: str, upstream: str, public: str) -> str:
    caddyfile = CADDYFILE.replace("UPSTREAM", upstream).replace("PUBLIC", public)
    spec = {
        "apiVersion": "serving.knative.dev/v1",
        "kind": "Service",
        "metadata": {"name": service, "labels": {"app": "immoscope"},
                     "annotations": {"run.googleapis.com/ingress": "all",
                                     "run.googleapis.com/invoker-iam-disabled": "true"}},
        "spec": {"template": {
            "metadata": {"annotations": {"autoscaling.knative.dev/minScale": "0",
                                         "autoscaling.knative.dev/maxScale": "3"}},
            "spec": {
                "serviceAccountName": RELAY_SA,
                "containerConcurrency": 80,
                "timeoutSeconds": 300,
                "containers": [{
                    "image": "docker.io/library/caddy:2.8-alpine",
                    "command": ["/bin/sh"],
                    "args": ["-c", "printf '%s' \"$CADDYFILE\" > /tmp/Caddyfile && "
                                   "exec caddy run --config /tmp/Caddyfile --adapter caddyfile"],
                    "ports": [{"containerPort": 8080}],
                    "env": [{"name": "CADDYFILE", "value": caddyfile},
                            {"name": "PROXY_KEY", "valueFrom": {"secretKeyRef": {"name": SECRET, "key": "latest"}}}],
                    "resources": {"limits": {"cpu": "1", "memory": "256Mi"}},
                }],
            },
        }},
    }
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(spec, f)
    res = subprocess.run(["gcloud", "run", "services", "replace", f.name, f"--region={REGION}",
                          f"--project={PROJECT}"], capture_output=True, text=True)
    if res.returncode and "invoker-iam-disabled" in res.stderr:
        # Contrainte d'organisation : repli sur l'accès public classique (allUsers).
        del spec["metadata"]["annotations"]["run.googleapis.com/invoker-iam-disabled"]
        with open(f.name, "w") as g:
            json.dump(spec, g)
        res = subprocess.run(["gcloud", "run", "services", "replace", f.name, f"--region={REGION}",
                              f"--project={PROJECT}"], capture_output=True, text=True)
        if not res.returncode:
            gcloud("run", "services", "add-iam-policy-binding", service, f"--region={REGION}",
                   "--member=allUsers", "--role=roles/run.invoker")
    if res.returncode:
        sys.exit(f"Cloud Run {service} : {res.stderr.strip()[-1500:]}")
    return gcloud("run", "services", "describe", service, f"--region={REGION}", "--format=value(status.url)")


def ensure_firebase() -> None:
    base = "https://firebase.googleapis.com/v1beta1"
    got = api("GET", f"{base}/projects/{PROJECT}", ok404=True)
    if got.get("_status"):
        op = api("POST", f"{base}/projects/{PROJECT}:addFirebase", {})
        wait_operation(op, base)
        print("Firebase ajouté au projet")


def publish_site(site: str, service: str) -> str:
    base = "https://firebasehosting.googleapis.com/v1beta1"
    got = api("GET", f"{base}/projects/{PROJECT}/sites/{site}", ok404=True)
    if got.get("_status"):
        api("POST", f"{base}/projects/{PROJECT}/sites?siteId={site}", {"labels": {"app": "immoscope"}})
    version = api("POST", f"{base}/sites/{site}/versions", {"config": {
        "rewrites": [{"glob": "**", "run": {"serviceId": service, "region": REGION}}],
    }})
    vname = version["name"]
    api("PATCH", f"{base}/{vname}?update_mask=status", {"status": "FINALIZED"})
    api("POST", f"{base}/sites/{site}/releases?versionName={vname}", {"message": "relais ImmoScope"})
    return f"https://{site}.web.app"


def main() -> None:
    gcloud("services", "enable", "run.googleapis.com", "firebase.googleapis.com",
           "firebasehosting.googleapis.com", "secretmanager.googleapis.com")
    ip = gcloud("compute", "instances", "describe", VM, f"--zone={ZONE}",
                "--format=value(networkInterfaces[0].accessConfigs[0].natIP)")
    domain = f"{ip.replace('.', '-')}.sslip.io"
    ensure_secret()
    # Relais d'abord, en parallèle : ils ne dépendent pas de Firebase.
    with ThreadPoolExecutor(len(SITES)) as pool:
        run_urls = list(pool.map(
            lambda kv: deploy_relay(kv[1][0], f"{kv[1][1]}.{domain}", f"{kv[0]}.web.app"), SITES.items()))
    for run_url in run_urls:
        print(f"relais : {run_url}")
    ensure_firebase()
    urls = {}
    for (site, (service, sub)), run_url in zip(SITES.items(), run_urls, strict=True):
        urls[sub] = publish_site(site, service)
        print(f"{urls[sub]}  ->  {run_url}  ->  https://{sub}.{domain}")
    env = (f"APP_PUBLIC_URL={urls['immoscope']}\nAIRFLOW_PUBLIC_URL={urls['airflow']}\n"
           f"KIBANA_PUBLIC_URL={urls['kibana']}\n")
    with open(".public.env", "w") as f:  # copié sur la VM par infra/gcp/deploy.sh
        f.write(env)
    print("URL publiques écrites dans .public.env")


if __name__ == "__main__":
    main()
