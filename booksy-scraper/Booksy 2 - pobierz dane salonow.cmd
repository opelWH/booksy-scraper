@echo off
rem Dwuklik = otwiera Brave (czysty profil) i po kolei wchodzi na podstrone kazdego salonu
rem z bazy booksy_salony.csv, ktory NIE MA jeszcze danych. Wynik: booksy_salony_dane.csv
rem Mozna przerwac (zamknij okno / Ctrl+C) i odpalic ponownie - pominie juz pobrane.
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"

echo === BOOKSY 2 - dane firmowe salonow ===
echo.
python booksy_dane_przegladarka.py %*

echo.
pause
