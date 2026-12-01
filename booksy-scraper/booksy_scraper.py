"""
Booksy: miasto (+ opcjonalnie kategoria) -> linki do wszystkich salonow.

Uzycie:
  python booksy_scraper.py czestochowa
  python booksy_scraper.py czestochowa brwi-i-rzesy
  python booksy_scraper.py https://booksy.com/pl-pl/s/brwi-i-rzesy/12416_czestochowa
  python booksy_scraper.py 12416_czestochowa paznokcie --max-stron 20
  python booksy_scraper.py --kategorie      (lista kategorii)

Wynik: booksy_<kategoria>_<miasto>.csv (link, nazwa_slug, kategoria_salonu, miasto)

Chodzi tylko po stronach listingu /s/...?businessesPage=N, ktore robots.txt
Booksy wprost dopuszcza. Domyslnie 2 s przerwy miedzy stronami.
"""
import argparse
import csv
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

BASE = "https://booksy.com"
LANG = "pl-pl"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
CACHE = Path(__file__).with_name("booksy_miasta.json")

KATEGORIE = [
    "barber-shop", "brwi-i-rzesy", "depilacja", "fizjoterapia", "fryzjer", "inni",
    "makijaz", "masaz", "medycyna-estetyczna", "medycyna-naturalna", "paznokcie",
    "podologia", "psychoterapia", "salon-kosmetyczny", "spa-i-wellness", "stomatolog",
    "tatuaz-i-piercing", "trening-i-dieta", "zdrowie", "zwierzaki",
]

SALON_RE = re.compile(r'href="/' + LANG + r'/(\d+)_([a-z0-9-]+)_([a-z0-9-]+)_(\d+)_([a-z0-9-]+)')
MIASTO_RE = re.compile(r'/' + LANG + r'/s/(?:[a-z0-9-]+/)?(\d+)_([a-z0-9-]+)')


def slug(txt: str) -> str:
    txt = txt.replace("ł", "l").replace("Ł", "L")
    txt = unicodedata.normalize("NFKD", txt).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", txt.lower()).strip("-")


def pobierz(url: str, proby: int = 3) -> str:
    for i in range(proby):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "pl-PL,pl"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                czekaj = 30 * (i + 1)
                print(f"  HTTP {e.code}, czekam {czekaj}s...", file=sys.stderr)
                time.sleep(czekaj)
                continue
            raise
        except urllib.error.URLError:
            time.sleep(10)
    raise RuntimeError(f"Nie udalo sie pobrac {url}")


# ---------- miasta: nazwa -> "id_slug" ----------

def wczytaj_miasta() -> dict:
    if CACHE.exists():
        return json.loads(CACHE.read_text(encoding="utf-8"))
    return {}


