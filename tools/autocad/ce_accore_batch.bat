@echo off
REM ce_accore_batch.bat - run a .scr over every DWG in a folder with AutoCAD Core Console (no GUI).
REM Usage:  ce_accore_batch.bat "D:\Projects\Site1\DWG" "C:\CadTools\ce_layerqty_accore.scr"
REM Needs a licensed AutoCAD (full, not LT) on this Windows PC. Status: UNTESTED (no Windows/AutoCAD here).
REM Change ACAD to your version's folder, e.g. "C:\Program Files\Autodesk\AutoCAD 2025\accoreconsole.exe".
setlocal enabledelayedexpansion
set ACAD="C:\Program Files\Autodesk\AutoCAD 2025\accoreconsole.exe"
set SRC=%~1
set SCR=%~2
if "%SRC%"=="" ( echo Usage: %~nx0 folder script.scr & exit /b 1 )
if not exist %ACAD% ( echo accoreconsole.exe not found - edit ACAD in this file & exit /b 1 )
set LOG=%SRC%\accore_batch_log.txt
echo Batch started %DATE% %TIME% > "%LOG%"
for %%F in ("%SRC%\*.dwg") do (
  echo Processing %%~nxF
  %ACAD% /i "%%F" /s "%SCR%" /l en-US >> "%LOG%" 2>&1
  echo %%~nxF exit !errorlevel! >> "%LOG%"
)
echo Done. See "%LOG%"
endlocal
