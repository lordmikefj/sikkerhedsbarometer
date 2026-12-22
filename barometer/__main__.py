"""python3 -m barometer  ->  henter nye data og skriver site/index.html"""
import argparse, datetime as dt, json, shutil
from pathlib import Path
from . import backtest, fetch, headlines, index, nato

ROOT = Path(__file__).resolve().parent.parent
MISSING = ["TV 2 Nyheder", "Berlingske", "Altinget", "OLFI", "Weekendavisen"]
NAMES = {"dr.dk": "DR", "bt.dk": "B.T.", "ekstrabladet.dk": "Ekstra Bladet", "jyllands-posten.dk": "Jyllands-Posten",
         "politiken.dk": "Politiken", "information.dk": "Information", "kristeligt-dagblad.dk": "Kristeligt Dagblad",
         "borsen.dk": "Børsen", "cphpost.dk": "Copenhagen Post", "finans.dk": "Finans"}


PWA = """<link rel="manifest" href="manifest.webmanifest"><link rel="apple-touch-icon" href="icon-180.png"><link rel="icon" href="icon-192.png">
<meta name="apple-mobile-web-app-title" content="Barometer"><meta name="theme-color" content="#ffffff" media="(prefers-color-scheme:light)"><meta name="theme-color" content="#141414" media="(prefers-color-scheme:dark)">
<script>if("serviceWorker" in navigator)navigator.serviceWorker.register("sw.js")</script>
"""


def build(web=False, ny=False):
    days = index.load_daily()
    rows = index.series(days)
    ok = [r for r in rows if r["score"] is not None]
    out = {}
    for d in days:
        for k, v in d["dk"]["outlets"].items():
            out[k] = out.get(k, 0) + v
    n = nato.load()
    data = dict(web=web,
        built=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"), days=[r["day"] for r in ok], weights=index.WEIGHTS, zones=index.ZONES,
        score={z: [round(r["z"][z]["score"], 1) for r in ok] for z in index.ZONES},
        n={z: [r["z"][z]["n"] for r in ok] for z in index.ZONES},
        share={z: [round(r["z"][z]["share"], 1) for r in ok] for z in index.ZONES},
        aggr=dict(share=[round(r["aggr"]["share"], 1) for r in ok], norm=round(ok[-1]["aggr"]["norm"], 1),
                  du=round(ok[-1]["aggr"]["du"]), de=round(ok[-1]["aggr"]["de"]), ukr=ok[-1]["aggr"]["ukr"],
                  ude=ok[-1]["aggr"]["ude"], maal=[[index.TARGETS[k], v] for k, v in ok[-1]["aggr"]["maal"].items()]),
        inc=ok[-1]["z"]["nord"]["inc"],
        media=dict(score=round(ok[-1]["media"]["score"]), n=ok[-1]["media"]["n"], all=ok[-1]["media"]["all"]),
        stories=headlines.stories(days), backtest=backtest.run(rows),
        outlets=[[NAMES[k], out.get(k, 0)] for k in sorted(NAMES, key=lambda k: -out.get(k, 0))], missing=MISSING,
        ndays=len(days), events=sum(d["total"] for d in days), nato=n, recs=nato.recommendations(n))
    tpl = (Path(__file__).parent / "template.html").read_text()
    site = ROOT / "site"
    site.mkdir(exist_ok=True)
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    if ny:      # prøveversion af brugerfladen; ændrer ikke site/index.html
        t = (Path(__file__).parent / "template_ny.html").read_text()
        geo = (Path(__file__).parent / "map.json").read_text()
        (site / "ny.html").write_text(t.replace("__DATA__", blob).replace("__MAP__", geo))
    (site / "index.html").write_text(tpl.replace("<!--PWA-->", PWA if web else "").replace("__DATA__", blob))
    if web:
        for f in (Path(__file__).parent / "pwa").iterdir():
            shutil.copy(f, site / f.name)
        index.trim()
    print("Skrev", site / "index.html", f"- data til og med {ok[-1]['day']}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--days", type=int, default=400, help="hvor mange døgns historik der skal være på disken")
    p.add_argument("--no-fetch", action="store_true", help="byg kun siden ud fra data på disken")
    p.add_argument("--web", action="store_true", help="byg som webapp med ikon og offline-visning, og slank historikken")
    p.add_argument("--ny", action="store_true", help="byg også prøveversionen site/ny.html")
    a = p.parse_args()
    if not a.no_fetch:
        fetch.update(a.days)
        try:
            nato.load(refresh=True)
        except Exception as e:          # NATO's side må ikke kunne vælte den daglige opdatering
            print("ADVARSEL: NATO-tal ikke opdateret, bruger de gemte:", e)
    build(a.web, a.ny)
