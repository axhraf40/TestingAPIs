"""Tests du moteur contre l'API cible réelle (cas 200, 400, 401, 404, 429, 500, délais, indisponibilité)."""
import pytest

from plateforme.moteur import (SecretManquant, executer_scenario, executer_suite, resoudre_secrets,
                               verifier_url)

CLE = {"X-API-Key": "{{secret:CIBLE_API_KEY}}"}


def sc(**kw):
    base = {"nom": "t", "type": "fonctionnel", "methode": "POST", "chemin": "/api/v1/predire", "entetes": CLE}
    base.update(kw)
    return base


@pytest.mark.parametrize("scenario,code", [
    (sc(corps={"texte": "Produit excellent, je recommande"}), 200),
    (sc(corps={"texte": "ok"}), 400),
    (sc(corps={"autre": "x"}), 400),
    (sc(entetes={}, corps={"texte": "bonjour"}), 401),
    (sc(methode="GET", chemin="/api/v1/modeles/inconnu"), 404),
    (sc(methode="GET", chemin="/api/v1/erreur-simulee", entetes={}), 500),
])
def test_codes_http(cible, scenario, code):
    scenario["attendu"] = {"code": code}
    r = executer_scenario(cible, scenario)
    assert r["succes"], r["echecs"]
    assert r["code_http"] == code


def test_quota_429(cible):
    s = sc(entetes={"X-API-Key": "{{secret:CIBLE_API_KEY_LIMITEE}}"}, corps={"texte": "test quota"},
           rafale=5, attendu={"code": 429})
    r = executer_scenario(cible, s)
    assert r["succes"], r["echecs"]


def test_ecart_detecte(cible):
    """Le moteur signale un échec quand la réponse ne respecte pas l'attendu."""
    r = executer_scenario(cible, sc(corps={"texte": "bon produit"}, attendu={"code": 200, "champs": ["inexistant"]}))
    assert not r["succes"]
    assert "Champ obligatoire absent : « inexistant »." in r["echecs"]


def test_delai_depasse(cible):
    s = sc(methode="GET", chemin="/api/v1/lent", entetes={}, parametres={"delai": 2}, timeout=0.5,
           attendu={"erreur_reseau": "timeout"})
    assert executer_scenario(cible, s)["succes"]


def test_api_indisponible():
    s = sc(methode="GET", chemin="/sante", entetes={}, attendu={"code": 200})
    r = executer_scenario("http://127.0.0.1:9", s, timeout=1)
    assert not r["succes"] and "API indisponible" in r["echecs"][0]


def test_latence_sur_repetitions(cible):
    s = sc(type="performance", corps={"texte": "colis reçu"}, attendu={"code": 200},
           performance={"repetitions": 20, "p95_max_ms": 2000})
    r = executer_scenario(cible, s)
    m = r["metriques"]
    assert r["succes"] and m["n"] == 20
    assert m["min_ms"] <= m["mediane_ms"] <= m["p95_ms"] <= m["max_ms"]
    assert m["debit_rps"] > 0


def test_ia_taux_de_reussite(cible):
    jeu = [{"texte": "Produit excellent, très satisfait", "classe": "positif"},
           {"texte": "Colis arrivé cassé, très déçu", "classe": "negatif"},
           {"texte": "Ceci est classé n'importe comment", "classe": "classe_impossible"}]
    s = sc(type="ia", corps={"texte": "{{texte}}"}, attendu={"code": 200},
           ia={"jeu_essai": jeu, "score_min": 0.3, "taux_reussite_min": 0.6})
    r = executer_scenario(cible, s)
    assert r["metriques"]["reussis"] == 2 and r["succes"]


def test_charge_plafonnee(cible, monkeypatch):
    from plateforme import moteur
    monkeypatch.setitem(moteur.LIMITES_CHARGE, "utilisateurs_max", 3)
    monkeypatch.setitem(moteur.LIMITES_CHARGE, "duree_max_s", 1)
    s = sc(type="charge", corps={"texte": "test de charge"}, attendu={"code": 200},
           charge={"utilisateurs": 50, "duree_s": 60})
    r = executer_scenario(cible, s)
    assert r["metriques"]["utilisateurs"] == 3 and r["metriques"]["duree_s"] == 1


def test_secret_manquant():
    with pytest.raises(SecretManquant):
        resoudre_secrets({"X-API-Key": "{{secret:N_EXISTE_PAS}}"})


def test_url_hors_liste_blanche():
    assert verifier_url("http://example.com") is not None
    assert verifier_url("file:///etc/passwd") is not None
    assert verifier_url("http://127.0.0.1:8001") is None
    with pytest.raises(PermissionError):
        executer_suite("http://10.0.0.1", [])
