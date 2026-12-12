"""Plan a timed talk from a dependency graph of source-grounded propositions."""
import argparse, json, re, math
from pathlib import Path
from deck import save,build

def schedule(plan):
    cards=plan['cards']
    lut={p['id']:p for p in cards}
    if len(lut)!=len(cards):raise ValueError('nonunique ids')
    n=int(plan['count'])
    if n<1 or n>len(cards):raise ValueError('need exactly count distinct page propositions or more')
    # Prerequisites are the concepts a listener needs first, not merely related concepts.
    def need(k,stack=()):
        if k not in lut:raise ValueError('missing dependency '+k)
        if k in stack:raise ValueError('cycle '+' / '.join(stack+(k,)))
        return set.union({k},*(need(pre,stack+(k,)) for pre in lut[k].get('needs',[])))
    deps={k:need(k) for k in lut}
    mandatory=set().union(*(deps[k] for k,p in lut.items() if p.get('must')))
    if len(mandatory)>n:raise ValueError('required pages with prerequisites exceed count')
    focus=plan['audience']
    def score(k):
        c=lut[k];return c.get('fit',{}).get(focus,c.get('weight',1))
    kept=set(mandatory);ranking=[]
    while len(kept)<n:
        candidates=[k for k in lut if k not in kept and len(kept|deps[k])<=n]
        if not candidates:raise ValueError('no viable selection')
        def utility(k):
            group=deps[k]-kept
            return sum(score(i) for i in sorted(group))/len(group),score(k)
        k=max(candidates,key=utility)
        ranking.append([k,sorted(deps[k]-kept),round(utility(k)[0],3)])
        kept|=deps[k]
    ordered=[];remaining=[k for k in lut if k in kept]
    while remaining:
        k=min((i for i in remaining if deps[i]-{i}<=set(ordered)),key=lambda i:lut[i].get('order',list(lut).index(i)))
        ordered.append(k);remaining.remove(k)
    total=int(plan['seconds'])-int(plan.get('reserve',0))
    if not 0<total<=plan['seconds']:raise ValueError('reserve outside time budget')
    # Allocate whole seconds, respecting hard minima. Pace is an estimate for rehearsal.
    mins=[int(lut[k].get('min_s',10)) for k in ordered]
    weights=[float(lut[k].get('pace',max(.5,score(k)))) for k in ordered]
    left=total-sum(mins)
    if min(mins)<1 or min(weights)<=0 or left<0:raise ValueError('check minima and pace')
    ideal=[left*a/sum(weights) for a in weights]
    ts=[b+math.floor(a) for a,b in zip(ideal,mins)]
    for i in sorted(range(n),key=lambda i:ideal[i]%1,reverse=True)[:total-sum(ts)]:ts[i]+=1
    now=0;pages=[];questions=[];alerts=[];agenda=[]
    for index,(k,duration) in enumerate(zip(ordered,ts),1):
        p=lut[k].copy();talk=p['notes'];bridge=p.get('bridge','')
        if index<n and not bridge:alerts.append(k+' missing transition')
        if not p.get('limit'):alerts.append(k+' state evidence boundary')
        if not p.get('why'):alerts.append(k+' explain inclusion for this audience')
        if not p.get('strength'):alerts.append(k+' add evidence strength')
        if not p.get('sources'):raise ValueError(k+' needs a pinpoint source')
        script=talk+' '+bridge
        estimate=math.ceil(len(re.findall(r'[\u3400-\u9fff]',script))/plan.get('han_per_sec',3.6)+
                           len(re.findall(r"[a-zA-Z0-9]+(?:[.-][a-zA-Z0-9]+)*",script))/plan.get('words_per_sec',2.25))
        if estimate>duration:alerts.append(k+' rehearse or shorten')
        if index<n and p.get('next') and p['next']!=ordered[index]:alerts.append(k+' transition targets a different slide')
        agenda.append({'slide':index,'id':k,'claim':p['claim'],'start':now,'end':now+duration,
                       'seconds':duration,'estimated_speech_s':estimate,'why':p.get('why'),'strength':p.get('strength'),
                       'bridge':bridge,'limit':p.get('limit'),'depends_on':p.get('needs',[])})
        now+=duration
        p['notes']=f'[{now-duration}–{now} s] '+talk+('\n→ '+bridge if bridge else '')
        for q in p.get('qa',[]):
            if q['ref'] not in [x['ref'] for x in p['sources']]:raise ValueError(k+' answer locator not bound to page')
            questions.append(dict(q,slide=index,claim=p['claim'],limit=p.get('limit')))
            p['notes']+='\nQ  '+q['q']+'\nA  '+q['a']+' ['+q['ref']+']'
        pages.append(p)
    if not questions:alerts.append('prepare source-linked questions')
    return pages,dict(case_id=plan['case_id'],audience=focus,goal=plan['goal'],seconds=now,
                      reserved_seconds=plan.get('reserve',0),timeline=agenda,questions=questions,alerts=alerts,
                      required=sorted(mandatory),selections=ranking,
                      omitted=[dict(id=k,reason=c.get('omit_reason','lower marginal relevance within page budget'),
                                    fit=score(k),claim=c['claim']) for k,c in lut.items() if k not in kept])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('plan',type=Path);p.add_argument('dest',type=Path)
    p.add_argument('--outline',action='store_true');a=p.parse_args()
    plan=json.loads(a.plan.read_text(encoding='utf-8-sig'))
    pages,run=schedule(plan);a.dest.mkdir(exist_ok=True,parents=True)
    save(a.dest/'run-of-show.json',run)
    script=['# '+plan['goal'],'',plan['audience']]
    for t,u in zip(run['timeline'],pages):
        script+=['',f"## {t['slide']} · {u['claim']}",'',u['notes'],'',u.get('limit','')]
    (a.dest/'rehearsal.md').write_text('\n'.join(script)+'\n',encoding='utf-8')
    print('Timed path',[(v['id'],v['seconds']) for v in run['timeline']],run['alerts'])
    if not a.outline:build(dict(plan,pages=pages),a.plan.resolve().parent,a.dest)
