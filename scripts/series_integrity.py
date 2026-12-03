"""P1 series integrity policy, snapshot-bound cross-review and optional real image decoding."""
import hashlib
import json
import re
import warnings

try:
    from PIL import Image, ImageFile
except ImportError:
    Image = ImageFile = None

CROSS_CHECKS = frozenset({
    "source_order", "source_coverage", "style_consistency", "character_consistency",
    "brand_consistency", "visual_continuity", "series_visual_consistency",
})
MAX_PIXELS = 100_000_000
MAX_FRAMES = 200
MAX_FILE_BYTES = 128 * 1024 * 1024
CHECK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

def need(condition, message):
    if not condition:
        raise ValueError(message)

def nonblank(value):
    return isinstance(value, str) and bool(value.strip())

def hash_json(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()

def is_front_matter(contract, item):
    return "series" in contract and item.get("role") in ("cover", "closing")

def series_checks(contract):
    policy = contract["series"]
    checks = set(policy.get("checks", []))
    if contract.get("ordered_source"):
        checks.update(("source_order", "source_coverage"))
    if sum(i["kind"] == "image" for i in contract["items"]) > 1:
        if policy.get("visual_consistency", "required") == "required":
            checks.add("series_visual_consistency")
    for item in contract["items"]:
        checks.update(set(item.get("checks", [])) & CROSS_CHECKS)
    return sorted(checks)

def validate_policy(contract):
    if "series" not in contract:
        return
    p = contract["series"]
    need(isinstance(p, dict), "series policy must be an object")
    need(not (set(p) - {"source_coverage","exclusions","checks","visual_consistency","visual_exception_reason","decode"}), "unknown series policy field")
    need(p.get("decode", "required") in ("required","optional"), "invalid series decode policy")
    visual = p.get("visual_consistency", "required")
    need(visual in ("required","not_applicable"), "invalid visual consistency policy")
    if visual == "not_applicable":
        need(nonblank(p.get("visual_exception_reason")), "visual exception must have a reason")
    checks = p.get("checks", [])
    need(isinstance(checks, list) and all(isinstance(c,str) and CHECK.fullmatch(c) for c in checks)
         and len(checks) == len(set(checks)), "invalid series checks")
    items = contract["items"]
    ordered = contract.get("ordered_source",False)
    mode = p.get("source_coverage", "full" if ordered else "none")
    need(mode in (("full","selected") if ordered else ("none",)), "invalid series source coverage policy")
    exclusions = p.get("exclusions",[])
    need(isinstance(exclusions,list), "invalid source exclusions")
    if mode != "selected":
        need(not exclusions, "source exclusions require selected coverage")
    else:
        need(bool(exclusions), "selected coverage requires explicit exclusions")
    intervals = []
    for idx,item in enumerate(items):
        role = item.get("role", "body")
        need(role in ("body","cover","closing"), "invalid series item role")
        if role != "body":
            need((role=="cover" and idx==0) or (role=="closing" and idx==len(items)-1),
                 "cover/closing must be at the corresponding series boundary")
            need(nonblank(item.get("role_reason")), "front matter requires explicit reason")
            need("source_span" not in item, "front matter must not consume a source span")
        elif ordered:
            intervals.append((item["source_span"][0],item["source_span"][1],"item"))
    if not ordered:
        return
    source = contract["source_text"]
    need(bool(intervals), "ordered series requires source-mapped body items")
    for e in exclusions:
        need(isinstance(e,dict) and nonblank(e.get("reason")), "each source exclusion requires a reason")
        s = e.get("span")
        need(isinstance(s,list) and len(s)==2 and all(type(v) is int for v in s)
             and 0<=s[0]<s[1]<=len(source), "invalid exclusion span")
        intervals.append((s[0],s[1],"exclusion"))
    last = 0
    for start,end,kind in sorted(intervals):
        need(start == last, "source coverage gap or overlap at offset " + str(last))
        last = end
    need(last == len(source), "source coverage gap at end of article")

def snapshot(contract, lock, records, root, safe_path, digest):
    artifacts = []
    expected_paths = {i["path"] for i in contract["items"]}
    for i in contract["items"]:
        observed = records.get(i["id"],{})
        sha = None
        try:
            p = safe_path(root,i["path"])
            if p.is_file() and p.stat().st_size>0:
                sha = digest(p)
        except (ValueError,OSError):
            pass
        artifacts.append({"id":i["id"],"path":i["path"],"sha256":sha,
            "manifest_path":observed.get("path"),"manifest_sha256":observed.get("sha256"),
            "producer_id":observed.get("producer_id"),"producer_session":observed.get("producer_session")})
    extras = sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
        if (p.is_file() or p.is_symlink()) and p.relative_to(root).as_posix() not in expected_paths)
    delivered = list(records)
    data = {"contract_sha256":lock["contract_sha256"],"source_sha256":hash_json(contract.get("source_text","")),
            "artifacts":artifacts,"delivered_ids":delivered,"extra_paths":extras}
    complete = (delivered == [i["id"] for i in contract["items"]] and not extras
        and all(r["sha256"] and r["sha256"]==r["manifest_sha256"] and r["path"]==r["manifest_path"]
            and nonblank(r["producer_id"]) and nonblank(r["producer_session"]) for r in artifacts))
    return {**data,"series_sha256":hash_json(data),"complete":bool(complete)}

