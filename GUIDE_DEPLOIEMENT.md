# Guide de déploiement : plateforme de tests des APIs intelligentes

## 1. Présentation et prérequis

### 1.1 Les composants

La plateforme se compose de trois processus. Chacun se lance avec une seule commande et lit sa configuration dans des variables d'environnement. Aucun secret n'est écrit dans le code.

*Composants et ports par défaut*

|Composant|Module ou fichier|Port|Rôle|
|---|---|---|---|
|API cible|api_cible.app:app|8001|API de sentiment de démonstration|
|Plateforme|plateforme.app:app|8000|Catalogue, suites, campagnes, rapports, historique|
|Tableau de bord|dashboard/app.py (Streamlit)|8501|Interface des développeurs, testeurs et responsables qualité|

L'API cible sert à la démonstration. Pour tester une autre API, on l'enregistre dans le catalogue et on ajoute son hôte à la liste blanche.

### 1.2 Prérequis

- Python 3.10 ou plus récent (la CI utilise Python 3.11).
- pip et le module venv.
- Pour Docker : Docker Engine avec le plugin docker compose.

Les dépendances sont listées dans requirements.txt : fastapi, uvicorn, pydantic, scikit-learn, requests, jsonschema, pandas, matplotlib, streamlit, pytest, httpx et locust.

### 1.3 Variables d'environnement

Le fichier .env.exemple donne le modèle. On le copie en .env et on remplace chaque valeur. Le fichier .env est exclu du dépôt par .gitignore.

*Variables d'environnement*

|Variable|Lue par|Valeur par défaut|Rôle|
|---|---|---|---|
|CIBLE_API_KEY|API cible, moteur|vide|Clé normale de l'API cible (1000 requêtes par seconde)|
|CIBLE_API_KEY_LIMITEE|API cible, moteur|vide|Clé limitée à 5 requêtes par 60 secondes, pour le scénario 429|
|PLATEFORME_CLES|Plateforme|vide|Clés et rôles au format cle:role:nom séparés par des virgules|
|HOTES_AUTORISES|Plateforme, moteur|127.0.0.1,localhost|Liste blanche des hôtes que la plateforme a le droit d'appeler|
|PLATEFORME_DB|Plateforme|plateforme.db|Chemin du fichier SQLite|
|CHARGE_UTILISATEURS_MAX|Moteur|20|Plafond d'utilisateurs simultanés en test de charge|
|CHARGE_DUREE_MAX_S|Moteur|30|Plafond de durée d'un test de charge, en secondes|
|CHARGE_REQUETES_MAX|Moteur|3000|Plafond de requêtes d'un test de charge|
|PLATEFORME_URL|Tableau de bord|http://127.0.0.1:8000|Adresse de la plateforme|
|PLATEFORME_CLE_UI|Tableau de bord|vide|Clé préremplie dans la barre latérale|

Les rôles acceptés dans PLATEFORME_CLES sont developpeur, testeur et qualite. Un rôle mal orthographié fait ignorer la clé, et la plateforme répond alors 401.

Le moteur lit aussi CIBLE_API_KEY et CIBLE_API_KEY_LIMITEE : les scénarios écrivent {{secret:CIBLE_API_KEY}} dans leurs en-têtes, et le moteur remplace ce repère par la valeur de la variable au moment de l'exécution. Le processus de la plateforme doit donc connaître ces deux variables.

## 2. Déploiement local

### 2.1 Installer

Depuis le dossier du projet :

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Sous Windows (PowerShell) :

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Si PowerShell refuse d'exécuter Activate.ps1, autoriser les scripts pour la session courante avec Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass.

### 2.2 Définir les variables

Linux ou macOS :

```bash
export CIBLE_API_KEY="une-cle-longue-et-aleatoire"
export CIBLE_API_KEY_LIMITEE="une-autre-cle"
export PLATEFORME_CLES="cle-dev:developpeur:Zineb,cle-test:testeur:Manal,cle-qa:qualite:Achraf"
export HOTES_AUTORISES="127.0.0.1,localhost"
export PLATEFORME_DB="plateforme.db"
```

