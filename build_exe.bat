@echo off
setlocal
cd /d "%~dp0"

if not exist "face_landmarker.task" (
    echo face_landmarker.task not found.
    echo Run eyebrow_scroller.py once to download it, or download it from:
    echo https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task
    echo and place it next to this script.
    exit /b 1
)

python -m PyInstaller --noconfirm --clean --onefile --windowed --name ibro-scroller --add-data "face_landmarker.task;." --collect-all mediapipe eyebrow_scroller.py
if errorlevel 1 exit /b 1

echo.
echo Built dist\ibro-scroller.exe
endlocal
