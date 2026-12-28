"""Check draft evidence coverage, including optional calibrated radio markers."""
import argparse
import hashlib
import json
from pathlib import Path

import selection_check
from bank_check import filled, read, require, template


def fields(names):
    return {k: dict(state="", note="", file="") for k in names.split()}


def build(bank):
    base = template(bank)
    scope = bank["scope"]
    require(scope in ("both", "preview", "import"), "scope")
    require(bank["platform"] in ("Kahoot", "Wayground") and filled(bank["draft"]), "草稿識別")
    require(bank["complete"] and type(bank["total"]) is type(bank["units"]) is int
            and bank["total"] == len(bank["items"])
            and bank["units"] == sum(len(q["checks"]) for q in bank["items"]), "清冊不完整")
    require(type(bank.get("captureReview", False)) is bool, "captureReview")
    play = scope != "import"
    if "selectionProfile" in bank:
        require(play and bank.get("captureReview"), "勾選檢查須啟用預覽圖證")
        selection_check.validate_profile(bank["selectionProfile"])
        require(all(len(q["checks"]) == len(bank["selectionProfile"]["boxes"]) for q in bank["items"]),
                "勾選區數與選項數不同")
    if "hostProfiles" in bank:
        profiles = bank["hostProfiles"]
        require(play and bank.get("captureReview") and bank["platform"] == "Kahoot"
                and "selectionProfile" not in bank and isinstance(profiles, list) and profiles,
                "主持端勾號僅適用 Kahoot 單選預覽，須與學生勾選分開")
        for profile in profiles:
            selection_check.validate_profile(profile)
            for q in bank["items"]:
                require(len(profile["boxes"]) == len(q["checks"]) and type(q.get("answer")) is int
                        and 1 <= q["answer"] <= len(q["checks"]), "主持端須有單一有效標答及對應區域")
    result = dict(digest=base["digest"], draft=bank["draft"], platform=bank["platform"],
                  scope=scope, version=bank["version"], items={})
    result.update(fields("draftStatus" + (" import" if scope != "preview" else "")
                         + (" total" if play else "")))
    for q in bank["items"]:
        extra = q.get("cases", [])
        require(isinstance(extra, list) and all(map(filled, extra)), "cases")
        names = q["checks"] + extra
        require(len(names) == len(set(names)), "重複案例")
        row = fields("readback key" + (" display explanation" if play else ""))
        row["units"] = {}
        for unit in names if play else q["checks"]:
            item = fields("readback" if unit in q["checks"] else "")
            if play:
                item.update(fields("action score"), level="")
                if bank.get("captureReview"):
                    item.update(scoring="", capture=dict(questionId="", unit="", before="", after="",
                                                         stable=False, legible=False, file="", sha256=""))
                    if "hostProfiles" in bank and unit in q["checks"]:
                        item["capture"].update(order=[], rejected=[])
                    if "selectionProfile" in bank and unit in q["checks"]:
                        item["capture"].update(order=[], selectedBefore="", selectedAfter="", rejected=[])
            row["units"][unit] = item
        result["items"][q["id"]] = row
    return result


