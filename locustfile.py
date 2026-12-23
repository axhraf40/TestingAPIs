"""Campagne de charge Locust sur l'API cible (environnement de test uniquement).

Exemple : locust -f locustfile.py --host http://127.0.0.1:8001 --headless -u 10 -r 5 -t 20s --csv resultats/locust
La clé est lue dans CIBLE_API_KEY ; elle n'est jamais écrite dans ce fichier.
"""
import os
import random

from locust import HttpUser, between, task

AVIS = ["Produit parfait, livraison rapide", "Colis arrivé abîmé, très déçu",
        "Commande reçue mardi", "Service client injoignable", "Je recommande ce vendeur"]


class UtilisateurApi(HttpUser):
    wait_time = between(0.05, 0.2)

    def on_start(self):
        self.client.headers["X-API-Key"] = os.environ["CIBLE_API_KEY"]

    @task(5)
    def predire(self):
        with self.client.post("/api/v1/predire", json={"texte": random.choice(AVIS)},
                              catch_response=True) as r:
            if r.status_code != 200 or "classe" not in r.json():
                r.failure(f"Réponse inattendue : {r.status_code}")

    @task(1)
    def sante(self):
        self.client.get("/sante")
