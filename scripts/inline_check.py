"""Audit a text/arrow material repair against a frozen plan and both ledgers."""
import argparse
import hashlib
import json
from pathlib import Path

import bank_check
import preview_check
from bank_check import filled, read, require


def photo(root, name):
    require(filled(name) and not Path(name).is_absolute(), "須用相對路徑")
    p = (root / name).resolve()
    require(root in p.parents and p.is_file() and p.stat().st_size
            and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"), "缺圖或路徑越界")
    return p


def compare(old, bank, plan):
    require(bank["scope"] == "both" and bank["materialReview"] is True
            and bank["captureReview"] is True, "須驗收教材、重新匯入與預覽圖證")
    require(old["platform"] == bank["platform"] and filled(old["draft"])
            and old["draft"] != bank["draft"] and old["version"] != bank["version"],
            "平台不符或沿用原草稿、原版本")
    require(plan["source"] == bank_check.template(old)["digest"], "修正計畫與原件不符")
    require(old["complete"] and old["total"] == len(old["items"])
            and old["units"] == sum(len(q["checks"]) for q in old["items"]), "原清冊不完整")
    targets = plan["targets"]
    ids = [q["id"] for q in old["items"]]
    require(isinstance(targets, dict) and targets and targets.keys() <= set(ids)
            and ids == [q["id"] for q in bank["items"]], "題號、順序或修正範圍異常")
    for a, b in zip(old["items"], bank["items"]):
        qid = a["id"]
        for key in ("checks", "answer", "explanation", "cases"):
            require(a.get(key) == b.get(key), qid + " 非預期變動 " + key)
        target = targets.get(qid)
        require(b["needsMaterial"] is (qid in targets), qid + " 教材依賴不符")
        stem, seconds = a["stem"], a["seconds"]
        if qid in targets:
            prefix = target["prefix"]
            require(filled(prefix) and prefix == b["materialRef"], qid + " 材料版本不符")
            stem = prefix + " " + stem
            seconds = target.get("seconds", seconds)
        require(b["stem"] == stem and b["seconds"] == seconds, qid + " 題幹、方位或秒數異常")


def audit_photos(root, plan, review, run):
    seen = set()
    for qid, row in run["items"].items():
        name = row["display"]["file"]
        path = photo(root, name)
        require(path not in seen, qid + " 作答前圖重用")
        seen.add(path)
        if qid in plan["targets"]:
            d = review["items"][qid]["delivery"]["教材交付"]
            require(d["mode"] == "embedded" and d["state"] == "pass"
                    and d["evidence"] == name, qid + " 缺內嵌作答前圖證")
    for entry in plan["retakes"]:
        row = run["items"][entry["id"]]
        field = entry["field"]
        require(field in ("display", "explanation", "key") and filled(entry["reason"])
                and row[field]["file"] == entry["replacement"], "未採用補拍圖或缺原因")
        for name, digest in (("rejected", "oldSha256"), ("replacement", "sha256")):
            p = photo(root, entry[name])
            require(hashlib.sha256(p.read_bytes()).hexdigest() == entry[digest], "補拍雜湊不符")
        require(entry["oldSha256"] != entry["sha256"], "棄用圖與補拍圖相同")


def check(old, bank, plan, review, run, root):
    compare(old, bank, plan)
    content, notes = bank_check.check(bank, review)
    preview, issues = preview_check.check(bank, run, root)
    audit_photos(root.resolve(), plan, review, run)
    return dict(content=content, preview=preview, notes=notes, issues=issues,
                repaired=len(plan["targets"]), total=bank["total"], units=bank["units"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("old", "bank", "plan", "review", "run"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    try:
        result = check(read(args.old), read(args.bank), read(args.plan),
                       read(args.review), read(args.run), args.run.parent)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return max(result["content"], result["preview"])
    except (KeyError, ValueError, TypeError, OSError, RuntimeError, AttributeError) as exc:
        print("待驗", exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
