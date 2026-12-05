@echo off
chcp 65001 >nul
title FinAll Assurance - demarrage
set ROOT=%~dp0
set LOG=%ROOT%demarrage.log
echo === FinAll Assurance : demarrage %date% %time% === > "%LOG%"
echo === FinAll Assurance : demarrage ===
echo (journal detaille : %LOG%)

cd /d "%ROOT%lloyd-backend"
if not exist ".venv\Scripts\python.exe" (
  echo [ERREUR] Environnement Python introuvable : lloyd-backend\.venv
  echo [ERREUR] venv introuvable >> "%LOG%"
  pause & exit /b 1
)
set PY=%ROOT%lloyd-backend\.venv\Scripts\python.exe

echo [1/6] Dependances Python...
echo --- pip >> "%LOG%"
"%PY%" -m pip install -r requirements.txt >> "%LOG%" 2>&1 || (echo [ERREUR] pip - voir demarrage.log & echo [ERREUR] pip >> "%LOG%" & pause & exit /b 1)

echo [2/6] Migrations MariaDB...
echo --- migrate >> "%LOG%"
"%PY%" manage.py migrate >> "%LOG%" 2>&1 || (echo [ERREUR] migrate - MariaDB est-il demarre ? voir demarrage.log & echo [ERREUR] migrate >> "%LOG%" & pause & exit /b 1)

echo [3/6] Chargement du catalogue...
echo --- seed_catalogue >> "%LOG%"
"%PY%" manage.py seed_catalogue >> "%LOG%" 2>&1 || (echo [ERREUR] seed_catalogue - voir demarrage.log & echo [ERREUR] seed >> "%LOG%" & pause & exit /b 1)

echo [4/6] Profils de demonstration...
echo --- seed_demo >> "%LOG%"
"%PY%" manage.py seed_demo >> "%LOG%" 2>&1

echo [5/6] Lancement du backend...
echo --- backend lance >> "%LOG%"
start "FinAll backend - ne pas fermer" cmd /k ""%PY%" manage.py runserver"

cd /d "%ROOT%frontend"
echo --- node >> "%LOG%"
where node >> "%LOG%" 2>&1
where npm >nul 2>nul || (echo [ERREUR] Node.js introuvable : installez-le depuis https://nodejs.org puis relancez. & echo [ERREUR] node introuvable >> "%LOG%" & pause & exit /b 1)
node -v >> "%LOG%" 2>&1
if not exist ".env" copy ".env.example" ".env" >nul
(
  echo Installation des dependances du frontend, 1 a 3 minutes...
  echo --- npm install >> "%LOG%"
  call npm install >> "%LOG%" 2>&1 || (echo [ERREUR] npm install - voir demarrage.log & echo [ERREUR] npm install >> "%LOG%" & pause & exit /b 1)
)
echo [6/6] Lancement du frontend...
echo --- frontend lance >> "%LOG%"
start "FinAll frontend - ne pas fermer" cmd /k "npm run dev"

timeout /t 8 >nul
start "" http://localhost:5173
echo OK >> "%LOG%"
echo.
echo Site : http://localhost:5173
echo API  : http://localhost:8000/api/docs/
echo Pour arreter : fermez les fenetres "FinAll backend" et "FinAll frontend".
pause
