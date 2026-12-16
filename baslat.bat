@echo off
rem MediSense'i çift tıklayarak açar.
rem Sanal ortam (venv) OneDrive dışında tutulur: %LOCALAPPDATA%\MediSense\venv
rem İlk açılışta venv yoksa oluşturulur ve requirements.txt kurulur.
rem Python 3.12, 3.13 ya da 3.14 gerekir; en yenisi seçilir.
rem Veritabanı yoksa seed.py ile örnek veriler eklenir.
chcp 65001 >nul
setlocal

rem Bu dosyanın bulunduğu klasör (proje kökü)
set "PROJE=%~dp0"
set "VENV=%LOCALAPPDATA%\MediSense\venv"
set "PY=%VENV%\Scripts\python.exe"

rem Veritabanı yolu: kayit.py'deki varsayilan_db_yolu() ile aynı kural
if defined MEDISENSE_DB (set "DB=%MEDISENSE_DB%") else (set "DB=%LOCALAPPDATA%\MediSense\hastane.db")

if exist "%PY%" goto veritabani

rem Sanal ortam yok: uygun Python aranır. Önce py başlatıcısıyla en yeni sürüm denenir.
set "PYKOMUT="
for %%s in (3.14 3.13 3.12) do (
    if not defined PYKOMUT (
        py -%%s -c "pass" >nul 2>&1 && set "PYKOMUT=py -%%s"
    )
)
rem py başlatıcısı yoksa PATH'teki python denenir; sürümü 3.12-3.14 arasında olmalı.
if not defined PYKOMUT (
    python -c "import sys; sys.exit(0 if (3, 12) <= sys.version_info[:2] <= (3, 14) else 1)" >nul 2>&1 && set "PYKOMUT=python"
)
if not defined PYKOMUT (
    echo Python 3.12, 3.13 ya da 3.14 bulunamadı. python.org adresinden kurup tekrar deneyin.
    pause
    exit /b 1
)

echo Sanal ortam bulunamadı, "%PYKOMUT%" ile kuruluyor. Bu işlem birkaç dakika sürebilir...
%PYKOMUT% -m venv "%VENV%" || (echo Sanal ortam oluşturulamadı. & pause & exit /b 1)
rem Kurulum yarıda kalırsa venv silinir; yoksa sonraki açılışta eksik paketlerle açılmaya çalışır.
"%PY%" -m pip install --disable-pip-version-check -r "%PROJE%requirements.txt" || (rmdir /s /q "%VENV%" & echo Paketler kurulamadı. İnternet bağlantısını kontrol edip tekrar deneyin. & pause & exit /b 1)

:veritabani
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
