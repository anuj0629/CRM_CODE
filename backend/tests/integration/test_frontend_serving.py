"""Single-port production mode: FastAPI serves the built frontend with correct MIME types and SPA fallback."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import mount_frontend


def test_serves_spa_with_javascript_mime_type(app, tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><div id=root></div>", encoding="utf-8")
    (dist / "assets" / "index-abc.js").write_text("console.log('ok')", encoding="utf-8")
    (dist / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    mount_frontend(app, dist)
    client = TestClient(app)

    js = client.get("/assets/index-abc.js")
    assert js.status_code == 200
    # Regression: the Windows registry can map .js to text/plain, which browsers refuse to execute (nosniff).
    assert js.headers["content-type"].startswith("text/javascript")
    assert js.headers["x-content-type-options"] == "nosniff"

    assert client.get("/customers/42").text.startswith("<!doctype html>")  # client-side route -> index.html
    assert client.get("/favicon.svg").headers["content-type"].startswith("image/svg+xml")
    assert client.get("/../../secrets.txt").text.startswith("<!doctype html>")  # no path traversal
    assert client.get("/api/v1/does-not-exist").status_code == 404  # unknown API paths are not swallowed
