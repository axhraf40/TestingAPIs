"""Enregistre l'API de démonstration et des APIs publiques, et lance une campagne sur chacune.

La plateforme doit tourner, avec les hôtes de ces APIs dans HOTES_AUTORISES.
Usage : python tester_apis_externes.py                 (démonstration + donnees/apis_externes)
        python tester_apis_externes.py sentiment pypi  (seulement celles-ci)
        python tester_apis_externes.py groq            (API à clé, voir donnees/apis_avec_cle)
Variables : PLATEFORME_URL, PLATEFORME_CLE (clé développeur, « cle-dev » par défaut).
"""
import json
import os
import sys
import time
from pathlib import Path

import requests

URL = os.getenv("PLATEFORME_URL", "http://127.0.0.1:8000")
ENTETES = {"X-API-Key": os.getenv("PLATEFORME_CLE", "cle-dev")}
DONNEES = Path(__file__).parent / "donnees"


def appel(methode, chemin, **kw):
    r = requests.request(methode, URL + chemin, headers=ENTETES, timeout=30, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f"{r.status_code} {r.json().get('erreur')} {r.json().get('details', '')}")
    return r.json()


def tester(definition):
    api, suite = definition["api"], definition["suite"]
    # réutilise l'API et la suite si elles sont déjà enregistrées
    api_id = next((a["id"] for a in appel("GET", "/api/v1/endpoints")
                   if (a["nom"], a["url_base"]) == (api["nom"], api["url_base"])), None)
    if api_id is None:
        api_id = appel("POST", "/api/v1/endpoints", json=api)["id"]
    suite_id = next((s["id"] for s in appel("GET", "/api/v1/suites")
                     if s["nom"] == suite["nom"] and s["api_id"] == api_id
                     and len(s["scenarios"]) == len(suite["scenarios"])), None)
    if suite_id is None:
        suite_id = appel("POST", "/api/v1/suites", json={**suite, "api_id": api_id})["id"]
    campagne = appel("POST", f"/api/v1/suites/{suite_id}/executer")["campagne_id"]
    while True:
        etat = appel("GET", f"/api/v1/campagnes/{campagne}")
        if etat["statut"] in ("terminee", "erreur"):
            return etat
        time.sleep(0.5)


def lire(nom):
    return json.loads((DONNEES / nom).read_text(encoding="utf-8"))


def main():
    voulus = sys.argv[1:]
    definitions = {}
    demo = {**lire("api_sentiment.json"), "version": "1.0"}
    definitions["sentiment"] = {"api": demo, "suite": lire("suite_sentiment.json")}
    dossiers = ["apis_externes"] + (["apis_avec_cle"] if voulus else [])  # à clé : seulement si nommées
    for dossier in dossiers:
        for fichier in sorted((DONNEES / dossier).glob("*.json")):
            definitions[fichier.stem] = lire(f"{dossier}/{fichier.name}")
    for nom, definition in definitions.items():
        if voulus and nom not in voulus:
            continue
        try:
            etat = tester(definition)
        except RuntimeError as e:
            print(f"{definition['api']['nom']} : non testée, {e}")
            continue
        resume = etat["resume"] or {}
        print(f"{definition['api']['nom']} : campagne {etat['id']}, "
              f"{resume.get('succes')}/{resume.get('total')} scénarios réussis")
        for r in etat["resultats"]:
            print(f"  [{'OK' if r['succes'] else 'ÉCHEC'}] {r['scenario']} "
                  f"(code {r['code_http']}, {r['duree_ms']} ms) {' '.join(r['echecs'])}")


if __name__ == "__main__":
    main()