def check(bank, log, root):
    issues = []
    root = root.resolve()

    def flag(path, status="pending"):
        issues.append((path, status))

    expected_run = build(bank)
    seen = set()

    def audit_capture(qid, unit, data, path):
        frame = data.get("capture")
        if not isinstance(frame, dict):
            flag(path + " 缺圖證")
            return
        if any(frame.get(k) != qid for k in ("before", "after", "questionId")) or frame.get("unit") != unit:
            flag(path + " 截圖題號或選項不符")
        if frame.get("stable") is not True or frame.get("legible") is not True:
            flag(path + " 轉場或可讀性待核")
        name = frame.get("file")
        if not filled(name) or Path(name).is_absolute():
            flag(path + " 缺圖檔相對路徑")
            return
        p = (root / name).resolve()
        if (root not in p.parents or not p.is_file() or not p.stat().st_size
                or p.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp")):
            flag(path + " 圖檔無效")
            return
        if p in seen:
            flag(path + " 重用同一圖檔")
        seen.add(p)
        digest = frame.get("sha256")
        if not filled(digest) or hashlib.sha256(p.read_bytes()).hexdigest() != digest.lower():
            flag(path + " 圖檔雜湊不符")

    def visit(expected, actual, path):
        if not isinstance(expected, dict):
            if actual != expected:
                flag(path)
            return
        if not isinstance(actual, dict) or set(expected) != set(actual):
            flag(path + " 欄位不符")
            if not isinstance(actual, dict):
                return
        if expected == fields("entry")["entry"]:
            state = actual.get("state")
            if state != "pass":
                flag(path, "fail" if state == "fail" else "pending")
            if not filled(actual.get("note")):
                flag(path + " 缺說明")
            f = actual.get("file")
            if not filled(f) or Path(f).is_absolute():
                flag(path + " 缺相對路徑")
            else:
                p = (root / f).resolve()
                if root not in p.parents or not p.is_file() or not p.stat().st_size:
                    flag(path + " 檔案無效")
            return
        if "level" in expected and "score" in expected and "action" in expected and expected["level"] == "":
            level = actual.get("level")
            if level not in ("clicked", "selected", "submitted", "graded"):
                flag(path + " 操作不明")
            score = actual.get("score")
            if level != "graded" and isinstance(score, dict) and score.get("state") == "pass":
                flag(path + " 操作不足以驗分")
        for k, val in expected.items():
            if k == "capture" and "scoring" in expected and expected["scoring"] == "":
                continue
            if k in actual and not (k in ("level", "scoring") and val == ""):
                visit(val, actual[k], path + "/" + k)

    visit(expected_run, log, "run")
    if bank.get("captureReview") and bank["scope"] != "import" and isinstance(log, dict):
        def mapping(obj):
            return obj if isinstance(obj, dict) else {}

        for qid, row in expected_run["items"].items():
            actual = mapping(mapping(log.get("items")).get(qid))
            for unit in row["units"]:
                data = mapping(mapping(actual.get("units")).get(unit))
                path = f"run/items/{qid}/units/{unit}"
                audit_capture(qid, unit, data, path)
                if "selectionProfile" in bank and "readback" in row["units"][unit]:
                    checks = [key for key, value in row["units"].items() if "readback" in value]
                    try:
                        selection_check.audit(root, mapping(data.get("capture")), unit, checks,
                                              bank["selectionProfile"])
                    except (ValueError, OSError, RuntimeError) as exc:
                        flag(path + " " + str(exc))
                if "hostProfiles" in bank and "readback" in row["units"][unit]:
                    q = next(q for q in bank["items"] if q["id"] == qid)
                    try:
                        selection_check.audit_host(root, mapping(data.get("capture")), q["checks"],
                                                   q["answer"], bank["hostProfiles"])
                    except (ValueError, OSError, RuntimeError) as exc:
                        flag(path + " " + str(exc))
                source = data.get("scoring")
                if source not in ("official", "simulated", "unavailable"):
                    flag(path + " 未記計分來源")
                if source != "official" or data.get("level") != "graded":
                    if data.get("level") == "graded" or mapping(data.get("score")).get("state") == "pass":
                        flag(path + " 模擬回饋或未交卷不得驗分")
                    if mapping(log.get("total")).get("state") == "pass":
                        flag(path + " 缺實際判分，總分待驗")
    return (2 if any(s == "pending" for _, s in issues) else int(bool(issues))), issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank")
    parser.add_argument("report", type=Path)
    parser.add_argument("--init", action="store_true")
    args = parser.parse_args()
    try:
        bank = read(args.bank)
        if args.init:
            data = build(bank)
            with args.report.open("x", encoding="utf8") as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2)
            return 0
        status, issues = check(bank, read(args.report), args.report.parent)
        print(json.dumps(dict(status=status, issues=issues), ensure_ascii=False, indent=2))
        return status
    except (ValueError, OSError, KeyError, TypeError, RuntimeError) as exc:
        print(str(exc))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
