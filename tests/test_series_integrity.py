import copy
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import review_v2 as v
import series_integrity as si
from test_review_v2 import png

class SeriesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name)
        self.c={"task_id":"series","original_request":"Three independent posters in full article order",
            "count":3,"ordered_source":True,"source_text":"甲乙丙丁戊己",
            "series":{"source_coverage":"full","decode":"optional"},"items":[]}
        self.m={"items":[]}
        for n in range(3):
            ident=str(n+1).zfill(2)
            path=ident+".png"
            p=self.root/path
            p.write_bytes(png(3,4,(n,0,0)))
            self.c["items"].append({"id":ident,"path":path,"kind":"image","ratio":[3,4],
                "source_span":[2*n,2*n+2],"checks":["style_consistency"]})
            self.m["items"].append({"id":ident,"path":path,"sha256":v.digest(p),
                "producer_id":"producer-"+ident,"producer_session":"generate-"+ident,"attempts":1})
        self.relock()

    def relock(self):
        self.lock=v.freeze(self.c)
        self.refresh_all()

    def refresh_all(self):
        p=v.prepare(self.c,self.lock,self.m,self.root)
        self.r={"reviews":[],"series_reviews":[]}
        for packet in p["packets"]:
            for check in packet["checks"]:
                self.r["reviews"].append({"id":packet["id"],"check":check,"observed_path":packet["path"],
                    "contract_sha256":packet["contract_sha256"],"observed_sha256":packet["observed_sha256"],
                    "source_sha256":packet["source_sha256"],"series_sha256":packet["series_sha256"],
                    "reviewer_id":"separate-reviewer","review_session":"separate-session",
                    "method":"opened_actual_artifact","status":"pass","evidence":"Synthetic fixture attestation, not live review."})
        s=p["series_packet"]
        for check in s["checks"]:
            self.r["series_reviews"].append({"check":check,"contract_sha256":s["contract_sha256"],
                "source_sha256":s["source_sha256"],"series_sha256":s["series_sha256"],
                "observed_ids":[i["id"] for i in self.c["items"]],"reviewer_id":"separate-reviewer",
                "review_session":"separate-session","method":"opened_actual_series","status":"pass",
                "evidence":"Synthetic fixture whole-series attestation."})

    def run_review(self):
        return v.review(self.c,self.lock,self.m,self.r,self.root)

    def replace(self,n,data):
        r=self.m["items"][n]
        p=self.root/r["path"]
        p.write_bytes(data)
        r["sha256"]=v.digest(p)

    def series_record(self,check):
        return next(r for r in self.r["series_reviews"] if r["check"]==check)

    def test_full_series_pass(self):
        r=self.run_review()
        self.assertEqual(r["status"],"PASS")
        self.assertEqual(len(r["repair_plan"]["preserve"]),3)
        self.assertTrue(r["series"]["complete"])
        self.assertIn("series_visual_consistency",r["series"]["checks"])

    def test_middle_source_gap_rejected(self):
        self.c["items"][1]["source_span"]=[3,4]
        with self.assertRaisesRegex(ValueError,"coverage gap"):
            v.freeze(self.c)

    def test_ending_source_gap_rejected(self):
        self.c["items"][2]["source_span"]=[4,5]
        with self.assertRaisesRegex(ValueError,"coverage gap"):
            v.freeze(self.c)

    def test_beginning_source_gap_rejected(self):
        self.c["items"][0]["source_span"]=[1,2]
        with self.assertRaisesRegex(ValueError,"coverage gap"):
            v.freeze(self.c)

    def test_selected_exclusion_with_reason(self):
        self.c["items"][1]["source_span"]=[3,4]
        self.c["series"].update({"source_coverage":"selected","exclusions":[{"span":[2,3],"reason":"Explicitly excluded in task contract"}]})
        self.relock()
        self.assertEqual(self.run_review()["status"],"PASS")

    def test_selected_exclusion_needs_reason(self):
        self.c["items"][1]["source_span"]=[3,4]
        self.c["series"].update({"source_coverage":"selected","exclusions":[{"span":[2,3],"reason":" "}]})
        with self.assertRaisesRegex(ValueError,"reason"):
            v.freeze(self.c)

    def test_selected_exclusion_cannot_overlap(self):
        self.c["series"].update({"source_coverage":"selected","exclusions":[{"span":[1,2],"reason":"excluded"}]})
        with self.assertRaisesRegex(ValueError,"coverage gap or overlap"):
            v.freeze(self.c)

    def test_full_cannot_silently_exclude(self):
        self.c["series"]["exclusions"]=[{"span":[1,2],"reason":"excluded"}]
        with self.assertRaisesRegex(ValueError,"selected coverage"):
            v.freeze(self.c)

    def test_cover_outside_source_mapping(self):
        p=self.root/"00.png"
        p.write_bytes(png(3,4,(200,0,0)))
        self.c["count"]=4
        self.c["items"].insert(0,{"id":"00","path":"00.png","kind":"image","role":"cover","role_reason":"User requested extra cover"})
        self.m["items"].insert(0,{"id":"00","path":"00.png","sha256":v.digest(p),"producer_id":"cover-generator","producer_session":"cover-session"})
        self.relock()
        self.assertEqual(self.run_review()["status"],"PASS")
        self.assertNotIn("source_fidelity",v.checks_for(self.c,self.c["items"][0]))
        self.assertIn("front_matter_fidelity",v.checks_for(self.c,self.c["items"][0]))

    def test_cover_in_middle_rejected(self):
        self.c["items"][1].pop("source_span")
        self.c["items"][1].update({"role":"cover","role_reason":"cover"})
        with self.assertRaisesRegex(ValueError,"boundary"):
            v.freeze(self.c)

    def test_change_neighbor_invalidates_cross_reviews(self):
        old=self.run_review()["series"]["series_sha256"]
        self.replace(1,png(3,4,(150,0,0)))
        r=self.run_review()
        self.assertEqual(r["status"],"UNVERIFIED")
        self.assertNotEqual(r["series"]["series_sha256"],old)
        self.assertEqual({i["id"] for i in r["repair_plan"]["retain_for_review"]},{"01","02","03"})
        self.assertTrue(all(x["action"]=="review_actual_artifact" for x in r["repair_plan"]["repair"]))
        self.assertIn("review_series",r["repair_plan"]["global_actions"])

    def test_refreshed_cross_reviews_pass(self):
        self.replace(1,png(3,4,(150,0,0)))
        self.refresh_all()
        self.assertEqual(self.run_review()["status"],"PASS")

    def test_series_missing_review(self):
        self.r["series_reviews"].remove(self.series_record("source_coverage"))
        r=self.run_review()
        self.assertEqual(r["status"],"UNVERIFIED")
        self.assertEqual(len(r["repair_plan"]["preserve"]),3)

    def test_series_reviewer_cannot_be_any_producer(self):
        self.series_record("source_order")["reviewer_id"]="producer-02"
        self.assertEqual(self.run_review()["status"],"UNVERIFIED")

    def test_series_session_cannot_match_any_producer(self):
        self.series_record("source_order")["review_session"]="generate-02"
        self.assertEqual(self.run_review()["status"],"UNVERIFIED")

    def test_series_wrong_actual_order(self):
        self.series_record("source_order")["observed_ids"]=["02","01","03"]
        self.assertEqual(self.run_review()["status"],"UNVERIFIED")

    def test_delivery_order_change_invalidates_snapshot(self):
        self.m["items"].reverse()
        r=self.run_review()
        self.assertEqual(r["status"],"FAIL")
        self.assertFalse(r["series"]["complete"])
        self.assertIn("reconcile_delivery_order",r["repair_plan"]["global_actions"])

    def test_series_failure_advisory_target_no_blind_regeneration(self):
        rec=self.series_record("series_visual_consistency")
        rec.update({"status":"fail","affected_ids":["02"],"evidence":"Synthetic fixture: image 02 inconsistent."})
        r=self.run_review()
        self.assertEqual(r["status"],"FAIL")
        self.assertEqual(r["repair_plan"]["repair"],[])
        self.assertIn("inspect_series_findings",r["repair_plan"]["global_actions"])
        f=next(f for f in r["global_findings"] if f["code"]=="SERIES_REVIEW_FAILED")
        self.assertEqual(f["detail"]["affected_ids"],["02"])
        self.assertEqual(r["repair_plan"]["series_review_targets"],["02"])

    def test_invalid_affected_id_unverified(self):
        self.series_record("source_coverage").update({"status":"fail","affected_ids":["99"]})
        self.assertEqual(self.run_review()["status"],"UNVERIFIED")

    def test_duplicate_series_review_rejected(self):
        self.r["series_reviews"].append(copy.deepcopy(self.r["series_reviews"][0]))
        with self.assertRaisesRegex(ValueError,"duplicate series review"):
            self.run_review()

    def test_visual_exception_requires_reason(self):
        self.c["series"]["visual_consistency"]="not_applicable"
        with self.assertRaisesRegex(ValueError,"reason"):
            v.freeze(self.c)

    def test_required_decoder_unavailable_is_unverified(self):
        self.c["series"]["decode"]="required"
        self.relock()
        with patch.object(si,"Image",None):
            r=self.run_review()
        self.assertEqual(r["status"],"UNVERIFIED")
        self.assertTrue(all(x["action"]=="review_actual_artifact" for x in r["repair_plan"]["repair"]))

    @unittest.skipIf(si.Image is None,"Pillow optional")
    def test_real_png_decode(self):
        r=self.run_review()
        self.assertEqual(r["status"],"PASS")
        self.assertEqual(r["items"][0]["full_decode"]["status"],"pass")

    @unittest.skipIf(si.Image is None,"Pillow optional")
    def test_real_jpeg_and_gif_decode(self):
        from PIL import Image
        for ext in ("jpg","gif"):
            with self.subTest(ext=ext):
                p=self.root/("real."+ext)
                im=Image.new("RGB",(12,16),(12,34,56))
                im.save(p,save_all=True,append_images=[Image.new("RGB",(12,16),(56,34,12))]) if ext=="gif" else im.save(p)
                fmt,dim=v.image_size(p)
                decoded=si.decode_image(p,fmt,*dim)
                self.assertEqual(decoded["status"],"pass")
                self.assertEqual(decoded["frames"],2 if ext=="gif" else 1)

    @unittest.skipIf(si.Image is None,"Pillow optional")
    def test_real_truncated_jpeg_rejected(self):
        from PIL import Image
        p=self.root/"trunc.jpg"
        Image.new("RGB",(64,64),(10,20,30)).save(p,quality=90)
        p.write_bytes(p.read_bytes()[:-20])
        fmt,dim=v.image_size(p)
        self.assertEqual(si.decode_image(p,fmt,*dim)["status"],"fail")

    @unittest.skipIf(si.Image is None,"Pillow optional")
    def test_resource_limit_never_passes(self):
        p=self.root/"01.png"
        with patch.object(si,"MAX_PIXELS",1):
            self.assertEqual(si.decode_image(p,"png",3,4)["status"],"unverified")

    def test_cross_item_reviewer_cannot_be_neighbor_producer(self):
        record=next(r for r in self.r["reviews"] if r["id"]=="01" and r["check"]=="style_consistency")
        record["reviewer_id"]="producer-02"
        r=self.run_review()
        self.assertEqual(r["status"],"UNVERIFIED")
        self.assertEqual(r["repair_plan"]["repair"][0]["id"],"01")

    def test_cross_item_session_cannot_be_neighbor_session(self):
        record=next(r for r in self.r["reviews"] if r["id"]=="01" and r["check"]=="source_order")
        record["review_session"]="generate-02"
        self.assertEqual(self.run_review()["status"],"UNVERIFIED")

    def test_series_failure_without_targets_requires_full_inspection(self):
        self.series_record("source_coverage").update({"status":"fail","evidence":"Synthetic fixture: coverage defect not localized."})
        r=self.run_review()
        self.assertEqual(r["status"],"FAIL")
        self.assertEqual(r["repair_plan"]["series_review_targets"],["01","02","03"])

    def test_legacy_explicitly_reports_series_disabled(self):
        self.c.pop("series")
        self.relock_legacy()
        r=self.run_review()
        self.assertEqual(r["status"],"PASS")
        self.assertFalse(r["series_enabled"])

    def relock_legacy(self):
        self.lock=v.freeze(self.c)
        self.r={"reviews":[]}
        for p in v.prepare(self.c,self.lock,self.m,self.root)["packets"]:
            for check in p["checks"]:
                self.r["reviews"].append({"id":p["id"],"check":check,"observed_path":p["path"],
                    "contract_sha256":p["contract_sha256"],"observed_sha256":p["observed_sha256"],
                    "source_sha256":p["source_sha256"],"reviewer_id":"separate-reviewer",
                    "review_session":"separate-session","method":"opened_actual_artifact","status":"pass","evidence":"Synthetic fixture."})

    @unittest.skipIf(si.Image is None,"Pillow optional")
    def test_required_decoder_pipeline_pass(self):
        self.c["series"]["decode"]="required"
        self.relock()
        r=self.run_review()
        self.assertTrue(r["series_enabled"])
        self.assertEqual(r["status"],"PASS")
        self.assertTrue(all(i["full_decode"]["status"]=="pass" for i in r["items"]))

if __name__=="__main__":
    unittest.main()
