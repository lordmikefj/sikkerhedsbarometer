"""Efterprøver indekset mod kendte hændelser.

De tre første blev valgt før den oprindelige metode blev testet. De fire sidste blev låst, før
Østersøzonens hændelsesmål blev beregnet, og er ikke brugt til at tilpasse det.

For hver hændelse: den højeste zonescore fra startdagen til 7 dage efter slutdagen.
Grundraten viser, hvor ofte et tilfældigt vindue af samme længde også når tærsklen.
"""
import datetime as dt
from .index import load_daily, series, ZONES

TERSKEL = 85
CASES = [
    ("dk", "2026-01-06", "2026-01-21", "Grønlandskrisen: USA truer med magtanvendelse og told"),
    ("nord", "2026-03-23", "2026-03-29", "Droner over Litauen, Estland, Letland og Finland"),
    ("nord", "2026-11-20", "2026-11-23", "Nedstyrtede missiler/drone i Polen, NATO-møde"),
    ("nord", "2026-02-25", "2026-02-25", "Formodet russisk drone jammet over Øresund"),
    ("nord", "2026-05-03", "2026-05-07", "Droner over Finland og Letland"),
    ("nord", "2026-07-30", "2026-07-30", "Russisk Kh-101-missil styrter ned i Polen"),
    ("nord", "2026-11-11", "2026-11-11", "Luftalarm i Baltikum under angreb på Ust-Luga"),
]


def run(rows):
    by = {r["day"]: r for r in rows if r["score"] is not None}
    keys, out = sorted(by), []
    for z, a, b, name in CASES:
        end = (dt.date.fromisoformat(b) + dt.timedelta(days=7)).isoformat()
        win = [k for k in keys if a <= k <= end]
        if not win:
            out.append(dict(zone=z, start=a, end=b, name=name, peak=None))
            continue
        peak = max(win, key=lambda k: by[k]["z"][z]["score"])
        L, sc = len(win), [by[k]["z"][z]["score"] for k in keys]
        hits = [max(sc[i:i + L]) >= TERSKEL for i in range(len(sc) - L + 1)]
        out.append(dict(zone=z, start=a, end=b, name=name, peak=round(by[peak]["z"][z]["score"]), peak_day=peak,
                        hit=by[peak]["z"][z]["score"] >= TERSKEL, base=round(100 * sum(hits) / len(hits)), window=L))
    return out


if __name__ == "__main__":
    rows = series(load_daily())
    for c in run(rows):
        print(c)
    ok = [r for r in rows if r["score"] is not None]
    for z in ZONES:
        s = [r["z"][z]["score"] for r in ok]
        print(z, "dage >= 85:", f"{100 * sum(x >= 85 for x in s) / len(s):.0f} %", "af", len(s))
