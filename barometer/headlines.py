"""Finder rigtige overskrifter (GDELT GKG) til de artikler, der driver hver zone."""
import html, io, json, re, zipfile
from concurrent.futures import ThreadPoolExecutor
from .fetch import BASE, DATA, get
from .index import ZONES, known

CACHE = DATA / "titles.json"
# Historielisten viser kun sprog, en dansk læser kan følge, og overskrifter med sikkerhedspolitisk indhold.
SKIP = {"lrt.lt", "lsm.lv", "hs.fi", "yle.fi", "pravda.com.ua", "dw.com", "spiegel.de", "tagesschau.de", "faz.net", "lemonde.fr", "err.ee"}
TOPIC = re.compile(r"\bnato\b|\bruss|rusland|putin|kreml|moscow|moskva|ukrain|kyiv|kiev|zelensk|crimea|krim|greenland|grønland|"
                   r"arctic|arktis|baltic|østersø|kaliningrad|belarus|hviderus|militar|militær|army|navy|defen[cs]e|forsvar|"
                   r"troop|soldat|missile?|drone|sabotage|hybrid|cyber|spion|\bspy|intelligence agenc|efterretning|nuclear|atomv|"
                   r"airspace|luftrum|border|grænse|ceasefire|våbenhvile|fsb|gru\b|weapon|våben|\bwar\b|\bkrig", re.I)
TITLE = re.compile(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>")


def _scan(job):
    (added, feed), urls = job
    blob = get(f"{BASE}/{added}.{'translation.' if feed == 'tr' else ''}gkg.csv.zip")
    found = {}
    if blob:
        z = zipfile.ZipFile(io.BytesIO(blob))
        for line in z.read(z.namelist()[0]).decode("utf-8", "replace").split("\n"):
            r = line.split("\t")
            if len(r) > 26 and r[4] in urls:
                m = TITLE.search(r[26])
                if m:
                    found[r[4]] = " ".join(html.unescape(m[1]).split())
    return found


def stories(days, per_zone=8, back=7):
    """Op til per_zone historier pr. zone fra de seneste døgn, højst to pr. medie og én zone pr. artikel."""
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    cand, seen = {}, set()
    for z in ZONES:
        pool = [dict(t, day=d["day"]) for d in days[-back:] for t in d["zones"][z]["top"]]
        pool.sort(key=lambda t: (not known(t["domain"]), -t["n"], -t["mentions"]))
        cand[z], per = [], {}
        for t in pool:
            if t["feed"] == "tr" and not t["domain"].endswith((".dk", ".no", ".se", ".ag")):
                continue
            if not TOPIC.search(re.sub(r'[-_/]', ' ', t["url"].split('/', 3)[-1])):
                continue
            if t["domain"] in SKIP or not known(t["domain"]) or t["url"] in seen or per.get(t["domain"], 0) >= 4:
                continue
            seen.add(t["url"]); per[t["domain"]] = per.get(t["domain"], 0) + 1
            cand[z].append(t)
            if len(cand[z]) == per_zone * 2:   # overskud, da nogle sorteres fra på overskriften
                break
    jobs = {}
    for t in (t for c in cand.values() for t in c):
        if t["url"] not in cache:
            jobs.setdefault((t["added"], t["feed"]), set()).add(t["url"])
    with ThreadPoolExecutor(8) as ex:
        for f in ex.map(_scan, jobs.items()):
            cache.update(f)
    used = {t["url"] for c in cand.values() for t in c}
    cache = {u: t for u, t in cache.items() if u in used}
    CACHE.write_text(json.dumps(cache, ensure_ascii=False))
    out = {}
    for z, c in cand.items():
        out[z], per, titles = [], {}, set()
        for t in c:
            title = cache.get(t["url"], "")
            if not TOPIC.search(title) or title in titles or per.get(t["domain"], 0) >= 2:
                continue
            titles.add(title); per[t["domain"]] = per.get(t["domain"], 0) + 1
            out[z].append(dict(url=t["url"], domain=t["domain"], day=t["day"], title=title))
            if len(out[z]) == per_zone:
                break
        out[z].sort(key=lambda t: t["day"], reverse=True)
    return out
