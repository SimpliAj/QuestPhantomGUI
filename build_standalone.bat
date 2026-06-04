@echo off
setlocal
cd /d "%~dp0"

echo [QuestPhantom] Preparing icon...
python -c "from PIL import Image; img=Image.open('logo.png'); img.save('logo.ico', sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])"
if errorlevel 1 goto failed

echo [QuestPhantom] Checking syntax...
python -m py_compile src\main.py
if errorlevel 1 goto failed

echo [QuestPhantom] Building standalone EXE...
python -m PyInstaller --clean --noconfirm QuestPhantom.spec
if errorlevel 1 goto failed

echo.
echo [QuestPhantom] Build complete:
echo %~dp0dist\QuestPhantom.exe
pause
exit /b 0

:failed
echo.
echo [QuestPhantom] Build failed.
pause
exit /b 1
