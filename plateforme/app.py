"""API REST de la plateforme de tests (FastAPI).

Rôles (clé passée dans l'en-tête X-API-Key) :
  developpeur : enregistre les APIs et les suites, lance des campagnes, consulte ;
  testeur     : lance des campagnes, consulte ;
  qualite     : consulte les rapports, compare les versions, valide une version.

Les clés sont lues dans la variable d'environnement PLATEFORME_CLES,
au format « cle:role:nom,cle:role:nom ». Aucune clé n'est écrite dans le code.
"""
import json
import os
import threading
from contextlib import asynccontextmanager
from typing import Any, Literal, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field, field_validator

from plateforme import db
from plateforme.moteur import executer_suite, resumer_campagne, verifier_url
from plateforme.rapport import par_endpoint, vers_csv, vers_html

PERMISSIONS = {
    "developpeur": {"lire", "ecrire", "lancer"},
    "testeur": {"lire", "lancer"},
    "qualite": {"lire", "valider"},
}



@asynccontextmanager
async def cycle_de_vie(app):
    db.initialiser()
    yield


app = FastAPI(title="Plateforme de tests des APIs intelligentes", version="1.0.0", lifespan=cycle_de_vie)


# ---------- Sécurité ----------
def charger_cles():
    cles = {}
    for item in os.getenv("PLATEFORME_CLES", "").split(","):
        parties = item.strip().split(":")
        if len(parties) == 3 and parties[1] in PERMISSIONS:
            cles[parties[0]] = {"role": parties[1], "nom": parties[2]}
    return cles


def exiger(permission):
    def dependance(x_api_key: str = Header(default="")):
        utilisateur = charger_cles().get(x_api_key)
        if not x_api_key or not utilisateur:
            raise HTTPException(401, "Clé d'API absente ou invalide.")
        if permission not in PERMISSIONS[utilisateur["role"]]:
            raise HTTPException(403, f"Le rôle « {utilisateur['role']} » n'a pas le droit « {permission} ».")
        return utilisateur
    return dependance


@app.exception_handler(HTTPException)
async def http_handler(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"erreur": exc.detail, "code": exc.status_code})


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    details = [f"{'.'.join(map(str, e['loc'][1:]))} : {e['msg']}" for e in exc.errors()]
    return JSONResponse(status_code=400, content={"erreur": "Données invalides.", "details": details, "code": 400})


# ---------- Schémas ----------
class Endpoint(BaseModel):
    chemin: str = Field(pattern=r"^/")
    methodes: list[Literal["GET", "POST", "PUT", "PATCH", "DELETE"]]


class ApiEntree(BaseModel):
    nom: str = Field(min_length=2, max_length=80)
    url_base: str
    environnement: Literal["dev", "test", "preprod"] = "test"
    version: str = Field(default="1.0", max_length=20)
    endpoints: list[Endpoint] = Field(min_length=1)

    @field_validator("url_base")
    @classmethod
    def url_valide(cls, v):
        refus = verifier_url(v)
        if refus:
            raise ValueError(refus)
        return v.rstrip("/")


class Scenario(BaseModel):
    nom: str = Field(min_length=2)
    type: Literal["fonctionnel", "ia", "performance", "charge"] = "fonctionnel"
    categorie: Literal["valide", "invalide", "limite", "erreur"] = "valide"
    methode: Literal["GET", "POST", "PUT", "PATCH", "DELETE"] = "GET"
    chemin: str = Field(pattern=r"^/")
    entetes: dict[str, str] = {}
    parametres: Optional[dict[str, Any]] = None
    corps: Optional[Any] = None
    attendu: Optional[dict[str, Any]] = None
    repetitions: int = Field(default=1, ge=1, le=100)
    rafale: int = Field(default=0, ge=0, le=50)  # requêtes envoyées avant la requête vérifiée (test 429)
    timeout: Optional[float] = Field(default=None, gt=0, le=30)
    ia: Optional[dict[str, Any]] = None
    performance: Optional[dict[str, Any]] = None
    charge: Optional[dict[str, Any]] = None

    @field_validator("entetes")
    @classmethod
    def pas_de_secret_en_clair(cls, v):
        for k, val in v.items():
            sensible = k.lower() in ("x-api-key", "authorization")
            # seule exception : une clé volontairement fausse pour tester le refus 401
            if sensible and val and "{{secret:" not in val and not val.startswith("invalide-"):
                raise ValueError(f"L'en-tête {k} doit référencer un secret ({{{{secret:NOM}}}}), pas une valeur en clair.")
        return v


