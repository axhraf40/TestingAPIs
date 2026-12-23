import os
import socket
import sys
import threading
import time

import pytest
import requests
import uvicorn

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)

# Secrets de test : générés pour la session, jamais écrits dans le dépôt.
os.environ.setdefault("CIBLE_API_KEY", "test-" + os.urandom(8).hex())
os.environ.setdefault("CIBLE_API_KEY_LIMITEE", "test-lim-" + os.urandom(8).hex())
os.environ["API_VERSION"] = "1.0"


def port_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def cible():
    """Lance l'API cible dans un thread pour la durée des tests."""
    from api_cible.app import app
    port = port_libre()
    serveur = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=serveur.run, daemon=True)
    t.start()
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            requests.get(url + "/sante", timeout=0.5)
            break
        except requests.exceptions.ConnectionError:
            time.sleep(0.1)
    yield url
    serveur.should_exit = True


@pytest.fixture()
def plateforme(tmp_path, monkeypatch):
    """Client de test de la plateforme avec une base SQLite temporaire et trois rôles."""
    monkeypatch.setenv("PLATEFORME_CLES", "k-dev:developpeur:Dev,k-test:testeur:Testeur,k-qa:qualite:QA")
    from plateforme import db
    monkeypatch.setattr(db, "CHEMIN", str(tmp_path / "test.db"))
    db.initialiser()
    from fastapi.testclient import TestClient
    from plateforme.app import app
    return TestClient(app)
