"""Modèle de sentiment de l'API cible de démonstration.

Classifieur TF-IDF (n-grammes de caractères) + régression logistique,
entraîné sur des avis clients fictifs générés à partir de gabarits.
Trois classes : positif, negatif, neutre.
"""
import random

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

OBJETS = [
    "le produit", "la livraison", "le service client", "l'application", "la commande",
    "le colis", "le remboursement", "l'emballage", "la qualité", "le site web",
    "le vendeur", "l'article", "le support", "le prix", "la batterie",
]

POSITIFS = [
    "{o} est excellent", "{o} est parfait", "très satisfait de {o}", "j'adore {o}",
    "{o} est arrivé rapidement, merci", "super expérience avec {o}", "{o} fonctionne très bien",
    "je recommande {o} sans hésiter", "{o} dépasse mes attentes", "bravo pour {o}",
    "{o} est de très bonne qualité", "content de {o}, rien à redire", "{o} est génial",
]

NEGATIFS = [
    "{o} est horrible", "{o} est arrivé cassé", "très déçu par {o}", "je déteste {o}",
    "{o} ne fonctionne pas", "{o} est une arnaque", "jamais plus je ne commande, {o} est nul",
    "{o} est arrivé en retard de deux semaines", "{o} est de mauvaise qualité",
    "remboursez-moi, {o} est inacceptable", "{o} est catastrophique", "{o} m'a fait perdre mon temps",
]

NEUTRES = [
    "{o} est arrivé mardi", "j'ai reçu {o} aujourd'hui", "{o} correspond à la description",
    "{o} est conforme", "je n'ai pas encore testé {o}", "{o} a été livré au point relais",
    "quelle est la garantie pour {o} ?", "{o} est dans la moyenne", "{o} est correct, sans plus",
    "j'ai une question sur {o}", "{o} est disponible en deux couleurs", "commande de {o} passée hier",
]


def generer_jeu_entrainement(proportion=1.0, graine=42):
    """Construit le jeu d'entraînement. proportion < 1 réduit le jeu."""
    rng = random.Random(graine)
    textes, etiquettes = [], []
    for gabarits, classe in ((POSITIFS, "positif"), (NEGATIFS, "negatif"), (NEUTRES, "neutre")):
        for g in gabarits:
            for o in OBJETS:
                textes.append(g.format(o=o))
                etiquettes.append(classe)
    paires = list(zip(textes, etiquettes))
    rng.shuffle(paires)
    n = max(30, int(len(paires) * proportion))
    paires = paires[:n]
    return [p[0] for p in paires], [p[1] for p in paires]


def entrainer(proportion=1.0, bruit=0.0, graine=42):
    """Entraîne le pipeline. bruit = part d'étiquettes permutées (pour simuler un modèle dégradé)."""
    rng = random.Random(graine)
    X, y = generer_jeu_entrainement(proportion, graine)
    if bruit > 0:
        classes = ["positif", "negatif", "neutre"]
        y = [rng.choice(classes) if rng.random() < bruit else e for e in y]
    pipe = Pipeline([
        ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)),
        ("clf", LogisticRegression(max_iter=2000)),
    ])
    pipe.fit(X, y)
    return pipe
