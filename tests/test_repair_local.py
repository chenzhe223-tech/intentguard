import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import repair_local as r
import review_v2 as v
import series_integrity as si
from test_review_v2 import png

@unittest.skipIf(si.Image is None,"Pillow optional")
class RepairTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=pathlib.Path(self.tmp.name);self.root=self.base/"outputs";self.root.mkdir()
        self.c={"task_id":"repair9","original_request":"Nine independent posters","count":9,"items":[]}
        self.m={"items":[]}
        for n in range(9):
            ident=str(n+1).zfill(2);name=ident+".png";p=self.root/name;p.write_bytes(png(3,4,(n,0,0)))
            self.c["items"].append({"id":ident,"path":name,"kind":"image","ratio":[3,4]})
            self.m["items"].append({"id":ident,"path":name,"sha256":v.digest(p),"producer_id":"old","producer_session":"old-session","attempts":1})
        self.lock=v.freeze(self.c)
        self.reviews={"reviews":[]}
        for p in v.prepare(self.c,self.lock,self.m,self.root)["packets"]:
            for k in p["checks"]:
                self.reviews["reviews"].append({"id":p["id"],"check":k,"contract_sha256":p["contract_sha256"],"source_sha256":p["source_sha256"],"observed_sha256":p["observed_sha256"],"observed_path":p["path"],"method":"opened_actual_artifact","reviewer_id":"reviewer","review_session":"review-session","status":"fail" if p["id"]=="03" and k=="independent_image" else "pass","evidence":"Synthetic fixture review."})
        self.manifest=self.base/"manifest.json";r.atomic_json(self.manifest,self.m)
        self.candidate=self.base/"candidate.png";self.candidate.write_bytes(png(3,4,(200,20,0)))
        self.state=self.base/"checkpoint"
        self.before=r.inventory(self.c,self.root)

    def stage(self,ident="03",max_attempts=3):
        return r.stage(self.c,self.lock,self.manifest,self.reviews,self.root,self.state,ident,self.candidate,v.digest(self.candidate),"new","new-session",max_attempts)
    def apply(self):
        return r.apply(self.c,self.lock,self.manifest,self.root,self.state)
    def test_real_repair_only_one_of_nine(self):
        self.stage();j=self.apply()
        after=r.inventory(self.c,self.root)
        self.assertEqual(j["phase"],"AWAITING_REVIEW")
        self.assertEqual([i for i in after if after[i]!=self.before[i]],["03"])
        self.assertEqual((self.root/"03.png").read_bytes(),self.candidate.read_bytes())
        self.assertEqual(v.digest(self.state/"backup"),self.before["03"])
        self.assertEqual(v.read_json(self.manifest)["items"][2]["attempts"],2)
        result=v.review(self.c,self.lock,v.read_json(self.manifest),self.reviews,self.root)
        self.assertEqual(result["status"],"UNVERIFIED")
        self.assertEqual(len(result["repair_plan"]["preserve"]),8)

    def test_stage_does_not_change_output(self):
        self.stage();self.assertEqual(r.inventory(self.c,self.root),self.before)
    def test_reject_approved_item(self):
        with self.assertRaisesRegex(ValueError,"no authorized"):
            self.stage("01")
    def test_retry_limit(self):
        with self.assertRaisesRegex(ValueError,"no authorized"):
            self.stage(max_attempts=1)
    def test_reject_duplicate_candidate(self):
        self.candidate.write_bytes((self.root/"01.png").read_bytes())
        with self.assertRaisesRegex(ValueError,"duplicates"):
            self.stage()
    def test_reject_bad_dimensions(self):
        self.candidate.write_bytes(png(4,3,(200,20,0)))
        with self.assertRaisesRegex(ValueError,"ratio"):
            self.stage()
    def test_non_target_change_blocks(self):
        self.stage();(self.root/"04.png").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"non-target"):
            self.apply()
        self.assertEqual(v.digest(self.root/"03.png"),self.before["03"])
    def test_candidate_change_blocks(self):
        self.stage();(self.state/"candidate").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"candidate changed"):
            self.apply()
    def test_resume_after_target_installed(self):
        self.stage()
        # Simulate process interrupted immediately after atomic replacement.
        (self.root/"03.png").write_bytes(self.candidate.read_bytes())
        self.assertEqual(self.apply()["phase"],"AWAITING_REVIEW")
        self.assertEqual(v.read_json(self.manifest)["items"][2]["attempts"],2)
    def test_resume_after_manifest_installed(self):
        j=self.stage();(self.root/"03.png").write_bytes(self.candidate.read_bytes())
        r.atomic_json(self.manifest,j["new_manifest"])
        self.assertEqual(self.apply()["phase"],"AWAITING_REVIEW")
        self.assertEqual(v.read_json(self.manifest)["items"][2]["attempts"],2)
    def test_apply_is_idempotent(self):
        self.stage();self.apply();after=r.inventory(self.c,self.root)
        self.apply();self.assertEqual(r.inventory(self.c,self.root),after)
        self.assertEqual(v.read_json(self.manifest)["items"][2]["attempts"],2)
    def test_existing_checkpoint_not_overwritten(self):
        self.stage()
        with self.assertRaisesRegex(ValueError,"new directory"):
            self.stage()
