"""Moteur d'exécution des scénarios de test.

Quatre types de scénarios :
  - fonctionnel : une requête (ou plusieurs répétitions) + assertions déterministes ;
  - ia          : jeu d'essai indépendant, classe attendue, score minimal, taux de réussite toléré ;
  - performance : N requêtes séquentielles, latence moyenne / médiane / p95 / débit ;
  - charge      : K utilisateurs simultanés pendant D secondes, plafonnés par la plateforme.
"""
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import requests

from plateforme.assertions import evaluer, lire_json
from plateforme.metriques import resumer

MOTIF_SECRET = re.compile(r"\{\{secret:([A-Z0-9_]+)\}\}")

# Plafonds de charge : une campagne ne peut pas dépasser ces valeurs.
LIMITES_CHARGE = {
    "utilisateurs_max": int(os.getenv("CHARGE_UTILISATEURS_MAX", "20")),
    "duree_max_s": int(os.getenv("CHARGE_DUREE_MAX_S", "30")),
    "requetes_max": int(os.getenv("CHARGE_REQUETES_MAX", "3000")),
}


class SecretManquant(Exception):
    pass


def hotes_autorises():
    return {h.strip() for h in os.getenv("HOTES_AUTORISES", "127.0.0.1,localhost").split(",") if h.strip()}


def verifier_url(url):
    """Refuse les URL hors liste blanche (protection contre les accès non autorisés / SSRF)."""
    p = urlparse(url)
    if p.scheme not in ("http", "https"):
        return f"Schéma « {p.scheme} » refusé : seuls http et https sont acceptés."
    if p.hostname not in hotes_autorises():
        return f"Hôte « {p.hostname} » absent de la liste blanche HOTES_AUTORISES."
    return None


def resoudre_secrets(valeur):
    """Remplace {{secret:NOM}} par la variable d'environnement NOM, sans jamais la stocker."""
    if isinstance(valeur, str):
        def remplacer(m):
            nom = m.group(1)
            if nom not in os.environ:
                raise SecretManquant(f"Secret « {nom} » non défini dans l'environnement.")
            return os.environ[nom]
        return MOTIF_SECRET.sub(remplacer, valeur)
    if isinstance(valeur, dict):
        return {k: resoudre_secrets(v) for k, v in valeur.items()}
    if isinstance(valeur, list):
        return [resoudre_secrets(v) for v in valeur]
    return valeur


def substituer(valeur, variables):
    """Remplace {{nom}} par variables[nom] (utilisé pour injecter les exemples du jeu d'essai)."""
    if isinstance(valeur, str):
        for k, v in variables.items():
            valeur = valeur.replace("{{" + k + "}}", str(v))
        return valeur
    if isinstance(valeur, dict):
        return {k: substituer(v, variables) for k, v in valeur.items()}
    if isinstance(valeur, list):
        return [substituer(v, variables) for v in valeur]
    return valeur


def envoyer(url_base, scenario, corps=None, timeout=5.0, session=None):
    """Envoie une requête. Retourne (code, texte, duree_ms, erreur_reseau)."""
    url = url_base.rstrip("/") + scenario["chemin"]
    entetes = resoudre_secrets(scenario.get("entetes", {}))
    corps = corps if corps is not None else scenario.get("corps")
    client = session or requests
    debut = time.perf_counter()
    try:
        r = client.request(scenario.get("methode", "GET"), url, headers=entetes,
                           json=corps, params=scenario.get("parametres"), timeout=timeout)
        return r.status_code, r.text, (time.perf_counter() - debut) * 1000, None
    except requests.exceptions.Timeout:
        return None, None, (time.perf_counter() - debut) * 1000, f"Délai dépassé ({timeout} s)."
    except requests.exceptions.ConnectionError:
        return None, None, (time.perf_counter() - debut) * 1000, "API indisponible (connexion refusée)."


def _base(scenario):
    return {
        "scenario": scenario["nom"],
        "type": scenario.get("type", "fonctionnel"),
        "categorie": scenario.get("categorie", "valide"),
        "methode": scenario.get("methode", "GET"),
        "chemin": scenario["chemin"],
    }


def _attendu_erreur_reseau(attendu, erreur):
    """Un scénario peut attendre explicitement un délai dépassé ou une API indisponible."""
    voulu = (attendu or {}).get("erreur_reseau")
    if not voulu:
        return [erreur]
    if voulu == "timeout" and erreur.startswith("Délai"):
        return []
    if voulu == "indisponible" and erreur.startswith("API indisponible"):
        return []
    return [f"Erreur réseau « {erreur} » différente de l'attendu « {voulu} »."]


