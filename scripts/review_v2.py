#!/usr/bin/env python3
"""IntentGuard v2: evidence-bound review and non-destructive repair planning.

No network or model API calls. Reviewer identities are attestations, not authenticated.
"""
import argparse
import hashlib
import json
import pathlib
import re
import struct
import sys
import zlib

from validate import digest, image_size
import series_integrity as si

SHA = re.compile(r"^[0-9a-f]{64}$")
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
MAX_PNG = 64 * 1024 * 1024
MAX_RAW = 128 * 1024 * 1024

def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()

def nonblank(value):
    return isinstance(value, str) and bool(value.strip())

def require(condition, message):
    if not condition:
        raise ValueError(message)

def is_sha(value):
    return isinstance(value, str) and bool(SHA.fullmatch(value))

def positive_pair(value):
    return isinstance(value, list) and len(value) == 2 and all(type(v) is int and v > 0 for v in value)

def safe_rel(value):
    if not isinstance(value, str) or not value or "\\" in value or ":" in value or "\x00" in value:
        return False
    parts = value.split("/")
    return all(p not in ("", ".", "..") for p in parts)

def contract_items(contract):
    require(isinstance(contract, dict), "contract must be an object")
    require(nonblank(contract.get("original_request")), "missing original request")
    require(nonblank(contract.get("task_id")), "missing task ID")
    items = contract.get("items")
    count = contract.get("count")
    require(isinstance(items, list) and type(count) is int and count > 0 and len(items) == count,
            "contract count does not match item list")
    require(type(contract.get("ordered_source", False)) is bool, "ordered_source must be boolean")
    ordered = contract.get("ordered_source", False)
    source = contract.get("source_text", "")
    require(isinstance(source, str) and (not ordered or bool(source)), "invalid source text")
    require(isinstance(contract.get("prohibited", []), list) and
        all(nonblank(v) for v in contract.get("prohibited", [])), "invalid prohibited list")
    ids, paths = set(), set()
    last = 0
    for item in items:
        require(isinstance(item, dict), "item must be an object")
        ident, path = item.get("id"), item.get("path")
        require(isinstance(ident, str) and bool(ID.fullmatch(ident)) and ident not in ids, "invalid or duplicate item ID")
        require(safe_rel(path) and path not in paths, "unsafe or duplicate item path")
        ids.add(ident); paths.add(path)
        require(item.get("kind") in ("image", "file"), "unsupported kind")
        checks = item.get("checks", [])
        require(isinstance(checks, list) and all(isinstance(v, str) and ID.fullmatch(v) for v in checks)
                and len(checks) == len(set(checks)), "invalid review check list")
        for key in ("ratio", "dimensions"):
            if key in item:
                require(item["kind"] == "image" and positive_pair(item[key]), "invalid " + key)
        if "protected_sha256" in item:
            require(is_sha(item["protected_sha256"]), "invalid protected hash")
        if "required_text" in item:
            require(nonblank(item["required_text"]), "required_text must be nonempty text")
        if "source_span" in item or (ordered and not si.is_front_matter(contract, item)):
            span = item.get("source_span")
            require(isinstance(span, list) and len(span) == 2 and all(type(v) is int for v in span)
                    and 0 <= span[0] < span[1] <= len(source), "invalid source span")
            if ordered:
                require(last <= span[0], "overlapping or out-of-order source spans")
                last = span[1]
    require(not any(a != b and b.startswith(a + "/") for a in paths for b in paths),
            "one deliverable path is an ancestor of another")
    si.validate_policy(contract)
    return items

def freeze(contract):
    contract_items(contract)
    return {"schema": 2, "task_id": contract["task_id"], "contract_sha256": canonical_hash(contract)}

def validate_lock(contract, lock):
    require(isinstance(lock, dict) and lock == freeze(contract), "contract lock mismatch; require original lock or authorized revision")

def source_excerpt(contract, item):
    if "source_span" not in item:
        return ""
    start, end = item["source_span"]
    return contract["source_text"][start:end]

