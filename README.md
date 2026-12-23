# Plateforme de tests et de validation des APIs intelligentes

[![tests](https://github.com/axhraf40/TestingAPIs/actions/workflows/tests.yml/badge.svg)](https://github.com/axhraf40/TestingAPIs/actions/workflows/tests.yml)

Une API d'IA peut répondre `200` et quand même se tromper. Cette plateforme enregistre des APIs, leur envoie des scénarios de test et produit un rapport : codes HTTP, format des réponses, qualité de l'IA, latence et tenue en charge.

Mini-projet 06, module Développement d'applications intelligentes, 5IIR IADATA2, EMSI Rabat, 2026-2027.
Groupe 10 : Zineb Zulgami, Manal Mokhlis, Achraf Bouhmala. Encadrant : Pr. Yassine Rhazali.

![Tableau de bord](docs/captures/tableau_de_bord.png)

## Rapport et présentation

| Document | Lire en ligne | Fichier d'origine |
|---|---|---|
| Rapport (39 pages) | [PDF](livrables/Rapport_MiniProjet06.pdf) | [Word](livrables/Rapport_MiniProjet06.docx) |
| Présentation (21 diapositives) | [PDF](livrables/Presentation_MiniProjet06.pdf) | [PowerPoint](livrables/Presentation_MiniProjet06.pptx) |

## Ce que la plateforme vérifie

| Type de test | Ce qui est contrôlé |
|---|---|
| Fonctionnel | Code HTTP, schéma JSON, champs, types, valeurs, latence maximale |
| IA | Classe et score sur un jeu d'essai, avec un taux de réussite minimal |
| Performance | Latence moyenne, médiane, p95 et débit |
| Charge | Utilisateurs simultanés pendant une durée limitée, taux d'erreur |

Trois rôles se partagent le travail : le développeur enregistre les APIs et les suites, le testeur lance les campagnes, le responsable qualité accepte ou refuse le résultat. Chaque rapport s'exporte en JSON, CSV ou HTML.

## Captures d'écran

**Enregistrer une API et ses scénarios**

![Configuration](docs/captures/configuration.png)

**Lancer une campagne** (ici sur PokeAPI)

![Lancer une campagne](docs/captures/lancer_campagne.png)

**Lire le détail d'une campagne réussie**

![Détail](docs/captures/detail.png)

**Comprendre un échec** : cette suite contient 12 erreurs volontaires, et chacune est signalée avec sa cause.

![Échecs](docs/captures/echecs.png)

**Juger l'IA** : la réponse du modèle est comparée à la bonne réponse, avis par avis.

![Jeu d'essai IA](docs/captures/jeu_essai_ia.png)

## Résultats des tests

| Test | Résultat |
|---|---|
| Tests automatisés (pytest) | 35 réussis sur 35 |
| API de sentiment | 16 scénarios réussis sur 16 |
| Qualité du modèle sur 18 avis | 16 bonnes réponses, soit 89 % (seuil : 75 %) |
| 12 erreurs volontaires | 12 détectées |
| 8 APIs publiques | 28 scénarios réussis sur 28 |

Détail des APIs publiques, testées sous Windows le 22/12/2026 :

| API | Scénarios réussis |
|---|---|
| JSONPlaceholder | 5/5 |
| DummyJSON | 5/5 |
| PokeAPI | 4/4 |
| Open-Meteo | 3/3 |
| PyPI | 3/3 |
| npm | 3/3 |
| RubyGems | 3/3 |
| Agify | 2/2 |

Ces résultats dépendent aussi des APIs publiques : une limite d'appels atteinte (code 429) fait échouer les scénarios.

## Lancer le projet

### Windows

Installer Python 3.10 ou plus récent, puis double-cliquer sur `LANCER_PROJET.bat`. Le premier lancement installe les bibliothèques et prend quelques minutes. Le site s'ouvre sur http://127.0.0.1:8501, avec la clé d'accès de démonstration `cle-dev` déjà remplie.

### Linux ou macOS

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.exemple .env          # valeurs de démonstration, à changer avant toute mise en ligne
set -a; source .env; set +a   # à faire dans chaque terminal
python -m uvicorn api_cible.app:app --port 8001    # terminal 1
python -m uvicorn plateforme.app:app --port 8000   # terminal 2
python -m streamlit run dashboard/app.py --server.address 127.0.0.1   # terminal 3
```

### Docker

```bash
cp .env.exemple .env          # puis remplacer les valeurs
docker compose up --build
```

La configuration Docker est fournie, mais la construction des images n'a pas encore été testée.

## Refaire les tests

```bash
python -m pytest -q                 # tests automatisés
python tester_apis_externes.py      # API de sentiment et 8 APIs publiques, avec le lancement local (pas Docker)
```

[EXEMPLES_A_COLLER.txt](EXEMPLES_A_COLLER.txt) contient des APIs et des scénarios prêts à coller dans le site, dont les 12 erreurs volontaires. [TESTER_LE_SITE.md](TESTER_LE_SITE.md) explique chaque étape.

## Le modèle d'IA

L'API de démonstration classe un avis client en positif, négatif ou neutre. Le modèle combine TF-IDF et régression logistique (scikit-learn). Il est entraîné à chaque démarrage sur 555 avis fictifs générés par le code, sans téléchargement. Ces phrases sont peu variées : le modèle sert à montrer la plateforme, pas à analyser de vrais avis en production.

## Clés et sécurité

- Le dépôt ne contient aucune clé d'API réelle. `cle-dev`, `cle-test`, `cle-qa`, `cle-api-demo` et `cle-api-limitee` sont des valeurs de démonstration pour un usage local. Il faut les changer avant toute mise en ligne.
- Les vraies clés se placent dans des variables d'environnement ou dans `.env`, exclu par `.gitignore`.
- Un scénario désigne une clé par son nom, `{{secret:NOM}}`. La plateforme refuse une clé écrite en clair dans les en-têtes `X-API-Key` et `Authorization`.
- La plateforme n'appelle que les hôtes listés dans `HOTES_AUTORISES`.

## Structure

```
api_cible/       API de sentiment testée par la plateforme
plateforme/      API REST, moteur de tests, assertions, métriques, rapports
dashboard/       site Streamlit
donnees/         APIs, suites de scénarios et jeu d'essai IA
tests/           35 tests pytest
docs/captures/   captures d'écran
livrables/       rapport et présentation
```

Technologies : Python, FastAPI, Streamlit, scikit-learn, SQLite, pytest, Locust, Docker.

Le [guide de déploiement](GUIDE_DEPLOIEMENT.md) couvre l'installation locale, Docker, un serveur et l'intégration continue.
