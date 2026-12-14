"""Evidence ledger. Trusted operator inputs only. No publication or execution of media."""
import argparse, hashlib, json, math, re, shutil, datetime
from pathlib import Path

def digest(data):
    return hashlib.sha256(data).hexdigest()

def hashfile(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def save(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')

def key(obj):
    return digest(json.dumps(obj,sort_keys=True,ensure_ascii=False,allow_nan=False).encode())

def evaluate(c,day):
    k=c['kind']
    a=c.get('actual')
    e=c.get('expected')
    if not c.get('evidence') or a is None or e is None:
        return 'UNTESTED'
    if k in ('price','version','availability') and not c.get('expires'):
        return 'UNTESTED'
    if c.get('expires') and day>datetime.date.fromisoformat(c['expires']):
        return 'STALE'
    if k=='scope':
        if not isinstance(a,list) or not isinstance(e,list) or not e:
            return 'UNTESTED'
        ok=set(e)<=set(a)
    elif k=='shadow':
        # horizontal vectors, from object towards source and towards shadow tip
        x,y=map(float,a)
        u,v=map(float,e)
        length=math.hypot(x,y)*math.hypot(u,v)
        if not length:return 'UNTESTED'
        ok=(x*u+y*v)/length <= -math.cos(math.radians(float(c.get('tol',1))))
    elif k=='moon':
        # elongation at observer, degrees, distant light source approximation
        ok=0<=e<=180 and 0<=a<=1 and abs(a-(1-math.cos(math.radians(e)))/2)<=c.get('tol',.02)
    elif k=='pipe':
        # static communicating vessels, identical liquid and surface pressure
        if not c.get('equilibrium') or len(a)<2:return 'UNTESTED'
        ok=max(a)-min(a)<=e
    elif k=='number':
        ok=abs(a-e)<=c.get('tol',0)
    elif k in ('claim','price','version','availability','origin','interface','species','subtitle','animation','thumbnail','narration','review'):
        ok=a==e
    else:
        raise ValueError('Unknown comparison '+k)
    return 'PASS' if ok else 'FAIL'

def audit(plan,out,media=None,qc=None,previous=None):
    p=read(plan)
    day=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()
    channel=p.get('channel','other')
    checks=p['checks']
    media_hash=hashfile(media) if media else p.get('revision')
    if not media_hash:raise ValueError('media or revision required')
    if qc:
        q=read(qc)
        if not media or hashfile(Path(q['probe']['file']))!=media_hash or not q['probe'].get('video_codec'):
            raise ValueError('QC media mismatch')
        for i,x in enumerate(q['issues']):
            decision=p.get('qc_reviews',{}).get(key([media_hash,x]),{})
            if decision.get('reviewer') and decision.get('evidence') and decision.get('confirmed_defect') in (True,False):
                checks.append(dict(id=f'QC-{i+1}',gate='G7',kind='review',actual=decision['confirmed_defect'],expected=False,
                    evidence=decision,time=x['timecode'],raw=x))
                continue
            checks.append(dict(id=f'QC-{i+1}',gate='G7',kind='review',actual=x['issue'],expected=None,
                time=x['timecode'],evidence=x['method'],level='P1' if x['severity']=='FAIL' else 'P2',
                review_key=key([media_hash,x]),action='inspect frames and sound before editing',raw=x))
    prior=read(previous/'issues.json') if previous else {}
    decisions=read(previous/'decisions.json') if previous and (previous/'decisions.json').exists() else []
    muted={k for k,d in {d['fingerprint']:d for d in decisions}.items() if d['choice']=='mute'}
    rows={}
    for c in checks:
        id=c['id']
        if not re.fullmatch(r'[\w.-]+',id) or id in rows or c['gate'] not in ['G'+str(i) for i in range(1,9)]:
            raise ValueError('invalid or duplicate check '+id)
        level=c.get('level','P1')
        if level not in ('P0','P1','P2','P3'):raise ValueError('invalid severity')
        st=evaluate(c,day)
        fp=key([media_hash,channel,p.get('model'),c,st])
        rows[id]=dict(c,status=st,level=level,fingerprint=fp,prompt=st!='PASS' and fp not in muted,
                      permission='review' if 'raw' in c else 'red')
    gates={}
    for i in range(1,9):
        g='G'+str(i)
        states=[r['status'] for r in rows.values() if r['gate']==g]
        gates[g]='FAIL' if 'FAIL' in states else 'PASS' if states and all(x=='PASS' for x in states) else 'UNTESTED'
    reg={i:[prior.get(i,{}).get('status'),rows.get(i,{}).get('status')] for i in sorted(rows.keys()|prior.keys())
         if prior.get(i,{}).get('status')!=rows.get(i,{}).get('status')}
    missing=[i for i in prior if i not in rows]
    result=dict(channel=channel,revision=media_hash,day=str(day),gates=gates,removed=missing,
        status='CHECKS_PASS' if not missing and set(gates.values())=={'PASS'} else 'HOLD')
    out.mkdir(parents=True,exist_ok=False)
    save(out/'issues.json',rows)
    save(out/'decisions.json',[d for d in decisions if d['fingerprint'] in muted and any(r['fingerprint']==d['fingerprint'] for r in rows.values())])
    save(out/'summary.json',result)
    save(out/'plan.json',read(plan))
    (out/'regression-report.md').write_text('# 前後狀態\n\n'+'\n\n'.join(f'{i} {a} → {b}' for i,(a,b) in reg.items()),encoding='utf8')
    (out/'verification-report.md').write_text('# '+channel+' / '+result['status']+'\n\n'+str(gates)+'\n\n'+'\n\n'.join(
        f"{r['gate']} {i} {r['level']} {r['status']} {r.get('time','')} {r.get('actual')} → {r.get('expected')} · {r.get('evidence','缺證')}" for i,r in rows.items()),encoding='utf8')
    render(out,rows)
    return result

def render(out,rows):
    items=[x for x in rows.values() if x['prompt']]
    if not items:return
    html=(Path(__file__).parent.parent/'references/review.html').read_text(encoding='utf-8-sig')
    (out/'review.html').write_text(html.replace('/*DATA*/',json.dumps(sorted(items,key=lambda x:x['level']),ensure_ascii=False).replace('<',r'\u003c')),encoding='utf8')

def decide(out,ids,choice,note):
    rows=read(out/'issues.json')
    records=read(out/'decisions.json')
    if not note.strip():raise ValueError('decision reason required')
    for i in ids:
        r=rows[i]
        if r['status']=='PASS':raise ValueError('no issue')
        records.append(dict(id=i,fingerprint=r['fingerprint'],choice=choice,note=note,at=datetime.datetime.now().isoformat()))
    save(out/'decisions.json',records)

def edit(out,id,target,candidate,approved,restore=False):
    # One explicitly approved text replacement. Never execute JSON-supplied paths.
    r=read(out/'issues.json')[id]
    d=[x for x in read(out/'decisions.json') if x['id']==id and x['fingerprint']==r['fingerprint']]
    if not d or d[-1]['choice'] not in ('fix','custom') or approved!=id or r['status']!='FAIL':
        raise ValueError('explicit issue approval required')
    if target.is_symlink() or target.suffix.lower() not in ('.md','.txt','.srt','.vtt','.html','.svg','.json'):
        raise ValueError('unsupported target')
    folder=out/'backups'/r['fingerprint']
    if restore:
        state=read(folder/'state.json')
        if str(target.resolve())!=state['path'] or hashfile(target)!=state['after'] or hashfile(folder/'original')!=state['before']:
            raise ValueError('changed since edit')
        shutil.copyfile(folder/'original',target)
        return
    data=target.read_bytes()
    old,new=r['old'].encode(),r['new'].encode()
    if not old or data.count(old)!=1 or digest(data)!=r['sha256'] or candidate.read_bytes()!=data.replace(old,new):
        raise ValueError('stale or unrelated modification')
    folder.mkdir(parents=True)
    (folder/'original').write_bytes(data)
    save(folder/'state.json',dict(path=str(target.resolve()),before=digest(data),after=digest(data.replace(old,new))))
    target.write_bytes(data.replace(old,new))

def main():
    cli=argparse.ArgumentParser()
    sub=cli.add_subparsers(dest='cmd',required=True)
    imp=sub.add_parser('import-audit')
    imp.add_argument('report',type=Path)
    imp.add_argument('out',type=Path)
    a=sub.add_parser('audit')
    a.add_argument('plan',type=Path)
    for opt in ['media','qc','previous']:a.add_argument('--'+opt,type=Path)
    b=sub.add_parser('decide')
    b.add_argument('choice',choices=['fix','keep','defer','investigate','mute','skip','custom','sample'])
    b.add_argument('note')
    b.add_argument('ids',nargs='+')
    c=sub.add_parser('edit')
    c.add_argument('id')
    c.add_argument('target',type=Path)
    c.add_argument('--candidate',type=Path)
    c.add_argument('--approved',required=True)
    c.add_argument('--restore',action='store_true')
    for cmd in [a,b,c]:cmd.add_argument('out',type=Path)
    x=vars(cli.parse_args())
    cmd=x.pop('cmd')
    if cmd=='import-audit':
        data=read(x['report'])
        checks=[]
        for i,r in enumerate(data['rows']):
            if r['status']=='NA':continue
            checks.append(dict(id='item-'+str(i+1),label=str(r['id'])+' '+r.get('label',''),kind='review',gate='G5',
                level=r.get('level','P1'),expected='PASS',actual=None if r['status']=='UNTESTED' else r['status'],
                evidence=dict(row=r,report=hashfile(x['report']))))
        x['out'].mkdir(parents=True,exist_ok=False)
        plan=x['out']/'input.json'
        save(plan,dict(revision=hashfile(x['report']),checks=checks))
        audit(plan,x['out']/'review')
        return 0 if data['verdict']=='PASS' else 2
    if cmd=='audit':
        result=audit(**x)
        print(json.dumps(result))
        return 0 if result['status']=='CHECKS_PASS' else 2
    if cmd=='edit':edit(**x)
    else:decide(**x)
    return 0
if __name__=='__main__':raise SystemExit(main())
