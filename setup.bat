@echo off
chcp 65001 >nul
cd /d "%~dp0backend"

python --version >nul 2>&1
if errorlevel 1 (
  echo Python topilmadi. python.org dan o'rnating va "Add python.exe to PATH" ni belgilang.
  pause
  exit /b 1
)

echo [1/5] Virtual muhit yaratilmoqda...
python -m venv .venv
call .venv\Scripts\activate.bat

echo [2/5] Kutubxonalar o'rnatilmoqda...
pip install -r ..\requirements.txt
if errorlevel 1 (
  echo O'rnatishda xato. Internet ulanishini tekshiring.
  pause
  exit /b 1
)

echo [3/5] Dasturchi akkauntini yaratish (eng yuqori huquqli akkaunt; Boshqaruvchi undan yaratiladi)
set /p BAM_DEVELOPER_USERNAME=Dasturchi login (masalan: dev): 
set /p BAM_DEVELOPER_PASSWORD=Dasturchi parol (kamida 12 belgi): 
echo Boshqaruvchi'ni hozir yaratish ham mumkin (Enter - keyin Dasturchi panelidan yarataman).
set /p BAM_FOUNDER_USERNAME=Boshqaruvchi login: 
if defined BAM_FOUNDER_USERNAME set /p BAM_FOUNDER_PASSWORD=Boshqaruvchi parol (kamida 12 belgi): 
python -m app.seed
if errorlevel 1 (
  echo Dasturchi yaratilmadi. Yuqoridagi xabarni o'qing va setup.bat ni qayta ishga tushiring.
  pause
  exit /b 1
)

echo [4/5] 2026 yil biletlari (139 ta bilet, savollar tartib va raqami bilan) bazaga yuklanmoqda...
python -m app.bank_import
echo.
echo [5/5] Demo ma'lumotlar (sinash uchun: ustoz, o'quvchilar, namunaviy savollar)
set /p DEMO=Demo ma'lumotlarni yuklaysizmi? (h/y - ha, Enter - yo'q): 
if /i "%DEMO%"=="h" python -m app.demo
if /i "%DEMO%"=="y" python -m app.demo

echo.
echo Tayyor! Endi run.bat ni ishga tushiring.
pause