def checks_for(contract, item):
    checks = set(item.get("checks", []))
    if item["kind"] == "image":
        checks.update(("image_decode", "independent_image"))
    if contract.get("ordered_source") and not si.is_front_matter(contract, item):
        checks.update(("source_order", "source_fidelity"))
    if item.get("required_text"):
        checks.add("text_accuracy")
    if si.is_front_matter(contract, item):
        checks.add("front_matter_fidelity")
    return sorted(checks)

def actual_path(root, relative):
    p = root
    for part in relative.split("/"):
        p = p / part
        if p.is_symlink():
            raise ValueError("symlink in artifact path")
    if root not in p.resolve().parents:
        raise ValueError("artifact escapes root")
    return p

def png_integrity(path):
    """Validate PNG chunk CRC, structure, and bounded scanline decompression.

    Return None when outside the supported bounded non-interlaced subset.
    This is not a full rendering or a semantic assessment.
    """
    if path.stat().st_size > MAX_PNG:
        return None
    with path.open("rb") as f:
        require(f.read(8) == b"\x89PNG\r\n\x1a\n", "bad PNG signature")
        header = None
        data = []
        seen_idat = False
        ended_idat = False
        palette = False
        while True:
            prefix = f.read(8)
            require(len(prefix) == 8, "missing or truncated PNG chunk")
            n, typ = struct.unpack(">I4s", prefix)
            require(n <= MAX_PNG, "oversized PNG chunk")
            payload = f.read(n)
            crc = f.read(4)
            require(len(payload) == n and len(crc) == 4, "truncated PNG chunk")
            require(zlib.crc32(typ + payload) & 0xffffffff == int.from_bytes(crc, "big"), "PNG CRC mismatch")
            if header is None:
                require(typ == b"IHDR" and n == 13, "PNG must start with IHDR")
                header = struct.unpack(">IIBBBBB", payload)
                continue
            require(typ != b"IHDR", "duplicate PNG IHDR")
            if seen_idat and typ != b"IDAT":
                ended_idat = True
            if typ == b"PLTE":
                require(not palette and not seen_idat and n > 0 and n <= 768 and n % 3 == 0, "invalid PNG palette")
                palette = True
            elif typ == b"IDAT":
                require(not ended_idat, "non-contiguous PNG IDAT")
                seen_idat = True
                data.append(payload)
            elif typ == b"IEND":
                require(n == 0 and seen_idat and not f.read(1), "invalid PNG IEND")
                break
            elif 65 <= typ[0] <= 90:
                raise ValueError("unknown critical PNG chunk")
        w, h, depth, color, compression, filter_method, interlace = header
        valid_depths = {0: (1,2,4,8,16), 2: (8,16), 3: (1,2,4,8), 4: (8,16), 6: (8,16)}
        require(w > 0 and h > 0 and color in valid_depths and depth in valid_depths[color],
                "invalid PNG dimensions or color depth")
        require(compression == 0 and filter_method == 0 and interlace in (0,1), "unsupported PNG header")
        require(color != 3 or palette, "indexed PNG missing palette")
        if interlace:
            return None
        channels = {0:1,2:3,3:1,4:2,6:4}[color]
        stride = 1 + (w * channels * depth + 7) // 8
        expected = stride * h
        if expected > MAX_RAW:
            return None
        decoder = zlib.decompressobj()
        raw = decoder.decompress(b"".join(data), expected + 1)
        require(decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail
                and len(raw) == expected, "PNG scanline data length mismatch")
        require(all(v <= 4 for v in raw[::stride]), "invalid PNG row filter")
        return True

