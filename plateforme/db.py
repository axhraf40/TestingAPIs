"""Persistance SQLite de la plateforme (catalogue, suites, campagnes, résultats)."""
import json
import os
import sqlite3
import threading
from datetime import datetime, timezone

CHEMIN = os.getenv("PLATEFORME_DB", "plateforme.db")
_verrou = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS apis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nom TEXT NOT NULL,
    url_base TEXT NOT NULL,
    environnement TEXT NOT NULL DEFAULT 'test',
    version TEXT NOT NULL DEFAULT '1.0',
    endpoints TEXT NOT NULL,           -- JSON : [{"chemin": "...", "methodes": ["GET"]}]
    cree_le TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS suites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nom TEXT NOT NULL,
    api_id INTEGER NOT NULL REFERENCES apis(id),
    scenarios TEXT NOT NULL,           -- JSON : liste de scénarios
    cree_le TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS campagnes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    suite_id INTEGER NOT NULL REFERENCES suites(id),
    api_id INTEGER NOT NULL REFERENCES apis(id),
    version_api TEXT NOT NULL,
    statut TEXT NOT NULL,              -- en_attente, en_cours, terminee, erreur
    progression TEXT,
    lance_par TEXT NOT NULL,
    debut TEXT, fin TEXT,
    resume TEXT,                       -- JSON
    validee_par TEXT, decision TEXT
);
CREATE TABLE IF NOT EXISTS resultats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campagne_id INTEGER NOT NULL REFERENCES campagnes(id),
    scenario TEXT, type TEXT, categorie TEXT, methode TEXT, chemin TEXT,
    succes INTEGER, code_http INTEGER, duree_ms REAL,
    details TEXT                       -- JSON complet du résultat
);
"""


def maintenant():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connexion():
    c = sqlite3.connect(CHEMIN, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def initialiser():
    with _verrou, connexion() as c:
        c.executescript(SCHEMA)


def executer(sql, params=()):
    with _verrou, connexion() as c:
        cur = c.execute(sql, params)
        return cur.lastrowid


def un(sql, params=()):
    with connexion() as c:
        ligne = c.execute(sql, params).fetchone()
        return dict(ligne) if ligne else None


def tous(sql, params=()):
    with connexion() as c:
        return [dict(x) for x in c.execute(sql, params).fetchall()]


def decoder(ligne, *champs):
    if ligne:
        for ch in champs:
            if ligne.get(ch):
                ligne[ch] = json.loads(ligne[ch])
    return ligne