Windows (PowerShell) :

```powershell
$env:CIBLE_API_KEY = "une-cle-longue-et-aleatoire"
$env:CIBLE_API_KEY_LIMITEE = "une-autre-cle"
$env:PLATEFORME_CLES = "cle-dev:developpeur:Zineb,cle-test:testeur:Manal,cle-qa:qualite:Achraf"
$env:HOTES_AUTORISES = "127.0.0.1,localhost"
$env:PLATEFORME_DB = "plateforme.db"
```

Ces variables ne valent que pour le terminal où on les tape. Chaque service se lance dans un terminal séparé, donc on les redéfinit dans chacun (ou on les place dans un script). Pour générer une clé : python -c "import secrets; print(secrets.token_urlsafe(16))".

### 2.3 Lancer les trois services

Un terminal par commande, toujours depuis le dossier du projet :

```bash
python -m uvicorn api_cible.app:app --host 127.0.0.1 --port 8001
python -m uvicorn plateforme.app:app --host 127.0.0.1 --port 8000
python -m streamlit run dashboard/app.py --server.port 8501
```

Sous PowerShell, les commandes sont les mêmes. Sous Windows, LANCER_PROJET.bat fait tout ce qui précède en un double-clic.

Le tableau de bord s'ouvre sur http://localhost:8501. La documentation interactive de chaque API FastAPI est servie sur /docs, par exemple http://127.0.0.1:8000/docs.

### 2.4 Lancer les tests

```bash
python -m pytest -q
```

Les tests démarrent leur propre API cible sur un port libre et utilisent une base SQLite temporaire. Ils n'ont pas besoin que les services de la section 2.3 tournent. Résultat attendu : 35 passed.

### 2.5 Lancer une campagne de charge avec Locust

Locust lit la clé dans CIBLE_API_KEY. On le lance uniquement sur une API cible de test :

```bash
python -m locust -f locustfile.py --host http://127.0.0.1:8001 --headless -u 10 -r 5 -t 20s --csv resultats/locust
```

Le dossier resultats/ doit exister avant la commande (mkdir resultats). Sans l'option --headless, Locust ouvre son interface web sur http://localhost:8089.

## 3. Déploiement avec Docker

### 3.1 Fichiers fournis

Le projet contient un Dockerfile et un docker-compose.yml.

- Le Dockerfile part de python:3.11-slim, installe requirements.txt, copie le code et lance le processus sous un utilisateur non root (appuser).
- docker-compose.yml déclare trois services : api-cible (8001), plateforme (8000) et dashboard (8501). Les trois utilisent la même image avec une commande différente.
- .dockerignore exclut .git, .env, les bases SQLite, resultats/ et les caches.

### 3.2 Lancer

Créer le fichier .env à côté de docker-compose.yml :

```bash
cp .env.exemple .env
# puis remplacer CIBLE_API_KEY, CIBLE_API_KEY_LIMITEE et PLATEFORME_CLES
docker compose up --build
```

docker compose lit .env pour remplacer les ${...} du fichier compose. Pour vérifier la configuration sans rien construire : docker compose config.

### 3.3 Points d'attention

- Dans le réseau Docker, la plateforme appelle l'API cible par son nom de service. HOTES_AUTORISES vaut donc api-cible,127.0.0.1,localhost dans docker-compose.yml, et l'API s'enregistre avec http://api-cible:8001 comme url_base, pas avec 127.0.0.1.
- Le tableau de bord joint la plateforme à l'adresse http://plateforme:8000 (variable PLATEFORME_URL du service dashboard). Le navigateur, lui, ouvre http://localhost:8501.
- La base SQLite est écrite dans /app/data/plateforme.db, sur le volume nommé donnees-plateforme. Elle survit à docker compose down, mais pas à docker compose down -v.
- Le service dashboard ne reçoit pas PLATEFORME_CLE_UI : on saisit la clé dans la barre latérale.

