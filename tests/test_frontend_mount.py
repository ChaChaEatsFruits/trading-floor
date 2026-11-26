from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api import mount_frontend


def test_serves_built_frontend_without_hiding_the_api(tmp_path):
    (tmp_path / "index.html").write_text('<div id="root"></div>')
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")

    app = FastAPI()

    @app.get("/api/ping")
    def ping():
        return {"ok": True}

    assert mount_frontend(app, tmp_path) is True
    client = TestClient(app)
    assert 'id="root"' in client.get("/").text
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/api/ping").json() == {"ok": True}


def test_no_build_means_no_mount(tmp_path):
    assert mount_frontend(FastAPI(), tmp_path / "missing") is False
