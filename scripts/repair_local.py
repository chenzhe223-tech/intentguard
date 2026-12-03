#!/usr/bin/env python3
"""P3 local, authorized staged-artifact repair. No autonomous generation or shell execution."""
import argparse
import copy
import json
import os
import pathlib
import shutil
import sys
import tempfile
from contextlib import contextmanager

import review_v2 as v
import series_integrity as si

def atomic_json(p,data):
    fd,name=tempfile.mkstemp(prefix=".intentguard-",dir=p.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False)
            f.write("\n");f.flush();os.fsync(f.fileno())
        os.replace(name,p)
    finally:
        if os.path.exists(name):os.unlink(name)

def outside(path,root):
    return path!=root and root not in path.parents

def safe_location(p,root):
    p=pathlib.Path(p).absolute()
    v.require(p==p.resolve() and outside(p,root),"metadata and candidate paths must be safe and outside outputs")
    return p

def current_hash(p):
    if p.exists():
        v.require(p.is_file() and not p.is_symlink(),"unsafe artifact")
        return v.digest(p)
    return None

def inventory(c,root):
    expected={i["path"] for i in c["items"]}
    actual={p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() or p.is_symlink()}
    v.require(actual<=expected,"unexpected output files; reconcile inventory first")
    return {i["id"]:current_hash(v.actual_path(root,i["path"])) for i in c["items"]}

def validate_candidate(c,item,p):
    v.require(p.is_file() and p.stat().st_size>0,"missing or empty candidate")
    if item["kind"]=="image":
        fmt,(w,h)=v.image_size(p)
        v.require(pathlib.Path(item["path"]).suffix.lower() in {"png":[".png"],"jpeg":[".jpg",".jpeg"],"gif":[".gif"]}[fmt],"candidate image format mismatch")
        v.require(w>0 and h>0,"invalid image size")
        if "dimensions" in item:
            v.require([w,h]==item["dimensions"],"candidate dimensions mismatch")
        if "ratio" in item:
            x,y=item["ratio"];v.require(w*y==h*x,"candidate ratio mismatch")
        if fmt=="png":
            v.png_integrity(p)
        result=si.decode_image(p,fmt,w,h)
        v.require(result["status"]=="pass" or (result["status"]=="unverified" and c.get("series",{}).get("decode")=="optional"),"candidate decode not accepted: "+result["detail"])

@contextmanager
def lock_state(state):
    p=state/".apply.lock"
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        os.write(fd,str(os.getpid()).encode())
        os.close(fd);fd=None
        yield
    finally:
        if fd is not None:os.close(fd)
        p.unlink()

def stage(c,lock,manifest_path,reviews,root,state,item_id,candidate,expected_sha,producer_id,producer_session,max_attempts=3):
    v.validate_lock(c,lock)
    root=pathlib.Path(root).resolve()
    v.require(root.is_dir(),"missing output directory")
    state=safe_location(state,root);candidate=safe_location(candidate,root);manifest_path=safe_location(manifest_path,root)
    v.require(outside(manifest_path,state) and outside(candidate,state),"manifest/candidate must be outside checkpoint")
    v.require(not state.exists() and state.parent.is_dir(),"checkpoint must be a new directory")
    v.require(v.nonblank(producer_id) and v.nonblank(producer_session),"actual candidate provenance required")
    m=v.read_json(manifest_path)
    v.require([i["id"] for i in m["items"]]==[i["id"] for i in c["items"]],"reconcile manifest order/IDs first")
    item=next((i for i in c["items"] if i["id"]==item_id),None)
    v.require(item is not None,"unknown repair target")
    report=v.review(c,lock,m,reviews,root,max_attempts)
    action=next((r["action"] for r in report["repair_plan"]["repair"] if r["id"]==item_id),None)
    v.require(action in ("generate","regenerate","restore"),"target has no authorized executable repair action")
    before=inventory(c,root)
    v.require(v.is_sha(expected_sha) and current_hash(candidate)==expected_sha,"candidate hash mismatch")
    v.require(expected_sha!=before[item_id] and expected_sha not in [x for k,x in before.items() if k!=item_id],"candidate unchanged or duplicates another artifact")
    if item.get("protected_sha256"):
        v.require(action=="restore" and item["protected_sha256"]==expected_sha,"protected artifact requires exact approved bytes")
    validate_candidate(c,item,candidate)
    new=copy.deepcopy(m)
    rec=next(r for r in new["items"] if r["id"]==item_id)
    rec.update({"path":item["path"],"sha256":expected_sha,"producer_id":producer_id,"producer_session":producer_session})
    if action!="restore":
        rec["attempts"]=rec.get("attempts",0)+1
        v.require(rec["attempts"]<=max_attempts,"repair retry limit reached")
    target=v.actual_path(root,item["path"])
    v.require(target.parent.is_dir(),"target directory must already exist")
    with tempfile.TemporaryDirectory(prefix=".intentguard-stage-",dir=state.parent) as tmp:
        d=pathlib.Path(tmp)/"checkpoint";d.mkdir()
        v.require(d.stat().st_dev==target.parent.stat().st_dev,"checkpoint and output must be on the same filesystem for atomic replacement")
        shutil.copyfile(candidate,d/"candidate")
        v.require(v.digest(d/"candidate")==expected_sha,"candidate changed during staging")
        if before[item_id] is not None:
            shutil.copyfile(target,d/"backup")
            v.require(v.digest(d/"backup")==before[item_id],"target changed during staging")
        v.require(inventory(c,root)==before and v.canonical_hash(v.read_json(manifest_path))==v.canonical_hash(m),"files or manifest changed during staging")
        journal={"schema":1,"phase":"STAGED","contract_sha256":lock["contract_sha256"],"root":str(root),
            "manifest_path":str(manifest_path),"target":item_id,"path":item["path"],"action":action,
            "before":before,"candidate_sha256":expected_sha,"manifest_before":v.canonical_hash(m),
            "manifest_after":v.canonical_hash(new),"new_manifest":new,
            "note":"Only staged candidate bytes are authorized. A new independent review is required after apply."}
        atomic_json(d/"journal.json",journal)
        d.rename(state)
    return journal

