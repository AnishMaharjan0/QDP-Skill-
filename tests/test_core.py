"""Offline checks of the pure logic. Run: python3 -m unittest discover -s tests (from the skill folder)."""
import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import mqa_core as core  # noqa: E402


def cfg():
    with open(HERE / "fixture_config.json", encoding="utf-8") as f:
        return core.compile_config(json.load(f))


def kw(keyword, sv, cpc):
    return {"keyword": keyword, "sv": sv, "cpc": cpc}


class Generation(unittest.TestCase):
    def test_variants_cover_every_axis(self):
        kws = {r["keyword"]: r for r in core.variants(cfg())}
        self.assertIn("ac repair lakeview", kws)
        self.assertIn("lakeview hvac", kws)
        self.assertIn("hvac company lakeview oh", kws)
        self.assertEqual(kws["ac repair spring"]["axis"], "area")
        self.assertIn("hvac repair for restaurants", kws)
        self.assertIn("restaurant hvac lakeview", kws)
        self.assertEqual(len(kws), len(core.variants(cfg())))  # deduped


class Detection(unittest.TestCase):
    def test_city_named_like_an_entity_word(self):
        c = cfg()
        self.assertEqual(core.find_page(c, "spring tune up spring")[0], "Seasonal Tune Up")
        self.assertEqual(core.find_axis(c, "spring tune up spring"), ("area", "Spring"))
        self.assertEqual(core.find_axis(c, "spring tune up lakeview"), ("main", "Lakeview"))

    def test_longest_city_form_wins(self):
        self.assertEqual(core.find_axis(cfg(), "hvac north lakeview"), ("area", "North Lakeview"))

    def test_longest_entity_wins_and_ambiguity_is_noted(self):
        m = core.map_keyword(cfg(), "ductless mini split heat pump lakeview")
        self.assertEqual(m["service_page"], "Mini Split")
        self.assertIn("Heat Pump", m["note"])

    def test_plural_entity_forms_match(self):
        self.assertEqual(core.find_page(cfg(), "heat pumps lakeview")[0], "Heat Pump")

    def test_exclusions(self):
        c = cfg()
        self.assertEqual(core.map_keyword(c, "hvac jobs lakeview")["excluded"], "job search")
        self.assertEqual(core.map_keyword(c, "hvac repair lakeview texas")["excluded"], "names another state")
        self.assertEqual(core.map_keyword(c, "roof repair lakeview")["excluded"], "no service term")
        self.assertEqual(core.map_keyword(c, "hvac repair")["excluded"], "no location / industry in keyword")
        self.assertEqual(core.map_keyword(c, "hvac for restaurants")["axis"], "industry")

    def test_target_page(self):
        self.assertEqual(core.target_page(cfg(), "Air Conditioning", "main", "Lakeview"), "Air Conditioning")
        self.assertEqual(core.target_page(cfg(), "Air Conditioning", "area", "Spring"), "Spring")


class Contexts(unittest.TestCase):
    def test_location_forms_order_and_stopwords_collapse(self):
        c = cfg()
        keys = {core.context_key(c, k)[0] for k in
                ("hvac lakeview oh", "lakeview hvac", "hvac in lakeview", "hvac lakeview ohio", "hvac lakeview 43001")}
        self.assertEqual(keys, {"hvac"})

    def test_synonym_joins_context_and_is_flagged(self):
        self.assertEqual(core.context_key(cfg(), "heating and cooling lakeview"), ("hvac", True))

    def test_plural_abbreviation_and_lemma(self):
        c = cfg()
        self.assertEqual(core.context_key(c, "hvac companies lakeview")[0], core.context_key(c, "lakeview hvac company")[0])
        self.assertEqual(core.context_key(c, "ac repair lakeview")[0], core.context_key(c, "air conditioning repairs lakeview")[0])
        self.assertEqual(core.context_key(c, "ac servicing")[0], core.context_key(c, "ac service")[0])

    def test_industry_forms_removed(self):
        c = cfg()
        self.assertEqual(core.context_key(c, "hvac for restaurants")[0], core.context_key(c, "restaurant hvac lakeview")[0])

    def test_zero_width_characters_stripped(self):
        self.assertEqual(core.clean("hvac maintenance lakeview oh​"), "hvac maintenance lakeview oh")


