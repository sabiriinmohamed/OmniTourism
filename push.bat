@echo off
setlocal EnableDelayedExpansion
title Push OmniTourism to GitHub
cd /d "%~dp0"

set "REPO_URL=https://github.com/sabiriinmohamed/OmniTourism.git"
set "BRANCH=main"

echo ================================================
echo   Pushing OmniTourism to GitHub
echo   %REPO_URL%
echo ================================================
echo.

where git >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Git is not installed. Download it from https://git-scm.com/download/win
    pause
    exit /b 1
)

REM ---- Git identity (needed once per computer) ----
for /f "delims=" %%i in ('git config --global user.name 2^>nul') do set "GIT_NAME=%%i"
if not defined GIT_NAME (
    set /p "GIT_NAME=Enter your name for Git commits: "
    git config --global user.name "!GIT_NAME!"
)
for /f "delims=" %%i in ('git config --global user.email 2^>nul') do set "GIT_EMAIL=%%i"
if not defined GIT_EMAIL (
    set /p "GIT_EMAIL=Enter your GitHub email: "
    git config --global user.email "!GIT_EMAIL!"
)

REM ---- Set up the repo the first time ----
if not exist ".git" (
    echo Initialising git repository...
    git init
)
git branch -M %BRANCH%

git remote get-url origin >nul 2>&1
if errorlevel 1 (
    git remote add origin %REPO_URL%
) else (
    git remote set-url origin %REPO_URL%
)

REM ---- Commit ----
set "MSG=%*"
if "%MSG%"=="" set /p "MSG=Commit message (press Enter for 'Update OmniTourism'): "
if "%MSG%"=="" set "MSG=Update OmniTourism"

git add -A
git diff --cached --quiet
if errorlevel 1 (
    git commit -m "%MSG%"
) else (
    echo No new changes to commit.
)

REM ---- Push ----
echo.
echo Pushing to GitHub (a sign-in window may open the first time)...
git push -u origin %BRANCH%
if errorlevel 1 (
    echo.
    echo Push was rejected - GitHub probably has files you don't have locally
    echo ^(for example a README created on the website^). Merging them in...
    git pull origin %BRANCH% --allow-unrelated-histories --no-edit
    git push -u origin %BRANCH%
    if errorlevel 1 (
        echo.
        echo [ERROR] Push failed. Check the message above.
        pause
        exit /b 1
    )
)

echo.
echo ================================================
echo   Done! View it at:
echo   https://github.com/sabiriinmohamed/OmniTourism
echo ================================================
pause
