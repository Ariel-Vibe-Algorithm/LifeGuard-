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
rem Speech model (not in git): without it the microphone listener does not start, so no danger-sound listening either
if exist "research\models\asr" xcopy /e /i /y /q "research\models\asr" "dist\models\asr" >nul
if not exist "research\models\asr" echo WARNING: no speech model - run: python speech_local.py --download he
start "" /wait dist\LifeGuard.exe --selftest dist\selftest.json
if errorlevel 1 goto selftest_failed
echo Build complete: dist\LifeGuard.exe (one file; user data is saved in a "data" folder next to it)
pause
exit /b 0
:selftest_failed
echo The EXE was built but the sound model does not run in it. See dist\selftest.json
pause
exit /b 1
:failed
echo Build failed. Review the error above.
pause
exit /b 1
