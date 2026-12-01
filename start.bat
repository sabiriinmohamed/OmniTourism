@echo off
setlocal
title OmniTourism launcher
rem ==========================================================
rem  OmniTourism - start backend (port 8001) + frontend (5180)
rem  Uses ONLY the "omnitourism" PostgreSQL database.
rem  OmniEducation is never touched.
rem ==========================================================
set "ROOT=%~dp0"
set "VENV=%ROOT%backend\venv"
cd /d "%ROOT%backend"

rem ---- 1. Python environment (own venv inside omnitourism-pro) ----
set "PY=%VENV%\Scripts\python.exe"
if exist "%PY%" (
  "%PY%" -c "import django, rest_framework, psycopg2" >nul 2>&1
  if errorlevel 1 (
    echo [1/5] Existing venv is broken - rebuilding it...
    rmdir /s /q "%VENV%"
  )
)
if not exist "%PY%" call :makevenv
if not exist "%PY%" goto :nopython
"%PY%" -c "import django, rest_framework, psycopg2" >nul 2>&1
if errorlevel 1 goto :pipfail
echo [1/5] Python environment OK

rem ---- 2. Create .env the first time -----------------------
if not exist "%ROOT%backend\.env" (
  echo [2/5] Creating backend\.env
  > "%ROOT%backend\.env" (
    echo DJANGO_DEBUG=true
    echo DJANGO_SECRET_KEY=local-dev-only-omnitourism-key-change-for-production
    echo POSTGRES_DB=omnitourism
    echo POSTGRES_USER=omnitourism
    echo POSTGRES_PASSWORD=omnitourism
    echo POSTGRES_HOST=localhost
    echo POSTGRES_PORT=5432
  )
) else (
  echo [2/5] Using existing backend\.env
)

rem ---- 3. Database migrations ------------------------------
echo [3/5] Applying database migrations...
"%PY%" manage.py migrate --noinput
if errorlevel 1 goto :dbfail

rem ---- 4. Demo data (first run only) -----------------------
if not exist "%ROOT%backend\.seeded" (
  echo [4/5] Loading demo data...
  "%PY%" manage.py seed_demo
  if not errorlevel 1 echo seeded> "%ROOT%backend\.seeded"
) else (
  echo [4/5] Demo data already loaded
)

rem ---- 5. Start both servers -------------------------------
echo [5/5] Starting servers...
start "OmniTourism API - port 8001" /D "%ROOT%backend" cmd /k ""%PY%" manage.py runserver 8001"

cd /d "%ROOT%frontend"
if not exist "%ROOT%frontend\node_modules\vite" (
  echo Installing frontend packages - first run only, please wait...
  call npm install
  if errorlevel 1 goto :npmfail
)
start "OmniTourism Web - port 5180" /D "%ROOT%frontend" cmd /k "npm run dev"

echo Waiting for servers to start...
timeout /t 8 /nobreak >nul
start "" http://localhost:5180

echo.
echo ==========================================================
echo  OmniTourism is running
echo    App:      http://localhost:5180
echo    API docs: http://127.0.0.1:8001/api/docs/
echo    Login:    traveler / agent / supplier / admin
echo    Password: Omni@2026!
echo  To stop: close the two server windows.
echo ==========================================================
pause
exit /b 0

rem ---------------------------------------------------------
:makevenv
echo [1/5] Creating Python environment - first run only, takes a few minutes...
set "BASEPY="
for %%V in (3.13 3.12 3.11 3.14 3) do (
  if not defined BASEPY (
    py -%%V -c "import sys" >nul 2>&1 && set "BASEPY=py -%%V"
  )
)
if not defined BASEPY (
  python -c "import sys" >nul 2>&1 && set "BASEPY=python"
)
if not defined BASEPY exit /b 1
echo       Using: %BASEPY%
%BASEPY% -m venv "%VENV%"
if not exist "%PY%" exit /b 1
"%PY%" -m pip install --upgrade pip >nul
"%PY%" -m pip install -r "%ROOT%backend\requirements.txt"
exit /b 0

:nopython
echo.
echo ERROR: No working Python found.
echo Install Python 3.12 or 3.13 from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH". Then run start.bat again.
pause
exit /b 1

:pipfail
echo.
echo ERROR: Python packages did not install. Check your internet connection,
echo then delete the folder backend\venv and run start.bat again.
pause
exit /b 1

:dbfail
echo.
echo ERROR: Could not connect to the "omnitourism" database (see the message above).
echo If the database does not exist yet, create it in pgAdmin as user postgres.
echo Run these two lines SEPARATELY:
echo    CREATE USER omnitourism WITH PASSWORD 'omnitourism' CREATEDB;
echo    CREATE DATABASE omnitourism OWNER omnitourism;
echo This adds a NEW database only - OmniEducation is not changed.
pause
exit /b 1

:npmfail
echo.
echo ERROR: npm install failed. Check that Node.js is installed and you are online.
pause
exit /b 1
