"""Cross-check two Wayground preview rounds. Never promotes a retake to pass."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re

from bank_check import read, require, filled
from selection_check import detect


def instant(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(t.utcoffset() is not None, "時間缺時區")
    return t


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def norm(s):
    return " ".join(s.split())


QUIZ_TABS = {"測試模式", "測驗模式"}
EXPLANATIONS = ("答案說明", "解答說明")


def selected_tab(s):
    tabs = re.findall(r'tab "([^"\n]+)"(?: \[active\])? \[selected\]', s)
    require(len(tabs) == 1, "預覽模式未選定或仍在轉場")
    return tabs[0]


def state(s, q, number, mode, option=None):
    allowed = QUIZ_TABS if mode in ("測試", "測驗") else {"經典模式"}
    require(mode in ("測試", "測驗", "經典") and selected_tab(s) in allowed,
            "預覽模式不符，請核對選取中的分頁")
    stem = norm(q["stem"])
    lines = [norm(re.sub(r"^\s*-?\s*(?:generic|paragraph):\s*", "", line)).strip('"')
             for line in s.splitlines()]
    require(f'generic: "{number}"' in s and stem in norm(s) and lines.count(stem) <= 1,
            "題號、題幹不符或重複題面")
    # Only the UI heading counts. A question may itself quote these terms.
    headings = re.findall(r'(?m)^\s*(?:- )?(?:generic|heading): "?([^"\n]+)"?\s*$', s)
    expanded = any(h.strip() in EXPLANATIONS for h in headings)
    if not headings or "- generic:" not in s:  # compact text snapshots used by earlier clients
        expanded = any(h in s.replace(q["stem"], "") for h in EXPLANATIONS)
    if option is None:
        require(expanded and filled(q["explanation"]) and
                norm(q["explanation"]) in norm(s), "解析標題或內容不符")
        if mode == "經典":
            require("隱藏答案" in s and all(c[2:] in s for c in q["checks"]), "未展開正解")
        return
    rows = re.findall(r'radio "preview-option-(\d+)"[^\n]*\n\s*- paragraph: (.+)', s)
    require([(int(i), v.strip('"')) for i, v in rows] ==
            list(enumerate(c[2:] for c in q["checks"])), "選項或排序不符")
    require(s.count("[checked]") == 1 and not expanded and
            f'radio "preview-option-{option-1}" [checked]' in s, "選取或轉場不符")


def compare_pair(a, b):
    from PIL import Image, ImageChops
    with Image.open(a) as x, Image.open(b) as y:
        box = ImageChops.difference(
            x.convert("RGB"), y.convert("RGB")).getbbox() if x.size == y.size else None
        same = x.size == y.size and box is None
    return dict(sameBytes=a.read_bytes() == b.read_bytes(), sameRGB=same, diffBox=box, sameSize=x.size == y.size)


def check(root, tag, number):
    require(re.fullmatch(r"[\w-]+", tag), "代號無效")
    bank = read(root / (tag + "-bank.json"))
    require(bank["platform"] == "Wayground" and 1 <= number <= len(bank["items"]), "題號或平台錯誤")
    q = bank["items"][number-1]
    prefix = f"{tag}-{number-1}"
    logs, pairs, seen = {}, {}, set()

    def load_segment(key):
        image = root / (key + ".jpg")
        log = root / (key + ".json")
        for path in (image, log):
            require(path.resolve().parent == root.resolve() and path.resolve() not in seen,
                    "路徑越界或重用")
            seen.add(path.resolve())
        logs[key] = dict(imageSHA256=digest(image), logSHA256=digest(log))
        return image, read(log)

    orders = []
    last = None
    for suffix in ("", "R"):
        events = []
        for n in range(1, len(q["checks"])+1):
            key = prefix + "P" + str(n) + suffix
            image, row = load_segment(key)
            require(row["n"] == n and detect(image, bank["selectionProfile"]) == n-1, "藍點不符")
            for field in ("selection", "before", "after"):
                state(row[field], q, number, "測試", n)
            start, capture, end = (instant(row[k]) for k in ("start", "capture", "ts"))
            require(start <= capture <= end, "截圖時序不符")
            logs[key].update(start=row["start"], capture=row["capture"], end=row["ts"],
                             tab=selected_tab(row["before"]))
            events.append((start, end, n))
        orders.append([event[2] for event in sorted(events)])
        for start, end, n in sorted(events):
            require(last is None or last < start, "操作重用或時間重疊")
            last = end
        require(n == q["answer"], "開解析前未選正解")
        key = prefix + "E" + suffix
        _, row = load_segment(key)
        for field in ("s", "after"):
            state(row[field], q, number, "測試")
        require(last < instant(row["ts"]) <= instant(row["end"]), "解析時序不符")
        logs[key].update(capture=row["ts"], end=row["end"], tab=selected_tab(row["s"]))
        last = instant(row["end"])
    for key in list(logs):
        if key.endswith("R"):
            require(logs[key]["logSHA256"] != logs[key[:-1]]["logSHA256"], "紀錄完全相同")
            pairs[key] = compare_pair(root / (key[:-1]+".jpg"), root / (key+".jpg"))
    question_pair = None
    # Optional pre-answer images have no paired action log on older runs.
    qa, qb = (root / (prefix + suffix + ".jpg") for suffix in ("Q", "QR"))
    if qb.exists():
        require(all(p.resolve().parent == root.resolve() and p.resolve() not in seen
                    for p in (qa, qb)) and qa.resolve() != qb.resolve(), "題面路徑越界或重用")
        question_pair = dict(compare_pair(qa, qb), original=digest(qa), repeat=digest(qb))
    classic = prefix + "classicE"
    image, row = load_segment(classic)
    for field in ("s", "after"):
        state(row[field], q, number, "經典")
    require(last < instant(row["ts"]) <= instant(row["end"]), "經典模式時間不符")
    logs[classic]["capture"] = row["ts"]
    from PIL import Image
    with Image.open(image) as im:
        im.verify()
    require(all(not compare_pair(root / (prefix+s+".jpg"), image)["sameRGB"]
                for s in ("E", "ER")), "經典畫面重用測試圖")
    elapsed = instant(logs[prefix+"ER"]["capture"]) - instant(logs[prefix+"E"]["capture"])
    return dict(question=q["id"], pairs=pairs, files=logs, chronology="consistent",
                optionOrders=orders, explanationIntervalSeconds=elapsed.total_seconds(),
                questionPair=question_pair, identicalPairs=[k for k, v in pairs.items() if v["sameBytes"]],
                expected=q["checks"][q["answer"]-1], status=2,
                pending="人工核對重入軌跡、經典綠色正解與解析，另判補拍成效")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("tag")
    p.add_argument("number", type=int)
    args = p.parse_args()
    try:
        result = check(args.root, args.tag, args.number)
    except (ImportError, OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
        result = dict(status=2, error=str(e))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(result["status"])