Le docker-compose.yml a été validé avec docker compose config. La construction de l'image n'a pas pu être testée pendant la rédaction de ce guide, parce que Docker Hub limitait le nombre de téléchargements.

## 4. Déploiement sur un serveur ou le cloud

### 4.1 Principes

On déploie chaque composant comme un service séparé : la plateforme, le tableau de bord et, si besoin, l'API cible de démonstration. Sur une machine virtuelle, docker compose suffit. Sur une plateforme d'hébergement comme Render, on crée un service web par composant avec la commande de démarrage correspondante :

```bash
uvicorn plateforme.app:app --host 0.0.0.0 --port $PORT
streamlit run dashboard/app.py --server.port $PORT --server.address 0.0.0.0 --server.headless true
```

La variable PORT est fournie par la plupart des hébergeurs ; sur une machine virtuelle, on fixe le port soi-même.

### 4.2 Sécurité en production

- Placer la plateforme et le tableau de bord derrière un proxy inverse qui termine HTTPS (Nginx, Caddy ou le proxy fourni par l'hébergeur). Les clés X-API-Key circulent dans les en-têtes : sans HTTPS, elles passent en clair.
- Écrire les secrets dans les variables d'environnement du service chez l'hébergeur, jamais dans le dépôt.
- Restreindre HOTES_AUTORISES aux seuls hôtes des APIs que l'équipe a le droit de tester. Une API de production ne doit pas figurer dans la liste.
- Garder les plafonds de charge (CHARGE_UTILISATEURS_MAX, CHARGE_DUREE_MAX_S, CHARGE_REQUETES_MAX) à des valeurs que l'environnement de test supporte.
- Séparer les environnements : le champ environnement d'une API enregistrée vaut dev, test ou preprod.

### 4.3 Persistance

SQLite convient à une seule instance de la plateforme. Il faut alors un disque persistant monté sur le dossier de PLATEFORME_DB : beaucoup d'hébergeurs effacent le système de fichiers à chaque redéploiement. Pour plusieurs instances, il faut remplacer SQLite par PostgreSQL ; le module plateforme/db.py concentre tous les accès à la base, c'est le seul fichier à adapter.

### 4.4 Limite connue

Les campagnes s'exécutent dans un thread du processus de la plateforme. Si le processus redémarre pendant une campagne, elle reste au statut en_cours. Pour un usage partagé, une file de tâches (Celery, RQ) serait plus sûre.

## 5. Intégration continue

Le fichier .github/workflows/tests.yml lance les tests à chaque push et à chaque pull request :

```yaml
name: tests
on: [push, pull_request]
jobs:
  pytest:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -r requirements.txt
      - run: pytest -q
```

Le fichier s'active dès que le projet est poussé sur GitHub. Les tests génèrent leurs propres clés : aucun secret GitHub n'est nécessaire. Pour bloquer une fusion quand un test échoue, on rend le contrôle pytest obligatoire dans les règles de protection de la branche principale.

## 6. Vérification après déploiement

### 6.1 Santé et authentification

```bash
curl http://127.0.0.1:8000/sante
# {"statut":"ok"}
curl http://127.0.0.1:8001/sante
# {"statut":"ok","version":"1.0"}
curl -i http://127.0.0.1:8000/api/v1/campagnes
# HTTP/1.1 401 Unauthorized
curl http://127.0.0.1:8000/api/v1/campagnes -H "X-API-Key: cle-qa"
# []
```

### 6.2 Lancer une campagne par l'API

Les fichiers du dossier donnees/ servent de point de départ. Le fichier de suite ne contient pas api_id : on l'ajoute avant l'envoi.

```bash
# 1. Enregistrer l'API cible (rôle developpeur) : réponse 201 avec "id": 1
curl -X POST http://127.0.0.1:8000/api/v1/endpoints \
  -H "X-API-Key: cle-dev" -H "Content-Type: application/json" \
  -d @donnees/api_sentiment.json

# 2. Créer la suite de 16 scénarios en lui ajoutant api_id
python -c "import json; s=json.load(open('donnees/suite_sentiment.json', encoding='utf-8')); s['api_id']=1; json.dump(s, open('suite.json','w', encoding='utf-8'), ensure_ascii=False)"
curl -X POST http://127.0.0.1:8000/api/v1/suites \
  -H "X-API-Key: cle-dev" -H "Content-Type: application/json" \
  -d @suite.json

# 3. Lancer la campagne (rôle testeur) : réponse 202 avec campagne_id
curl -X POST http://127.0.0.1:8000/api/v1/suites/1/executer -H "X-API-Key: cle-test"

# 4. Suivre l'état, puis lire le rapport (rôle qualite)
curl http://127.0.0.1:8000/api/v1/campagnes/1 -H "X-API-Key: cle-qa"
curl "http://127.0.0.1:8000/api/v1/rapports/1?format=html" -H "X-API-Key: cle-qa" -o rapport_1.html
```

La campagne dure environ 15 secondes, surtout à cause du test de charge de 8 secondes. Le résumé attendu est 16 scénarios réussis sur 16. Pour comparer deux campagnes, on relance la même suite puis on lit /api/v1/historique.

Sous PowerShell, curl est un alias d'Invoke-WebRequest : écrire curl.exe pour utiliser les mêmes options, et remplacer les barres obliques inverses de fin de ligne par des accents graves (`).

### 6.3 Tableau de bord

Ouvrir http://localhost:8501, coller une clé dans la barre latérale et vérifier que la vue Tableau de bord liste la campagne. La vue Détail d'une campagne doit proposer les exports JSON, CSV et HTML.

## 7. Dépannage

*Problèmes fréquents*

|Symptôme|Cause probable|Correction|
|---|---|---|
|401 Clé d'API absente ou invalide|En-tête X-API-Key manquant, clé absente de PLATEFORME_CLES ou rôle mal orthographié|Vérifier le format cle:role:nom et les rôles developpeur, testeur, qualite ; relancer la plateforme après modification|
|403 sur une action|Le rôle n'a pas ce droit (le testeur ne valide pas, le responsable qualité ne lance pas)|Utiliser la clé du bon rôle|
|400 absent de la liste blanche HOTES_AUTORISES|L'hôte de url_base n'est pas autorisé|Ajouter l'hôte à HOTES_AUTORISES, puis relancer la plateforme|
|400 L'en-tête X-API-Key doit référencer un secret|Clé écrite en clair dans un scénario|Écrire {{secret:NOM}} et définir la variable NOM dans l'environnement de la plateforme|
|Scénario en échec avec Secret non défini|La plateforme ne connaît pas CIBLE_API_KEY ou CIBLE_API_KEY_LIMITEE|Exporter ces variables dans le terminal de la plateforme, pas seulement dans celui de l'API cible|
|Campagne bloquée au statut en_cours|La plateforme a redémarré pendant l'exécution|Relancer la campagne ; les campagnes interrompues ne reprennent pas|
|Scénarios de l'API cible en échec avec 401 (Quota dépassé reçoit 401 au lieu de 429)|CIBLE_API_KEY ou CIBLE_API_KEY_LIMITEE n'a pas la même valeur dans l'API cible et dans la plateforme|Donner les mêmes valeurs aux deux processus, puis les relancer|
|Plateforme injoignable dans le tableau de bord|PLATEFORME_URL pointe vers une mauvaise adresse|Vérifier PLATEFORME_URL ; sous Docker, elle vaut http://plateforme:8000|
|toomanyrequests ou 429 au téléchargement de python:3.11-slim|Limite de téléchargements anonymes de Docker Hub|Se connecter avec docker login, ou attendre et relancer docker compose up --build|
|Tests Locust en échec avec KeyError CIBLE_API_KEY|La variable n'est pas définie dans le terminal de Locust|Définir CIBLE_API_KEY avant la commande locust|
