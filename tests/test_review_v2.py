import copy
import hashlib
import pathlib
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import review_v2 as v

def png(w, h, color):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t+d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))
            + chunk(b"IDAT",zlib.compress((b"\0"+bytes(color)*w)*h)) + chunk(b"IEND",b""))

class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.c = {"task_id":"fixture", "original_request":"Nine independent posters in article order.",
                  "count":9, "ordered_source":True,"source_text":"123456789","prohibited":["collage"],"items":[]}
        self.m = {"items":[]}
        for n in range(9):
            ident = str(n+1).zfill(2)
            rel = ident + ".png"
            data = png(3,4,(n,0,0))
            (self.root/rel).write_bytes(data)
            self.c["items"].append({"id":ident,"path":rel,"kind":"image","ratio":[3,4],"source_span":[n,n+1]})
            self.m["items"].append({"id":ident,"path":rel,"sha256":hashlib.sha256(data).hexdigest(),
                "producer_id":"generator", "producer_session":"generate-1","attempts":1})
        self.relock()

    def relock(self):
        self.lock = v.freeze(self.c)
        self.reviews = {"reviews":[]}
        for p in v.prepare(self.c,self.lock,self.m,self.root)["packets"]:
            for check in p["checks"]:
                self.reviews["reviews"].append({
                    "id":p["id"],"check":check,"observed_path":p["path"],
                    "contract_sha256":p["contract_sha256"],"observed_sha256":p["observed_sha256"],
                    "source_sha256":p["source_sha256"],"reviewer_id":"reviewer","review_session":"review-1",
                    "method":"opened_actual_artifact","status":"pass","evidence":"Synthetic fixture attestation, not a live visual review."})

    def run_review(self, **kw):
        return v.review(self.c,self.lock,self.m,self.reviews,self.root,**kw)

    def record(self, ident, check):
        return next(r for r in self.reviews["reviews"] if r["id"]==ident and r["check"]==check)

    def replace(self, n, data):
        record = self.m["items"][n]
        (self.root/record["path"]).write_bytes(data)
        record["sha256"] = hashlib.sha256(data).hexdigest()

    def test_valid_nine_evidence_bound(self):
        r = self.run_review()
        self.assertEqual(r["status"],"PASS")
        self.assertEqual(len(r["repair_plan"]["preserve"]),9)
        self.assertEqual(r["repair_plan"]["repair"],[])

    def test_contract_tampering(self):
        self.c["prohibited"] = []
        with self.assertRaisesRegex(ValueError,"lock mismatch"):
            self.run_review()

    def test_same_reviewer(self):
        self.record("03","independent_image")["reviewer_id"] = "generator"
        r=self.run_review()
        self.assertEqual(r["status"],"UNVERIFIED")
        self.assertEqual(r["repair_plan"]["repair"][0]["action"],"review_actual_artifact")

    def test_same_session(self):
        self.record("03","source_fidelity")["review_session"] = "generate-1"
        self.assertEqual(self.run_review()["status"],"UNVERIFIED")

    def test_wrong_review_method(self):
        self.record("03","source_order")["method"]="read_prompt"
        self.assertEqual(self.run_review()["status"],"UNVERIFIED")

    def test_stale_file_hash(self):
        self.replace(2,png(3,4,(200,0,0)))
        r=self.run_review()
        self.assertEqual(r["status"],"UNVERIFIED")
        self.assertEqual(len(r["repair_plan"]["preserve"]),8)
        self.assertEqual(r["repair_plan"]["repair"][0]["id"],"03")

    def test_wrong_source_hash(self):
        self.record("03","source_order")["source_sha256"]=v.canonical_hash("other")
        self.assertEqual(self.run_review()["status"],"UNVERIFIED")

    def test_wrong_contract_hash(self):
        self.record("03","source_order")["contract_sha256"]="0"*64
        self.assertEqual(self.run_review()["status"],"UNVERIFIED")

    def test_missing_review(self):
        self.reviews["reviews"].remove(self.record("03","image_decode"))
        self.assertEqual(self.run_review()["status"],"UNVERIFIED")

    def test_collage_review_fails_only_item(self):
        self.record("03","independent_image")["status"]="fail"
        r=self.run_review()
        self.assertEqual(r["status"],"FAIL")
        self.assertEqual(r["repair_plan"]["repair"],[{"id":"03","path":"03.png","action":"regenerate","reasons":["REVIEW_FAILED"],"attempts":1}])
        self.assertEqual(len(r["repair_plan"]["preserve"]),8)
        self.assertTrue(r["repair_plan"]["rerun_full_acceptance"])

    def test_swapped_delivery_order_no_regeneration(self):
        self.m["items"][0],self.m["items"][1]=self.m["items"][1],self.m["items"][0]
        r=self.run_review()
        self.assertEqual(r["status"],"FAIL")
        self.assertEqual(r["repair_plan"]["global_actions"],["reconcile_delivery_order"])
        self.assertEqual(len(r["repair_plan"]["preserve"]),9)

    def test_single_collage_for_nine(self):
        for item in self.c["items"][1:]:
            (self.root/item["path"]).unlink()
        self.m["items"]=self.m["items"][:1]
        self.reviews["reviews"]=[r for r in self.reviews["reviews"] if r["id"]=="01"]
        r=self.run_review()
        self.assertEqual(r["status"],"FAIL")
        self.assertEqual([a["action"] for a in r["repair_plan"]["repair"]],["generate"]*8)

    def test_truncated_png_with_valid_header(self):
        self.replace(2,(self.root/"03.png").read_bytes()[:24])
        r=self.run_review()
        self.assertEqual(r["status"],"FAIL")
        self.assertEqual(r["repair_plan"]["repair"][0]["action"],"regenerate")

    def test_crc_corruption(self):
        data=bytearray((self.root/"03.png").read_bytes())
        data[29]^=1
        self.replace(2,bytes(data))
        self.assertEqual(self.run_review()["status"],"FAIL")

    def test_protected_artifact_changed(self):
        self.c["items"][2]["protected_sha256"]=self.m["items"][2]["sha256"]
        self.relock()
        self.replace(2,png(3,4,(200,0,0)))
        r=self.run_review()
        self.assertEqual(r["repair_plan"]["repair"][0]["action"],"restore")

    def test_protected_semantic_failure_needs_manual_resolution(self):
        self.c["items"][2]["protected_sha256"]=self.m["items"][2]["sha256"]
        self.relock()
        self.record("03","source_fidelity")["status"]="fail"
        self.assertEqual(self.run_review()["repair_plan"]["repair"][0]["action"],"manual_resolution")

    def test_retry_limit(self):
        self.record("03","source_fidelity")["status"]="fail"
        self.m["items"][2]["attempts"]=3
        r=self.run_review()
        self.assertEqual(r["repair_plan"]["repair"][0]["action"],"blocked_retry_limit")

    def test_extra_file(self):
        (self.root/"extra.txt").write_text("unexpected")
        r=self.run_review()
        self.assertEqual(r["status"],"FAIL")
        self.assertIn("quarantine_extra_files",r["repair_plan"]["global_actions"])

    def test_duplicate_review_rejected(self):
        self.reviews["reviews"].append(copy.deepcopy(self.reviews["reviews"][0]))
        with self.assertRaisesRegex(ValueError,"duplicate review"):
            self.run_review()

    def test_duplicate_manifest_rejected(self):
        self.m["items"].append(copy.deepcopy(self.m["items"][0]))
        with self.assertRaisesRegex(ValueError,"duplicate manifest"):
            self.run_review()

    def test_unsafe_contract_path(self):
        self.c["items"][0]["path"]="../escape.png"
        with self.assertRaisesRegex(ValueError,"unsafe"):
            v.freeze(self.c)

    def test_source_spans_must_follow_order(self):
        self.c["items"][1]["source_span"]=[0,1]
        with self.assertRaisesRegex(ValueError,"out-of-order"):
            v.freeze(self.c)

    def test_prepare_includes_actual_excerpt_and_hash(self):
        packets=v.prepare(self.c,self.lock,self.m,self.root)["packets"]
        self.assertEqual(packets[2]["source_excerpt"],"3")
        self.assertEqual(packets[2]["observed_sha256"],self.m["items"][2]["sha256"])

    def test_duplicate_artifact_targeted(self):
        self.replace(2,(self.root/"01.png").read_bytes())
        r=self.run_review()
        self.assertEqual(r["status"],"FAIL")
        self.assertEqual(r["repair_plan"]["repair"][0]["id"],"03")

    def test_manifest_hash_stale_not_regeneration(self):
        self.m["items"][2]["sha256"]="0"*64
        self.assertEqual(self.run_review()["repair_plan"]["repair"][0]["action"],"reconcile_manifest")

    def test_symlink_artifact_rejected(self):
        target=self.root/"03.png"
        target.unlink()
        target.symlink_to(self.root/"01.png")
        r=self.run_review()
        self.assertEqual(r["status"],"FAIL")
        self.assertEqual(r["repair_plan"]["repair"][0]["action"],"manual_resolution")

if __name__=="__main__":
    unittest.main()
