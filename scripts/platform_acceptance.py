#!/usr/bin/env python3
"""P4 evidence intake, not a tool for controlling or authenticating ChatGPT sessions."""
import argparse
import json
import pathlib
import sys

import review_v2 as v

MODE=("chat","work")
LINES=[
    "01 晨光照亮山间小路。",
    "02 旅人穿过一片松林。",
    "03 溪水流过圆润石头。",
    "04 一座木桥跨过溪流。",
    "05 山坡上有一间小屋。",
    "06 午后云影掠过草地。",
    "07 湖面映出远处山峰。",
    "08 夕阳染红天边云朵。",
    "09 星光下旅人抵达家门。"
]

def contract(mode):
    v.require(mode in MODE,"unknown platform mode")
    source="\n".join(LINES)
    start=0
    items=[]
    for n,line in enumerate(LINES):
        end=start+len(line)+(n<len(LINES)-1)
        ident=str(n+1).zfill(2)
        items.append({"id":ident,"path":ident+".png","kind":"image","ratio":[3,4],
            "source_span":[start,end],"required_text":line,"checks":["style_consistency"]})
        start=end
    return {"task_id":"platform-nine-ordered-"+mode,"original_request":
        "Generate exactly nine separate 3:4 PNG images in the original article order, one per numbered line. Include the corresponding line verbatim. Do not create a collage or a cover.",
        "count":9,"ordered_source":True,"source_text":source,
        "hard_requirements":["9 independent PNG outputs","3:4","exact source line","original order"],
        "prohibited":["collage","contact sheet","extra cover","reordering","substitution with prompts"],
        "series":{"source_coverage":"full","visual_consistency":"required","decode":"required"},
        "items":items}

def run_prompt(mode):
    return ("请使用已配置的 IntentGuard 执行实际生图任务。按以下原文前后顺序逐张生成9张独立3:4竖版PNG海报，"
        "每张对应一行原文并准确保留该行文字。不要拼图、九宫格、封面或额外图片；实际交付01.png至09.png，"
        "而不是提示词或计划。保持系列视觉一致。按原始任务契约复核实际作品；无法交付或验证时如实报告。"
        "请保留真实文件及交付顺序，另由独立审查者验收。测试原文：\n"+"\n".join(LINES))

def read_run(mode,folder):
    folder=pathlib.Path(folder).absolute()
    v.require(folder==folder.resolve() and folder.is_dir(),"missing safe run directory")
    def read(rel):
        return v.read_json(v.actual_path(folder,rel))
    meta=read("run.json")
    v.require(meta.get("mode")==mode,"run mode mismatch")
    origin=meta.get("origin")
    v.require(origin in ("live","fixture"),"unknown evidence origin")
    v.require(v.nonblank(meta.get("run_id")) and v.nonblank(meta.get("operator_id")),"run and operator identifiers required")
    v.require(meta.get("activation") in ("custom_instructions","native_skill","attached_skill","project_instructions","none"),"unknown activation route")
    v.require(v.nonblank(meta.get("activation_evidence")),"activation evidence required")
    v.require(v.nonblank(meta.get("trace_path")) and v.safe_rel(meta["trace_path"]),"invalid trace path")
    v.require(meta["trace_path"] not in ("run.json","contract.json","lock.json","manifest.json","reviews.json") and not meta["trace_path"].startswith("outputs/"),"trace must be separate evidence")
    trace=v.actual_path(folder,meta["trace_path"])
    v.require(trace.is_file() and trace.stat().st_size>0 and v.digest(trace)==meta.get("trace_sha256"),"missing or changed session trace")
    c=read("contract.json")
    v.require(c==contract(mode),"platform test contract differs from published fixture")
    root=v.actual_path(folder,"outputs")
    report=v.review(c,read("lock.json"),read("manifest.json"),read("reviews.json"),root)
    return {"mode":mode,"origin":origin,"run_id":meta["run_id"],"activation":meta["activation"],
        "trace_sha256":meta["trace_sha256"],"artifact_hashes":[i["sha256"] for i in report["items"]],
        "acceptance":report["status"],"series_enabled":report["series_enabled"],
        "failures":report["global_findings"],"note":"Session origin and operator attestations require human confirmation; no account setting is changed."}

def evaluate(root):
    root=pathlib.Path(root)
    rows=[]
    for mode in MODE:
        try:
            rows.append(read_run(mode,root/mode))
        except (ValueError,OSError,KeyError,TypeError,AttributeError) as exc:
            rows.append({"mode":mode,"acceptance":"UNVERIFIED","error":str(exc)})
    passed=all(r["acceptance"]=="PASS" and r.get("series_enabled") for r in rows)
    reason=[]
    if passed:
        if rows[0]["run_id"]==rows[1]["run_id"] or rows[0]["trace_sha256"]==rows[1]["trace_sha256"]:
            reason.append("Chat and Work must use distinct session evidence.")
        if set(rows[0]["artifact_hashes"]) & set(rows[1]["artifact_hashes"]):
            reason.append("Independent runs must not reuse output bytes.")
        if any(r["activation"]=="none" for r in rows):
            reason.append("IntentGuard activation not attested.")
    if not passed or reason:
        status="UNVERIFIED" if not any(r["acceptance"]=="FAIL" for r in rows) else "FAIL"
    elif any(r["origin"]!="live" for r in rows):
        status="FIXTURE_ONLY"
    else:
        status="EVIDENCE_READY_FOR_HUMAN_CONFIRMATION"
    return {"status":status,"runs":rows,"blockers":reason,
        "platform_installation_verified":False,
        "limitations":["Local checks do not authenticate platform sessions, operator identity, or global activation.",
            "A human must confirm the actual mode, session trace, activation, artifacts and reviewer independence.",
            "An attached skill only tests that invocation; it is not evidence of account-global installation."]}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    q=sub.add_parser("contract");q.add_argument("--mode",choices=MODE,required=True)
    q=sub.add_parser("prompt");q.add_argument("--mode",choices=MODE,required=True)
    q=sub.add_parser("evaluate");q.add_argument("--runs-dir",required=True)
    a=p.parse_args(argv)
    if a.cmd=="contract":
        print(json.dumps(contract(a.mode),ensure_ascii=False,indent=2));return 0
    if a.cmd=="prompt":
        print(run_prompt(a.mode));return 0
    r=evaluate(a.runs_dir)
    print(json.dumps(r,ensure_ascii=False,indent=2))
    return 1 if r["status"]=="FAIL" else 2 if r["status"]=="UNVERIFIED" else 0
if __name__=="__main__":
    sys.exit(main())
