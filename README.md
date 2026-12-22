# Sikkerhedsbarometer

Måler den sikkerhedspolitiske temperatur i nyhedsdækningen og sammenligner Danmarks forsvarstal med syv NATO-lande.

    pip install -r requirements.txt
    python3 -m barometer            # henter nye data og skriver site/index.html
    python3 -m barometer --no-fetch # bygger siden uden at hente
    python3 -m barometer.backtest   # test mod kendte hændelser
    python3 -m unittest discover tests

Første kørsel henter 400 døgn (ca. 2 GB trafik, ca. 400 MB på disken, cirka et kvarter). Derefter hentes kun nye døgn.
Kræver Python 3.10+ og adgang til storage.googleapis.com og www.nato.int.

## Metode
- Kilde: GDELT 2.0-hændelser, engelsk og oversat feed, hvert 15. minut.
- Filtre og zoner ligger i `barometer/index.py`. Hæv `VERSION`, når de ændres.
- Score pr. zone: gennemsnittet af to percentiler (omfang og konfliktandel), 7 døgn mod de foregående 180.
- Østersøzonen bruger hændelsesartikler (droner, missiler, luftrum, kabler, sabotage) i stedet for konfliktandel.
- Vægte: 35/30/20 for Danmark, Østersøen og Rusland-NATO. Et skøn, som kan justeres på siden. Ukraine tæller ikke med.
- Forskydning: andelen af omtalt russisk aggression, der er rettet mod andre end Ukraine (`target` i `index.py`).
  "Tegn på forskydning" kræver mindst 20 % over normalen uden for Ukraine og mindst 10 % under i Ukraine. Grænserne er et skøn.
- Anbefalinger: regler i `barometer/nato.py`. En regel forsvinder, når tallene ikke længere opfylder dens betingelse.

## Kendte begrænsninger
- Måler dækning, ikke fare. Må ikke bruges som varsling.
- TV 2 Nyheder, Berlingske, Altinget, OLFI og Weekendavisen findes ikke i kilden.
- Østersøzonen fangede 2 af 6 kendte hændelser over tærsklen. Mindre hændelser med lidt dækning ses dårligt.
- NATO-filens adresse indeholder årstallet og skal opdateres, når 2027-tabellen udkommer.

## Webapp
`.github/workflows/opdater.yml` henter hver morgen nye døgn, gemmer sammendragene i `data/daily` og lægger siden på GitHub Pages.
Slå Pages til én gang: Settings > Pages > Source: GitHub Actions.
Ændres filtrene i `index.py`, skal hele historikken hentes igen lokalt med `python3 -m barometer.fetch --days 400`.
