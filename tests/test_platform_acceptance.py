import pathlib
import sys
import tempfile
import unittest
import zipfile
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import platform_acceptance as pa
import package_skill as pack
import repair_local as repair
import review_v2 as v
import series_integrity as si
from test_review_v2 import png

@unittest.skipIf(si.Image is None,"Pillow optional")
class PlatformTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=pathlib.Path(self.tmp.name)
        for index,mode in enumerate(pa.MODE):
            root=self.base/mode;out=root/"outputs";out.mkdir(parents=True)
            c=pa.contract(mode);lock=v.freeze(c);m={"items":[]}
            for n,i in enumerate(c["items"]):
                p=out/i["path"];p.write_bytes(png(3,4,(index*100+n,0,0)))
                m["items"].append({"id":i["id"],"path":i["path"],"sha256":v.digest(p),
                    "producer_id":"fixture-producer-"+mode,"producer_session":"fixture-generation-"+mode})
            p=v.prepare(c,lock,m,out);reviews={"reviews":[],"series_reviews":[]}
            for item in p["packets"]:
                for check in item["checks"]:
                    reviews["reviews"].append({"id":item["id"],"check":check,"observed_path":item["path"],
                        "contract_sha256":item["contract_sha256"],"observed_sha256":item["observed_sha256"],
                        "source_sha256":item["source_sha256"],"series_sha256":item["series_sha256"],
                        "reviewer_id":"fixture-reviewer","review_session":"fixture-review",
                        "method":"opened_actual_artifact","status":"pass","evidence":"Synthetic test attestation, not real platform review."})
            s=p["series_packet"]
            for check in s["checks"]:
                reviews["series_reviews"].append({"check":check,"contract_sha256":s["contract_sha256"],
                    "source_sha256":s["source_sha256"],"series_sha256":s["series_sha256"],
                    "observed_ids":[i["id"] for i in c["items"]],"reviewer_id":"fixture-reviewer","review_session":"fixture-review",
                    "method":"opened_actual_series","status":"pass","evidence":"Synthetic test attestation only."})
            trace=root/"trace.txt";trace.write_text("Synthetic platform fixture "+mode)
            meta={"mode":mode,"origin":"fixture","run_id":"fixture-"+mode,"operator_id":"fixture-operator",
                  "activation":"attached_skill","activation_evidence":"Synthetic fixture only",
                  "trace_path":"trace.txt","trace_sha256":v.digest(trace)}
            for name,data in (("contract",c),("lock",lock),("manifest",m),("reviews",reviews),("run",meta)):
                repair.atomic_json(root/(name+".json"),data)

    def test_two_fixture_modes_not_live(self):
        r=pa.evaluate(self.base)
        self.assertEqual(r["status"],"FIXTURE_ONLY")
        self.assertFalse(r["platform_installation_verified"])
        self.assertEqual([x["acceptance"] for x in r["runs"]],["PASS","PASS"])

    def test_missing_trace_blocks(self):
        (self.base/"work/trace.txt").unlink()
        self.assertEqual(pa.evaluate(self.base)["status"],"UNVERIFIED")

    def test_missing_image_blocks(self):
        (self.base/"work/outputs/03.png").unlink()
        self.assertEqual(pa.evaluate(self.base)["status"],"FAIL")

    def test_contract_changed_blocks(self):
        p=self.base/"work/contract.json";c=v.read_json(p);c["source_text"]="changed";repair.atomic_json(p,c)
        self.assertEqual(pa.evaluate(self.base)["status"],"UNVERIFIED")

    def test_same_session_blocks(self):
        p=self.base/"work/run.json";m=v.read_json(p);m["run_id"]="fixture-chat";repair.atomic_json(p,m)
        self.assertEqual(pa.evaluate(self.base)["status"],"UNVERIFIED")

    def test_no_activation_blocks(self):
        p=self.base/"work/run.json";m=v.read_json(p);m["activation"]="none";repair.atomic_json(p,m)
        self.assertEqual(pa.evaluate(self.base)["status"],"UNVERIFIED")

    def test_original_source_partitions(self):
        c=pa.contract("chat")
        self.assertEqual("".join(v.source_excerpt(c,i) for i in c["items"]),c["source_text"])
        self.assertEqual(len(c["items"]),9)

class PackageTests(unittest.TestCase):
    def test_package_layout_and_reproducibility(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);a=pack.build(root/"a.zip");b=pack.build(root/"b.zip")
            self.assertEqual(v.digest(a),v.digest(b))
            with zipfile.ZipFile(a) as z:
                names=z.namelist()
                self.assertIn("intentguard/SKILL.md",names)
                self.assertIn("intentguard/scripts/reviewer_exchange.py",names)
                self.assertIn("intentguard/scripts/repair_local.py",names)
                self.assertIn("intentguard/scripts/platform_acceptance.py",names)
                self.assertTrue(all(n.startswith("intentguard/") and ".." not in n.split("/") for n in names))
                self.assertEqual(z.testzip(),None)