def executer_fonctionnel(url_base, sc, timeout):
    res = _base(sc)
    reps = int(sc.get("repetitions", 1))
    durees, echecs, code = [], [], None
    for _ in range(int(sc.get("rafale", 0))):  # rafale préalable, non vérifiée (test de quota)
        envoyer(url_base, sc, timeout=timeout)
    for _ in range(reps):
        code, texte, duree, err = envoyer(url_base, sc, timeout=sc.get("timeout", timeout))
        durees.append(duree)
        if err:
            echecs += _attendu_erreur_reseau(sc.get("attendu"), err)
        else:
            if (sc.get("attendu") or {}).get("erreur_reseau"):
                echecs.append(f"Erreur réseau attendue, mais l'API a répondu {code}.")
            echecs += evaluer(code, texte, duree, sc.get("attendu"))
    res.update(code_http=code, duree_ms=round(sum(durees) / len(durees), 2),
               succes=not echecs, echecs=sorted(set(echecs)),
               metriques=resumer(durees) if reps > 1 else None)
    return res


def executer_ia(url_base, sc, timeout):
    """Tests probabilistes : on juge un taux de réussite sur un jeu d'essai, pas une réponse isolée."""
    res = _base(sc)
    ia = sc["ia"]
    champ_classe = ia.get("champ_classe", "classe")
    champ_score = ia.get("champ_score", "score")
    score_min = ia.get("score_min", 0.0)
    details, durees, echecs_contrat = [], [], []
    for ex in ia["jeu_essai"]:
        corps = substituer(sc.get("corps", {}), ex)
        code, texte, duree, err = envoyer(url_base, sc, corps=corps, timeout=timeout)
        durees.append(duree)
        ligne = {"entree": ex.get("texte"), "attendu": ex["classe"], "obtenu": None,
                 "score": None, "ok": False}
        if err:
            ligne["remarque"] = err
        else:
            contrat = evaluer(code, texte, duree, sc.get("attendu"))
            echecs_contrat += contrat
            obj, _ = lire_json(texte)
            if isinstance(obj, dict):
                ligne["obtenu"] = obj.get(champ_classe)
                ligne["score"] = obj.get(champ_score)
                classe_ok = ligne["obtenu"] == ex["classe"]
                score_ok = isinstance(ligne["score"], (int, float)) and ligne["score"] >= score_min
                # le taux IA ne juge que la classe et le score ; le contrat est compté à part
                ligne["ok"] = classe_ok and score_ok
                if classe_ok and not score_ok:
                    ligne["remarque"] = f"bonne classe mais score < {score_min}"
        details.append(ligne)
    n_ok = sum(d["ok"] for d in details)
    taux = n_ok / len(details) if details else 0.0
    taux_min = ia.get("taux_reussite_min", 0.8)
    echecs = sorted(set(echecs_contrat))
    if taux < taux_min:
        echecs.append(f"Taux de réussite IA {taux:.0%} sous le seuil de {taux_min:.0%}.")
    m = resumer(durees)
    res.update(code_http=200 if not echecs_contrat else None, duree_ms=m.get("moyenne_ms"),
               succes=not echecs, echecs=echecs,
               metriques={**m, "taux_reussite": round(taux, 3), "reussis": n_ok,
                          "total": len(details)},
               details_ia=details)
    return res


def executer_performance(url_base, sc, timeout):
    res = _base(sc)
    perf = sc.get("performance", {})
    n = int(perf.get("repetitions", 20))
    durees, erreurs = [], 0
    session = requests.Session()
    debut = time.perf_counter()
    for _ in range(n):
        code, texte, duree, err = envoyer(url_base, sc, timeout=timeout, session=session)
        if err or evaluer(code, texte, duree, {"code": (sc.get("attendu") or {}).get("code")}):
            erreurs += 1
        durees.append(duree)
    m = resumer(durees, time.perf_counter() - debut)
    m["erreurs"] = erreurs
    echecs = []
    if perf.get("p95_max_ms") and m["p95_ms"] > perf["p95_max_ms"]:
        echecs.append(f"p95 de {m['p95_ms']} ms au-delà de {perf['p95_max_ms']} ms.")
    if erreurs:
        echecs.append(f"{erreurs} requête(s) en erreur sur {n}.")
    res.update(code_http=None, duree_ms=m["moyenne_ms"], succes=not echecs,
               echecs=echecs, metriques=m, durees_ms=[round(d, 2) for d in durees])
    return res


