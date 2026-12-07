@echo off
chcp 65001 >nul
echo ============================================
echo   FFmpeg GUI PL - budowanie pliku .exe
echo ============================================
echo.

REM Sprawdź, czy Python jest dostępny
where python >nul 2>nul
if errorlevel 1 (
    echo [BŁĄD] Nie znaleziono Pythona w PATH.
    echo Zainstaluj Pythona 3.10+ i dodaj go do PATH.
    pause
    exit /b 1
)

REM Instalacja zależności
echo [1/4] Instalacja PyQt5 i PyInstallera...
python -m pip install --upgrade pip
python -m pip install PyQt5 pyinstaller
if errorlevel 1 (
    echo [BŁĄD] Nie udało się zainstalować zależności.
    pause
    exit /b 1
)

REM Uruchomienie skryptu budującego
echo.
echo [2/4] Budowanie pliku .exe przez PyInstaller...
python build_exe.py
if errorlevel 1 (
    echo [BŁĄD] Budowanie nie powiodło się.
    pause
    exit /b 1
)

REM Sprawdzenie wyniku
echo.
echo [3/4] Sprawdzanie wyniku...
if exist "dist\FFmpegGUI.exe" (
    echo [OK] Znaleziono dist\FFmpegGUI.exe
) else (
    echo [UWAGA] Nie znaleziono dist\FFmpegGUI.exe
)

REM Opcjonalnie: budowa instalatora (wymaga Inno Setup)
echo.
echo [4/4] Budowa instalatora (jeśli dostępny Inno Setup)...
if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" (
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\ffmpeg_gui.iss
) else (
    echo [POMINIĘTO] Inno Setup nie jest zainstalowany.
)

echo.
echo ============================================
echo   GOTOWE. Pliki w katalogu dist\
echo ============================================
pause