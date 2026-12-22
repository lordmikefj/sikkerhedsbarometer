"""NATO's officielle forsvarstal (2014-2026e) og anbefalinger udledt af dem."""
import io, json, re
import urllib.request
from .fetch import DATA

URL = "https://www.nato.int/content/dam/nato/webready/documents/finance/def-exp-2026-en.xlsx"
CACHE = DATA / "nato.json"
YEARS = list(range(2014, 2027))
LAND = {"Denmark": "Danmark", "Norway": "Norge", "Sweden": "Sverige", "Finland": "Finland", "Estonia": "Estland",
        "Netherlands": "Nederlandene", "Germany": "Tyskland", "Poland": "Polen"}
# (nøgle, arkets navn, blokkens overskrift)
BLOCKS = [("bnp", "Table 3", "Share of real GDP (%)"), ("usd", "Table 2", "Constant 2021 prices and exchange rates"),
          ("gdp", "Table 5", "Constant 2021 prices and exchange rates"),
          ("gdppc", "Table 6", "GDP per capita (thousand US dollars)"),
          ("pers", "Table 7", "Thousands"), ("materiel", "Table 8a", "Equipment (a)"),
          ("loen", "Table 8a", "Personnel (b)"), ("infra", "Table 8b", "Infrastructure (c)"),
          ("andet", "Table 8b", "Other (d)")]


def _block(ws, head):
    on, out = False, {}
    for row in ws.iter_rows(values_only=True):
        first = next((c for c in row if c is not None), None)
        if first == head:
            on = True
            continue
        if not on or first is None:
            continue
        name = re.sub(r"[*\s]+$", "", str(row[0] or "")).strip()
        if name in LAND:
            vals = [v if isinstance(v, (int, float)) else None for v in row[1:14]]
            if len(vals) != 13:
                raise ValueError(f"{ws.title}/{head}/{name}: uventet antal kolonner")
            out[LAND[name]] = vals
            if len(out) == len(LAND):
                return out
    raise ValueError(f"{ws.title}/{head}: fandt kun {sorted(out)}")


def load(refresh=False):
    if CACHE.exists() and not refresh:
        return json.loads(CACHE.read_text())
    import openpyxl
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    wb = openpyxl.load_workbook(io.BytesIO(urllib.request.urlopen(req, timeout=60).read()), data_only=True)
    d = {k: _block(wb[s], h) for k, s, h in BLOCKS}
    mul = lambda a, b, f: [None if x is None or y in (None, 0) else f(x, y) for x, y in zip(a, b)]
    d["pr1000"], d["prsoldat"], d["matusd"], d["persidx"] = {}, {}, {}, {}
    for l in LAND.values():
        pop = mul(d["gdp"][l], d["gdppc"][l], lambda g, c: g / c)          # tusinde indbyggere
        d["pr1000"][l] = mul(d["pers"][l], pop, lambda p, n: 1000 * p / n)
        d["prsoldat"][l] = mul(d["usd"][l], d["pers"][l], lambda u, p: u / p)  # tusinde USD
        d["matusd"][l] = mul(d["usd"][l], d["materiel"][l], lambda u, m: u * m / 100)
        d["persidx"][l] = [100 * p / d["pers"][l][0] for p in d["pers"][l]]
    out = dict(years=YEARS, land=list(LAND.values()), url=URL,
               m={k: {l: [None if v is None else round(v, 2) for v in s] for l, s in t.items()} for k, t in d.items()})
    CACHE.write_text(json.dumps(out, ensure_ascii=False))
    return out


def da(x, n=0):
    return f"{x:,.{n}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def recommendations(n):
    """Hver anbefaling har en betingelse. Holder tallene ikke længere, forsvinder den."""
    m, DK = n["m"], "Danmark"
    L = lambda k, l=DK: m[k][l][-1]
    F = lambda k, l=DK: m[k][l][0]
    rest = [l for l in n["land"] if l != DK]
    growth = {l: 100 * (L("pers", l) / F("pers", l) - 1) for l in n["land"]}
    spend = L("usd") / F("usd")
    out = []
    if spend > 2 and growth[DK] < 25:
        out.append(dict(
            title="Gør bemanding til styrende mål nummer et",
            why=f"Udgifterne er {da(spend, 1)} gange større i faste priser end i 2014, men personellet er kun vokset "
                f"{da(growth[DK])} %. Sverige er vokset {da(growth['Sverige'])} % og Norge {da(growth['Norge'])} %.",
            do="Fastsæt årlige mål for fastholdelse og nettotilgang, og lad store materielkøb følge en bemandingsplan.",
            but=f"Danmark har {da(L('pr1000'), 1)} soldater pr. 1.000 indbyggere, mere end Sverige ({da(L('pr1000', 'Sverige'), 1)}) "
                f"og Nederlandene ({da(L('pr1000', 'Nederlandene'), 1)}). Problemet er væksten, ikke nødvendigvis niveauet. "
                "Effekten af 11 måneders værnepligt ses heller ikke fuldt ud endnu.",
            conf="Middel til høj"))
    mat = L("matusd") / F("matusd")
    lowest = all(L("loen") <= L("loen", l) for l in rest if L("loen", l) is not None)
    if mat > 5 and lowest:
        out.append(dict(
            title="Sæt penge af til drift, før det næste store køb",
            why=f"Materieludgifterne er {da(mat)} gange større end i 2014. Personel fylder nu {da(L('loen'), 1)} % af budgettet, "
                f"den laveste andel blandt de {1 + sum(L('loen', l) is not None for l in rest)} lande med tal for 2026.",
            do="Kræv en finansieret plan for drift, ammunition, reservedele og uddannelse i hele levetiden ved hvert større køb.",
            but="Andelen falder også, fordi det samlede budget vokser hurtigt. NATO's tal viser ikke, om driften faktisk er "
                "underfinansieret. Det kræver Forsvarsministeriets egne tal.",
            conf="Middel"))
    if L("bnp") >= 3.3:
        nxt = m["bnp"][DK][-1] - m["bnp"][DK][-2]
        out.append(dict(
            title="Styr efter leverede kapaciteter i stedet for BNP-procent",
            why=f"Med {da(L('bnp'), 2)} % af BNP ligger Danmark praktisk talt på NATO's kernemål på 3,5 % og over Norge, Sverige "
                f"og Finland. Stigningen er aftaget til {da(nxt, 2)} procentpoint i 2026.",
            do="Følg op på klarhed, bemandede enheder og leveringstider hvert halve år, og offentliggør det, der kan offentliggøres.",
            but="NATO's kapacitetsmål for de enkelte lande er klassificerede. En åben opgørelse kan derfor kun blive delvis.",
            conf="Middel"))
    if L("prsoldat") > 2 * L("prsoldat", "Finland"):
        out.append(dict(
            title="Undersøg den finske reservemodel nærmere",
            why=f"Danmark bruger ca. {da(L('prsoldat'))}.000 dollar pr. aktiv soldat, Finland ca. {da(L('prsoldat', 'Finland'))}.000. "
                "Finland bygger på værnepligt og en stor reserve.",
            do="Få regnet på, hvad en øvet og udrustet dansk reserve koster pr. indsatsklar enhed sammenlignet med fastansatte.",
            but="NATO tæller ikke reserver med, og Danmark er midt i en investeringsbølge. Forskellen er derfor et spørgsmål "
                "at undersøge, ikke et bevis for ineffektivitet.",
            conf="Lav"))
    return out
