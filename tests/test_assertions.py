"""Tests unitaires des assertions et des métriques (aucun réseau)."""
import json

from plateforme.assertions import evaluer, lire_json, verifier_types
from plateforme.metriques import percentile, resumer

ATTENDU = {"code": 200, "champs": ["classe", "score"], "types": {"score": "number", "classe": "string"}}


def test_reponse_conforme():
    assert evaluer(200, json.dumps({"classe": "positif", "score": 0.9}), 12.0, ATTENDU) == []


def test_code_http_inattendu():
    echecs = evaluer(500, json.dumps({"erreur": "x"}), 5.0, {"code": 200})
    assert echecs == ["Code HTTP 500 au lieu de [200]."]


def test_plusieurs_codes_acceptes():
    assert evaluer(429, "{}", 1.0, {"code": [200, 429]}) == []


def test_json_mal_forme():
    echecs = evaluer(200, "{classe: positif", 5.0, ATTENDU)
    assert any("JSON mal formé" in e for e in echecs)


def test_reponse_vide():
    _, err = lire_json("")
    assert err == "Réponse vide : JSON attendu."


def test_champ_absent():
    echecs = evaluer(200, json.dumps({"classe": "positif"}), 5.0, ATTENDU)
    assert "Champ obligatoire absent : « score »." in echecs


def test_type_incorrect():
    echecs = evaluer(200, json.dumps({"classe": "positif", "score": "0.9"}), 5.0, ATTENDU)
    assert any("Type de « score »" in e for e in echecs)


def test_booleen_refuse_comme_nombre():
    assert verifier_types({"score": True}, {"score": "number"})


def test_valeur_attendue():
    echecs = evaluer(200, json.dumps({"statut": "ko"}), 1.0, {"valeurs": {"statut": "ok"}})
    assert echecs == ["Valeur de « statut » : 'ko' au lieu de 'ok'."]


def test_schema_json():
    schema = {"type": "object", "properties": {"score": {"type": "number", "maximum": 1}}}
    echecs = evaluer(200, json.dumps({"score": 1.5}), 1.0, {"schema": schema})
    assert len(echecs) == 1 and "Schéma" in echecs[0]


def test_latence_max():
    assert evaluer(200, "{}", 900.0, {"latence_max_ms": 500})


def test_percentile_et_resume():
    valeurs = list(range(1, 101))
    assert percentile(valeurs, 50) == 50.5
    assert round(percentile(valeurs, 95), 2) == 95.05
    r = resumer(valeurs, duree_totale_s=2.0)
    assert r["moyenne_ms"] == 50.5 and r["mediane_ms"] == 50.5 and r["debit_rps"] == 50.0
