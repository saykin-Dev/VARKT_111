@echo off
chcp 65001 >nul
rem Отправка проекта в GitHub: двойной клик по файлу.
cd /d "%~dp0"
where git >nul 2>nul || (echo Git не установлен. Скачай с https://git-scm.com/download/win и запусти этот файл снова. & pause & exit /b 1)
if not exist .git (
  echo Первый запуск: связываю папку с репозиторием...
  git init -b main
  git remote add origin https://github.com/saykin-Dev/VARKT_111.git
  git fetch origin main || (echo Не получилось скачать репозиторий. & pause & exit /b 1)
  git reset origin/main
)
git config user.name >nul 2>nul || (
  echo Git не знает, кто делает коммит. Это нужно один раз.
  set /p GITNAME=Имя для коммитов, например Aleksandr Korepanov: 
  set /p GITMAIL=Почта, привязанная к GitHub: 
)
if defined GITNAME git config user.name "%GITNAME%"
if defined GITMAIL git config user.email "%GITMAIL%"
git pull --no-rebase origin main
git add --ignore-removal .
git commit -m "Полёт в KSP: телеметрия, измеренное сопротивление, сравнение с моделью"
git push -u origin main
echo.
echo Готово. Если выше нет ошибок, всё в репозитории.
pause
