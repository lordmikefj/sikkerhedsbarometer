"""Beregner temperaturindekset ud fra de filtrerede hændelser.

Metode (se README):
  1. Hændelser sorteres i zoner. Alm. kriminalitet og hændelser uden stats-/militærkobling sies fra.
  2. For hver zone og dag måles to ting på UNIKKE artikler:
       omfang    = konfliktartikler pr. 10.000 hændelser i hele GDELT den dag
       skærpelse = konfliktartikler som andel af alle zonens artikler
  3. 7 dages gennemsnit placeres som percentil mod de foregående 180 dage.
     50 = normalt niveau, 90 = varmere end 90 % af dagene i perioden.
"""
import bisect, csv, gzip, json, re
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from .fetch import DAILY, EVENTS

VERSION = 6           # hæves når zoner/filter ændres, så cachen genberegnes
SMOOTH, BASE, MIN_BASE = 7, 180, 45

ZONES = {
    "dk": "Danmark, Grønland og Færøerne",
    "nord": "Østersøen og Norden",
    "nato": "Rusland og NATO-landene",
    "ukr": "Krigen i Ukraine",
}
# Ukraine tæller ikke med: temperaturen skal vise spændingen uden for krigen. Resten er et skøn.
WEIGHTS = {"dk": 35, "nord": 30, "nato": 20, "ukr": 0}

RIGET, RIGET_GEO = {"DNK", "GRL", "FRO"}, {"DA", "GL", "FO"}
NORD = {"NOR", "SWE", "FIN", "EST", "LVA", "LTU", "POL", "ISL"}
NORD_GEO = {"NO", "SW", "FI", "EN", "LG", "LH", "PL", "IC"}
OST = {"RUS", "BLR"}
VEST = {"USA", "GBR", "FRA", "DEU", "EUR", "CAN", "ITA", "ESP", "NLD", "BEL", "TUR", "ROU", "CZE", "WST"} | NORD | RIGET
STATE = {"MIL", "SPY", "GOV", "IGO"}
HARD = {"MIL", "SPY"}
CIVIL_CODES = ("173", "174", "1712")   # anholdelser, udvisninger, beslaglæggelser
CIVIL_TYPES = {"COP", "CRM", "JUD", "MED", "EDU", "HLH"}


# Kilder der prioriteres i historielisten. Påvirker IKKE scoren.
KNOWN = {"reuters.com", "apnews.com", "bbc.com", "bbc.co.uk", "theguardian.com", "ft.com", "politico.eu", "politico.com",
         "euronews.com", "france24.com", "dw.com", "aljazeera.com", "cnn.com", "nytimes.com", "washingtonpost.com",
         "independent.co.uk", "defensenews.com", "breakingdefense.com", "thebarentsobserver.com", "news.err.ee",
         "err.ee", "lrt.lt", "eng.lsm.lv", "lsm.lv", "yle.fi", "hs.fi", "svt.se", "dn.se", "svd.se", "nrk.no",
         "aftenposten.no", "vg.no", "sermitsiaq.ag", "highnorthnews.com", "kyivindependent.com", "pravda.com.ua",
         "ukrinform.net", "spiegel.de", "tagesschau.de", "faz.net", "lemonde.fr", "notesfrompoland.com",
         "justsecurity.org", "warontherocks.com", "euractiv.com", "abcnews.go.com", "cbsnews.com", "thehill.com"}


def known(dom):
    return dom.endswith(".dk") or dom in KNOWN


def zones(r):
    a, b, geo = r["a1"], r["a2"], r["geo"]
    pair, types = {a, b} - {""}, {r["a1t"], r["a2t"]} - {""}
    if r["code"].startswith(CIVIL_CODES) or types & CIVIL_TYPES:
        return []
    out = []
    in_dk = bool(pair & RIGET) or geo in RIGET_GEO
    if in_dk:
        rival = pair & (OST | {"CHN", "USA"})
        # Stedet skal passe: enten i Riget, eller med en rival som modpart i dennes land
        if (geo in RIGET_GEO and (rival or types & HARD)) or \
           (pair & RIGET and rival and geo not in {"US", "IN", ""}) or \
           (pair & {"GRL"} and rival):
            out.append("dk")
    if pair & NORD or geo in NORD_GEO:
        if (geo in NORD_GEO and (pair & OST or types & HARD)) or (pair & NORD and pair & OST):
            out.append("nord")
    if pair & OST and pair & VEST:
        out.append("nato")
    if pair == {"RUS", "UKR"}:
        out.append("ukr")
    return out


