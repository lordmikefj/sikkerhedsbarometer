import unittest
from barometer.index import MIN_BASE, SMOOTH, ZONES, incident, pct, series, slug, zones
from barometer.headlines import TOPIC


def ev(**k):
    return dict(dict(a1="", a2="", a1t="", a2t="", geo="", code="130"), **k)


class T(unittest.TestCase):
    def test_zoner(self):
        self.assertEqual(zones(ev(a1="RUS", a2="UKR", geo="UP")), ["ukr"])
        self.assertIn("dk", zones(ev(a1="USA", a2="GRL", geo="GL")))
        self.assertIn("nord", zones(ev(a1="RUS", a2="EST", geo="EN")))

    def test_kriminalitet_og_fejlkodning_sies_fra(self):
        self.assertEqual(zones(ev(a1="DNK", a2="RUS", geo="DA", code="173")), [])
        self.assertEqual(zones(ev(a1="DNK", a2="USA", geo="US", code="172")), [])
        self.assertEqual(zones(ev(a1="RUS", a2="DNK", a2t="COP", geo="DA")), [])

    def test_haendelser_uden_modpart_fanges(self):
        self.assertTrue(incident(dict(geo="LH", url="https://x.lt/drone-crash-near-border")))
        self.assertFalse(incident(dict(geo="US", url="https://x.com/drone-crash-near-border")))
        self.assertFalse(incident(dict(geo="DA", url="https://x.dk/dronning-margrethe")))
        self.assertFalse(incident(dict(geo="SW", url="https://x.se/drottningen-besoker-lund")))
        self.assertFalse(incident(dict(geo="NO", url="https://x.no/dronningen-besoker-oslo")))

    def test_percentil(self):
        self.assertEqual(pct(5, [5, 5, 5]), 50)
        self.assertEqual(pct(9, [1, 2, 3]), 100)

    def test_slug_samler_kopier(self):
        self.assertEqual(slug("https://a.com/x/en-lang-artikel-om-forsvaret"), slug("https://b.dk/en-lang-artikel-om-forsvaret"))

    def test_emnefilter(self):
        self.assertIsNone(TOPIC.search("Cuba er ikke nogen trussel"))
        self.assertTrue(TOPIC.search("Russia warns Nato"))

    def test_stigning_giver_hoej_score_og_kun_bagudrettet(self):
        n = SMOOTH + MIN_BASE + 20
        day = lambda i, c: dict(day=str(i), complete=True, total=1000, dk=dict(all=10, sec=1),
                                zones={z: dict(conf=c, all=100, inc=c) for z in ZONES})
        flat = [day(i, 10 + i % 3) for i in range(n)]
        spike = flat[:-3] + [day(i, 80) for i in range(n - 3, n)]
        a, b = series(flat), series(spike)
        self.assertEqual(b[-1]["score"], 100)
        self.assertEqual(a[-4]["score"], b[-4]["score"])   # fremtiden må ikke ændre fortiden


if __name__ == "__main__":
    unittest.main()
