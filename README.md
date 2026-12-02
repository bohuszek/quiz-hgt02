# Quiz HGT.02

Aplikacja webowa (PWA) z pytaniami z części pisemnej egzaminu zawodowego: 913 pytań z arkuszy CKE
(T.06 i TG.07 z lat 2013–2024 oraz przykładowy arkusz HGT.02).

## Jak działa

- **Runda**: co kilka minut (domyślnie 10) trzeba odpowiedzieć dobrze na 3 pytania.
- **Blokada**: po złej odpowiedzi przyciski są zablokowane na 5 s, po kolejnym błędzie na 10 s, 20 s, 40 s… (do 120 s).
  Dobra odpowiedź za pierwszym razem skraca następną blokadę o jeden stopień. Blokada przetrwa odświeżenie strony.
- **Powtórki**: pytanie z błędem wraca po kilku innych pytaniach; pytania opanowane wracają coraz rzadziej.
- **Wyniki**: zakładka z postępem, skutecznością za pierwszym razem, historią dni i najtrudniejszymi pytaniami.
- **Ustawienia**: długość rundy, przerwa, czasy blokad, kod rodzica chroniący ustawienia.

Postępy są zapisane w pamięci przeglądarki na telefonie.

## Uruchomienie na komputerze

    py -m http.server 8765 --directory quiz-hgt02

i w przeglądarce `http://localhost:8765`.

## Instalacja na iPhonie

Aplikacja musi leżeć pod adresem HTTPS (dowolny hosting plików statycznych: wystarczy wgrać cały folder).
Na iPhonie otworzyć adres w Safari → Udostępnij → „Do ekranu początkowego”. Po pierwszym otwarciu działa bez internetu.

Adres z dopiskiem `?runda` od razu rozpoczyna rundę (przydatne w automatyzacji w aplikacji Skróty).

## Pliki

- `index.html`, `style.css`, `app.js`: aplikacja
- `sw.js`, `manifest.webmanifest`, `icon-*.png`: instalacja i praca offline
- `questions.json`, `img/`: baza pytań i ilustracje
- `narzedzia/`: skrypty, które zbudowały bazę z plików PDF (wymagają `pymupdf` i `pillow`)

## Źródła i ograniczenia bazy

- Pytania i klucze pochodzą z arkuszy CKE; kopie PDF pobrano z cke.gov.pl, oke.waw.pl i arkusze.pl.
- Do przykładowego arkusza HGT.02 CKE nie opublikowało klucza. Odpowiedzi do 37 jego pytań opracowano samodzielnie
  (aplikacja to zaznacza); pominięto zadania 24 (film), 26 i 36 (odpowiedź niepewna).
- 7 arkuszy T.06 z lat 2014–2017 ma tekst zapisany jako krzywe; ich treść rozpoznano OCR-em wbudowanym w Windows
  (`narzedzia/render_pages.py`, `narzedzia/ocr.ps1`), więc w tych 275 pytaniach mogą trafić się pojedyncze literówki.
  Klucze odpowiedzi są oficjalne.
- 72 pytania, w których odpowiedziami są ilustracje lub tabele (albo OCR był niepewny, np. przy temperaturach),
  są pokazane jako obraz całego zadania.