def prepare(contract, lock, manifest, root):
    """Produce reviewer packets from the actual artifacts and locked source, not generation prompts."""
    validate_lock(contract, lock)
    root = pathlib.Path(root).resolve()
    require(root.is_dir(), "missing output directory")
    records = manifest_records(manifest)
    packets = []
    snapshot = si.snapshot(contract, lock, records, root, actual_path, digest) if "series" in contract else None
    for item in contract["items"]:
        ident = item["id"]
        p = actual_path(root, item["path"])
        if not p.is_file() or p.stat().st_size == 0:
            continue
        record = records.get(ident, {})
        excerpt = source_excerpt(contract, item)
        packets.append({
            "id": ident, "path": item["path"], "kind": item["kind"],
            "contract_sha256": lock["contract_sha256"], "observed_sha256": digest(p),
            "source_sha256": canonical_hash(excerpt), "source_excerpt": excerpt,
            "original_request": contract["original_request"], "hard_requirements": contract.get("hard_requirements", []),
            "prohibited": contract.get("prohibited", []), "required_text": item.get("required_text", ""),
            "source_span": item.get("source_span"), "checks": checks_for(contract, item),
            "producer_id": record.get("producer_id"), "producer_session": record.get("producer_session"),
            **({"series_sha256": snapshot["series_sha256"]} if snapshot else {}),
        })
    return {"schema": 2, "task_id": contract["task_id"], "packets": packets, "series_enabled": bool(snapshot),
            **({"series_packet": si.series_packet(contract, lock, snapshot)} if snapshot else {}),
            "instruction": "Open each actual artifact. Review against this packet; compare cross-item checks across the series. Record specific observations or unverified. Do not reuse the generator's assertions."}

def manifest_records(manifest):
    require(isinstance(manifest, dict) and isinstance(manifest.get("items"), list), "invalid manifest")
    records = {}
    for r in manifest["items"]:
        require(isinstance(r, dict) and isinstance(r.get("id"), str) and r["id"] not in records, "invalid or duplicate manifest ID")
        require(type(r.get("attempts", 0)) is int and r.get("attempts", 0) >= 0, "invalid attempt count")
        records[r["id"]] = r
    return records

def review_records(reviews):
    require(isinstance(reviews, dict) and isinstance(reviews.get("reviews"), list), "invalid review document")
    records = {}
    for r in reviews["reviews"]:
        require(isinstance(r, dict) and isinstance(r.get("id"), str) and isinstance(r.get("check"), str), "invalid review record")
        key = (r["id"], r["check"])
        require(key not in records, "duplicate review record")
        records[key] = r
    return records

def issue(code, severity, action, detail):
    return {"code": code, "severity": severity, "action": action, "detail": detail}

def result_status(findings):
    if any(f["severity"] == "fail" for f in findings):
        return "FAIL"
    return "UNVERIFIED" if findings else "PASS"