class Roles(unittest.TestCase):
    """The strategist's rule, as confirmed: per context the highest-CPC version with SV > 0 is the major;
    equal CPC -> higher SV; synonyms and 0-SV versions are never the major."""

    def roles(self, rows):
        return {r["keyword"]: r for r in core.assign_roles(cfg(), rows)}

    def test_lower_cpc_is_secondary(self):
        r = self.roles([kw("hvac repair lakeview", 390, 25.46), kw("hvac repair lakeview oh", 210, 22.79)])
        self.assertEqual(r["hvac repair lakeview"]["role"], "Major")
        self.assertEqual(r["hvac repair lakeview oh"]["role"], "Secondary")

    def test_equal_cpc_goes_to_higher_sv(self):
        r = self.roles([kw("hvac companies lakeview oh", 170, 19.75), kw("lakeview hvac company", 110, 19.75)])
        self.assertEqual(r["hvac companies lakeview oh"]["role"], "Major")
        self.assertEqual(r["lakeview hvac company"]["role"], "Secondary")

    def test_zero_sv_high_cpc_is_not_major(self):
        r = self.roles([kw("lakeview hvac installation", 0, 13.76), kw("hvac installation lakeview", 140, 0)])
        self.assertEqual(r["hvac installation lakeview"]["role"], "Major")
        self.assertEqual(r["lakeview hvac installation"]["role"], "Secondary")
        self.assertIn("chosen by SV", r["hvac installation lakeview"]["note"])

    def test_synonym_never_major_even_with_more_sv(self):
        r = self.roles([kw("hvac lakeview oh", 390, 24.62), kw("heating and cooling lakeview", 720, 24.62),
                        kw("hvac lakeview ohio", 20, 20.37), kw("hvac lakeview", 720, 17.78)])
        self.assertEqual(r["hvac lakeview oh"]["role"], "Major")
        for k in ("heating and cooling lakeview", "hvac lakeview ohio", "hvac lakeview"):
            self.assertEqual(r[k]["role"], "Secondary", k)
        self.assertIn("synonym", r["heating and cooling lakeview"]["note"])

    def test_page_order_and_placement(self):
        out = core.assign_roles(cfg(), [kw("hvac repair lakeview", 390, 25.46), kw("hvac services lakeview", 70, 30.62),
                                         kw("hvac repair lakeview oh", 210, 22.79), kw("hvac maintenance lakeview", 70, 0)])
        self.assertEqual([r["keyword"] for r in out],
                         ["hvac services lakeview", "hvac repair lakeview", "hvac maintenance lakeview", "hvac repair lakeview oh"])
        self.assertEqual(out[0]["placement"], core.PLACE_H1)
        self.assertEqual(out[1]["placement"], core.PLACE_MAJOR)
        self.assertEqual(out[-1]["placement"], core.PLACE_SECONDARY)

    def test_context_with_no_volume_has_no_major(self):
        r = self.roles([kw("ac tune up lakeview", 0, 0)])
        self.assertEqual(r["ac tune up lakeview"]["role"], "Secondary")
        self.assertIn("no major", r["ac tune up lakeview"]["note"])


