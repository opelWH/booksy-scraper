"""
Booksy: CSV z linkami (z booksy_scraper.py) -> dane salonow.

Uzycie:
  python booksy_dane.py booksy_brwi-i-rzesy_czestochowa.csv
  python booksy_dane.py booksy_brwi-i-rzesy_czestochowa.csv --bez-stron   (nie wchodz na strony www salonow)
  python booksy_dane.py wejscie.csv --limit 10

Wynik: <wejscie>_dane.csv. Mozna przerwac (Ctrl+C) i odpalic ponownie - pominie juz pobrane.

Skad dane:
  - z Booksy: nazwa, osoba kontaktowa, kategoria, adres, miasto, kod, ocena, liczba opinii,
    Instagram, Facebook, strona www
  - Booksy NIE pokazuje telefonu ani maila salonu publicznie. Jesli salon ma wlasna strone www,
    skrypt wchodzi na nia (strona glowna + /kontakt) i wyciaga tel/mail stamtad.
"""
import argparse
import csv
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"

POLA = ["link", "nazwa", "osoba_kontaktowa", "kategoria", "miejscowosc", "adres", "kod_pocztowy",
        "telefon", "email", "instagram", "facebook", "strona_www", "ocena", "opinie",
        "zrodlo_kontaktu", "blad"]

NUXT_RE = re.compile(r'id="__NUXT_DATA__"[^>]*>(.*?)</script>', re.S)
LDJSON_RE = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
TEL_RE = re.compile(r"(?:\+48[\s-]?)?(?<!\d)(?:\d{3}[\s-]?\d{3}[\s-]?\d{3}|\d{2}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2})(?!\d)")
SMIECI_MAIL = ("example.", "sentry", "wixpress", "domain.", "@2x", ".png", ".jpg", ".webp", ".svg", "booksy.com")


