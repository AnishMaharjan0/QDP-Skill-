"""Offline end-to-end: variants -> volumes -> discovery -> cached SERPs -> build outputs. No network:
every SERP is pre-filled in serp_cache.json and no page has a URL, so nothing is fetched."""
import csv
import json
import pathlib
import shutil
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import mqa  # noqa: E402
import mqa_build  # noqa: E402


def dedicated(kw):
    return {"provider": "serper", "location": "x", "retrieved_at": "2026-12-01",
            "results": [{"pos": i, "title": f"AC Repair Spring OH {i}", "link": f"https://d{i}.test/ac-repair-spring/"}
                        for i in range(1, 11)]}


def hubs(kw):
    return {"provider": "serper", "location": "x", "retrieved_at": "2026-12-01",
            "results": [{"pos": i, "title": f"HVAC Restaurants {i}", "link": f"https://h{i}.test/"} for i in range(1, 11)]}


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.work = pathlib.Path(tempfile.mkdtemp())
        c = json.load(open(HERE / "fixture_config.json", encoding="utf-8"))
        for p in c["pages"]:
            p["url"] = ""
        c["chunks"] = 1
        c["serp_providers"] = []  # a missing SERP must fail the test, never call a provider
        json.dump(c, open(self.work / "config.json", "w", encoding="utf-8"))

    def tearDown(self):
        shutil.rmtree(self.work)

    def run_build(self, site_urls, serps):
        mqa.cmd_variants(self.work)
        vols = {"hvac lakeview": (720, 1778), "hvac lakeview oh": (390, 2462), "hvac repair lakeview": (390, 2546),
                "ac repair lakeview": (590, 2546), "lakeview ac repair": (260, 2577),
                "ac repair spring": (90, 1500), "air conditioning repair spring": (30, ""),
                "hvac repair for restaurants": (50, 900)}
        with open(self.work / "ahrefs_vol_chunk1.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["keyword", "volume", "cpc_cents"])
            w.writerows([k, v, c] for k, (v, c) in vols.items())
        with open(self.work / "ahrefs_discovery.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["seed", "keyword", "volume", "cpc_cents"])
            w.writerows([["lakeview", "heating and cooling lakeview", 720, 2462],
                         ["lakeview", "hvac jobs lakeview", 90, 100],
                         ["spring", "heat pump installers spring", 40, 1200]])
        self.assertTrue(mqa.cmd_verify(self.work))
        (self.work / "urls.csv").write_text("url\n" + "\n".join("https://example-air.test" + u for u in site_urls),
                                            encoding="utf-8")
        mqa_build.make_inventory(mqa_build.core.load_config(self.work), self.work, self.work / "urls.csv")
        json.dump(serps, open(self.work / "serp_cache.json", "w", encoding="utf-8"))
        return mqa_build.build(self.work)

    def test_audit_existing_pages(self):
        """Pages the input never mentioned are found in the URL list and audited with the QDP arbiter."""
        own = dedicated("")
        own["results"][1] = {"pos": 2, "title": "AC Repair Spring OH", "link": "https://example-air.test/ac-repair-spring/"}
        decs = self.run_build(["/air-conditioning/", "/ac-repair-spring/", "/blog/ac-repair-spring-tips/"],
                              {"ac repair spring": own, "air conditioning repair spring": dedicated(""),
                               "heat pump installers spring": hubs(""), "hvac repair for restaurants": hubs(""),
                               "ac repair lakeview": hubs(""), "lakeview ac repair": hubs("")})
        by = {(d["axis_page"], d["service_page"]): d for d in decs}
        spring = by[("Spring", "Air Conditioning")]
        self.assertEqual((spring["verdict"], spring["own_rank"]), (mqa_build.KEEP, "#2"))
        self.assertEqual(spring["existing"], "https://example-air.test/ac-repair-spring/")
        main = by[("Lakeview", "Air Conditioning")]  # the service page itself, ruled on its own SERPs
        self.assertEqual((main["mode"], main["verdict"]), ("Audit (page exists)", mqa_build.MERGE))
        self.assertIn("Homepage", main["action"])
        self.assertEqual(by[("Spring", "Heat Pump")]["mode"], "New page?")

    def test_build(self):
        self.run_build([], {"ac repair spring": dedicated(""), "air conditioning repair spring": dedicated(""),
                            "heat pump installers spring": hubs(""), "hvac repair for restaurants": hubs("")})

        with open(self.work / "money-qdp-keywords.csv", encoding="utf-8") as f:
            lines = list(csv.reader(f))
        self.assertEqual(lines[0], mqa_build.KW_HEAD)
        self.assertEqual(lines[1][:5], ["Homepage", "hvac repair lakeview", "390", "25.46", "Major"])
        by_kw = {l[1]: l for l in lines[1:] if l[1]}
        self.assertEqual(by_kw["heating and cooling lakeview"][4], "Secondary")
        self.assertEqual(by_kw["hvac lakeview"][4], "Secondary")
        self.assertEqual(by_kw["lakeview ac repair"][4], "Major")
        self.assertNotIn("hvac jobs lakeview", by_kw)
        self.assertEqual(by_kw["ac repair spring"][7], mqa_build.BUILD)  # Spring page, expansion decision
        self.assertTrue((self.work / "money-qdp.xlsx").exists())


if __name__ == "__main__":
    unittest.main()
