@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Деплой на Vercel...
call npx --yes vercel@latest deploy --prod --yes
echo.
if errorlevel 1 (echo Ошибка. Проверьте: npx vercel login) else (echo Готово.)
pause
