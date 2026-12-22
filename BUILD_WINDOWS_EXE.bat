@echo off
setlocal
cd /d "%~dp0"
title LifeGuard - Build Windows App
if not exist ".venv\Scripts\python.exe" call INSTALL_WINDOWS.bat
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pyinstaller
if errorlevel 1 goto failed
if not exist "research\models\yamnet\yamnet_float_embeddings.tflite" python tools\get_yamnet.py
if errorlevel 1 goto failed
pyinstaller --noconfirm --clean LifeGuard.spec
if errorlevel 1 goto failed
echo Build complete: dist\LifeGuard.exe (one file; user data is saved in a "data" folder next to it)
pause
exit /b 0
:failed
echo Build failed. Review the error above.
pause
exit /b 1