def review(contract, lock, manifest, reviews, root, max_attempts=3):
    validate_lock(contract, lock)
    require(type(max_attempts) is int and max_attempts > 0, "invalid max_attempts")
    root = pathlib.Path(root).resolve()
    require(root.is_dir(), "missing output directory")
    by_id = manifest_records(manifest)
    by_check = review_records(reviews)
    snapshot = si.snapshot(contract, lock, by_id, root, actual_path, digest) if "series" in contract else None
    snapshot_rows = {r["id"]:r for r in snapshot["artifacts"]} if snapshot else {}
    items = contract["items"]
    expected_ids = [i["id"] for i in items]
    expected_paths = {i["path"] for i in items}
    findings = []
    global_findings = []
    if list(by_id) != expected_ids:
        global_findings.append(issue("DELIVERY_ORDER", "fail", "reconcile_delivery_order", "Manifest IDs must exactly match the contract in order."))
    extra_files = sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                        if (p.is_file() or p.is_symlink()) and p.relative_to(root).as_posix() not in expected_paths)
    if extra_files:
        global_findings.append(issue("EXTRA_FILES", "fail", "quarantine_extra_files", extra_files))
    valid_keys = {(i["id"], check) for i in items for check in checks_for(contract, i)}
    unexpected = sorted([list(key) for key in by_check if key not in valid_keys])
    if unexpected:
        global_findings.append(issue("UNEXPECTED_REVIEWS", "fail", "reconcile_review_document", unexpected))
    rows = []
    known_hashes = {}
    for item in items:
        ident, rel = item["id"], item["path"]
        observed = by_id.get(ident, {})
        row = {"id": ident, "path": rel, "findings": [], "attempts": observed.get("attempts", 0), "sha256": None}
        fs = row["findings"]
        try:
            p = actual_path(root, rel)
            if not p.is_file() or p.stat().st_size == 0:
                fs.append(issue("MISSING_ARTIFACT", "fail", "restore" if item.get("protected_sha256") else "generate", "File absent or empty."))
            else:
                sha = digest(p)
                row["sha256"] = sha
                if snapshot and snapshot_rows[ident]["sha256"] != sha:
                    fs.append(issue("SNAPSHOT_CHANGED", "fail", "review_actual_artifact", "Artifact changed during review; retry with stable files."))
                if observed.get("path") != rel or observed.get("sha256") != sha:
                    fs.append(issue("MANIFEST_MISMATCH", "unverified", "reconcile_manifest", "Manifest does not describe the actual file."))
                if item.get("protected_sha256") and sha != item["protected_sha256"]:
                    fs.append(issue("PROTECTED_CHANGED", "fail", "restore", "Protected artifact no longer matches approved hash."))
                if sha in known_hashes:
                    earlier = known_hashes[sha]
                    if item.get("protected_sha256") and not earlier.get("protected_sha256"):
                        earlier["row"]["findings"].append(issue("DUPLICATE_CONTENT", "fail", "regenerate", ident))
                        known_hashes[sha] = {"row": row, "protected_sha256": item.get("protected_sha256")}
                    else:
                        fs.append(issue("DUPLICATE_CONTENT", "fail", "manual_resolution" if item.get("protected_sha256") else "regenerate", earlier["row"]["id"]))
                else:
                    known_hashes[sha] = {"row": row, "protected_sha256": item.get("protected_sha256")}
                if item["kind"] == "image":
                    try:
                        fmt, (w,h) = image_size(p)
                        require(w > 0 and h > 0, "invalid dimensions")
                        require(p.suffix.lower() in {"png": [".png"],"jpeg": [".jpg",".jpeg"],"gif": [".gif"]}[fmt], "wrong image extension")
                        if "dimensions" in item:
                            require([w,h] == item["dimensions"], "dimensions mismatch")
                        if "ratio" in item:
                            x,y = item["ratio"]
                            require(w*y == h*x, "aspect ratio mismatch")
                        row["dimensions"] = [w,h]
                        row["png_integrity"] = png_integrity(p) if fmt == "png" else None
                        if snapshot:
                            decoded = si.decode_image(p, fmt, w, h)
                            row["full_decode"] = decoded
                            if decoded["status"] == "fail":
                                fs.append(issue("IMAGE_DECODE_FAILED", "fail", "manual_resolution" if item.get("protected_sha256") else "regenerate", decoded["detail"]))
                            elif decoded["status"] != "pass" and contract["series"].get("decode", "required") == "required":
                                fs.append(issue("IMAGE_DECODE_UNVERIFIED", "unverified", "review_actual_artifact", decoded["detail"]))
                    except (ValueError, OSError, struct.error, zlib.error) as exc:
                        fs.append(issue("IMAGE_INVALID", "fail", "manual_resolution" if item.get("protected_sha256") else "regenerate", str(exc)))
                excerpt_hash = canonical_hash(source_excerpt(contract, item))
                for check in checks_for(contract, item):
                    r = by_check.get((ident, check), {})
                    valid = (r.get("contract_sha256") == lock["contract_sha256"]
                        and r.get("observed_sha256") == sha and r.get("source_sha256") == excerpt_hash
                        and r.get("observed_path") == rel and r.get("method") == "opened_actual_artifact"
                        and nonblank(observed.get("producer_id")) and nonblank(observed.get("producer_session"))
                        and nonblank(r.get("reviewer_id")) and nonblank(r.get("review_session"))
                        and r["reviewer_id"] != observed["producer_id"] and r["review_session"] != observed["producer_session"]
                        and nonblank(r.get("evidence"))
                        and (not snapshot or check not in si.CROSS_CHECKS or (
                            r.get("series_sha256") == snapshot["series_sha256"] and si.independent_reviewer(r, snapshot))))
                    if not valid or r.get("status") not in ("pass", "fail"):
                        fs.append(issue("REVIEW_UNVERIFIED", "unverified", "review_actual_artifact", check))
                    elif r["status"] == "fail":
                        fs.append(issue("REVIEW_FAILED", "fail", "manual_resolution" if item.get("protected_sha256") else "regenerate", check))
        except (ValueError, OSError) as exc:
            fs.append(issue("UNSAFE_OR_UNREADABLE", "fail", "manual_resolution", str(exc)))
        rows.append(row)
    preserve = []
    repair = []
    priority = {"manual_resolution":0,"restore":1,"regenerate":2,"generate":3,"reconcile_manifest":4,"review_actual_artifact":5}
    for row in rows:
        fs = row["findings"]
        row["status"] = result_status(fs)
        findings.extend(fs)
        if not fs:
            preserve.append({"id": row["id"], "path": row["path"], "sha256": row["sha256"]})
            continue
        action = min((f["action"] for f in fs), key=lambda a: priority[a])
        if action in ("generate", "regenerate") and row["attempts"] >= max_attempts:
            action = "blocked_retry_limit"
        repair.append({"id": row["id"], "path": row["path"], "action": action,
                       "reasons": sorted({f["code"] for f in fs}), "attempts": row["attempts"]})
    if snapshot:
        global_findings.extend(si.check_series_reviews(contract, lock, snapshot, by_id, reviews, issue))
        # Detect changes during evaluation, including delivery metadata/inventory changes.
        final_snapshot = si.snapshot(contract, lock, by_id, root, actual_path, digest)
        if final_snapshot["series_sha256"] != snapshot["series_sha256"]:
            global_findings.append(issue("SERIES_CHANGED_DURING_REVIEW", "fail", "review_series", "Series changed during evaluation; discard this review and retry."))
    status = result_status(findings + global_findings)
    retain_for_review = [{"id": r["id"], "path": r["path"], "sha256": r["sha256"]} for r in rows
        if r["sha256"] and r["findings"] and all(f["action"] in ("review_actual_artifact", "reconcile_manifest") for f in r["findings"])]
    series_targets = si.reinspection_targets(contract, global_findings) if snapshot else []
    return {"schema": 2, "status": status, "task_id": contract["task_id"], "series_enabled": bool(snapshot),
            "contract_sha256": lock["contract_sha256"], "items": rows, "global_findings": global_findings,
            **({"series": si.series_packet(contract, lock, snapshot)} if snapshot else {}),
            "repair_plan": {"preserve": preserve, "retain_for_review": retain_for_review, "repair": repair,
                "global_actions": sorted({f["action"] for f in global_findings}),
                "series_review_targets": series_targets,
                "rerun_full_acceptance": bool(findings or global_findings)},
            "limitations": ["Reviewer identities and observations are supplied attestations, not independently authenticated.",
                "PNG checks cover bounded scanline integrity; P1 series can additionally use optional Pillow full decoding. Without a required decoder, results remain unverified.",
                "A PASS means deterministic checks and bound review attestations passed, not independently proven semantic correctness.",
                "Without a series policy, only the legacy per-file gate is evaluated; series_enabled is false.",
                "Repair plan does not mutate or regenerate artifacts. The calling agent must execute allowed actions and re-review."]}

def read_json(path):
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="cmd", required=True)
    for name in ("freeze", "prepare", "review"):
        sub = commands.add_parser(name)
        sub.add_argument("--contract", required=True)
        if name != "freeze":
            for flag in ("lock","manifest","output-dir"):
                sub.add_argument("--" + flag, required=True)
        if name == "review":
            sub.add_argument("--reviews", required=True)
            sub.add_argument("--max-attempts", type=int, default=3)
    a = p.parse_args(argv)
    try:
        c = read_json(a.contract)
        if a.cmd == "freeze":
            out = freeze(c)
        elif a.cmd == "prepare":
            out = prepare(c, read_json(a.lock), read_json(a.manifest), a.output_dir)
        else:
            out = review(c, read_json(a.lock), read_json(a.manifest), read_json(a.reviews), a.output_dir, a.max_attempts)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return {"PASS":0,"FAIL":1,"UNVERIFIED":2}.get(out.get("status"), 0)
    except (ValueError, OSError, KeyError, TypeError, AttributeError, IndexError) as exc:
        print(json.dumps({"status":"UNVERIFIED","error":str(exc)}, ensure_ascii=False))
        return 2

if __name__ == "__main__":
    sys.exit(main())
