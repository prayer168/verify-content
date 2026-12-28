"""Optional, calibrated radio-button audit for single-answer screenshot evidence."""
from hashlib import sha256
from pathlib import Path

from bank_check import filled, require


def validate_profile(profile):
    require(isinstance(profile, dict), "selectionProfile 必須為物件")
    size = profile.get("size")
    require(isinstance(size, list) and len(size) == 2 and
            all(type(x) is int and x > 0 for x in size), "圖像尺寸無效")
    boxes = profile.get("boxes")
    require(isinstance(boxes, list) and len(boxes) >= 2, "至少兩個勾選區域")
    for i, box in enumerate(boxes):
        require(isinstance(box, list) and len(box) == 4 and all(type(x) is int for x in box),
                "座標無效")
        x, y, right, bottom = box
        require(0 <= x < right <= size[0] and 0 <= y < bottom <= size[1], "座標超出圖像")
        for a, b, c, d in boxes[:i]:
            require(right <= a or x >= c or bottom <= b or y >= d, "勾選區域重疊")
    for key in ("rgb", "tolerance"):
        v = profile.get(key)
        require(isinstance(v, list) and len(v) == 3 and
                all(type(x) is int and 0 <= x <= 255 for x in v), "色彩設定無效")
    lo, hi = profile.get("offMax"), profile.get("onMin")
    require(all(type(x) in (int, float) for x in (lo, hi)) and 0 <= lo < hi <= 1,
            "未選與已選門檻須分離")


def detect(path, profile):
    validate_profile(profile)
    try:
        from PIL import Image
    except ImportError as exc:
        raise ValueError("缺少 Pillow，須另做逐張人工核對") from exc
    with Image.open(path) as im:
        require(list(im.size) == profile["size"], "尺寸變更，須重新校準")
        fractions = []
        for box in profile["boxes"]:
            tile = im.crop(box).convert("RGB")
            pixels = tile.get_flattened_data() if hasattr(tile, "get_flattened_data") else tile.getdata()
            hits = sum(all(abs(a - b) <= t for a, b, t in
                           zip(pixel, profile["rgb"], profile["tolerance"])) for pixel in pixels)
            fractions.append(hits / (tile.width * tile.height))
    marked = [i for i, x in enumerate(fractions) if x >= profile["onMin"]]
    require(len(marked) == 1 and all(x <= profile["offMax"] or i in marked
                                    for i, x in enumerate(fractions)),
            "勾選缺失、多重或轉場不清 " + str(fractions))
    return marked[0]


def audit(root, frame, unit, checks, profile):
    """The row order comes from this attempt, never from the expected key."""
    order = frame.get("order")
    require(isinstance(order, list) and all(map(filled, order)) and sorted(order) == sorted(checks),
            "當輪選項映射不完整")
    require(frame.get("selectedBefore") == frame.get("selectedAfter") == unit,
            "截圖前後勾選不一致")
    name = frame.get("file")
    require(filled(name) and not Path(name).is_absolute(), "缺圖證")
    path = (root / name).resolve()
    require(root in path.parents and path.is_file(), "圖檔位置異常")
    observed = order[detect(path, profile)]
    require(observed == unit, "圖中勾選位置不符，實見 " + observed)
    audit_rejected(root, frame, path)


def audit_host(root, frame, checks, answer, profiles):
    """Identify the host key independently of the participant's click."""
    order = frame.get("order")
    require(isinstance(order, list) and all(map(filled, order)) and sorted(order) == sorted(checks),
            "主持端當輪排列缺漏")
    name = frame.get("file")
    require(filled(name) and not Path(name).is_absolute(), "主持端缺圖")
    path = (root / name).resolve()
    require(root in path.parents and path.is_file(), "主持端圖檔位置異常")
    try:
        from PIL import Image
    except ImportError as exc:
        raise ValueError("缺少 Pillow，須人工核對") from exc
    with Image.open(path) as im:
        matches = [p for p in profiles if p["size"] == list(im.size)]
    require(len(matches) == 1, "主持端尺寸須唯一校準")
    require(order[detect(path, matches[0])] == checks[answer - 1], "主持端勾號與標答不符")
    audit_rejected(root, frame, path)


def audit_rejected(root, frame, path):
    rejected = frame.get("rejected")
    require(isinstance(rejected, list), "缺補拍紀錄欄")
    seen = {path}
    for entry in rejected:
        require(isinstance(entry, dict) and filled(entry.get("reason")) and
                filled(entry.get("file")) and not Path(entry["file"]).is_absolute(), "補拍原因或舊檔不明")
        old = (root / entry["file"]).resolve()
        require(root in old.parents and old.is_file() and old not in seen, "補拍覆寫或遺失原圖")
        seen.add(old)
        require(old.stat().st_size and sha256(old.read_bytes()).hexdigest() == entry.get("sha256"),
                "棄用圖雜湊不符")