def pobierz(url: str, timeout=30, proby=3) -> str:
    for i in range(proby):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "pl-PL,pl"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read(3_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
        except urllib.error.HTTPError as e:
            if (e.code == 429 or e.code >= 500) and i < proby - 1:
                time.sleep(30 * (i + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if i < proby - 1:
                time.sleep(5)
                continue
            raise
    raise RuntimeError("nie pobrano")


# ---------- Booksy ----------

def dane_booksy(link: str) -> dict:
    return parsuj_booksy(pobierz(link), link)


def parsuj_booksy(html: str, link: str) -> dict:
    w = {"link": link}

    # 1) JSON-LD (nazwa, adres, ocena, sameAs)
    obiekty = []
    for blok in LDJSON_RE.findall(html):
        try:
            d = json.loads(blok)
        except ValueError:
            continue
        # JSON-LD bywa pojedynczym obiektem albo lista obiektow
        obiekty.extend(x for x in (d if isinstance(d, list) else [d]) if isinstance(x, dict))
    for d in obiekty:
        if d.get("@type") == "BreadcrumbList":
            el = d.get("itemListElement") or []
            if len(el) >= 2:
                w["kategoria"] = el[1].get("item", {}).get("name", "")
            continue
        if "address" in d:
            a = d["address"]
            w["nazwa"] = d.get("name", "")
            w["miejscowosc"] = a.get("addressLocality", "")
            w["kod_pocztowy"] = a.get("postalCode", "")
            ulica = a.get("streetAddress", "")
            # "Kościuszki, 7, 42-217, Częstochowa" -> "Kościuszki 7"
            czesci = [c.strip() for c in ulica.split(",")]
            czesci = [c for c in czesci if c and c != w["kod_pocztowy"] and c != w["miejscowosc"]]
            w["adres"] = " ".join(czesci)
            r = d.get("aggregateRating") or {}
            w["ocena"] = r.get("ratingValue", "")
            w["opinie"] = r.get("reviewCount", "")
            for s in d.get("sameAs") or []:
                if "instagram.com" in s:
                    w.setdefault("instagram", s)
                elif "facebook.com" in s:
                    w.setdefault("facebook", s)
                else:
                    w.setdefault("strona_www", s)

    # 2) payload Nuxt (contactName, website, facebookLink, instagramLink)
    m = NUXT_RE.search(html)
    if m:
        try:
            arr = json.loads(m.group(1))
            biz = next(x for x in arr if isinstance(x, dict) and "instagramLink" in x and "contactName" in x)
            val = lambda k: arr[biz[k]] if isinstance(biz.get(k), int) and biz[k] < len(arr) else None
            for k, pole in (("contactName", "osoba_kontaktowa"), ("website", "strona_www"),
                            ("facebookLink", "facebook"), ("instagramLink", "instagram")):
                v = val(k)
                if isinstance(v, str) and v.strip() and not w.get(pole):
                    w[pole] = v.strip()
            if not w.get("nazwa"):
                w["nazwa"] = val("name") or ""
        except (StopIteration, ValueError):
            pass

    if w.get("strona_www") and not w["strona_www"].startswith("http"):
        w["strona_www"] = "https://" + w["strona_www"]
    return w


# ---------- wlasna strona salonu ----------

def norm_tel(t: str) -> str:
    cyfry = re.sub(r"\D", "", t)
    if cyfry.startswith("48") and len(cyfry) == 11:
        cyfry = cyfry[2:]
    return cyfry if len(cyfry) == 9 else ""


def kontakt_ze_strony(url: str) -> tuple[str, str]:
    host = urllib.parse.urlparse(url).netloc.lower()
    if any(x in host for x in ("instagram.", "facebook.", "booksy.", "linktr.ee", "tiktok.")):
        return "", ""
    maile, tele = [], []
    adresy = [url]
    for p in ("/kontakt", "/contact"):
        adresy.append(urllib.parse.urljoin(url, p))
    for u in adresy:
        try:
            h = pobierz(u, timeout=15, proby=1)
        except Exception:
            continue
        for mm in re.findall(r'mailto:([^"\'?>\s]+)', h) + EMAIL_RE.findall(h):
            mm = urllib.parse.unquote(mm).strip().lower()
            if EMAIL_RE.fullmatch(mm) and not any(s in mm for s in SMIECI_MAIL) and mm not in maile:
                maile.append(mm)
        kandydaci = re.findall(r'tel:([+\d\s()-]{9,20})', h) or TEL_RE.findall(re.sub(r"<[^>]+>", " ", h))
        for t in kandydaci:
            n = norm_tel(t)
            if n and n not in tele:
                tele.append(n)
        if maile and tele:
            break
        time.sleep(0.5)
    return ", ".join(maile[:2]), ", ".join(tele[:2])


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wejscie", help="CSV z booksy_scraper.py (kolumna 'link')")
    ap.add_argument("--out")
    ap.add_argument("--przerwa", type=float, default=1.5)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--bez-stron", action="store_true", help="nie odwiedzaj stron www salonow")
    a = ap.parse_args()

    wej = Path(a.wejscie)
    out = Path(a.out or wej.with_name(wej.stem + "_dane.csv"))
    with wej.open(encoding="utf-8-sig") as f:
        linki = [r["link"] for r in csv.DictReader(f, delimiter=";") if r.get("link")]
    if a.limit:
        linki = linki[:a.limit]

    gotowe = set()
    if out.exists():
        with out.open(encoding="utf-8-sig") as f:
            gotowe = {r["link"] for r in csv.DictReader(f, delimiter=";") if not r.get("blad")}
    nowy = not out.exists()

    with out.open("a", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=POLA, delimiter=";", extrasaction="ignore")
        if nowy:
            w.writeheader()
        do_zrobienia = [l for l in linki if l not in gotowe]
        print(f"{len(do_zrobienia)} do pobrania ({len(gotowe)} juz jest) -> {out}", file=sys.stderr)
        for i, link in enumerate(do_zrobienia, 1):
            try:
                d = dane_booksy(link)
                if d.get("strona_www") and not a.bez_stron:
                    d["email"], d["telefon"] = kontakt_ze_strony(d["strona_www"])
                    if d["email"] or d["telefon"]:
                        d["zrodlo_kontaktu"] = "strona_www"
            except Exception as e:
                d = {"link": link, "blad": str(e)[:200]}
            w.writerow(d)
            f.flush()
            print(f"[{i}/{len(do_zrobienia)}] {d.get('nazwa') or link} | IG:{'tak' if d.get('instagram') else '-'}"
                  f" FB:{'tak' if d.get('facebook') else '-'} WWW:{'tak' if d.get('strona_www') else '-'}"
                  f" tel:{d.get('telefon') or '-'} mail:{d.get('email') or '-'}", file=sys.stderr)
            time.sleep(a.przerwa)
    print(f"\nGotowe -> {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
