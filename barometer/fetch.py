"""Henter GDELT 2.0-hændelser (engelsk + oversat feed) og gemmer et filtreret udtræk pr. døgn.

Kun standardbiblioteket. Kilden er GDELT's officielle bucket; hver fil dækker 15 minutter.
"""
import argparse, csv, datetime as dt, gzip, io, json, time, urllib.error, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

BASE = "https://storage.googleapis.com/data.gdeltproject.org/gdeltv2"
DATA = Path(__file__).resolve().parent.parent / "data"
EVENTS = DATA / "events"
DAILY = DATA / "daily"      # små døgnsammendrag, som gemmes i git

# FIPS-landekoder (sted) og CAMEO/ISO3-koder (aktør) for interesseområdet
GEO = {"DA", "GL", "FO", "IC", "NO", "SW", "FI", "EN", "LG", "LH", "PL", "GM", "RS", "UP", "BO"}
ACT = {"DNK", "GRL", "FRO", "ISL", "NOR", "SWE", "FIN", "EST", "LVA", "LTU", "POL", "DEU", "RUS", "UKR", "BLR"}
# Kolonner i GDELT 2.0 export
C = dict(id=0, a1=7, a1t=12, a2=17, a2t=22, root=28, code=26, quad=29, gold=30, mentions=31,
         sources=32, tone=34, place=52, geo=53, added=59, url=60)
FIELDS = ["feed"] + list(C) + ["domain"]


def domain(url):
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def get(url, tries=4):
    """Returnerer bytes, eller None hvis filen ikke findes hos GDELT (huller forekommer)."""
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if i == tries - 1:
                raise
        except OSError:
            if i == tries - 1:
                raise
        time.sleep(2 ** i)


def parse(blob, feed):
    z = zipfile.ZipFile(io.BytesIO(blob))
    total, keep = 0, []
    for line in z.read(z.namelist()[0]).decode("utf-8", "replace").split("\n"):
        r = line.split("\t")
        if len(r) != 61:
            continue
        total += 1
        dom = domain(r[60])
        if r[53] in GEO or r[7] in ACT or r[17] in ACT or dom.endswith(".dk"):
            keep.append([feed] + [r[i] for i in C.values()] + [dom])
    return total, keep


def fetch_day(day, pool, until=None):
    """Henter et døgn. Skriver kun til disk, når hele døgnet er behandlet."""
    slots = [dt.datetime.combine(day, dt.time()) + dt.timedelta(minutes=15 * i) for i in range(96)]
    if until:
        slots = [s for s in slots if s <= until]
    jobs = [(s, f) for s in slots for f in ("en", "tr")]

    def one(job):
        s, feed = job
        mid = "translation." if feed == "tr" else ""
        blob = get(f"{BASE}/{s:%Y%m%d%H%M%S}.{mid}export.CSV.zip")
        if blob is None:
            return feed, None
        try:
            return feed, parse(blob, feed)
        except zipfile.BadZipFile:
            return feed, None

    totals, files, rows = {"en": 0, "tr": 0}, {"en": 0, "tr": 0}, []
    for feed, res in pool.map(one, jobs):
        if res:
            files[feed] += 1
            totals[feed] += res[0]
            rows += res[1]
    EVENTS.mkdir(parents=True, exist_ok=True)
    tmp = EVENTS / f"{day:%Y%m%d}.tmp"
    with gzip.open(tmp, "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(FIELDS)
        w.writerows(rows)
    tmp.replace(EVENTS / f"{day:%Y%m%d}.tsv.gz")
    # Mangler der mange filer hos GDELT, prøves døgnet igen de følgende dage
    old = (dt.datetime.now(dt.timezone.utc).date() - day).days > 3
    whole = len(slots) == 96 and (min(files.values()) >= 90 or old)
    meta = dict(day=f"{day:%Y-%m-%d}", totals=totals, files=files, kept=len(rows), complete=whole)
    (EVENTS / f"{day:%Y%m%d}.json").write_text(json.dumps(meta))
    return meta


def update(days=150, workers=32, skip=0):
    """Henter manglende og ufuldstændige døgn, nyeste først."""
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - dt.timedelta(minutes=30)
    with ThreadPoolExecutor(workers) as pool:
        for i in range(skip, days + 1):
            day = now.date() - dt.timedelta(days=i)
            name = f"{day:%Y%m%d}.json"
            if any(m.exists() and json.loads(m.read_text())["complete"] for m in (EVENTS / name, DAILY / name)):
                continue
            print(fetch_day(day, pool, now if i == 0 else None), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--days", type=int, default=150)
    p.add_argument("--workers", type=int, default=32)
    p.add_argument("--skip", type=int, default=0, help="spring de nyeste N døgn over (til parallel hentning)")
    a = p.parse_args()
    update(a.days, a.workers, a.skip)
