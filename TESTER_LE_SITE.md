# Tester le site avec plusieurs APIs

## 1. Lancer le projet sur Windows

1. Python doit être installé (https://www.python.org/downloads/, case « Add python.exe to PATH » cochée).
2. Dans le dossier du projet, double-cliquer sur `LANCER_PROJET.bat`. Le premier lancement installe les bibliothèques et prend quelques minutes.
3. Trois fenêtres noires s'ouvrent. Il faut les laisser ouvertes : ce sont l'API de démonstration, la plateforme et le site.
4. Le site s'ouvre sur http://127.0.0.1:8501. S'il affiche une erreur, attendre quelques secondes et actualiser.

Pour tout arrêter, fermer les fenêtres.

## 2. Ne pas confondre les deux sortes de clés

| Clé | À quoi elle sert | Où la mettre |
|---|---|---|
| Clé de la plateforme (`cle-dev`, `cle-test`, `cle-qa`) | Entrer sur le site avec un rôle | Champ « Clé d'accès » à gauche |
| Clé d'une API externe (Groq, Gemini...) | Appeler cette API | Variable d'environnement Windows, jamais dans le site |

Mettre la clé d'une API externe dans « Clé d'accès » donne l'erreur 401, même si cette clé est valide.

| Clé | Droits |
|---|---|
| `cle-dev` (déjà remplie) | enregistrer une API, créer une suite, lancer, consulter |
| `cle-test` | lancer, consulter |
| `cle-qa` | consulter, accepter ou refuser une campagne |

## 3. Tester une première API : PyPI, sans clé

1. **Configuration**, bloc « Définition JSON de l'API » : effacer l'exemple, coller ceci, cliquer sur Enregistrer.

```json
{
  "nom": "PyPI",
  "url_base": "https://pypi.org",
  "environnement": "test",
  "version": "1.0",
  "endpoints": [{"chemin": "/pypi/{paquet}/json", "methodes": ["GET"]}]
}
```

2. Le site affiche « API enregistrée avec l'id N ». Retenir ce numéro.
3. Même page, « Créer une suite de scénarios » : mettre ce numéro dans « Id de l'API », coller ceci dans « Scénarios », cliquer sur Créer la suite.

```json
[
  {"nom": "Fiche de fastapi", "methode": "GET", "chemin": "/pypi/fastapi/json",
   "attendu": {"code": 200, "champs": ["info", "urls"]}},
  {"nom": "Paquet inexistant", "categorie": "erreur", "methode": "GET",
   "chemin": "/pypi/paquet-qui-nexiste-pas-emsi-06/json", "attendu": {"code": 404}}
]
```

4. **Lancer une campagne** : choisir la suite et l'API PyPI, cliquer sur Lancer. Résultat attendu : 2 scénarios réussis sur 2.
5. **Détail d'une campagne** : entrer le numéro de la campagne pour voir chaque scénario et exporter le rapport.

Pour montrer un échec, créer une suite où le premier scénario attend le code 201 au lieu de 200. La plateforme répond « Code HTTP 200 au lieu de [201] ».

## 4. Tester toutes les APIs d'un coup

Dans la fenêtre de `LANCER_PROJET.bat`, appuyer sur une touche. Le script `tester_apis_externes.py` enregistre l'API de démonstration (16 scénarios) et les APIs de `donnees/apis_externes`, lance une campagne sur chacune et affiche les résultats. Les campagnes apparaissent aussi dans le site.

Chaque fichier de ce dossier contient un bloc `api` et une liste `scenarios` que l'on peut copier dans le site.

## 5. Où trouver des APIs

Sans clé, à utiliser en premier :

| API | `url_base` | Exemple de chemin |
|---|---|---|
| JSONPlaceholder (articles fictifs) | https://jsonplaceholder.typicode.com | `/posts/1` |
| Open-Meteo (météo) | https://api.open-meteo.com | `/v1/forecast` |
| PokeAPI | https://pokeapi.co | `/api/v2/pokemon/pikachu` |
| DummyJSON (boutique fictive) | https://dummyjson.com | `/products/1` |
| Agify (âge estimé d'après un prénom) | https://api.agify.io | `/` |
| PyPI, npm, RubyGems | voir `donnees/apis_externes` | |

D'autres listes : https://github.com/public-api-lists/public-api-lists

Intelligence artificielle, avec une clé gratuite :

- Groq : https://console.groq.com/keys
- Google Gemini : https://aistudio.google.com/apikey

## 6. Tester une API d'IA avec une clé : exemple Groq

1. Créer un compte et une clé sur https://console.groq.com/keys.
2. Ouvrir PowerShell et taper, avec sa propre clé :

```powershell
setx GROQ_API_KEY "gsk_votre_cle"
```

3. Fermer les fenêtres du projet et relancer `LANCER_PROJET.bat`, car la plateforme lit les clés au démarrage.
4. Dans PowerShell, depuis le dossier du projet :

```powershell
.venv\Scripts\python.exe tester_apis_externes.py groq
```

Dans les scénarios, la clé s'écrit `"Authorization": "Bearer {{secret:GROQ_API_KEY}}"`. La plateforme met la vraie valeur au moment de l'envoi et ne l'enregistre pas dans la base.

## 7. Tester une autre API

1. Ajouter son domaine à la fin de la ligne `HOTES_AUTORISES` dans `LANCER_PROJET.bat`, sans `https://`, puis relancer.
2. Refaire la section 3 avec son adresse.

Ne pas lancer de scénario de type `charge` sur une API publique : ce serait envoyer des centaines de requêtes au serveur de quelqu'un d'autre. Les tests de charge se font sur l'API de démonstration.

Limite actuelle : le type `ia` attend la classe et le score au premier niveau de la réponse JSON. Les APIs comme Groq ou Gemini imbriquent leur réponse, donc on les teste avec le type `fonctionnel` et un schéma JSON.

## 8. Messages d'erreur

| Message | Cause | Solution |
|---|---|---|
| 401 Clé d'API absente ou invalide | Mauvaise clé dans « Clé d'accès » | Mettre `cle-dev` |
| 403 Le rôle n'a pas le droit | Le rôle ne permet pas cette action | Changer de clé (section 2) |
| 400 Hôte absent de la liste blanche | Domaine non autorisé | Section 7 |
| 400 doit référencer un secret | Clé écrite en clair dans un scénario | Écrire `{{secret:NOM}}` |
| Secret non défini dans l'environnement | Variable absente ou plateforme non relancée | Section 6, étapes 2 et 3 |
| Plateforme injoignable | La fenêtre Plateforme est fermée | Relancer `LANCER_PROJET.bat` |
