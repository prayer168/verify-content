"""Compare two JSON reports generated with exactly the same acceptance plan."""
from pathlib import Path
import sys,json
a,b=[json.loads(Path(f).read_text(encoding="utf8")) for f in sys.argv[1:]]
if a["info"]["plan_sha256"]!=b["info"]["plan_sha256"]:
    sys.exit("驗收計畫已改變，請先用同一份規格重新測試")
old={r["id"]:r["status"] for r in a["rows"]}
new={r["id"]:r["status"] for r in b["rows"]}
if old.keys()!=new.keys(): sys.exit("檢查項目不同")
for key in old:
    print(key,old[key],"->",new[key])
sys.exit(1 if any(s in ("FAIL","UNTESTED") for s in new.values()) else 0)
