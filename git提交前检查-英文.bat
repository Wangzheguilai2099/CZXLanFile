@echo off
REM ============================================================
REM  Pre-commit check (ASCII only on purpose - no codepage mess)
REM  Run by double-click, or: cmd /c git_check.bat
REM ============================================================
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================
echo   Pre-commit check: keys / build output / local data
echo ============================================
echo.

where git >nul 2>nul
if errorlevel 1 (
  echo [ERROR] git not found. Install Git for Windows first.
  pause
  exit /b 1
)
if not exist ".gitignore" (
  echo [ERROR] .gitignore is missing in %~dp0
  echo         Copy the .gitignore I sent into this folder, then run again.
  pause
  exit /b 1
)

if not exist ".git" (
  echo [1/4] git init
  git init --quiet
) else (
  echo [1/4] repo exists, skip init
)

echo.
echo [2/4] reset index and re-add by .gitignore ...
git rm -r --cached . >nul 2>nul
git add .
echo       done

echo.
echo [3/4] scanning staged files ...
set BAD=0
for /f "delims=" %%F in ('git ls-files') do (
  set "P=%%F"
  echo !P! | findstr /i /r /c:"dist/" /c:"/certs/" /c:"keystore" /c:"\.key$" /c:"\.crt$" /c:"__pycache__" /c:".idea/" /c:"phone_shares" /c:"\.apk$" /c:"\.zip$" /c:"\.rar$" >nul
  if !errorlevel!==0 (
    echo   [DANGER] !P!
    set BAD=1
  )
)

echo.
if "!BAD!"=="1" (
  echo [4/4] PROBLEM: files above must NOT be committed.
  echo       Usually .gitignore is not in the repo root, or a path pattern is wrong.
  echo       Fix it, then run this script again. Do NOT commit yet.
) else (
  echo [4/4] CLEAN. Nothing dangerous staged.
  echo.
  echo Next steps:
  echo     git commit -m "v1.0.6 first commit"
  echo     git branch -M main
  echo     git remote add origin https://github.com/Wangzheguilai2099/CZXLanFile.git
  echo     git push -u origin main
)

echo.
echo Staged file count:
git ls-files | find /c /v ""
echo.
pause