# Fysiske hændelser i artiklens adresse, på områdets sprog. Fanger nedstyrtede droner o.l., som GDELT
# ofte koder som udtalelser uden modpart og derfor ikke som konflikt.
INCIDENT = re.compile(r"dron(?!t|ning)|droon|lennok|\buav\b|bezpilot|bezza|missil|raket|rakiet|rakett|pocisk|ohju|"
                      r"luftrum|luftrom|airspace|ilmatil|ohuruum|oro-erdv|gaisa-telp|przestrzen-powietrz|przestrzeni-powietrz|"
                      r"sabota|undersea|subsea|merikaapel|sokabel|sjokabel|shadow-fleet|skuggflott|skyggefla|varjolaiva")


def incident(r):
    return r["geo"] in NORD_GEO and bool(INCIDENT.search(r["url"].split("//", 1)[-1].lower()))


# Ruslands (og Belarus') aggression fordelt på mål: trusler, magtdemonstration, tvang, angreb og kamp
AGGR_CODES = {"13", "15", "17", "18", "19", "20"}
PARTNERS = OST | {"IRN", "CHN", "PRK", "CUB", "VEN", "SYR", "AFG", "NIC"}   # nævnes sammen med Rusland, ikke som mål
KAUKASUS = {"ARM", "GEO", "AZE", "KAZ", "UZB", "KGZ", "TJK", "TKM"}
TARGETS = {"nord": "Norden, Baltikum og Polen", "eur": "Øvrige Europa og NATO", "kauk": "Kaukasus og Centralasien",
           "verden": "Resten af verden"}
EUROPA = VEST | {"MDA", "HUN", "BGR", "SVK", "SRB", "GRC", "AUT", "CHE", "PRT", "IRL", "HRV", "SVN", "ALB", "MKD", "MNE",
                 "BIH", "LUX", "CYP", "MLT", "NMR", "WSB"}


def target(r):
    """Målet for en russisk aggression: 'ukr', en gruppe i TARGETS eller None."""
    if r["a1"] not in OST or r["code"][:2] not in AGGR_CODES or r["code"].startswith(CIVIL_CODES) \
            or {r["a1t"], r["a2t"]} & CIVIL_TYPES:
        return None
    if r["a2"] == "UKR" or r["geo"] == "UP":
        return "ukr"
    t = r["a2"]
    if not t or t in PARTNERS:
        return None
    return "nord" if t in NORD | RIGET else "kauk" if t in KAUKASUS else "eur" if t in EUROPA else "verden"


def slug(url):
    """Samme artikel hos flere sider i en aviskæde har ofte samme sidste led i adressen."""
    parts = [p for p in re.split(r"[/?#]", url.split("//", 1)[-1])[1:] if p]
    best = max(parts, key=len, default=url)
    return best.lower() if len(best) > 20 else url


def reduce_day(path):
    out = DAILY / path.name.replace(".tsv.gz", ".json")
    meta = json.loads(path.with_name(path.name.replace(".tsv.gz", ".json")).read_text())
    if out.exists():
        old = json.loads(out.read_text())
        if old["v"] == VERSION and old["kept"] == meta["kept"]:
            return old
    allz = {z: set() for z in ZONES}
    conf = {z: defaultdict(list) for z in ZONES}
    inc, aggr = set(), {k: set() for k in ["ukr", *TARGETS]}
    dk_all, dk_sec, dk_out = set(), set(), defaultdict(set)
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            zs, conflict, s = zones(r), r["quad"] in ("3", "4"), slug(r["url"])
            t = target(r)
            if t:
                aggr[t].add(s)
            if incident(r):
                inc.add(s)
            if r["domain"].endswith(".dk"):
                dk_all.add(s); dk_out[r["domain"]].add(s)
                if zs and conflict:
                    dk_sec.add(s)
            for z in zs:
                allz[z].add(s)
                if conflict:
                    conf[z][s].append((r["domain"], r["url"], int(r["mentions"] or 0), float(r["gold"] or 0),
                                       r["added"], r["feed"]))
    tot = sum(meta["totals"].values())
    res = dict(v=VERSION, day=meta["day"], kept=meta["kept"], total=tot, complete=meta["complete"], zones={},
               dk=dict(all=len(dk_all), sec=len(dk_sec), outlets={k: len(v) for k, v in dk_out.items()}))
    for z in ZONES:
        top = []
        for s, ev in conf[z].items():
            doms = {e[0] for e in ev}
            top.append(dict(url=ev[0][1], domain=ev[0][0], added=ev[0][4], feed=ev[0][5], n=len(ev),
                            doms=len(doms), mentions=sum(e[2] for e in ev), gold=min(e[3] for e in ev)))
        top.sort(key=lambda t: (not known(t["domain"]), -t["doms"], -t["n"], -t["mentions"]))
        res["zones"][z] = dict(all=len(allz[z]), conf=len(conf[z]), top=top[:40])
    res["zones"]["nord"]["inc"] = len(inc)
    # En artikel, der også nævner angreb på Ukraine, tæller kun som Ukraine
    ude = {k: aggr[k] - aggr["ukr"] for k in TARGETS}
    res["aggr"] = dict(ukr=len(aggr["ukr"]), ude=len(set().union(*ude.values())), maal={k: len(v) for k, v in ude.items()})
    DAILY.mkdir(exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False))
    return res