class SuiteEntree(BaseModel):
    nom: str = Field(min_length=2, max_length=120)
    api_id: int
    scenarios: list[Scenario] = Field(min_length=1)


class Lancement(BaseModel):
    api_id: Optional[int] = None  # permet de rejouer la même suite sur une autre version


class Validation(BaseModel):
    decision: Literal["acceptee", "refusee"]
    commentaire: str = ""


# ---------- Routes ----------
@app.get("/sante")
def sante():
    return {"statut": "ok"}


@app.post("/api/v1/endpoints", status_code=201)
def enregistrer_api(entree: ApiEntree, u=Depends(exiger("ecrire"))):
    endpoints = json.dumps([e.model_dump() for e in entree.endpoints])
    api_id = db.executer(
        "INSERT INTO apis (nom, url_base, environnement, version, endpoints, cree_le) VALUES (?,?,?,?,?,?)",
        (entree.nom, entree.url_base, entree.environnement, entree.version, endpoints, db.maintenant()))
    return {"id": api_id, **entree.model_dump()}


@app.get("/api/v1/endpoints")
def lister_apis(u=Depends(exiger("lire"))):
    return [db.decoder(a, "endpoints") for a in db.tous("SELECT * FROM apis ORDER BY id")]


@app.post("/api/v1/suites", status_code=201)
def creer_suite(entree: SuiteEntree, u=Depends(exiger("ecrire"))):
    if not db.un("SELECT id FROM apis WHERE id=?", (entree.api_id,)):
        raise HTTPException(404, f"API {entree.api_id} introuvable.")
    scenarios = [s.model_dump(exclude_none=True) for s in entree.scenarios]
    suite_id = db.executer("INSERT INTO suites (nom, api_id, scenarios, cree_le) VALUES (?,?,?,?)",
                           (entree.nom, entree.api_id, json.dumps(scenarios), db.maintenant()))
    return {"id": suite_id, "nom": entree.nom, "api_id": entree.api_id, "nb_scenarios": len(scenarios)}


@app.get("/api/v1/suites")
def lister_suites(u=Depends(exiger("lire"))):
    return [db.decoder(s, "scenarios") for s in db.tous("SELECT * FROM suites ORDER BY id")]


def _executer_campagne(campagne_id, api, scenarios):
    db.executer("UPDATE campagnes SET statut='en_cours', debut=? WHERE id=?", (db.maintenant(), campagne_id))

    def rappel(i, total):
        db.executer("UPDATE campagnes SET progression=? WHERE id=?", (f"{i}/{total}", campagne_id))

    try:
        resultats = executer_suite(api["url_base"], scenarios, rappel=rappel)
        for r in resultats:
            db.executer(
                "INSERT INTO resultats (campagne_id, scenario, type, categorie, methode, chemin, succes, "
                "code_http, duree_ms, details) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (campagne_id, r["scenario"], r["type"], r["categorie"], r["methode"], r["chemin"],
                 int(r["succes"]), r.get("code_http"), r.get("duree_ms"), json.dumps(r, ensure_ascii=False)))
        db.executer("UPDATE campagnes SET statut='terminee', fin=?, resume=? WHERE id=?",
                    (db.maintenant(), json.dumps(resumer_campagne(resultats)), campagne_id))
    except Exception as e:  # la campagne passe en erreur au lieu de rester bloquée « en_cours »
        db.executer("UPDATE campagnes SET statut='erreur', fin=?, resume=? WHERE id=?",
                    (db.maintenant(), json.dumps({"erreur": str(e)}), campagne_id))


@app.post("/api/v1/suites/{suite_id}/executer", status_code=202)
def lancer_campagne(suite_id: int, lancement: Optional[Lancement] = None, u=Depends(exiger("lancer"))):
    suite = db.decoder(db.un("SELECT * FROM suites WHERE id=?", (suite_id,)), "scenarios")
    if not suite:
        raise HTTPException(404, f"Suite {suite_id} introuvable.")
    api_id = (lancement.api_id if lancement and lancement.api_id else suite["api_id"])
    api = db.un("SELECT * FROM apis WHERE id=?", (api_id,))
    if not api:
        raise HTTPException(404, f"API {api_id} introuvable.")
    campagne_id = db.executer(
        "INSERT INTO campagnes (suite_id, api_id, version_api, statut, lance_par) VALUES (?,?,?,?,?)",
        (suite_id, api_id, api["version"], "en_attente", u["nom"]))
    threading.Thread(target=_executer_campagne, args=(campagne_id, api, suite["scenarios"]),
                     daemon=True).start()
    return {"campagne_id": campagne_id, "statut": "en_attente",
            "suivi": f"/api/v1/campagnes/{campagne_id}"}


