"""Testy parserów Booksy na sztucznych stronach HTML - bez połączenia z internetem."""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import booksy_dane
import booksy_scraper


def listing(*salony: tuple[int, str, str, str]) -> str:
    """Strona wyników Booksy z linkami do salonów: (id, slug_nazwy, kategoria, slug_miasta)."""
    linki = "".join(
        f'<a href="/pl-pl/{bid}_{nazwa}_{kat}_12416_{miasto}">x</a>' for bid, nazwa, kat, miasto in salony
    )
    return f'<html><a href="/pl-pl/s/brwi-i-rzesy/12416_czestochowa">miasto</a>{linki}</html>'


STRONA_SALONU = """<html><head>
<script type="application/ld+json">{"@type": "BreadcrumbList", "itemListElement": [
  {"item": {"name": "Booksy"}}, {"item": {"name": "Brwi i rzęsy"}}]}</script>
<script type="application/ld+json">[{"@type": "BeautySalon", "name": "Studio Przykład",
  "address": {"streetAddress": "Kościuszki, 7, 42-217, Częstochowa", "addressLocality": "Częstochowa",
              "postalCode": "42-217"},
  "aggregateRating": {"ratingValue": 4.9, "reviewCount": 120},
  "sameAs": ["https://www.instagram.com/studio_przyklad/", "https://www.facebook.com/studioprzyklad"]}]</script>
</head><body>
<script id="__NUXT_DATA__" type="application/json">%s</script>
</body></html>""" % json.dumps([
    {"name": 1, "contactName": 2, "website": 3, "facebookLink": 4, "instagramLink": 5},
    "Studio Przykład", "Anna Przykładowa", "studio-przyklad.example.com", "", "",
])


class ScraperTests(unittest.TestCase):
    def test_slug_removes_polish_characters(self) -> None:
        self.assertEqual(booksy_scraper.slug("Częstochowa"), "czestochowa")
        self.assertEqual(booksy_scraper.slug("Łódź"), "lodz")
        self.assertEqual(booksy_scraper.slug("Bielsko-Biała "), "bielsko-biala")

    def test_city_id_from_url_or_id_needs_no_network(self) -> None:
        with mock.patch.object(booksy_scraper, "pobierz", side_effect=AssertionError("bez sieci")):
            self.assertEqual(
                booksy_scraper.znajdz_miasto("https://booksy.com/pl-pl/s/brwi-i-rzesy/12416_czestochowa"),
                "12416_czestochowa",
            )
            self.assertEqual(booksy_scraper.znajdz_miasto("12416_czestochowa"), "12416_czestochowa")

    def test_scrape_filters_other_cities_and_stops_after_empty_pages(self) -> None:
        strony = [
            listing((1, "salon-a", "brwi-i-rzesy", "czestochowa"), (2, "salon-b", "paznokcie", "czestochowa"),
                    (9, "polecany", "brwi-i-rzesy", "warszawa")),
            listing((2, "salon-b", "paznokcie", "czestochowa"), (3, "salon-c", "brwi-i-rzesy", "czestochowa")),
            listing((3, "salon-c", "brwi-i-rzesy", "czestochowa")),   # brak nowych
            listing(),                                                 # drugi raz brak -> koniec
            listing((4, "nie-powinno-dojsc", "x", "czestochowa")),
        ]
        with tempfile.TemporaryDirectory() as katalog, \
                mock.patch.object(booksy_scraper, "CACHE", Path(katalog) / "miasta.json"), \
                mock.patch.object(booksy_scraper, "pobierz", side_effect=strony) as pobierz, \
                mock.patch.object(booksy_scraper.time, "sleep"):
            wynik = booksy_scraper.scrapuj("12416_czestochowa", "brwi-i-rzesy", 50, 0, tylko_miasto=True)
        self.assertEqual([r["nazwa_slug"] for r in wynik], ["salon-a", "salon-b", "salon-c"])
        self.assertEqual(pobierz.call_count, 4)
        self.assertTrue(pobierz.call_args_list[1].args[0].endswith("?businessesPage=2"))

    def test_database_append_has_no_duplicates(self) -> None:
        with tempfile.TemporaryDirectory() as katalog:
            baza = Path(katalog) / "booksy_salony.csv"
            wiersz = {"link": "https://booksy.com/pl-pl/1_a_b_1_c", "nazwa_slug": "a", "kategoria_salonu": "b", "miasto": "c"}
            with mock.patch.object(booksy_scraper, "BAZA", baza):
                self.assertEqual(booksy_scraper.dopisz_do_bazy([wiersz]), 1)
                self.assertEqual(booksy_scraper.dopisz_do_bazy([wiersz]), 0)
            with baza.open(encoding="utf-8-sig") as plik:
                self.assertEqual(len(list(csv.DictReader(plik, delimiter=";"))), 1)


class SalonPageTests(unittest.TestCase):
    def test_parses_json_ld_list_and_nuxt_payload(self) -> None:
        dane = booksy_dane.parsuj_booksy(STRONA_SALONU, "https://booksy.com/pl-pl/1_studio")
        self.assertEqual(dane["nazwa"], "Studio Przykład")
        self.assertEqual(dane["kategoria"], "Brwi i rzęsy")
        self.assertEqual(dane["adres"], "Kościuszki 7")
        self.assertEqual(dane["kod_pocztowy"], "42-217")
        self.assertEqual(dane["ocena"], 4.9)
        self.assertEqual(dane["opinie"], 120)
        self.assertEqual(dane["instagram"], "https://www.instagram.com/studio_przyklad/")
        self.assertEqual(dane["osoba_kontaktowa"], "Anna Przykładowa")
        self.assertEqual(dane["strona_www"], "https://studio-przyklad.example.com")

    def test_phone_normalisation(self) -> None:
        self.assertEqual(booksy_dane.norm_tel("+48 600 100 200"), "600100200")
        self.assertEqual(booksy_dane.norm_tel("34 123 45 67"), "341234567")
        self.assertEqual(booksy_dane.norm_tel("12345"), "")

    def test_contact_from_own_website(self) -> None:
        html = ('<a href="mailto:kontakt@salon-test.pl">napisz</a> tel. '
                '<a href="tel:+48600100200">600 100 200</a> <img src="logo@2x.png">')
        with mock.patch.object(booksy_dane, "pobierz", return_value=html), \
                mock.patch.object(booksy_dane.time, "sleep"):
            mail, tel = booksy_dane.kontakt_ze_strony("https://salon-test.pl")
        self.assertEqual((mail, tel), ("kontakt@salon-test.pl", "600100200"))

    def test_social_media_pages_are_not_visited(self) -> None:
        with mock.patch.object(booksy_dane, "pobierz", side_effect=AssertionError("nie powinno pobierać")):
            self.assertEqual(booksy_dane.kontakt_ze_strony("https://www.instagram.com/salon"), ("", ""))


if __name__ == "__main__":
    unittest.main()
