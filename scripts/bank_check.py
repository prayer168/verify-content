"""Validate review coverage, never infer truth from the ledger."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

STEPS = "完整性 學科知識 獨立解題 全選項查證 答案唯一性與完整性 命題品質 平台相容性 修正後複驗".split()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def filled(s):
    return isinstance(s, str) and bool(s.strip())


def unique(pairs):
    data = {}
    for key, value in pairs:
        require(key not in data, "重複欄位 " + key)
        data[key] = value
    return data


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def template(bank):
    require(filled(bank["version"]) and type(bank["complete"]) is bool, "版本或完整性不明")
    require(type(bank.get("materialReview", False)) is bool, "materialReview")
    rows = {}
    require(isinstance(bank["items"], list) and bank["items"], "空題庫")
    for q in bank["items"]:
        key, units = q["id"], q["checks"]
        require(filled(key) and key not in rows and filled(q["stem"]), f"題號或題幹異常 {key}")
        require(isinstance(units, list) and units and all(map(filled, units))
                and len(set(units)) == len(units), f"{key} 檢核單元空白或重複")
        if bank.get("materialReview"):
            require(type(q.get("needsMaterial")) is bool, f"{key} 共用教材依賴未判定")
            if q["needsMaterial"]:
                require(filled(q.get("materialRef")), f"{key} 缺教材識別")
        rows[key] = {
            "steps": {s: dict(state="", note="") for s in STEPS},
            "checks": {u: dict(state="", note="", evidence="", confidence="") for u in units}}
        if bank.get("materialReview") and q["needsMaterial"]:
            rows[key]["delivery"] = {"教材交付": dict(state="", note="", mode="", evidence="")}
    digest = hashlib.sha256(json.dumps(bank, sort_keys=True).encode()).hexdigest()
    return dict(version=bank["version"], digest=digest, items=rows)


def check(bank, report):
    expected = template(bank)
    errors, failures = [], []
    rows = expected["items"]
    count = sum(len(q["checks"]) for q in rows.values())
    if not bank["complete"]:
        errors.append("原件不完整")
    for name, value in [("total", len(rows)), ("units", count)]:
        if type(bank[name]) is not int or bank[name] != value:
            errors.append(f"{name} 與原始總數不符")
    for name in ("version", "digest"):
        require(report[name] == expected[name], "清冊或版本已變更，須重新複驗")
    actual = report["items"]
    done = reviewed = 0
    for key in actual.keys() - rows.keys():
        errors.append("額外題目 " + key)
    for key, q in rows.items():
        before = len(errors)
        for group, targets in q.items():
            values = actual.get(key, {}).get(group, {})
            for extra in values.keys() - targets.keys():
                errors.append(f"{key} 額外欄位 {extra}")
            for name in targets:
                entry = values.get(name, {})
                state = entry.get("state")
                label = f"{key} / {name}"
                valid = filled(entry.get("note")) and state in ("pass", "fail")
                if group == "delivery":
                    mode = entry.get("mode")
                    valid = valid and filled(entry.get("evidence")) and (
                        (mode in ("embedded", "provided") and state == "pass")
                        or (mode == "missing" and state == "fail"))
                    if mode == "missing" and actual[key].get("steps", {}).get("完整性", {}).get("state") != "fail":
                        errors.append(label + " 缺教材須標記完整性有誤")
                if group == "checks":
                    valid = valid and filled(entry.get("evidence")) and entry.get("confidence") in ("High", "Medium", "Low")
                    reviewed += int(valid)
                if not valid:
                    errors.append(label + " 未完成")
                elif state == "fail":
                    failures.append(label + " 有誤")
        done += int(len(errors) == before)
    lines = [f"已查題 {done}/{bank['total']}，已查單元 {reviewed}/{bank['units']}"]
    return (2 if errors else 1 if failures else 0), lines + errors + failures


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bank")
    parser.add_argument("review")
    parser.add_argument("--init", action="store_true")
    args = parser.parse_args()
    bank = read(args.bank)
    if args.init:
        data = template(bank)
        with open(args.review, "x", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print("已建立空白紀錄，尚未查證")
        return 0
    code, lines = check(bank, read(args.review))
    print(*lines, ["紀錄齊全，未標記錯誤", "紀錄齊全，有錯誤", "未完成"][code], sep="\n")
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        print("無法驗收", exc, file=sys.stderr)
        sys.exit(2)