def load_daily():
    paths = [p for p in sorted(EVENTS.glob("*.tsv.gz")) if p.with_name(p.name.replace(".tsv.gz", ".json")).exists()]
    with ProcessPoolExecutor() as ex:
        list(ex.map(reduce_day, paths, chunksize=8))
    days = [json.loads(p.read_text()) for p in sorted(DAILY.glob("*.json"))]
    if any(d["v"] != VERSION for d in days):
        raise SystemExit("Døgnsammendrag har forskellig version. Hent rådata igen med: python3 -m barometer.fetch")
    return days


def trim(keep=10):
    """Sletter artikellister ældre end keep døgn, så historikken i git forbliver lille."""
    for p in sorted(DAILY.glob("*.json"))[:-keep]:
        d = json.loads(p.read_text())
        if any(z["top"] for z in d["zones"].values()):
            for z in d["zones"].values():
                z["top"] = []
            p.write_text(json.dumps(d, ensure_ascii=False))


def pct(value, history):
    """Midt-percentil: andel af historikken under værdien, lige værdier tæller halvt."""
    h = sorted(history)
    return 100 * (bisect.bisect_left(h, value) + bisect.bisect_right(h, value)) / 2 / len(h)


def series(days):
    """Pr. dag: 7-dages omfang/skærpelse og percentilscore. Kun hele døgn tæller med."""
    days = [d for d in days if d["complete"]]
    rows = []
    for i in range(SMOOTH - 1, len(days)):
        w = days[i - SMOOTH + 1:i + 1]
        tot, row = sum(d["total"] for d in w), dict(day=days[i]["day"], z={})
        for z in ZONES:
            c, a = sum(d["zones"][z]["conf"] for d in w), sum(d["zones"][z]["all"] for d in w)
            row["z"][z] = dict(vol=1e4 * c / tot, share=100 * c / a if a else 0, n=c)
        i_n = sum(d["zones"]["nord"]["inc"] for d in w)
        row["z"]["nord"].update(inc=i_n, ivol=1e4 * i_n / tot)
        u, e = sum(d["aggr"]["ukr"] for d in w), sum(d["aggr"]["ude"] for d in w)
        row["aggr"] = dict(ukr=u, ude=e, share=100 * e / (u + e) if u + e else 0, uvol=1e4 * u / tot, evol=1e4 * e / tot,
                           maal={k: sum(d["aggr"]["maal"][k] for d in w) for k in TARGETS})
        s, a = sum(d["dk"]["sec"] for d in w), sum(d["dk"]["all"] for d in w)
        row["media"] = dict(share=100 * s / a if a else 0, n=s, all=a)
        rows.append(row)
    for i, row in enumerate(rows):
        hist = rows[max(0, i - BASE):i]
        if len(hist) < MIN_BASE:
            row["score"] = None
            continue
        for z in ZONES:
            v = row["z"][z]
            v["pv"] = pct(v["vol"], [h["z"][z]["vol"] for h in hist])
            v["ps"] = pct(v["share"], [h["z"][z]["share"] for h in hist])
            v["score"] = (v["pv"] + v["ps"]) / 2
            if z == "nord":     # hændelser erstatter konfliktandelen, som er ustabil i en zone med få artikler
                v["pi"] = pct(v["ivol"], [h["z"][z]["ivol"] for h in hist])
                v["score"] = (v["pv"] + v["pi"]) / 2
        mean = lambda k: sum(h["aggr"][k] for h in hist) / len(hist)
        g = row["aggr"]
        g.update(norm=mean("share"), du=100 * (g["uvol"] / mean("uvol") - 1), de=100 * (g["evol"] / mean("evol") - 1))
        row["media"]["score"] = pct(row["media"]["share"], [h["media"]["share"] for h in hist])
        row["score"] = sum(WEIGHTS[z] * row["z"][z]["score"] for z in ZONES) / sum(WEIGHTS.values())
    return rows