def series_packet(contract, lock, snap):
    return {**snap, "checks":series_checks(contract), "original_request":contract["original_request"],
        "hard_requirements":contract.get("hard_requirements",[]),"prohibited":contract.get("prohibited",[]),
        "source_text":contract.get("source_text",""),"series_policy":contract["series"],
        "source_mapping":[{"id":i["id"],"path":i["path"],"role":i.get("role","body"),
            "source_span":i.get("source_span"),"role_reason":i.get("role_reason")} for i in contract["items"]],
        "instruction":"Open every actual artifact in the actual delivery order. Compare the whole series with the locked source, approved exclusions, and style requirements. Record separate evidence for each series check and identify affected IDs if a check fails."}

def independent_reviewer(record, snap):
    producers={r["producer_id"] for r in snap["artifacts"] if nonblank(r["producer_id"])}
    sessions={r["producer_session"] for r in snap["artifacts"] if nonblank(r["producer_session"])}
    return (nonblank(record.get("reviewer_id")) and record["reviewer_id"] not in producers
        and nonblank(record.get("review_session")) and record["review_session"] not in sessions)

def reinspection_targets(contract, findings):
    """Review targets are advisory, never instructions to replace valid bytes."""
    ids=[i["id"] for i in contract["items"]]
    selected=set()
    for f in findings:
        if f["code"]=="SERIES_REVIEW_FAILED":
            selected.update(f["detail"]["affected_ids"] or ids)
        elif f["action"] in ("review_series","reconcile_delivery_order","quarantine_extra_files","reconcile_review_document"):
            selected.update(ids)
    return [i for i in ids if i in selected]

def check_series_reviews(contract,lock,snap,records,reviews,issue):
    findings=[]
    required=series_checks(contract)
    supplied=reviews.get("series_reviews",[])
    need(isinstance(supplied,list),"series_reviews must be an array")
    indexed={}
    for r in supplied:
        need(isinstance(r,dict) and isinstance(r.get("check"),str),"invalid series review")
        k=r["check"]
        need(k not in indexed,"duplicate series review")
        indexed[k]=r
    for k in sorted(set(indexed)-set(required)):
        findings.append(issue("UNEXPECTED_SERIES_REVIEW","fail","reconcile_review_document",k))
    if not snap["complete"]:
        findings.append(issue("SERIES_INCOMPLETE","unverified","review_series","Complete ordered inventory and producer metadata are required before series acceptance."))
    ids=[i["id"] for i in contract["items"]]
    for k in required:
        r=indexed.get(k,{})
        affected=r.get("affected_ids",[])
        valid=(snap["complete"] and r.get("contract_sha256")==lock["contract_sha256"]
            and r.get("source_sha256")==snap["source_sha256"] and r.get("series_sha256")==snap["series_sha256"]
            and r.get("observed_ids")==ids and r.get("method")=="opened_actual_series"
            and independent_reviewer(r,snap)
            and nonblank(r.get("evidence")) and isinstance(affected,list)
            and all(isinstance(i,str) and i in ids for i in affected) and len(affected)==len(set(affected))
            and (r.get("status")!="pass" or not affected))
        if not valid or r.get("status") not in ("pass","fail"):
            findings.append(issue("SERIES_REVIEW_UNVERIFIED","unverified","review_series",k))
        elif r["status"]=="fail":
            findings.append(issue("SERIES_REVIEW_FAILED","fail","inspect_series_findings",
                {"check":k,"affected_ids":affected,"evidence":r["evidence"]}))
    return findings

def decode_image(path, fmt, width, height):
    """Fully decode supported PNG/JPEG/GIF frames with bounded resources.

    Optional Pillow; unavailable/unsupported/resource limits are unverified, not pass.
    """
    if Image is None:
        return {"status":"unverified","detail":"Pillow not installed; install requirements-vision.txt."}
    if path.stat().st_size > MAX_FILE_BYTES or width*height>MAX_PIXELS:
        return {"status":"unverified","detail":"Image exceeds decode resource limit."}
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error",Image.DecompressionBombWarning)
            if ImageFile.LOAD_TRUNCATED_IMAGES:
                return {"status":"unverified","detail":"Unsafe Pillow truncated-image mode is enabled."}
            with Image.open(path,formats=["PNG","JPEG","GIF"]) as im:
                need(im.format.lower()==fmt and im.size==(width,height),"decoder/header format or size mismatch")
                im.verify()
            total=0
            with Image.open(path,formats=["PNG","JPEG","GIF"]) as im:
                frames=getattr(im,"n_frames",1)
                if frames>MAX_FRAMES:
                    return {"status":"unverified","detail":"Frame count exceeds decode limit."}
                for n in range(frames):
                    im.seek(n)
                    total+=im.width*im.height
                    if total>MAX_PIXELS:
                        return {"status":"unverified","detail":"Cumulative frame pixels exceed decode limit."}
                    im.load()
                need(frames>=1,"no image frames")
            return {"status":"pass","detail":"Pillow verified and decoded all frames.","frames":frames}
    except (Image.DecompressionBombWarning,Image.DecompressionBombError):
        return {"status":"unverified","detail":"Decoder decompression-bomb limit reached."}
    except (OSError,ValueError,SyntaxError,EOFError) as exc:
        return {"status":"fail","detail":str(exc)}
