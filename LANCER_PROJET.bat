@echo off
rem Lance tout le projet en local : API de demonstration, plateforme et site.
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1

if exist ".venv\Scripts\python.exe" goto installe
echo Creation de l'environnement Python...
py -3 -m venv .venv 2>nul || python -m venv .venv
if not exist ".venv\Scripts\python.exe" (
  echo Python est introuvable. Installez-le depuis https://www.python.org/downloads/ en cochant "Add python.exe to PATH".
  pause
  exit /b 1
)
:installe
echo Installation des bibliotheques, quelques minutes la premiere fois...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo L'installation a echoue. Lisez le message ci-dessus.
  pause
  exit /b 1
)

rem Cles de demonstration : elles ne servent que sur cet ordinateur.
set "CIBLE_API_KEY=cle-api-demo"
set "CIBLE_API_KEY_LIMITEE=cle-api-limitee"
set "PLATEFORME_CLES=cle-dev:developpeur:Dev,cle-test:testeur:Testeur,cle-qa:qualite:Responsable QA"
set "PLATEFORME_CLE_UI=cle-dev"
set "PLATEFORME_DB=plateforme.db"
rem Pour tester une autre API, ajoutez son domaine a la fin de cette ligne.
set "HOTES_AUTORISES=127.0.0.1,localhost,jsonplaceholder.typicode.com,api.open-meteo.com,pokeapi.co,dummyjson.com,api.agify.io,pypi.org,registry.npmjs.org,rubygems.org,api.groq.com,generativelanguage.googleapis.com"

start "API sentiment - 8001" cmd /k ".venv\Scripts\python.exe -m uvicorn api_cible.app:app --host 127.0.0.1 --port 8001"
start "Plateforme - 8000" cmd /k ".venv\Scripts\python.exe -m uvicorn plateforme.app:app --host 127.0.0.1 --port 8000"
start "Site - 8501" cmd /k ".venv\Scripts\python.exe -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false"

echo Demarrage des services...
timeout /t 15 /nobreak >nul
start "" http://127.0.0.1:8501

echo.
echo Site       : http://127.0.0.1:8501
echo Cle d'acces: cle-dev (tout sauf valider), cle-test (lancer), cle-qa (valider)
echo.
echo Appuyez sur une touche pour tester les APIs publiques, ou fermez cette fenetre.
pause >nul
".venv\Scripts\python.exe" tester_apis_externes.py
pause