def apply(c,lock,manifest_path,root,state):
    v.validate_lock(c,lock)
    root=pathlib.Path(root).resolve()
    state=safe_location(state,root);manifest_path=safe_location(manifest_path,root)
    with lock_state(state):
        j=v.read_json(state/"journal.json")
        v.require(j["contract_sha256"]==lock["contract_sha256"] and j["root"]==str(root) and j["manifest_path"]==str(manifest_path),"checkpoint context mismatch")
        v.require(j["phase"] in ("STAGED","AWAITING_REVIEW"),"invalid checkpoint phase")
        target=next(i for i in c["items"] if i["id"]==j["target"])
        v.require(target["path"]==j["path"],"checkpoint target mismatch")
        p=v.actual_path(root,target["path"])
        v.require(v.digest(state/"candidate")==j["candidate_sha256"],"checkpoint candidate changed")
        v.require(v.canonical_hash(j["new_manifest"])==j["manifest_after"],"checkpoint manifest changed")
        before=j["before"];now=inventory(c,root);ident=j["target"]
        v.require(all(now[k]==x for k,x in before.items() if k!=ident),"non-target artifact changed; stop")
        if before[ident] is not None:
            v.require(current_hash(state/"backup")==before[ident],"checkpoint backup changed")
        h=v.canonical_hash(v.read_json(manifest_path))
        v.require(now[ident] in (before[ident],j["candidate_sha256"]) and h in (j["manifest_before"],j["manifest_after"]),"unexpected target or manifest change")
        if j["phase"]=="AWAITING_REVIEW":
            v.require(now[ident]==j["candidate_sha256"] and h==j["manifest_after"],"completed checkpoint no longer matches actual files")
            return j
        if now[ident]!=j["candidate_sha256"]:
            v.require(h==j["manifest_before"],"manifest advanced before target; inspect manually")
            # Only the candidate is installed; all other output paths are untouched.
            validate_candidate(c,target,state/"candidate")
            fd,tmp=tempfile.mkstemp(prefix=".install-",dir=state);os.close(fd)
            try:
                shutil.copyfile(state/"candidate",tmp)
                v.require(v.digest(pathlib.Path(tmp))==j["candidate_sha256"],"staged copy mismatch")
                os.replace(tmp,p)
            finally:
                if os.path.exists(tmp):os.unlink(tmp)
        # If interrupted after os.replace, resume sees candidate hash and skips installation.
        now=inventory(c,root)
        v.require(now[ident]==j["candidate_sha256"] and all(now[k]==x for k,x in before.items() if k!=ident),"post-repair inventory mismatch")
        h=v.canonical_hash(v.read_json(manifest_path))
        v.require(h in (j["manifest_before"],j["manifest_after"]),"manifest changed concurrently")
        if h==j["manifest_before"]:
            atomic_json(manifest_path,j["new_manifest"])
        j["phase"]="AWAITING_REVIEW"
        atomic_json(state/"journal.json",j)
        return j

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    for name in ("stage","apply"):
        q=sub.add_parser(name)
        for flag in ("contract","lock","manifest","output-dir","checkpoint"):q.add_argument("--"+flag,required=True)
        if name=="stage":
            for flag in ("reviews","item-id","candidate","candidate-sha256","producer-id","producer-session"):
                q.add_argument("--"+flag,required=True)
            q.add_argument("--max-attempts",type=int,default=3)
    a=p.parse_args(argv)
    try:
        c,lock=v.read_json(a.contract),v.read_json(a.lock)
        if a.cmd=="stage":
            r=stage(c,lock,a.manifest,v.read_json(a.reviews),a.output_dir,a.checkpoint,a.item_id,a.candidate,a.candidate_sha256,a.producer_id,a.producer_session,a.max_attempts)
        else:
            r=apply(c,lock,a.manifest,a.output_dir,a.checkpoint)
        print(json.dumps({"status":r["phase"],"target":r["target"],"candidate_sha256":r["candidate_sha256"],"note":r["note"]},ensure_ascii=False))
        return 0
    except (ValueError,OSError,KeyError,TypeError,AttributeError,StopIteration) as exc:
        print(json.dumps({"status":"BLOCKED","error":str(exc)},ensure_ascii=False))
        return 2
if __name__=="__main__":
    sys.exit(main())
