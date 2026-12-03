#!/usr/bin/env python3
"""Local pixel-based triage. Explicitly not a semantic or collage classifier."""
import argparse
import json
import pathlib
import sys

import review_v2 as v
import series_integrity as si

def pixels(p):
    if si.Image is None:
        raise ValueError("Pillow unavailable")
    fmt,(w,h)=v.image_size(p)
    check=si.decode_image(p,fmt,w,h)
    if check["status"]!="pass":
        raise ValueError(check["detail"])
    if check["frames"]!=1:
        raise ValueError("animated image not supported by static pixel triage")
    with si.Image.open(p) as im:
        rgba=im.convert("RGBA")
        bg=si.Image.new("RGBA",rgba.size,"white")
        bg.alpha_composite(rgba)
        small=bg.convert("RGB").resize((32,32),si.Image.Resampling.LANCZOS)
        return list(small.getdata())

def blank_score(values):
    # Average channel range across the sampled raster: solid backgrounds score zero.
    return max(max(px[c] for px in values)-min(px[c] for px in values) for c in range(3))

def distance(a,b):
    return sum(abs(x-y) for u,w in zip(a,b) for x,y in zip(u,w))/(len(a)*3*255)

def assess(paths):
    valid={}; findings=[]
    for ident,p in paths:
        try:
            values=pixels(pathlib.Path(p))
            valid[ident]=values
            score=blank_score(values)
            if score<=5:
                findings.append({"kind":"nearly_uniform","ids":[ident],"score":score,"action":"inspect"})
        except (ValueError,OSError,AttributeError) as exc:
            findings.append({"kind":"pixel_unverified","ids":[ident],"detail":str(exc),"action":"inspect"})
    ids=list(valid)
    for n,a in enumerate(ids):
        for b in ids[n+1:]:
            d=distance(valid[a],valid[b])
            if d<=0.015:
                findings.append({"kind":"near_duplicate_candidate","ids":[a,b],"score":round(d,6),"action":"inspect"})
    return {"status":"TRIAGE_ONLY","findings":findings,
        "limitations":"Sampled pixel differences flag candidates only. No claim about collage, article meaning, text, identity, or aesthetics; no automated semantic PASS or FAIL."}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--contract",required=True);p.add_argument("--output-dir",required=True)
    a=p.parse_args(argv)
    c=v.read_json(a.contract)
    v.contract_items(c)
    root=pathlib.Path(a.output_dir).resolve()
    files=[(i["id"],v.actual_path(root,i["path"])) for i in c["items"] if i["kind"]=="image"]
    print(json.dumps(assess(files),ensure_ascii=False,indent=2))
    return 0
if __name__=="__main__":
    sys.exit(main())
