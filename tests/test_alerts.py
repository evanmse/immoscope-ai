from types import SimpleNamespace

from immoscope import alerts


class FakeResponse:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def capture(monkeypatch):
    sent = {}

    def fake_urlopen(req, timeout=None):
        sent["req"] = req
        return FakeResponse()

    monkeypatch.setattr(alerts.urllib.request, "urlopen", fake_urlopen)
    return sent


def test_ntfy_gets_plain_text_with_title_and_link(monkeypatch):
    sent = capture(monkeypatch)
    assert alerts.send("ImmoScope : échec", "format_dpe", link="https://x/log", url="https://ntfy.sh/sujet")
    req = sent["req"]
    assert req.data == b"format_dpe"
    assert req.get_header("Click") == "https://x/log" and req.get_header("Priority") == "high"


def test_generic_webhook_gets_json(monkeypatch):
    sent = capture(monkeypatch)
    alerts.send("Titre", "corps", url="https://hooks.example.com/abc")
    assert b'"text"' in sent["req"].data and sent["req"].get_header("Content-type") == "application/json"


def test_no_url_means_log_only(monkeypatch):
    monkeypatch.delenv("ALERT_WEBHOOK_URL", raising=False)
    assert alerts.send("Titre", "corps") is False


def test_send_failure_is_swallowed(monkeypatch):
    def boom(req, timeout=None):
        raise OSError("réseau coupé")

    monkeypatch.setattr(alerts.urllib.request, "urlopen", boom)
    assert alerts.send("Titre", "corps", url="https://ntfy.sh/sujet") is False


def test_sla_alert_ignores_backfill(monkeypatch):
    from datetime import UTC, datetime, timedelta

    sent = []
    monkeypatch.setattr(alerts, "send", lambda **kw: sent.append(kw["message"]))
    now, dag = datetime.now(UTC), SimpleNamespace(dag_id="immoscope_pipeline")
    old = SimpleNamespace(task_id="format_dvf", execution_date=now - timedelta(days=3))
    late = SimpleNamespace(task_id="format_dpe", execution_date=now - timedelta(hours=27, minutes=5))
    alerts.on_sla_miss(dag, "", "", [old], [])
    assert sent == []                                    # rattrapage : silence
    alerts.on_sla_miss(dag, "", "", [old, late], [])
    assert len(sent) == 1 and "format_dpe" in sent[0] and "format_dvf" not in sent[0]
