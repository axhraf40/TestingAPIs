"""Tests de l'API de la plateforme : contrat REST, validation et contrôle des droits."""
import time

DEV, TEST, QA = ({"X-API-Key": k} for k in ("k-dev", "k-test", "k-qa"))


def api_payload(url="http://127.0.0.1:8001"):
    return {"nom": "API sentiment", "url_base": url, "version": "1.0",
            "endpoints": [{"chemin": "/sante", "methodes": ["GET"]}]}


def test_sans_cle_401(plateforme):
    assert plateforme.get("/api/v1/campagnes").status_code == 401


def test_cle_invalide_401(plateforme):
    assert plateforme.get("/api/v1/campagnes", headers={"X-API-Key": "faux"}).status_code == 401


def test_testeur_ne_peut_pas_enregistrer_api(plateforme):
    r = plateforme.post("/api/v1/endpoints", json=api_payload(), headers=TEST)
    assert r.status_code == 403


def test_qualite_ne_peut_pas_lancer(plateforme):
    r = plateforme.post("/api/v1/suites/1/executer", headers=QA)
    assert r.status_code == 403


def test_url_non_autorisee_400(plateforme):
    r = plateforme.post("/api/v1/endpoints", json=api_payload("http://192.168.1.10"), headers=DEV)
    assert r.status_code == 400 and "liste blanche" in str(r.json()["details"])


def test_secret_en_clair_refuse(plateforme):
    api_id = plateforme.post("/api/v1/endpoints", json=api_payload(), headers=DEV).json()["id"]
    suite = {"nom": "s", "api_id": api_id, "scenarios": [
        {"nom": "x", "chemin": "/sante", "entetes": {"X-API-Key": "ma-vraie-cle"}}]}
    assert plateforme.post("/api/v1/suites", json=suite, headers=DEV).status_code == 400


def test_ressources_inconnues_404(plateforme):
    assert plateforme.get("/api/v1/campagnes/999", headers=QA).status_code == 404
    assert plateforme.get("/api/v1/rapports/999", headers=QA).status_code == 404
    assert plateforme.post("/api/v1/suites/999/executer", headers=TEST).status_code == 404


def test_parcours_complet(plateforme, cible):
    api_id = plateforme.post("/api/v1/endpoints", json=api_payload(cible), headers=DEV).json()["id"]
    suite = {"nom": "Suite courte", "api_id": api_id, "scenarios": [
        {"nom": "Santé", "chemin": "/sante", "attendu": {"code": 200, "valeurs": {"statut": "ok"}}},
        {"nom": "Sans clé", "methode": "POST", "chemin": "/api/v1/predire", "corps": {"texte": "abc"},
         "categorie": "erreur", "attendu": {"code": 401}}]}
    r = plateforme.post("/api/v1/suites", json=suite, headers=DEV)
    assert r.status_code == 201
    r = plateforme.post(f"/api/v1/suites/{r.json()['id']}/executer", headers=TEST)
    assert r.status_code == 202
    cid = r.json()["campagne_id"]
    for _ in range(50):
        etat = plateforme.get(f"/api/v1/campagnes/{cid}", headers=QA).json()
        if etat["statut"] == "terminee":
            break
        time.sleep(0.1)
    assert etat["resume"]["succes"] == 2
    assert plateforme.get(f"/api/v1/rapports/{cid}?format=html", headers=QA).text.startswith("<!DOCTYPE html>")
    assert "scenario;type" in plateforme.get(f"/api/v1/rapports/{cid}?format=csv", headers=QA).text
    assert plateforme.post(f"/api/v1/campagnes/{cid}/valider", json={"decision": "acceptee"},
                           headers=TEST).status_code == 403
    assert plateforme.post(f"/api/v1/campagnes/{cid}/valider", json={"decision": "acceptee"},
                           headers=QA).status_code == 200
    h = plateforme.get("/api/v1/historique", headers=QA).json()
    assert len(h["campagnes"]) == 1