def executer_charge(url_base, sc, timeout):
    """Campagne de charge contrôlée : les paramètres demandés sont plafonnés par LIMITES_CHARGE."""
    res = _base(sc)
    ch = sc.get("charge", {})
    users = min(int(ch.get("utilisateurs", 5)), LIMITES_CHARGE["utilisateurs_max"])
    duree_s = min(float(ch.get("duree_s", 5)), LIMITES_CHARGE["duree_max_s"])
    plafond = LIMITES_CHARGE["requetes_max"]
    durees, erreurs, verrou = [], [0], threading.Lock()
    fin = time.perf_counter() + duree_s
    code_ok = (sc.get("attendu") or {}).get("code", 200)

    def utilisateur():
        session = requests.Session()
        while time.perf_counter() < fin:
            with verrou:
                if len(durees) >= plafond:
                    return
            code, _, duree, err = envoyer(url_base, sc, timeout=timeout, session=session)
            with verrou:
                durees.append(duree)
                if err or code != code_ok:
                    erreurs[0] += 1

    debut = time.perf_counter()
    with ThreadPoolExecutor(max_workers=users) as pool:
        for _ in range(users):
            pool.submit(utilisateur)
    m = resumer(durees, time.perf_counter() - debut)
    m.update(utilisateurs=users, duree_s=duree_s, erreurs=erreurs[0],
             taux_erreur=round(erreurs[0] / max(len(durees), 1), 4))
    echecs = []
    if m["taux_erreur"] > ch.get("taux_erreur_max", 0.01):
        echecs.append(f"Taux d'erreur {m['taux_erreur']:.1%} au-delà de {ch.get('taux_erreur_max', 0.01):.1%}.")
    if ch.get("p95_max_ms") and m.get("p95_ms", 0) > ch["p95_max_ms"]:
        echecs.append(f"p95 sous charge de {m['p95_ms']} ms au-delà de {ch['p95_max_ms']} ms.")
    res.update(code_http=None, duree_ms=m.get("moyenne_ms"), succes=not echecs,
               echecs=echecs, metriques=m)
    return res


EXECUTEURS = {
    "fonctionnel": executer_fonctionnel,
    "ia": executer_ia,
    "performance": executer_performance,
    "charge": executer_charge,
}


def executer_scenario(url_base, scenario, timeout=5.0):
    debut = time.perf_counter()
    try:
        res = EXECUTEURS[scenario.get("type", "fonctionnel")](url_base, scenario, timeout)
    except SecretManquant as e:
        res = {**_base(scenario), "code_http": None, "duree_ms": None,
               "succes": False, "echecs": [str(e)], "metriques": None}
    res["duree_totale_s"] = round(time.perf_counter() - debut, 3)
    return res


def executer_suite(url_base, scenarios, timeout=5.0, rappel=None):
    """Exécute tous les scénarios d'une suite. `rappel(i, total)` permet de suivre l'avancement."""
    refus = verifier_url(url_base)
    if refus:
        raise PermissionError(refus)
    resultats = []
    for i, sc in enumerate(scenarios, 1):
        resultats.append(executer_scenario(url_base, sc, timeout))
        if rappel:
            rappel(i, len(scenarios))
    return resultats


def resumer_campagne(resultats):
    n = len(resultats)
    ok = sum(r["succes"] for r in resultats)
    par_type = {}
    for r in resultats:
        t = par_type.setdefault(r["type"], {"total": 0, "succes": 0})
        t["total"] += 1
        t["succes"] += int(r["succes"])
    resume = {"total": n, "succes": ok, "echecs": n - ok,
              "taux_succes": round(ok / n, 3) if n else 0.0, "par_type": par_type}
    for r in resultats:
        if r["type"] == "ia" and r.get("metriques"):
            resume["taux_reussite_ia"] = r["metriques"]["taux_reussite"]
        if r["type"] == "performance" and r.get("metriques"):
            resume["latence_p95_ms"] = r["metriques"]["p95_ms"]
            resume["latence_moyenne_ms"] = r["metriques"]["moyenne_ms"]
        if r["type"] == "charge" and r.get("metriques"):
            resume["debit_charge_rps"] = r["metriques"].get("debit_rps")
    return resume
