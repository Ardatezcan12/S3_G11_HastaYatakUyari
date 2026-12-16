@echo off
rem MediSense'i çift tıklayarak açar.
rem Sanal ortam (venv) OneDrive dışında tutulur: %LOCALAPPDATA%\MediSense\venv
rem İlk açılışta venv yoksa oluşturulur ve requirements.txt kurulur (Python 3.14 gerekir).
rem Veritabanı yoksa seed.py ile örnek veriler eklenir.
chcp 65001 >nul
setlocal

rem Bu dosyanın bulunduğu klasör (proje kökü)
set "PROJE=%~dp0"
set "VENV=%LOCALAPPDATA%\MediSense\venv"
set "PY=%VENV%\Scripts\python.exe"

rem Veritabanı yolu: kayit.py'deki varsayilan_db_yolu() ile aynı kural
if defined MEDISENSE_DB (set "DB=%MEDISENSE_DB%") else (set "DB=%LOCALAPPDATA%\MediSense\hastane.db")

if not exist "%PY%" (
    echo Sanal ortam bulunamadı, kuruluyor. Bu işlem birkaç dakika sürebilir...
    py -3.14 -m venv "%VENV%" || (echo Python 3.14 bulunamadı. & pause & exit /b 1)
    "%PY%" -m pip install --disable-pip-version-check -r "%PROJE%requirements.txt" || (echo Paketler kurulamadı. & pause & exit /b 1)
)

if not exist "%DB%" (
    echo Veritabanı bulunamadı, örnek veriler ekleniyor...
    "%PY%" "%PROJE%seed.py" >nul || (echo Örnek veriler eklenemedi. & pause & exit /b 1)
)

"%PY%" "%PROJE%main.py"
if errorlevel 1 (
    echo.
    echo Uygulama bir hatayla kapandı. Yukarıdaki mesajı ekibe iletin.
    pause
)
endlocal
