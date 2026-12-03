import pathlib
import sys
import tempfile
import unittest
import copy
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import reviewer_exchange as ex
import review_v2 as v
from test_review_v2 import png

class ExchangeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=pathlib.Path(self.tmp.name);self.root=self.base/"out";self.root.mkdir()
        self.p=self.root/"01.png";self.p.write_bytes(png(3,4,(0,0,0)))
        self.c={"task_id":"exchange","original_request":"One independent image","count":1,
            "items":[{"id":"01","path":"01.png","kind":"image"}]}
        self.lock=v.freeze(self.c)
        self.m={"items":[{"id":"01","path":"01.png","sha256":v.digest(self.p),"producer_id":"p","producer_session":"ps"}]}
        self.bundle=self.base/"bundle"
        self.req=ex.export_bundle(self.c,self.lock,self.m,self.root,self.bundle)
        p=self.req["packet"]["packets"][0]
        self.response={"protocol":1,"packet_sha256":self.req["packet_sha256"],"reviews":[
            {"id":"01","check":k,"contract_sha256":p["contract_sha256"],"source_sha256":p["source_sha256"],
             "observed_sha256":p["observed_sha256"],"observed_path":p["path"],"method":"opened_actual_artifact",
             "reviewer_id":"r","review_session":"rs","status":"pass","evidence":"Synthetic fixture attestation only."}
            for k in p["checks"]],"series_reviews":[]}

    def run_import(self):
        return ex.import_response(self.c,self.lock,self.m,self.root,self.bundle,self.response)["acceptance"]

    def test_actual_image_copied(self):
        self.assertEqual((self.bundle/"artifacts/01.png").read_bytes(),self.p.read_bytes())

    def test_valid_response_fixture(self):
        self.assertEqual(self.run_import()["status"],"PASS")

    def test_missing_evidence_not_filled(self):
        self.response["reviews"]=[]
        self.assertEqual(self.run_import()["status"],"UNVERIFIED")

    def test_generator_cannot_review(self):
        self.response["reviews"][0]["reviewer_id"]="p"
        self.assertEqual(self.run_import()["status"],"UNVERIFIED")

    def test_stale_source_artifact(self):
        self.p.write_bytes(png(3,4,(100,0,0)))
        self.m["items"][0]["sha256"]=v.digest(self.p)
        with self.assertRaisesRegex(ValueError,"stale"):
            self.run_import()

    def test_bundle_file_tampered(self):
        (self.bundle/"artifacts/01.png").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"bytes mismatch"):
            self.run_import()

    def test_response_wrong_packet(self):
        self.response["packet_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"binding"):
            self.run_import()

    def test_cannot_export_inside_output(self):
        with self.assertRaisesRegex(ValueError,"outside"):
            ex.export_bundle(self.c,self.lock,self.m,self.root,self.root/"bundle")

    def test_extra_bundle_file(self):
        (self.bundle/"artifacts/extra").write_text("extra")
        with self.assertRaisesRegex(ValueError,"inventory"):
            self.run_import()

    def test_export_no_overwrite(self):
        with self.assertRaisesRegex(ValueError,"new directory"):
            ex.export_bundle(self.c,self.lock,self.m,self.root,self.bundle)