def _campagne(campagne_id):
    c = db.decoder(db.un(
        "SELECT c.*, a.nom AS api_nom FROM campagnes c JOIN apis a ON a.id=c.api_id WHERE c.id=?",
        (campagne_id,)), "resume")
    if not c:
        raise HTTPException(404, f"Campagne {campagne_id} introuvable.")
    return c


def _resultats(campagne_id):
    return [json.loads(r["details"]) for r in
            db.tous("SELECT details FROM resultats WHERE campagne_id=? ORDER BY id", (campagne_id,))]


@app.get("/api/v1/campagnes")
def lister_campagnes(u=Depends(exiger("lire"))):
    return [db.decoder(c, "resume") for c in db.tous(
        "SELECT c.*, a.nom AS api_nom FROM campagnes c JOIN apis a ON a.id=c.api_id ORDER BY c.id DESC")]


@app.get("/api/v1/campagnes/{campagne_id}")
def etat_campagne(campagne_id: int, u=Depends(exiger("lire"))):
    c = _campagne(campagne_id)
    c["resultats"] = [{k: r.get(k) for k in ("scenario", "type", "categorie", "succes", "code_http",
                                             "duree_ms", "echecs")} for r in _resultats(campagne_id)]
    return c


@app.get("/api/v1/rapports/{campagne_id}")
def rapport(campagne_id: int, format: Literal["json", "html", "csv"] = "json", u=Depends(exiger("lire"))):
    c = _campagne(campagne_id)
    if c["statut"] not in ("terminee", "erreur"):
        raise HTTPException(409, f"Campagne {campagne_id} encore {c['statut']}.")
    resultats = _resultats(campagne_id)
    if format == "html":
        return HTMLResponse(vers_html(c, resultats))
    if format == "csv":
        return PlainTextResponse(vers_csv(resultats), media_type="text/csv")
    return {"campagne": c, "par_endpoint": par_endpoint(resultats), "resultats": resultats}


@app.get("/api/v1/historique")
def historique(api_nom: Optional[str] = None, suite_id: Optional[int] = None, u=Depends(exiger("lire"))):
    sql = ("SELECT c.id, c.suite_id, c.version_api, c.statut, c.debut, c.resume, c.decision, a.nom AS api_nom "
           "FROM campagnes c JOIN apis a ON a.id=c.api_id WHERE c.statut='terminee'")
    params = []
    if api_nom:
        sql += " AND a.nom=?"
        params.append(api_nom)
    if suite_id:
        sql += " AND c.suite_id=?"
        params.append(suite_id)
    campagnes = [db.decoder(c, "resume") for c in db.tous(sql + " ORDER BY c.id", params)]
    comparaison = None
    if len(campagnes) >= 2:
        a, b = campagnes[-2], campagnes[-1]
        comparaison = {"reference": a["id"], "nouvelle": b["id"], "ecarts": {}}
        for k in ("taux_succes", "taux_reussite_ia", "latence_moyenne_ms", "latence_p95_ms", "debit_charge_rps"):
            va, vb = (a["resume"] or {}).get(k), (b["resume"] or {}).get(k)
            if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
                comparaison["ecarts"][k] = {"avant": va, "apres": vb, "delta": round(vb - va, 3)}
        regressions = set()
        res_a = {r["scenario"]: r["succes"] for r in _resultats(a["id"])}
        for r in _resultats(b["id"]):
            if res_a.get(r["scenario"]) and not r["succes"]:
                regressions.add(r["scenario"])
        comparaison["regressions"] = sorted(regressions)
    return {"campagnes": campagnes, "comparaison": comparaison}


@app.post("/api/v1/campagnes/{campagne_id}/valider")
def valider(campagne_id: int, v: Validation, u=Depends(exiger("valider"))):
    c = _campagne(campagne_id)
    if c["statut"] != "terminee":
        raise HTTPException(409, "Seule une campagne terminée peut être validée.")
    db.executer("UPDATE campagnes SET validee_par=?, decision=? WHERE id=?", (u["nom"], v.decision, campagne_id))
    return {"campagne_id": campagne_id, "decision": v.decision, "validee_par": u["nom"],
            "commentaire": v.commentaire}
