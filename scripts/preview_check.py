"""Check draft evidence coverage, not platform behaviour or screenshot contents."""
import argparse
import json
from pathlib import Path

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
    play = scope != "import"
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
            row["units"][unit] = item
        result["items"][q["id"]] = row
    return result


def check(bank, log, root):
    issues = []
    root = root.resolve()

    def flag(path, status="pending"):
        issues.append((path, status))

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
            if k in actual and not (k == "level" and val == ""):
                visit(val, actual[k], path + "/" + k)

    visit(build(bank), log, "run")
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
