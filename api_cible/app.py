"""API cible de démonstration : analyse de sentiment d'avis clients.

Cette API sert de « système sous test » pour la plateforme.
Variables d'environnement :
  CIBLE_API_KEY          clé normale (quota large)
  CIBLE_API_KEY_LIMITEE  clé de démonstration avec un quota de 5 requêtes / 60 s
  API_VERSION            numéro de version affiché (1.0 par défaut)
"""
import os
import threading
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from api_cible.modele import entrainer

VERSION = os.getenv("API_VERSION", "1.0")
CLE = os.getenv("CIBLE_API_KEY", "")
CLE_LIMITEE = os.getenv("CIBLE_API_KEY_LIMITEE", "")

QUOTAS = {CLE: (1000, 1.0), CLE_LIMITEE: (5, 60.0)}  # clé -> (requêtes max, fenêtre en s)
_appels = defaultdict(deque)
_verrou = threading.Lock()

MODELE = entrainer()

app = FastAPI(title=f"API cible - sentiment ({VERSION})", version=VERSION)


class Requete(BaseModel):
    texte: str


def erreur(code, message):
    return JSONResponse(status_code=code, content={"erreur": message, "code": code})


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    return erreur(400, "Corps de requête invalide : le champ « texte » (chaîne) est obligatoire.")


def verifier_cle(cle):
    """Retourne une JSONResponse d'erreur, ou None si l'accès est autorisé."""
    if not cle or cle not in QUOTAS or not cle.strip():
        return erreur(401, "Clé d'API absente ou invalide.")
    limite, fenetre = QUOTAS[cle]
    maintenant = time.monotonic()
    with _verrou:
        file = _appels[cle]
        while file and maintenant - file[0] > fenetre:
            file.popleft()
        if len(file) >= limite:
            return erreur(429, f"Quota dépassé : {limite} requêtes par {int(fenetre)} s.")
        file.append(maintenant)
    return None


@app.get("/sante")
def sante():
    return {"statut": "ok", "version": VERSION}


@app.post("/api/v1/predire")
def predire(req: Requete, x_api_key: str = Header(default="")):
    refus = verifier_cle(x_api_key)
    if refus:
        return refus
    texte = req.texte.strip()
    if len(texte) < 3:
        return erreur(400, "Le texte doit contenir au moins 3 caractères.")
    if len(texte) > 1000:
        return erreur(400, "Le texte ne doit pas dépasser 1000 caractères.")
    debut = time.perf_counter()
    probas = MODELE.predict_proba([texte])[0]
    classes = list(MODELE.classes_)
    i = int(probas.argmax())
    corps = {
        "classe": classes[i],
        "score": round(float(probas[i]), 4),
        "probabilites": {c: round(float(p), 4) for c, p in zip(classes, probas)},
        "latence_ms": round((time.perf_counter() - debut) * 1000, 2),
        "version": VERSION,
    }
    return corps


@app.get("/api/v1/modeles/{nom}")
def modele(nom: str, x_api_key: str = Header(default="")):
    refus = verifier_cle(x_api_key)
    if refus:
        return refus
    if nom != "sentiment":
        return erreur(404, f"Modèle « {nom} » introuvable.")
    return {"nom": "sentiment", "classes": list(MODELE.classes_), "version": VERSION}


@app.get("/api/v1/erreur-simulee")
def erreur_simulee():
    """Endpoint de démonstration qui renvoie toujours une erreur serveur."""
    return erreur(500, "Erreur interne simulée.")


@app.get("/api/v1/lent")
def lent(delai: float = 3.0):
    """Endpoint de démonstration qui répond après `delai` secondes (max 10)."""
    time.sleep(min(max(delai, 0.0), 10.0))
    return {"statut": "ok", "delai": delai}
