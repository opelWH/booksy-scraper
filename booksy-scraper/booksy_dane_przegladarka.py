"""
Booksy - ta sama zbiorka co booksy_dane.py, ale w widocznej przegladarce (Playwright),
zebys widzial jak przechodzi po salonach.

Uzycie:
  python booksy_dane_przegladarka.py booksy_brwi-i-rzesy_czestochowa.csv
  python booksy_dane_przegladarka.py booksy_brwi-i-rzesy_czestochowa.csv --limit 10
  python booksy_dane_przegladarka.py wejscie.csv --bez-stron --przerwa 2

Zbiera: nazwa, osoba kontaktowa, kategoria, miejscowosc, adres, kod, Instagram, Facebook,
strona www, ocena, liczba opinii oraz telefon: najpierw z sekcji "Dane biznesu" na Booksy
(bez klikania "Pokaz"), a jesli go tam nie ma - z wlasnej strony www salonu. Maili nie zbiera.
Przegladarka: Brave ze stalym profilem brave_profil_booksy (bez logowania do Booksy),
a bez Brave (albo z --chromium) - Chromium z Playwrighta w czystym profilu.
Jesli pojawi sie captcha, skrypt zatrzymuje sie i czeka, az rozwiazesz ja recznie w oknie.
Wynik: <wejscie>_dane.csv (ten sam format co booksy_dane.py, mozna wznawiac).
"""
import argparse
import csv
import os
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from booksy_dane import POLA, kontakt_ze_strony, parsuj_booksy

# Domyslnie Brave na Windows. Inna przegladarka oparta na Chromium (Chrome, Edge, Brave na macOS/Linux):
# ustaw zmienna srodowiskowa BOOKSY_PRZEGLADARKA na pelna sciezke do pliku wykonywalnego.
BRAVE = os.environ.get("BOOKSY_PRZEGLADARKA") or r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"
PROFIL = Path(__file__).with_name("brave_profil_booksy")


def odrzuc_cookies(page):
    try:
        page.get_by_role("button", name="Odmowa").click(timeout=3000)
    except Exception:
        pass


CAPTCHA_SEL = ('iframe[src*="captcha"], iframe[src*="challenges.cloudflare"], iframe[title*="hCaptcha"], '
               'iframe[title*="reCAPTCHA"], #challenge-form, .h-captcha, .g-recaptcha')


def jest_captcha(page):
    """Widoczna captcha (niewidzialne iframe'y w tle sie nie licza)."""
    try:
        t = (page.title() or "").lower()
        if any(s in t for s in ("captcha", "just a moment", "attention required", "weryfikacja")):
            return True
        el = page.locator(CAPTCHA_SEL)
        for i in range(el.count()):
            box = el.nth(i).bounding_box() if el.nth(i).is_visible() else None
            if box and box["width"] >= 100 and box["height"] >= 60:
                return True
    except Exception:
        pass
    return False


def czekaj_na_captcha(page):
    """Jesli jest captcha: zatrzymaj sie i czekaj, az rozwiazesz ja recznie. Zwraca True, jesli byla."""
    if not jest_captcha(page):
        return False
    print("\a\n>>> CAPTCHA! Rozwiaz ja w oknie przegladarki - skrypt poczeka i sam ruszy dalej.", file=sys.stderr)
    while jest_captcha(page):
        time.sleep(2)
    print(">>> Captcha rozwiazana, kontynuuje.", file=sys.stderr)
    time.sleep(2)
    return True


def otworz(page, link):
    for _ in range(3):
        try:
            page.goto(link, wait_until="domcontentloaded", timeout=45000)
        except Exception:
            time.sleep(2)
            if not jest_captcha(page):
                raise
        if not czekaj_na_captcha(page):
            return
        # po rozwiazaniu captchy ladujemy strone salonu jeszcze raz
    raise RuntimeError("captcha wraca za kazdym razem")


