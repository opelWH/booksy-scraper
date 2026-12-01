@echo off
rem Dwuklik = pyta o miasto i kategorie, zbiera linki WSZYSTKICH salonow z Booksy
rem i dopisuje je do jednej bazy: booksy_salony.csv (bez duplikatow).
rem Mozesz odpalac wiele razy dla roznych miast/kategorii - wszystko idzie do tej samej bazy.
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"

:znowu
echo.
echo === BOOKSY 1 - pobieranie salonow do bazy ===
echo.
set "MIASTO="
set /p MIASTO="Miasto (np. czestochowa) albo link z Booksy (Enter = koniec): "
if "%MIASTO%"=="" goto koniec

echo.
echo Kategorie: brwi-i-rzesy, paznokcie, salon-kosmetyczny, makijaz, fryzjer,
echo            medycyna-estetyczna, depilacja, masaz, barber-shop ...  (Enter = wszystkie)
set "KAT="
set /p KAT="Kategoria: "

python booksy_scraper.py "%MIASTO%" %KAT%
goto znowu

:koniec
echo.
echo Baza salonow: booksy_salony.csv
echo Teraz odpal "Booksy 2 - pobierz dane salonow.cmd"
pause
