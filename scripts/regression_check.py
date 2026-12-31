"""Cross-check an existing-draft preview batch against a frozen roster."""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import bank_check
import preview_check
from bank_check import filled, read, require
from inline_check import audit_photos, photo


def identity(spec, bank, start, end):
    require(spec["draft"] == bank["draft"] == start["url"] == end["url"]
            and spec["version"] == bank["version"] and spec["platform"] == bank["platform"],
            "草稿識別、平台或版本不符")
    require(all(x.get("draft") is True or
                (x.get("draft") is None and str(x.get("status", "")).strip()
                 in ("你的草稿", "這是一個草稿活動", "這是一份草稿活動", "- status: 已儲存至：你的草稿"))
                for x in (start, end)), "缺起訖草稿證據")
    require(bank["scope"] == "preview" and bank["captureReview"] is True
            and bank["materialReview"] is True, "須啟用預覽、教材及圖證")
    require(spec["items"] == {q["id"]: len(q["checks"]) for q in bank["items"]},
            "題號或選項數不符")
    targets = spec["embedded"]
    require(isinstance(targets, dict) and targets.keys() <= spec["items"].keys(), "額外教材題號")
    for q in bank["items"]:
        key = q["id"]
        if key in targets:
            prefix = targets[key]
            require(filled(prefix) and q["needsMaterial"] is True
                    and q["materialRef"] == prefix and q["stem"].startswith(prefix + " ")
                    and q["stem"][len(prefix):].strip(), key + " 內嵌材料缺漏或改變")


def retakes(root, records, linked, accepted):
    seen, unchanged = set(), []
    for r in records:
        old = photo(root, r["rejected"])
        new = photo(root, r["replacement"])
        require(old not in seen and old not in accepted and new in accepted and filled(r["reason"]),
                "重複棄圖、重用棄圖或補拍未被採用")
        seen.add(old)
        for p, key in [(old, "oldSha256"), (new, "sha256")]:
            require(hashlib.sha256(p.read_bytes()).hexdigest() == r[key], "補拍雜湊不符")
        if r["oldSha256"] == r["sha256"]:
            unchanged.append(r["replacement"])
        if old in linked:
            require(linked[old] == new, "選項補拍未對應原操作")
        else:
            require(accepted[new] in ("display", "key", "explanation"), "選項缺少棄圖紀錄")
    require(linked.keys() <= seen, "總表漏列選項重試")
    return unchanged


def check(root, roster, records):
    root = root.resolve()
    plans = roster["banks"]
    require(isinstance(plans, dict) and plans and len(plans) == roster["count"], "清冊數不符")
    require(isinstance(records, list), "補拍總表格式錯誤")
    drafts, accepted, linked = set(), {}, {}
    totals, pending, details = Counter(), Counter(), {}
    status = 0
    for tag, spec in plans.items():
        require(re.fullmatch(r"[A-Za-z0-9_-]+", tag) and spec["draft"] not in drafts,
                "清冊代號無效或草稿重複")
        drafts.add(spec["draft"])
        bank, review, run, start, end = [read(root / (tag + suffix + ".json")) for suffix in
                                         ("-bank", "-review", "-run", "draft", "final")]
        identity(spec, bank, start, end)
        code, notes = bank_check.check(bank, review)
        preview, issues = preview_check.check(bank, run, root)
        audit_photos(root, {"targets": spec["embedded"], "retakes": []}, review, run)
        status = max(status, code, preview)
        details[tag] = dict(content=code, preview=preview, notes=notes, issues=issues)
        pending.update(path.split("/")[-1] for path, state in issues if state == "pending")
        totals.update(banks=1, questions=bank["total"], options=bank["units"],
                      embedded=len(spec["embedded"]))
        for row in run["items"].values():
            for field in ("display", "key", "explanation"):
                if row[field]["state"] == "pass":
                    path = photo(root, row[field]["file"])
                    require(path not in accepted, "跨題重用題面、正解或解析")
                    accepted[path] = field
            for unit in row["units"].values():
                frame = unit["capture"]
                path = photo(root, frame["file"])
                same_key = (row["key"]["state"] == "pass" and accepted.get(path) == "key"
                            and row["key"]["file"] == frame["file"])
                require(path not in accepted or same_key, "重用操作圖")
                accepted[path] = "capture"
                for entry in frame.get("rejected", []):
                    old = photo(root, entry["file"])
                    require(old not in linked, "棄圖對應多次操作")
                    linked[old] = path
    unchanged = retakes(root, records, linked, accepted)
    if unchanged:
        status = 2
    return dict(status=status, totals=dict(totals), retakes=len(records),
                pending=dict(pending), identicalRetakes=unchanged, results=details)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("roster", type=Path)
    p.add_argument("evidence", type=Path)
    args = p.parse_args()
    try:
        report = check(args.evidence, read(args.roster), read(args.evidence / "retakes.json"))
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return report["status"]
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, AttributeError) as exc:
        print("待驗", exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
