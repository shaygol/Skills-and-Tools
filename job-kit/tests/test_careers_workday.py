"""fetch_careers.py on Workday and Oracle careers sites, with get/post_json patched (no network)."""
import json, os, shutil, tempfile, unittest

import helpers as h

H = "nv.wd5"
def wd_list(offset):
    jobs = [{"title": f"Senior Engineer {i}", "externalPath": f"/job/Israel/Senior-Engineer-{i}_JR{i}", "locationsText": "2 Locations",
             "bulletFields": [f"JR{i}"]} for i in range(1, 4)]
    return {"total": 3 if offset == 0 else 0, "jobPostings": jobs[offset:offset + 20] or jobs,  # past the end repeats page 1
            "facets": [{"facetParameter": "locationMainGroup", "values": [{"facetParameter": "locations", "values": [
                {"id": "aaa", "descriptor": "Haifa", "count": 2}, {"id": "bbb", "descriptor": "Jerusalem", "count": 1}]}]}]}

class WorkdayOracleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jobkit-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.fc = h.load("fetch_careers")
        self.posts, self.gets = [], []
        self.fc.post_json = self.fake_post
        self.fc.get = self.fake_get
        self.cfg = os.path.join(self.tmp, "c.md")
        open(self.cfg, "w").write("city: Haifa\ncareers_keywords: [engineer]\ncompanies:\n"
            "  - name: Nv\n    ats: workday\n    id: nv.wd5\n    token: Site\n    facet: locations=aaa|bbb\n"
            "  - name: Dl\n    ats: oracle\n    id: jobs.dl.com\n    token: CX_1\n    facet: 300\n")

    def fake_post(self, url, body, timeout=30):
        self.posts.append((url, body))
        return json.dumps(wd_list(body["offset"]))

    def fake_get(self, url, timeout=30):
        self.gets.append(url)
        if "/wday/cxs/nv/Site/job/" in url:
            n = url.rsplit("JR", 1)[1]
            info = {"id": n, "title": "x", "jobDescription": "<p>Write C++ for <b>kernels</b></p>", "location": "Haifa",
                    "startDate": "2026-11-01", "externalUrl": "https://nv.wd5.myworkdayjobs.com/Site/job/x", "remoteType": "Hybrid",
                    "jobRequisitionLocation": {"country": {"alpha2Code": "IE" if n == "3" else "IL"}}}
            return json.dumps({"jobPostingInfo": info})
        if "recruitingCEJobRequisitions?" in url:
            off = int(url.split("offset=")[1].split(",")[0])
            return json.dumps({"items": [{"TotalJobsCount": 2, "requisitionList": [] if off else [
                {"Id": "296149", "Title": "Software Principal Engineer", "PrimaryLocation": "Petah Tikva", "PrimaryLocationCountry": "IL",
                 "PostedDate": "2026-10-06", "WorkplaceType": "On-site"},
                {"Id": "R1", "Title": "Sales Manager", "PrimaryLocation": "Herzliya", "PrimaryLocationCountry": "IL", "PostedDate": "2026-10-07"}]}]})
        if "recruitingCEJobRequisitionDetails" in url:
            return json.dumps({"items": [{"ExternalDescriptionStr": "<p>Build things in C</p>", "ExternalQualificationsStr": "<ul><li>BSc</li></ul>"}]})
        raise OSError("unexpected " + url)

    def test_both(self):
        out = os.path.join(self.tmp, "p")
        code, so, err = h.run_main(self.fc, ["--config", self.cfg, "--out", out])
        self.assertEqual(code, 0, err)
        pi = h.load("postings_io")
        got = {r["id"]: r for r in pi.load(out)}
        self.assertEqual(sorted(got), ["or-296149", "wd-JR1", "wd-JR2"])  # JR3 is in Ireland, R1 fails the title keyword
        w = got["wd-JR1"]
        self.assertEqual((w["company"], w["mode"], w["posted"]), ("Nv", "Hybrid", "2026-11-01"))
        self.assertIn("Haifa, Israel", w["location"]); self.assertIn("C++ for", w["body"]); self.assertEqual(w["source"], "workday careers page")
        o = got["or-296149"]
        self.assertEqual((o["mode"], o["location"], o["posted"]), ("Onsite", "Petah Tikva, Israel", "2026-10-06"))
        self.assertIn("Build things in C", o["body"]); self.assertIn("/sites/careers/job/296149", o["link"])
        self.assertEqual(self.posts[0][1]["appliedFacets"], {"locations": ["aaa", "bbb"]})
        self.assertEqual(self.posts[0][1]["limit"], 20)
        self.assertEqual(len(self.posts), 1, "stops at the total instead of paging past the end")
        n = len(self.gets)
        code, so, _ = h.run_main(self.fc, ["--config", self.cfg, "--out", out])
        self.assertIn("total new postings: 0", so)
        again = [u for u in self.gets[n:] if "Details" in u or "/job/" in u]
        self.assertEqual(len(again), 1, "a rerun fetches only the posting that was not saved (Ireland), not the saved ones")
        self.assertIn("JR3", again[0])

    def test_no_facet_reads_multi_location_postings_and_finds_isr_locations(self):
        open(self.cfg, "w").write("city: Haifa\ncareers_keywords: [engineer]\ncompanies:\n"
                                  "  - name: Nv\n    ats: workday\n    id: nv.wd5\n    token: Site\n")
        def isr_only(url, body, timeout=30):
            self.posts.append((url, body))
            if body["searchText"] == "Israel":
                return json.dumps({"total": 0, "jobPostings": []})
            d = wd_list(body["offset"])
            d["facets"][0]["values"][0]["values"].append({"id": "isr", "descriptor": "ISR-Tel Aviv", "count": 3})
            return json.dumps(d)
        self.fc.post_json = isr_only
        out = os.path.join(self.tmp, "p")
        code, so, err = h.run_main(self.fc, ["--config", self.cfg, "--out", out])
        self.assertEqual(code, 0, err)
        self.assertEqual(self.posts[-1][1]["appliedFacets"], {"locations": ["isr"]})
        self.assertEqual(sorted(r["id"] for r in h.load("postings_io").load(out)), ["wd-JR1", "wd-JR2"])

    def test_detect_workday_lists_location_facets(self):
        code, out, err = h.run_main(self.fc, ["--detect", "https://nv.wd5.myworkdayjobs.com/en-US/Site"])
        self.assertEqual(code, 0, err)
        self.assertIn("ats: workday", out); self.assertIn("id: nv.wd5", out); self.assertIn("token: Site", out)
        self.assertIn("locations=aaa   Haifa (2)", out)

    def test_blocked_keeps_what_was_read(self):
        base = self.fake_get
        def flaky(url, timeout=30):
            if "JR2" in url:
                raise OSError("blocked by the site's bot protection (HTTP 429); run again later")
            return base(url)
        self.fc.get = flaky
        out = os.path.join(self.tmp, "p")
        code, so, _ = h.run_main(self.fc, ["--config", self.cfg, "--company", "nv", "--out", out])
        self.assertIn("stopped:", so)
        self.assertEqual([r["id"] for r in h.load("postings_io").load(out)], ["wd-JR1"])

if __name__ == "__main__":
    unittest.main()
