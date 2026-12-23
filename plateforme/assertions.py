"""Assertions déterministes sur une réponse HTTP.

Chaque fonction renvoie une liste de messages d'échec (vide = succès),
ce qui permet d'afficher toutes les erreurs d'un scénario d'un coup.
"""
import json

from jsonschema import Draft7Validator

TYPES = {
    "string": str,
    "number": (int, float),
    "integer": int,
    "boolean": bool,
    "object": dict,
    "array": list,
}


def lire_json(texte):
    """Retourne (objet, erreur). Une réponse vide ou mal formée donne une erreur explicite."""
    if texte is None or texte == "":
        return None, "Réponse vide : JSON attendu."
    try:
        return json.loads(texte), None
    except (ValueError, TypeError) as e:
        return None, f"JSON mal formé : {e}"


def verifier_code(code_obtenu, code_attendu):
    if code_attendu is None:
        return []
    attendus = code_attendu if isinstance(code_attendu, list) else [code_attendu]
    if code_obtenu not in attendus:
        return [f"Code HTTP {code_obtenu} au lieu de {attendus}."]
    return []


def verifier_schema(corps, schema):
    if not schema:
        return []
    validateur = Draft7Validator(schema)
    return [f"Schéma : {'/'.join(map(str, e.path)) or 'racine'} : {e.message}"
            for e in validateur.iter_errors(corps)]


def verifier_champs(corps, champs):
    if not champs:
        return []
    if not isinstance(corps, dict):
        return ["Corps JSON attendu sous forme d'objet."]
    return [f"Champ obligatoire absent : « {c} »." for c in champs if c not in corps]


def verifier_types(corps, types):
    if not types or not isinstance(corps, dict):
        return []
    echecs = []
    for champ, nom_type in types.items():
        if champ not in corps:
            continue  # l'absence est signalée par verifier_champs
        attendu = TYPES[nom_type]
        valeur = corps[champ]
        # bool est une sous-classe de int en Python : on l'exclut des nombres
        if isinstance(valeur, bool) and nom_type in ("number", "integer"):
            echecs.append(f"Type de « {champ} » : booléen au lieu de {nom_type}.")
        elif not isinstance(valeur, attendu):
            echecs.append(f"Type de « {champ} » : {type(valeur).__name__} au lieu de {nom_type}.")
    return echecs


def verifier_valeurs(corps, valeurs):
    if not valeurs or not isinstance(corps, dict):
        return []
    return [f"Valeur de « {k} » : {corps.get(k)!r} au lieu de {v!r}."
            for k, v in valeurs.items() if corps.get(k) != v]


def verifier_latence(duree_ms, latence_max_ms):
    if latence_max_ms is None or duree_ms is None:
        return []
    if duree_ms > latence_max_ms:
        return [f"Latence {duree_ms:.0f} ms au-delà du maximum de {latence_max_ms} ms."]
    return []


def evaluer(code, texte, duree_ms, attendu):
    """Applique toutes les assertions du bloc « attendu » d'un scénario."""
    attendu = attendu or {}
    echecs = verifier_code(code, attendu.get("code"))
    besoin_json = any(attendu.get(k) for k in ("schema", "champs", "types", "valeurs"))
    corps = None
    if besoin_json:
        corps, err = lire_json(texte)
        if err:
            echecs.append(err)
        else:
            echecs += verifier_schema(corps, attendu.get("schema"))
            echecs += verifier_champs(corps, attendu.get("champs"))
            echecs += verifier_types(corps, attendu.get("types"))
            echecs += verifier_valeurs(corps, attendu.get("valeurs"))
    echecs += verifier_latence(duree_ms, attendu.get("latence_max_ms"))
    return echecs
