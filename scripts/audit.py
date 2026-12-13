"""Run a reviewed local JSON plan. Python 3.10+, Playwright for browser steps."""
import json, sys, math, argparse, hashlib
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter

WEIGHTS=dict(fact=20,model=20,motion=15,visual=10,control=10,requirement=10,sync=5,learning=5,access=5)

def law(name,v):
    if not all(math.isfinite(x) for x in v): raise ValueError("nonfinite input")
    if name=="balance": # max height spread
        if len(v)<2: raise ValueError("need two levels")
        return max(v)-min(v)
    if name=="volume": # area,height before,height after per column
        if len(v)<6 or len(v)%3 or min(v[::3])<=0: raise ValueError("invalid columns")
        return sum(a*(c-b) for a,b,c in zip(v[::3],v[1::3],v[2::3]))
    if name=="shadow":
        h,t=v
        if h<0 or not 0<t<=90: raise ValueError("height/angle")
        return h/math.tan(math.radians(t))
    if name=="torque":
        a,b,c,d=v
        return a*b-c*d
    if name=="fall":
        g,t=v
        if g<=0 or t<0: raise ValueError("g/time")
        return g*t*t/2
    if name=="lens":
        f,u=v
        if min(f,u)<=0 or u==f: raise ValueError("test focus separately")
        return 1/(1/f-1/u)
    if name=="difference":
        a,b=v
        return a-b
    raise ValueError("unknown model "+name)

def report(rows,out,info):
    counts=Counter(r["status"] for r in rows)
    n=len(rows)-counts["NA"]-counts["RISK"]
    tested=counts["PASS"]+counts["FAIL"]
    assert 0 <= tested <= n
    score=weight=0
    for key,w in WEIGHTS.items():
        sub=[r for r in rows if r["group"]==key and r["status"] in ("PASS","FAIL")]
        if sub:
            weight+=w
            score+=w*sum(r["status"]=="PASS" for r in sub)/len(sub)
    verdict="未通過" if any(r["status"]=="FAIL" and r["level"] in ("P0","P1") for r in rows) else "部分驗證" if tested<n or not n else "有待改善" if counts["FAIL"] or counts["RISK"] else "計畫內通過"
    result=dict(info=info,verdict=verdict,counts=counts,coverage=round(100*tested/n,2) if n else None,
                tested_score=round(100*score/weight,2) if weight else None,rows=rows)
    (out/"report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
    lines=["# "+info["title"],verdict,f"覆蓋 {tested}/{n}，已測加權分數 {result['tested_score']}（限本計畫）",str(counts),
           "|ID|領域|等級|判定|項目|預期 ± 容差|觀察|證據|","|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("|"+"|".join(str(x).replace("|","／").replace("\n"," ") for x in [r["id"],r["group"],r["level"],r["status"],r["label"],str(r.get("expect",""))+" ± "+str(r.get("tol",0)),r["actual"],r["evidence"]])+"|")
    (out/"report.md").write_text("\n\n".join(lines[:4])+"\n\n"+"\n".join(lines[4:]),encoding="utf8")
    print(verdict,counts)
    return 1 if counts["FAIL"] else 2 if tested<n or not n or counts["RISK"] else 0

def run(plan,out,target):
    data=json.loads(plan.read_text(encoding="utf-8-sig"))
    out.mkdir(parents=True,exist_ok=False)
    info=dict(title=data["title"],time=datetime.now(timezone.utc).isoformat(),target=str(target),
              plan_sha256=hashlib.sha256(plan.read_bytes()).hexdigest())
    shots={}; errors=[]; rows=[]; seen=set()
    if data.get("steps"):
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                b=p.chromium.launch()
                info["browser"]=b.version
                page=b.new_page(viewport=data.get("viewport",dict(width=1280,height=900)))
                page.set_default_timeout(5000)
                page.on("pageerror",lambda e:errors.append(str(e)))
                url=target if target.startswith(("https://","http://")) else Path(target).resolve().as_uri()
                if url.startswith("file:"): page.route("http**://**/*",lambda route: route.abort())
                page.goto(url,wait_until="domcontentloaded", timeout=25000)
                for s in data["steps"]:
                    if "wait" in s: page.wait_for_timeout(s["wait"])
                    if "click" in s: page.locator(s["click"]).click()
                    if "select" in s: page.locator(s["select"]).select_option(s["value"])
                    if "fill" in s: page.locator(s["fill"]).fill(s["value"])
                    if "shot" in s:
                        key=s["shot"]
                        if not key.isidentifier() or key in shots: raise ValueError("shot id")
                        loc=page.locator(data.get("scope","body"))
                        loc.scroll_into_view_if_needed()
                        values=page.evaluate(data["probe"])
                        values["_time"]=page.evaluate("performance.now()")
                        loc.screenshot(path=str(out/(key+".png")))
                        shots[key]=values
                b.close()
        except Exception as e: info["blocked"]=str(e)
    info.update(samples=shots,errors=errors)
    def get(x):
        if not isinstance(x,str): return x
        shot,key=x.split(".",1)
        return shots[shot][key]
    for c in data["checks"]:
        if c["id"] in seen or c["group"] not in WEIGHTS or c["level"] not in ("P0","P1","P2","P3"): raise ValueError(c)
        seen.add(c["id"])
        r=dict(c,status="UNTESTED",actual="未取得證據",evidence=c.get("evidence",str(c.get("args",c.get("read","")))))
        try:
            if "manual" in c:
                if c["manual"] not in ("NA","PASS","FAIL","UNTESTED") or not c.get("evidence"): raise ValueError("需提供依據")
                r.update(status=c["manual"],actual=c["note"])
            else:
                a=law(c["law"],[get(x) for x in c["args"]]) if "law" in c else get(c["read"])
                e=get(c["reference"]) if "reference" in c else c["expect"]
                tol=c.get("tol",0)
                if a is None or e is None or tol<0 or not math.isfinite(tol): raise ValueError("缺值或容差錯誤")
                if type(e) in (int,float):
                    if type(a) not in (int,float) or not all(map(math.isfinite,[a,e])): raise ValueError("無有效數值")
                    ok=abs(a-e)<=tol
                else: ok=type(a)==type(e) and a==e
                if c.get("assumption"):
                    r.update(status="RISK" if not ok else "NA",actual=a,expect=e,evidence=c["assumption"]+" "+r["evidence"])
                elif "law" in c and "reference" in c:
                    r.update(status="PASS" if ok else "FAIL",actual=e,expect=a)
                else:
                    r.update(status="PASS" if ok else "FAIL",actual=a,expect=e)
        except Exception as ex: r["actual"]=str(ex)
        rows.append(r)
    if data.get("steps"):
        issue=info.get("blocked")
        rows.append(dict(id="browser-runtime",label="瀏覽器執行",group="control",level="P1",status="UNTESTED" if issue else "FAIL" if errors else "PASS",actual=issue or errors,evidence="report.json / info"))
    return report(rows,out,info)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("plan",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--target",default="")
    a=parser.parse_args()
    sys.exit(run(a.plan,a.out,a.target))