def zapisz_miasta(m: dict):
    CACHE.write_text(json.dumps(m, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")


def zbierz_miasta(html: str, miasta: dict):
    for mid, s in MIASTO_RE.findall(html):
        miasta.setdefault(s, f"{mid}_{s}")
    for m in SALON_RE.finditer(html):
        miasta.setdefault(m.group(5), f"{m.group(4)}_{m.group(5)}")


def znajdz_miasto(nazwa: str) -> str:
    """Zwraca 'id_slug'. Przyjmuje 'czestochowa', 'Częstochowa', '12416_czestochowa' albo URL."""
    m = MIASTO_RE.search(nazwa)
    if m:
        return f"{m.group(1)}_{m.group(2)}"
    if re.fullmatch(r"\d+_[a-z0-9-]+", nazwa):
        return nazwa
    s = slug(nazwa)
    miasta = wczytaj_miasta()
    if s in miasta:
        return miasta[s]
    print(f"Szukam ID miasta '{s}' na stronach kategorii...", file=sys.stderr)
    for kat in [""] + KATEGORIE:
        url = f"{BASE}/{LANG}/s" + (f"/{kat}" if kat else "")
        try:
            zbierz_miasta(pobierz(url), miasta)
        except Exception as e:
            print(f"  pomijam {url}: {e}", file=sys.stderr)
        if s in miasta:
            break
        time.sleep(1.5)
    zapisz_miasta(miasta)
    if s in miasta:
        return miasta[s]
    raise SystemExit(
        f"Nie znalazlem ID dla '{nazwa}'. Wejdz na booksy.com, wyszukaj miasto i wklej URL "
        f"(np. .../s/brwi-i-rzesy/12416_czestochowa) albo samo '12416_czestochowa'."
    )


# ---------- scraping ----------

def scrapuj(miasto_id: str, kategoria: str | None, max_stron: int, przerwa: float, tylko_miasto: bool):
    sciezka = f"/{LANG}/s/" + (f"{kategoria}/" if kategoria else "") + miasto_id
    miasto_slug = miasto_id.split("_", 1)[1]
    salony: dict[str, dict] = {}
    puste = 0
    miasta = wczytaj_miasta()

    for strona in range(1, max_stron + 1):
        url = BASE + sciezka + (f"?businessesPage={strona}" if strona > 1 else "")
        html = pobierz(url)
        zbierz_miasta(html, miasta)
        nowe = 0
        for m in SALON_RE.finditer(html):
            bid, nazwa, kat, _, msl = m.groups()
            if tylko_miasto and msl != miasto_slug:
                continue  # Booksy dokleja "polecane" salony z innych miast
            link = f"{BASE}/{LANG}/{bid}_{nazwa}_{kat}_{m.group(4)}_{msl}"
            if link not in salony:
                salony[link] = {"link": link, "nazwa_slug": nazwa, "kategoria_salonu": kat, "miasto": msl}
                nowe += 1
        print(f"strona {strona}: +{nowe} (razem {len(salony)})", file=sys.stderr)
        if nowe == 0:
            puste += 1
            if puste >= 2:
                break
        else:
            puste = 0
        time.sleep(przerwa)

    zapisz_miasta(miasta)
    return list(salony.values())


def main():
    ap = argparse.ArgumentParser(description="Booksy: linki salonow z miasta")
    ap.add_argument("miasto", nargs="?", help="nazwa miasta, id_slug albo URL booksy")
    ap.add_argument("kategoria", nargs="?", help="np. brwi-i-rzesy, paznokcie (brak = wszystkie)")
    ap.add_argument("--max-stron", type=int, default=500)
    ap.add_argument("--przerwa", type=float, default=2.0, help="sekundy miedzy stronami")
    ap.add_argument("--z-okolicy", action="store_true", help="nie odrzucaj salonow z innych miast")
    ap.add_argument("--out", help="plik CSV wyniku")
    ap.add_argument("--kategorie", action="store_true", help="pokaz liste kategorii")
    a = ap.parse_args()

    if a.kategorie or not a.miasto:
        print("Kategorie:\n  " + "\n  ".join(KATEGORIE))
        return

    kategoria = a.kategoria
    m = re.search(r"/s/([a-z0-9-]+)/\d+_", a.miasto)
    if m and not kategoria:
        kategoria = m.group(1)
    if kategoria and kategoria not in KATEGORIE:
        print(f"Uwaga: '{kategoria}' nie ma na liscie znanych kategorii, probuje mimo to.", file=sys.stderr)

    miasto_id = znajdz_miasto(a.miasto)
    print(f"Miasto: {miasto_id} | kategoria: {kategoria or 'wszystkie'}", file=sys.stderr)
    wynik = scrapuj(miasto_id, kategoria, a.max_stron, a.przerwa, not a.z_okolicy)

    out = Path(a.out or f"booksy_{kategoria or 'wszystkie'}_{miasto_id.split('_', 1)[1]}.csv")
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["link", "nazwa_slug", "kategoria_salonu", "miasto"], delimiter=";")
        w.writeheader()
        w.writerows(wynik)
    print(f"\nZapisano {len(wynik)} salonow -> {out}", file=sys.stderr)
    nowe = dopisz_do_bazy(wynik)
    print(f"Baza {BAZA.name}: +{nowe} nowych salonow", file=sys.stderr)


BAZA = Path(__file__).with_name("booksy_salony.csv")
POLA_BAZY = ["link", "nazwa_slug", "kategoria_salonu", "miasto"]


def dopisz_do_bazy(wynik: list[dict]) -> int:
    """Dopisuje salony do jednej wspolnej bazy, bez duplikatow."""
    jest = set()
    if BAZA.exists():
        with BAZA.open(encoding="utf-8-sig") as f:
            jest = {r["link"] for r in csv.DictReader(f, delimiter=";")}
    nowe = [r for r in wynik if r["link"] not in jest]
    if nowe:
        nowy_plik = not BAZA.exists()
        with BAZA.open("a", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=POLA_BAZY, delimiter=";")
            if nowy_plik:
                w.writeheader()
            w.writerows(nowe)
    return len(nowe)


if __name__ == "__main__":
    main()