class SerpClasses(unittest.TestCase):
    def rc(self, title, link, page="Air Conditioning", item="Spring"):
        return core.result_class(cfg(), page, item, {"title": title, "link": link})

    def test_classes(self):
        self.assertEqual(self.rc("AC Repair in Spring, OH", "https://a1.test/a"), "DEDICATED_EXACT")
        self.assertEqual(self.rc("AC Repair North Lakeview", "https://a1.test/b"), "DEDICATED_NARROW")
        self.assertEqual(self.rc("Air Conditioning Services", "https://a1.test/air-conditioning/"), "HYBRID_SECTION")
        self.assertEqual(self.rc("HVAC Spring", "https://y.test/spring/hvac/"), "PARENT_HUB")
        self.assertEqual(self.rc("HVAC Spring - AC Repair", "https://y.test/spring/hvac/"), "PARENT_HUB")
        self.assertEqual(self.rc("Best AC Repair in Spring", "https://www.yelp.com/biz/x"), "MARKETPLACE")
        self.assertEqual(self.rc("ac spring", "https://www.facebook.com/x"), "SOCIAL")
        self.assertEqual(self.rc("ac spring", "https://spam.vercel.app/"), "OFF_TOPIC")

    def test_domains_match_whole_labels(self):
        self.assertEqual(self.rc("AC Repair Spring", "https://www.springplumbing.com/ac/"), "DEDICATED_EXACT")  # not bing
        self.assertEqual(self.rc("AC Repair Spring", "https://www.bestfix.com/"), "DEDICATED_EXACT")  # not x.com
        self.assertEqual(self.rc("AC Repair Spring", "https://x.com/post"), "SOCIAL")

    def test_own_domain_roles(self):
        c = cfg()
        rows = core.qdp_rows(c, "Air Conditioning", "Spring",
                             [{"pos": 1, "title": "Spring HVAC", "link": "https://example-air.test/areas/spring/"},
                              {"pos": 2, "title": "AC Repair Spring", "link": "https://example-air.test/ac-repair-spring/"}],
                             parent_urls=["https://example-air.test/areas/spring/"])
        self.assertEqual([r["own_role"] for r in rows], ["PARENT", "CHILD"])

    def test_known_child_and_home_parent_match_exactly(self):
        c = cfg()
        org = [{"pos": 1, "title": "Example Air", "link": "https://www.example-air.test/"},
               {"pos": 2, "title": "Cooling", "link": "https://example-air.test/air-conditioning/?utm=x"},
               {"pos": 3, "title": "AC", "link": "https://notexample-air.test/air-conditioning/"}]
        rows = core.qdp_rows(c, "Air Conditioning", "Lakeview", org, parent_urls=["https://example-air.test/"],
                             child_urls=["https://example-air.test/air-conditioning/"])
        self.assertEqual([(r["is_own_domain"], r["own_role"]) for r in rows],
                         [(True, "PARENT"), (True, "CHILD"), (False, "")])


class Inventory(unittest.TestCase):
    def kind(self, path):
        r = core.classify_url(cfg(), "https://example-air.test" + path)
        return r["kind"], r["service_page"], r["axis_item"]

    def test_norm_url(self):
        self.assertEqual(core.norm_url("HTTPS://www.Example-Air.test/a/b/?q=1#x"), "example-air.test/a/b")

    def test_classify(self):
        self.assertEqual(self.kind("/ac-repair-spring-oh/"), ("child", "Air Conditioning", "Spring"))
        self.assertEqual(self.kind("/areas/spring/"), ("hub", "", "Spring"))
        self.assertEqual(self.kind("/hvac-for-restaurants/"), ("hub", "", "Restaurants"))
        self.assertEqual(self.kind("/air-conditioning/"), ("service", "Air Conditioning", "Lakeview"))
        self.assertEqual(self.kind("/spring-tune-up/"), ("service", "Seasonal Tune Up", "Lakeview"))  # not the town
        self.assertEqual(self.kind("/blog/ac-repair-spring/")[0], "skipped")
        self.assertEqual(self.kind("/about-us/")[0], "other")

    def test_out_of_state(self):
        c = cfg()
        self.assertTrue(core.out_of_state(c, "Spring", [{"title": "AC Repair Spring, TX", "link": "https://a.test"}] * 10))
        self.assertFalse(core.out_of_state(c, "Spring", [{"title": "AC Repair Spring OH", "link": "https://a.test"}] * 10))


class NicheFree(unittest.TestCase):
    """The scripts hold method only: no client, city, trade or competitor names (lessons 2026-10-07, 2026-10-13)."""

    BANNED = ["pittsburgh", "koirala", "copperhead", "amr garage", "houston", "boca", "palm beach",
              "plumb", "hvac", "garage door", "roof", "air condition", "furnace", "lakeview"]

    def test_scripts_contain_no_job_specifics(self):
        for f in (HERE.parent / "scripts").glob("*.py"):
            text = f.read_text(encoding="utf-8").lower()
            hits = [w for w in self.BANNED if w in text]
            self.assertFalse(hits, f"{f.name} mentions {hits}")


if __name__ == "__main__":
    unittest.main()
