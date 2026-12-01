# Booksy Scraper: baza salonów beauty z Booksy w dwóch krokach

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Playwright](https://img.shields.io/badge/Playwright-krok_2-2EAD33?logo=playwright&logoColor=white)
![Testy](https://img.shields.io/badge/testy-offline-brightgreen)
![Licencja](https://img.shields.io/badge/licencja-MIT-blue)

Zestaw skryptów, które budują bazę salonów (brwi i rzęsy, paznokcie, fryzjerzy, kosmetyczki…) z serwisu [Booksy](https://booksy.com/pl-pl) dla wybranego miasta i kategorii, a potem uzupełniają ją o dane z profilu każdego salonu: nazwę, osobę kontaktową, adres, ocenę, liczbę opinii, Instagram, Facebook, stronę www i telefon.

Wynik to plik CSV, który otwierasz w Excelu (średnik jako separator, kodowanie UTF-8 z BOM, więc polskie znaki wyświetlają się poprawnie).

```text
KROK 1  "Booksy 1 - pobierz salony.cmd"        KROK 2  "Booksy 2 - pobierz dane salonow.cmd"
miasto + kategoria  ──►  booksy_salony.csv  ──►  booksy_salony_dane.csv
(strony wyników)         (linki, bez duplikatów)   (dane z profilu każdego salonu)
```

---

## Spis treści

1. [Co jest w repozytorium](#co-jest-w-repozytorium)
2. [Technologie](#technologie)
3. [Szybki start (Windows)](#szybki-start-windows)
4. [Krok 1: lista salonów (`booksy_scraper.py`)](#krok-1-lista-salonów-booksy_scraperpy)
5. [Krok 2: dane salonów](#krok-2-dane-salonów)
6. [Skąd pochodzi każda kolumna](#skąd-pochodzi-każda-kolumna)
7. [Wznawianie, przerwy i błędy](#wznawianie-przerwy-i-błędy)
8. [Testy](#testy)
9. [Ograniczenia](#ograniczenia)
10. [Odpowiedzialne użycie](#odpowiedzialne-użycie)

## Co jest w repozytorium

| Plik | Rola |
|---|---|
| `Booksy 1 - pobierz salony.cmd` | Dwuklik: pyta o miasto i kategorię, uruchamia krok 1 w pętli (wiele miast lub kategorii do jednej bazy). |
| `Booksy 2 - pobierz dane salonow.cmd` | Dwuklik: uruchamia krok 2 w widocznej przeglądarce dla wszystkich salonów z bazy, które nie mają jeszcze danych. |
| `booksy_scraper.py` | **Krok 1.** Miasto + kategoria → linki do wszystkich salonów. |
| `booksy_dane_przegladarka.py` | **Krok 2 (domyślny).** Dane salonów w widocznej przeglądarce (Playwright). Widzisz, co robi, i możesz rozwiązać captchę. |
| `booksy_dane.py` | **Krok 2 (alternatywa bez przeglądarki)** i wspólne funkcje: parser strony salonu, wyciąganie kontaktu z własnej strony www. |
| `tests/test_booksy.py` | Testy na sztucznych stronach HTML, bez łączenia się z Booksy. |
| `examples/` | Przykładowe pliki wynikowe z fikcyjnymi danymi. |

## Technologie

| Co | Użyte | Dlaczego |
|---|---|---|
| Pobieranie stron (krok 1, krok 2 bez przeglądarki) | `urllib.request` | Biblioteka standardowa, więc instalacja nie jest potrzebna. Własny `User-Agent` i `Accept-Language: pl-PL`. |
| Lista salonów | wyrażenia regularne na linkach `/pl-pl/<id>_<nazwa>_<kategoria>_<idMiasta>_<miasto>` | Booksy renderuje linki do salonów w HTML stron wyników, więc nie trzeba uruchamiać JavaScriptu. |
| Dane salonu | **JSON-LD** (`<script type="application/ld+json">`) + **payload Nuxt** (`__NUXT_DATA__`) | Dane strukturalne, które strona sama publikuje dla wyszukiwarek, są stabilniejsze niż klasy CSS. |
| Przeglądarka (krok 2) | **Playwright** + Brave (albo Chromium) | Widoczne okno, obsługa stron ładowanych przez JavaScript, możliwość ręcznego rozwiązania captchy. |
| Wynik | `csv` (separator `;`, UTF-8 z BOM) | Otwiera się w polskim Excelu dwuklikiem, bez kreatora importu. |
| Testy | `unittest` + `unittest.mock` | Testy podmieniają pobieranie stron, więc działają offline. |

## Szybki start (Windows)

1. Zainstaluj **Python 3.10+** z zaznaczonym „Add python.exe to PATH”.
2. Tylko dla kroku 2 zainstaluj Playwright. W PowerShellu w folderze projektu:
   ```powershell
   pip install -r requirements.txt
   ```
   Jeśli nie masz przeglądarki **Brave**, doinstaluj Chromium dla Playwright:
   ```powershell
   python -m playwright install chromium
   ```
3. Dwuklik na **`Booksy 1 - pobierz salony.cmd`**:
   - wpisz miasto, np. `czestochowa` albo `Częstochowa` (możesz też wkleić link z Booksy),
   - wpisz kategorię, np. `brwi-i-rzesy`, albo naciśnij Enter, żeby pobrać wszystkie,
   - powtórz dla kolejnych miast lub kategorii, a pustym Enterem zakończ.
4. Dwuklik na **`Booksy 2 - pobierz dane salonow.cmd`**. Otworzy się przeglądarka i będzie przechodzić po salonach.
5. Wynik: **`booksy_salony_dane.csv`** (otwórz w Excelu).

macOS / Linux: te same polecenia uruchamiasz w terminalu (`python3 booksy_scraper.py …`, `python3 booksy_dane_przegladarka.py`). Ścieżkę do przeglądarki ustawisz zmienną `BOOKSY_PRZEGLADARKA` (zob. niżej) albo flagą `--chromium`.

## Krok 1: lista salonów (`booksy_scraper.py`)

```bash
python booksy_scraper.py czestochowa                       # wszystkie kategorie
python booksy_scraper.py czestochowa brwi-i-rzesy          # jedna kategoria
python booksy_scraper.py "https://booksy.com/pl-pl/s/brwi-i-rzesy/12416_czestochowa"
python booksy_scraper.py 12416_czestochowa paznokcie --max-stron 20
python booksy_scraper.py --kategorie                       # lista kategorii
```

| Opcja | Domyślnie | Opis |
|---|---|---|
| `miasto` | (wymagane) | Nazwa (`Częstochowa`), `id_slug` (`12416_czestochowa`) albo link z Booksy. |
| `kategoria` | wszystkie | `barber-shop`, `brwi-i-rzesy`, `depilacja`, `fizjoterapia`, `fryzjer`, `makijaz`, `masaz`, `medycyna-estetyczna`, `paznokcie`, `podologia`, `salon-kosmetyczny`, `spa-i-wellness`, `tatuaz-i-piercing` i inne (`--kategorie`). |
| `--max-stron` | 500 | Górny limit stron wyników. |
| `--przerwa` | 2.0 | Sekundy między stronami. |
| `--z-okolicy` | wyłączone | Zostawia też salony z innych miejscowości, które Booksy dokleja jako „polecane”. |
| `--out` | `booksy_<kategoria>_<miasto>.csv` | Plik wyniku tego uruchomienia. |

### Jak działa

1. **ID miasta.** Booksy adresuje miasta jako `<id>_<slug>`, np. `12416_czestochowa`. Nazwa jest zamieniana na slug (`Częstochowa` → `czestochowa`, `Łódź` → `lodz`). ID jest szukane w pamięci podręcznej `booksy_miasta.json`, a jeśli go tam nie ma, skrypt przegląda strony kategorii Booksy i zbiera z linków pary slug → ID. Wynik jest zapamiętywany, więc kolejne uruchomienia nie pobierają tych stron ponownie.
2. **Strony wyników.** Pobiera `https://booksy.com/pl-pl/s/<kategoria>/<id_miasta>?businessesPage=N` dla N = 1, 2, 3…
3. **Linki salonów.** Z każdej strony wyciąga linki wzorcem `/pl-pl/<id>_<nazwa>_<kategoria>_<idMiasta>_<miasto>` i odrzuca salony z innych miast (chyba że użyjesz `--z-okolicy`).
4. **Koniec.** Kończy po **dwóch kolejnych stronach bez nowych salonów** albo po `--max-stron`.
5. **Zapis.**
   - plik tego uruchomienia `booksy_<kategoria>_<miasto>.csv`,
   - **dopisanie do wspólnej bazy `booksy_salony.csv`** bez duplikatów (porównanie po linku), więc możesz uruchamiać krok 1 wiele razy dla różnych miast.

Kolumny: `link`, `nazwa_slug`, `kategoria_salonu`, `miasto`.

## Krok 2: dane salonów

### Wariant domyślny: widoczna przeglądarka (`booksy_dane_przegladarka.py`)

```bash
python booksy_dane_przegladarka.py                                 # cała baza booksy_salony.csv
python booksy_dane_przegladarka.py booksy_brwi-i-rzesy_czestochowa.csv --limit 10
python booksy_dane_przegladarka.py --bez-stron --przerwa 3
python booksy_dane_przegladarka.py --chromium                      # Chromium z Playwright zamiast Brave
```

| Opcja | Domyślnie | Opis |
|---|---|---|
| `wejscie` | `booksy_salony.csv` | CSV z kolumną `link` (wynik kroku 1). |
| `--out` | `<wejscie>_dane.csv` | Plik wyniku. |
| `--limit` | 0 (wszystkie) | Tylko pierwsze N salonów, np. do próby. |
| `--przerwa` | 2.0 | Sekundy między salonami. |
| `--bez-stron` | wyłączone | Nie odwiedza stron www salonów. |
| `--chromium` | wyłączone | Używa Chromium z Playwright zamiast Brave. |

Przeglądarka:

- **Brave** z osobnym, stałym profilem `brave_profil_booksy/` (bez logowania do Booksy), domyślnie `C:\Program Files\BraveSoftware\…\brave.exe`. Inną przeglądarkę opartą na Chromium (Chrome, Edge, Brave na macOS) wskażesz zmienną środowiskową:
  ```powershell
  $env:BOOKSY_PRZEGLADARKA = "C:\Program Files\Google\Chrome\Application\chrome.exe"
  ```
- Bez Brave albo z `--chromium` używany jest **Chromium z Playwright** w czystym profilu.

Dla każdego salonu skrypt:

1. otwiera stronę salonu, a przy pierwszym wejściu odrzuca cookies przyciskiem „Odmowa”,
2. **sprawdza, czy jest captcha.** Jeśli tak, wydaje sygnał dźwiękowy i **czeka, aż rozwiążesz ją ręcznie** w oknie, a potem ładuje stronę jeszcze raz. Skrypt nie rozwiązuje captchy sam,
3. przewija stronę i parsuje JSON-LD oraz payload Nuxt (zob. [kolumny](#skąd-pochodzi-każda-kolumna)),
4. czeka, aż doczyta się sekcja **„Dane biznesu”**, i bierze z niej **telefon**, jeśli jest widoczny. Nie klika „Pokaż”, więc ukrytego maila nie odkrywa,
5. jeśli telefonu nie ma na Booksy, a salon ma własną stronę www, szuka telefonu na tej stronie (zob. niżej),
6. dopisuje wiersz do CSV i od razu zapisuje plik (`flush`),
7. wypisuje w konsoli podsumowanie (IG, FB, WWW, telefon, ewentualny błąd).

`Ctrl+C` przerywa pracę po bieżącym salonie, a zebrane dane zostają w pliku.

### Wariant bez przeglądarki (`booksy_dane.py`)

```bash
python booksy_dane.py booksy_salony.csv --limit 10 --przerwa 1.5
```

Pobiera strony salonów przez `urllib`, bez okna przeglądarki. Jest szybszy i nie wymaga Playwright, ale nie poradzi sobie z captchą. Z własnej strony www salonu zbiera **telefon i e-mail**.

### Kontakt z własnej strony salonu (`kontakt_ze_strony`)

- Odwiedza stronę główną, `/kontakt` i `/contact` (kończy wcześniej, gdy ma już i mail, i telefon).
- Pomija adresy Instagram, Facebook, Booksy, Linktree i TikTok.
- **Telefon:** najpierw linki `tel:`, a jeśli ich nie ma, polskie numery w tekście (`600 100 200`, `+48 600-100-200`, `34 123 45 67`), normalizowane do 9 cyfr.
- **E-mail** (tylko `booksy_dane.py`): linki `mailto:` i adresy w treści. Odrzuca śmieci, np. `logo@2x.png`, adresy Sentry, Wix i Booksy.
- Bierze maksymalnie 2 telefony i 2 maile.

## Skąd pochodzi każda kolumna

Plik `*_dane.csv` (przykład: [`examples/przyklad_booksy_salony_dane.csv`](examples/przyklad_booksy_salony_dane.csv)):

| Kolumna | Źródło |
|---|---|
| `link` | wynik kroku 1 |
| `nazwa` | JSON-LD `name`, a zapasowo payload Nuxt `name` |
| `osoba_kontaktowa` | payload Nuxt `contactName` |
| `kategoria` | JSON-LD `BreadcrumbList`, drugi element ścieżki |
| `miejscowosc`, `kod_pocztowy` | JSON-LD `address.addressLocality`, `address.postalCode` |
| `adres` | JSON-LD `address.streetAddress` bez kodu i miasta (`Kościuszki, 7, 42-217, Częstochowa` → `Kościuszki 7`) |
| `ocena`, `opinie` | JSON-LD `aggregateRating.ratingValue`, `reviewCount` |
| `instagram`, `facebook`, `strona_www` | JSON-LD `sameAs` oraz Nuxt `instagramLink`, `facebookLink`, `website`. Adres bez `http` dostaje `https://`. |
| `telefon` | sekcja „Dane biznesu” na Booksy (wariant przeglądarkowy) albo własna strona www |
| `email` | tylko `booksy_dane.py`, z własnej strony www |
| `zrodlo_kontaktu` | `booksy` albo `strona_www` |
| `blad` | treść błędu, jeśli strony nie udało się pobrać |

## Wznawianie, przerwy i błędy

- **Wznawianie:** krok 2 dopisuje do istniejącego pliku wyniku i pomija salony, które **już mają dane bez błędu**. Możesz zamknąć okno i uruchomić skrypt ponownie.
- **Ponawianie błędów:** salon z błędem jest przy następnym uruchomieniu pobierany jeszcze raz (w pliku zostaje wtedy stary wiersz z błędem i nowy z danymi, a w Excelu odfiltruj kolumnę `blad`).
- **HTTP 429 i 5xx** (za dużo zapytań, błąd serwera): skrypt czeka coraz dłużej (30 s, potem 60 s…) i próbuje ponownie, maksymalnie 3 razy na stronę. Gdy to nie pomoże, krok 1 kończy się błędem, a krok 2 zapisuje błąd w kolumnie `blad` i przechodzi do następnego salonu.
- **Przerwy:** 2 s między stronami wyników i 1,5–2 s między salonami (zmienisz to opcją `--przerwa`).

## Testy

```bash
python -m unittest discover -s tests -t . -v
```

Testy działają **bez internetu** (pobieranie stron jest podmienione). Sprawdzają:

- zamianę nazw miast na slug (polskie znaki, `ł`),
- rozpoznanie ID miasta z linku bez łączenia się z siecią,
- odrzucanie salonów z innych miast i koniec po dwóch pustych stronach,
- dopisywanie do bazy bez duplikatów,
- parsowanie JSON-LD (obiekt i lista) oraz payloadu Nuxt,
- normalizację telefonów,
- wyciąganie kontaktu ze strony www i pomijanie mediów społecznościowych.

## Ograniczenia

- **Zależność od struktury Booksy.** Jeśli Booksy zmieni format linków, JSON-LD albo payload Nuxt, parsery trzeba będzie dostosować. Testy pokazują, czego dokładnie oczekują.
- **Booksy domyślnie nie pokazuje publicznie telefonu ani maila salonu.** Telefon pojawia się tylko wtedy, gdy jest widoczny w sekcji „Dane biznesu” albo na własnej stronie salonu.
- **Captcha:** wariant przeglądarkowy czeka na ręczne rozwiązanie, a wariant bez przeglądarki zapisze błąd.
- Język i domena są ustawione na `pl-pl` (stała `LANG`).

## Odpowiedzialne użycie

- Skrypt pobiera **tylko publicznie dostępne strony**. Odwiedza wyłącznie strony wyników wyszukiwania i profile salonów, czyli ścieżki, których plik [robots.txt Booksy](https://booksy.com/robots.txt) nie blokuje (stan z grudnia 2026). Robi przerwy między zapytaniami i zwalnia po błędzie 429.
- **robots.txt to nie zgoda na wszystko.** Przed użyciem sprawdź [regulamin Booksy](https://booksy.com/pl-pl/p/terms). Odpowiedzialność za sposób użycia ponosi użytkownik.
- **Zebrane dane to w części dane osobowe** (imię i nazwisko osoby kontaktowej, telefon), a wielu salonów prowadzą jednoosobowe działalności. Ich przetwarzanie podlega **RODO**: potrzebujesz podstawy prawnej (np. prawnie uzasadnionego interesu), musisz spełnić obowiązek informacyjny (art. 14) i umożliwić sprzeciw.
- Wysyłanie ofert handlowych na telefon lub e-mail bez zgody adresata może naruszać przepisy o komunikacji elektronicznej.
- **Nie publikuj zebranych plików.** `.gitignore` wyklucza wszystkie `*.csv` poza fikcyjnymi przykładami.

---

**Autor:** Patryk Olech · AI Automation & GTM Engineer · [inne projekty](https://github.com/patrykolech) · Licencja [MIT](LICENSE)