TEL_RE = re.compile(r"(?:\+48[\s-]?)?(?<!\d)(?:\d{3}[\s-]?\d{3}[\s-]?\d{3}|\d{2}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2})(?!\d)")
MAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def kontakt_z_booksy(page):
    """Tel/mail z sekcji szczegolow salonu na Booksy (widoczne po zalogowaniu)."""
    sekcja = page.locator("#business-details")
    czytaj = """el => ({
        tel: [...el.querySelectorAll('a[href^="tel:"]')].map(a => a.getAttribute('href').slice(4)),
        mail: [...el.querySelectorAll('a[href^="mailto:"]')].map(a => a.getAttribute('href').slice(7).split('?')[0]),
        tekst: el.innerText})"""
    try:
        sekcja.scroll_into_view_if_needed(timeout=5000)
        # "DANE BIZNESU" (osoba, telefon, mail "Ukryte" + "Pokaż") doczytuje sie z opoznieniem
        try:
            # czekamy nie na sam naglowek, tylko az pod nim pojawi sie numer / "Ukryte" / mail
            page.wait_for_function(
                """() => { const t = document.querySelector('#business-details')?.innerText || '';
                           const i = t.search(/dane biznesu/i);
                           if (i < 0) return false;
                           // tylko sama sekcja - nizej jest stopka z mailem Booksy
                           let s = t.slice(i);
                           const k = s.search(/media spo|informacje dla/i);
                           if (k > 0) s = s.slice(0, k);
                           return /(\\d{3}[\\s-]?\\d{3}[\\s-]?\\d{3}|\\d{2}[\\s-]?\\d{3}[\\s-]?\\d{2}[\\s-]?\\d{2}|Ukryte)/.test(s); }""",
                timeout=15000)
        except Exception:
            pass
        # bez klikania "Pokaż" (odkrywa mail i wywoluje captche) - bierzemy tylko telefon
        dane = sekcja.evaluate(czytaj)
    except Exception as e:
        print(f"   [kontakt] blad: {str(e)[:150]}", file=sys.stderr)
        return "", ""
    tekst = dane["tekst"]
    i = tekst.lower().find("dane biznesu")
    if i < 0:
        print("   [kontakt] brak sekcji DANE BIZNESU na stronie", file=sys.stderr)
    elif not (dane["tel"] or TEL_RE.search(tekst[i:])):
        print("   [kontakt] DANE BIZNESU bez numeru: " + " | ".join(tekst[i:i + 200].split("\n")), file=sys.stderr)
    tele, maile = [], []
    for t in dane["tel"] + TEL_RE.findall(dane["tekst"]):
        cyfry = re.sub(r"\D", "", t)
        if cyfry.startswith("48") and len(cyfry) == 11:
            cyfry = cyfry[2:]
        if len(cyfry) == 9 and cyfry not in tele:
            tele.append(cyfry)
    return "", ", ".join(tele[:2])  # maili nie zbieramy


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wejscie", nargs="?", default=str(Path(__file__).with_name("booksy_salony.csv")),
                    help="CSV z linkami (domyslnie wspolna baza booksy_salony.csv)")
    ap.add_argument("--out")
    ap.add_argument("--przerwa", type=float, default=2.0)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--bez-stron", action="store_true", help="nie odwiedzaj stron www salonow")
    ap.add_argument("--chromium", action="store_true", help="uzyj Chromium z Playwrighta zamiast Brave")
    a = ap.parse_args()

    wej = Path(a.wejscie)
    out = Path(a.out or wej.with_name(wej.stem + "_dane.csv"))
    with wej.open(encoding="utf-8-sig") as f:
        linki = list(dict.fromkeys(r["link"] for r in csv.DictReader(f, delimiter=";") if r.get("link")))
    if a.limit:
        linki = linki[:a.limit]

    gotowe = set()
    if out.exists():
        with out.open(encoding="utf-8-sig") as f:
            gotowe = {r["link"] for r in csv.DictReader(f, delimiter=";") if not r.get("blad")}
    nowy = not out.exists()
    do_zrobienia = [l for l in linki if l not in gotowe]
    print(f"{len(do_zrobienia)} do pobrania ({len(gotowe)} juz jest) -> {out}", file=sys.stderr)
    if not do_zrobienia:
        print("Wszystkie salony z bazy maja juz dane. Dobierz nowe przyciskiem 'Booksy 1'.", file=sys.stderr)
        return

    with sync_playwright() as p, out.open("a", newline="", encoding="utf-8-sig") as f:
        brave = BRAVE if Path(BRAVE).exists() and not a.chromium else None
        if brave:
            # staly profil Brave do scrapowania (brave_profil_booksy), wyglada jak zwykly Brave
            ctx = p.chromium.launch_persistent_context(
                str(PROFIL), executable_path=brave, headless=False, no_viewport=True, locale="pl-PL",
                args=["--start-maximized"], ignore_default_args=["--enable-automation", "--disable-extensions"])
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            # Brave przywraca karty/okna z poprzedniej sesji - zostaw tylko jedna karte
            time.sleep(1)
            for extra in ctx.pages:
                if extra != page:
                    try:
                        extra.close()
                    except Exception:
                        pass
            print(f"Przegladarka: Brave, profil {PROFIL.name} (Booksy wylogowane)", file=sys.stderr)
        else:
            ctx = p.chromium.launch(headless=False, args=["--start-maximized"]).new_context(
                locale="pl-PL", no_viewport=True)
            page = ctx.new_page()
            print("Przegladarka: Chromium (czysty profil)", file=sys.stderr)
        browser = ctx
        w = csv.DictWriter(f, fieldnames=POLA, delimiter=";", extrasaction="ignore")
        if nowy:
            w.writeheader()

        for i, link in enumerate(do_zrobienia, 1):
            try:
                otworz(page, link)
                if i == 1:
                    odrzuc_cookies(page)
                page.mouse.wheel(0, 900)  # przewin, zebys widzial sekcje z danymi
                d = parsuj_booksy(page.content(), link)
                d["email"], d["telefon"] = kontakt_z_booksy(page)
                if d["email"] or d["telefon"]:
                    d["zrodlo_kontaktu"] = "booksy"
                elif d.get("strona_www") and not a.bez_stron:
                    _, d["telefon"] = kontakt_ze_strony(d["strona_www"])  # maili nie zbieramy
                    if d["telefon"]:
                        d["zrodlo_kontaktu"] = "strona_www"
            except KeyboardInterrupt:
                break
            except Exception as e:
                d = {"link": link, "blad": str(e)[:200]}
            w.writerow(d)
            f.flush()
            print(f"\n[{i}/{len(do_zrobienia)}] {d.get('nazwa') or link}  ({d.get('adres', '')}, {d.get('miejscowosc', '')})"
                  f"\n   IG:  {d.get('instagram') or '-'}"
                  f"\n   FB:  {d.get('facebook') or '-'}"
                  f"\n   WWW: {d.get('strona_www') or '-'}"
                  + (f"\n   tel: {d.get('telefon')}  mail: {d.get('email')}" if d.get('telefon') or d.get('email') else "")
                  + (f"\n   BLAD: {d['blad']}" if d.get('blad') else ""), file=sys.stderr)
            time.sleep(a.przerwa)

        browser.close()
    print(f"\nGotowe -> {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
