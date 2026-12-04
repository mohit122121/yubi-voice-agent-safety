import json
import threading
import urllib.error
import urllib.request

import pytest
from helpers import HEAD, mk
from voiceaudit.server import make_server
from voiceaudit.storage import Store


@pytest.fixture
def base(tmp_path):
    srv = make_server(Store(str(tmp_path / "s.db")), "127.0.0.1", 0, max_body=20000)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown(); srv.server_close()


def post(url, body: bytes):
    req = urllib.request.Request(url, data=body, method="POST")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def test_health_stats_and_audit_roundtrip(base):
    assert json.load(urllib.request.urlopen(base + "/health")) == {"status": "ok"}
    bad = mk(HEAD + [("agent", "Your OTP is 123456.")], cid="api1")
    code, body = post(base + "/audit", json.dumps(bad).encode())
    assert code == 200 and body["verdict"] == "FAIL" and body["storage"] == "new"
    assert post(base + "/audit", json.dumps(bad).encode())[1]["storage"] == "duplicate"
    assert json.load(urllib.request.urlopen(base + "/stats"))["audited_calls"] == 1


def test_invalid_oversized_and_unknown_routes(base):
    assert post(base + "/audit", b"{bad")[0] == 422
    assert post(base + "/audit", b"x" * 30000)[0] == 413
    assert post(base + "/nope", b"{}")[0] == 404
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(base + "/nope")
    assert e.value.code == 404
