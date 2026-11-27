@echo off
REM A teljes adatut inditasa harom kulon ablakban + a muszerfal a bongeszoben (Windows).
REM Hasznalat a repo gyokerebol:  scripts\inditas.bat [forgatokonyv] [gyorsitas]
REM Pelda:  scripts\inditas.bat kompresszorhiba 10

set FK=%~1
if "%FK%"=="" set FK=ajtonyitas
set GY=%~2
if "%GY%"=="" set GY=1
set PYTHONPATH=src
set MOSQ="C:\Program Files\mosquitto\mosquitto.exe"

start "Mosquitto broker" %MOSQ% -c config\mosquitto.conf -v
timeout /t 2 /nobreak >nul
start "Feldolgozo" cmd /k python -m hutolanc.feldolgozo
timeout /t 2 /nobreak >nul
start "" dashboard\index.html
timeout /t 3 /nobreak >nul
start "Publikalo" cmd /k python -m hutolanc.publikalo --forgatokonyv %FK% --gyorsitas %GY%
