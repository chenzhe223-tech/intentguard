#!/usr/bin/env python3
"""P2 offline multimodal reviewer exchange. No API, no fabricated reviewer identity."""
import argparse
import json
import pathlib
import shutil
import sys
import tempfile

import review_v2 as v
import series_integrity as si

def write_json(p, data):
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+"\n",encoding="utf-8")

def packet_binding(c,lock,m,root):
    data=v.prepare(c,lock,m,root)
    return {"protocol":1,"packet":data,"packet_sha256":v.canonical_hash(data)}

def export_bundle(c,lock,m,root,destination):
    root=pathlib.Path(root).resolve()
    dest=pathlib.Path(destination).absolute()
    v.require(not dest.exists() and not dest.is_symlink(),"bundle must be a new directory")
    v.require(root not in dest.resolve().parents and dest.resolve()!=root,"bundle must be outside outputs")
    v.require(dest.parent.is_dir(),"bundle parent missing")
    request=packet_binding(c,lock,m,root)
    v.require(len(request["packet"]["packets"])==len(c["items"]),"all actual artifacts required for review bundle")
    with tempfile.TemporaryDirectory(prefix=".intentguard-export-",dir=dest.parent) as tmp:
        stage=pathlib.Path(tmp)/"bundle"
        (stage/"artifacts").mkdir(parents=True)
        for p in request["packet"]["packets"]:
            src=v.actual_path(root,p["path"])
            out=stage/"artifacts"/p["path"]
            out.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(src,out)
            v.require(v.digest(out)==p["observed_sha256"],"file changed during export")
        v.require(packet_binding(c,lock,m,root)==request,"source or artifact changed during export")
        write_json(stage/"request.json",request)
        write_json(stage/"response.template.json",{"protocol":1,"packet_sha256":request["packet_sha256"],
            "reviews":[],"series_reviews":[],"note":"Independent reviewer: open actual artifacts and return records per the packet and P1 protocol."})
        stage.rename(dest)
    return request

def check_bundle(request,bundle):
    bundle=pathlib.Path(bundle).resolve()
    v.require(isinstance(request,dict) and request.get("protocol")==1,"invalid review request")
    v.require(v.canonical_hash(request["packet"])==request["packet_sha256"],"packet hash mismatch")
    expected={p["path"]:p["observed_sha256"] for p in request["packet"]["packets"]}
    root=bundle/"artifacts"
    v.require(root.is_dir() and not root.is_symlink(),"missing safe artifact directory")
    found={p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() or p.is_symlink()}
    v.require(found==set(expected),"review bundle inventory mismatch")
    for rel,sha in expected.items():
        v.require(v.digest(v.actual_path(root,rel))==sha,"review bundle bytes mismatch: "+rel)

def import_response(c,lock,m,root,bundle,response):
    bundle=pathlib.Path(bundle)
    v.require(not bundle.is_symlink(),"symlink bundle")
    request=v.read_json(bundle/"request.json")
    check_bundle(request,bundle)
    fresh=packet_binding(c,lock,m,root)
    v.require(fresh==request,"review bundle is stale; export current artifacts")
    v.require(isinstance(response,dict) and response.get("protocol")==1 and response.get("packet_sha256")==request["packet_sha256"],"response binding mismatch")
    v.require(isinstance(response.get("reviews"),list) and isinstance(response.get("series_reviews",[]),list),"invalid response records")
    reviews={"reviews":response["reviews"],"series_reviews":response.get("series_reviews",[])}
    # Never fill in reviewer IDs, status, evidence or hashes on behalf of a reviewer.
    acceptance=v.review(c,lock,m,reviews,root)
    return {"protocol":1,"packet_sha256":request["packet_sha256"],"reviews":reviews,
            "acceptance":acceptance,"note":"Caller-supplied reviewer identity and observations are not authenticated by this exchange."}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    for name in ("export","import"):
        q=sub.add_parser(name)
        for flag in ("contract","lock","manifest","output-dir","bundle"):
            q.add_argument("--"+flag,required=True)
        if name=="import":
            q.add_argument("--response",required=True)
    a=p.parse_args(argv)
    try:
        c,lock,m=[v.read_json(x) for x in (a.contract,a.lock,a.manifest)]
        if a.cmd=="export":
            request=export_bundle(c,lock,m,a.output_dir,a.bundle)
            print(json.dumps({"status":"EXPORTED","packet_sha256":request["packet_sha256"]},ensure_ascii=False))
            return 0
        result=import_response(c,lock,m,a.output_dir,a.bundle,v.read_json(a.response))
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return {"PASS":0,"FAIL":1,"UNVERIFIED":2}[result["acceptance"]["status"]]
    except (ValueError,OSError,KeyError,TypeError,AttributeError) as exc:
        print(json.dumps({"status":"UNVERIFIED","error":str(exc)},ensure_ascii=False))
        return 2

if __name__=="__main__":
    sys.exit(main())
