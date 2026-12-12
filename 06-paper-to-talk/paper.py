"""Build a searchable, page-preserving reading index, then audit an authored talk plan."""
from pathlib import Path
import argparse,json,re
from deck import digest,document,normalize,save,build,evidence,pdf

MARK=re.compile(r'(?i)(?:\b(?:fig(?:ure)?s?|tables?|equation|eq)\.?\s*|[图表]\s*)S?\d+[a-z]?')
HEAD=re.compile(r'(?im)^\s*(?:\d+(?:\.\d+)*[.)]?\s+)?(?:abstract|introduction|materials and methods|methods|results|discussion|conclusions?|limitations?|supplement\w*|references|摘要|方法|结果|讨论|总结|局限性)[^\n]{0,60}')
def index(path,dest):
    raw=document(path);dest.mkdir(exist_ok=True,parents=True)
    data={'file':str(path),'sha256':digest(path),'pages':[]}
    d=pdf.open(path) if pdf and path.suffix.lower()=='.pdf' else None
    for n,text in enumerate(raw,1):
        anchors=[]
        for m in MARK.finditer(text):
            anchors.append({'label':m.group(),'around':text[max(0,m.start()-24):m.end()+100]})
        info={'page':n,'heads':[x.group().strip() for x in HEAD.finditer(text)],
              'check_image_or_ocr':len(text.strip())<65,'mentions':anchors}
        if d is not None:
            p=d[n-1]
            info['bounds_pt']=list(p.rect);info['rotation']=p.rotation
            info['image_regions_pt']=[list(b[:4]) for b in p.get_text('blocks') if b[6]==1]
            info['labels_pt']=[(b[:4],b[4][:115]) for b in p.get_text('blocks') if b[6]==0 and MARK.search(b[4][:36])]
            p.get_pixmap(matrix=pdf.Matrix(1,1)).save(str(dest/f'p{n:03}.png'))
        (dest/f'p{n:03}.txt').write_text(text,encoding='utf-8')
        data['pages'].append(info)
    if d:d.close()
    save(dest/'map.json',data)
    print(len(raw),'pages;',sum(len(q['mentions']) for q in data['pages']),'figure/table/equation mentions')

def audit(plan,base,dest):
    cache={};flags=[];links=[];roles=set()
    for n,p in enumerate(plan['pages'],1):
        checks=[];rr=[evidence(e,base,cache,checks) for e in p['sources']]
        if not rr:checks.append('no locators')
        roles.update(p.get('roles',[]))
        if not p.get('limit'):checks.append('add applicability boundary')
        if p.get('figure'):
            g=p['figure']
            if not any(x['file']==g['file'] and x.get('page')==g.get('page') for x in rr):
                checks.append('attach locator for the actual displayed panel')
        labels={normalize(m.group()).rstrip('.') for m in MARK.finditer(' '.join([p['claim'],*p.get('points',[]),p.get('caption',''),p.get('figure',{}).get('caption','')]))}
        hay=normalize(' '.join(q.get('quote','')+' '+q['ref'] for q in rr))
        for label in sorted(labels):
            if label not in hay:checks.append('verify panel label '+label)
        links.append({'slide':n,'claim':p['claim'],'sources':rr,'checks':checks})
        flags.extend('p%d '%n+s for s in checks)
    missing=sorted(set(plan.get('required_roles',[]))-roles)
    if missing:flags.append('check narrative gaps '+','.join(missing))
    save(dest/'traceability.json',dict(case_id=plan['case_id'],claims=links,review=flags))
    print('Review:',flags)
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('action',choices=['index','audit','build']);cli.add_argument('src',type=Path);cli.add_argument('out',type=Path)
    a=cli.parse_args();a.out.mkdir(exist_ok=True,parents=True)
    if a.action=='index':index(a.src,a.out)
    else:
        spec=json.loads(a.src.read_text(encoding='utf-8-sig'))
        audit(spec,a.src.resolve().parent,a.out)
        if a.action=='build':build(spec,a.src.resolve().parent,a.out)
