"""Source-linked editable presentations. All lengths in layout overrides are slide fractions."""
import argparse, hashlib, io, json, math, re, shutil, subprocess, tempfile, unicodedata
from pathlib import Path
from collections import Counter
import pptx
from pptx import Presentation
from pptx.util import Pt
from pptx.enum.shapes import PP_PLACEHOLDER as PH
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_THEME_COLOR as Theme
try:
    import pymupdf as pdf
except ImportError:
    try:
        import fitz as pdf
    except ImportError:
        pdf = None

def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def normalize(t):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', str(t)).replace('\xad','')).casefold()

def layout_list(pr):
    return [l for m in pr.slide_masters for l in m.slide_layouts]

def box(sh):
    return tuple(int(v or 0) for v in (sh.left,sh.top,sh.width,sh.height))

def inspect(pr):
    w,h=pr.slide_width,pr.slide_height
    return {'points':[round(w/12700),round(h/12700)],'old_pages':len(pr.slides),
            'layouts':[{'index':i,'name':l.name,'slots':[
                [s.name,str(s.placeholder_format.type) if s.is_placeholder else 'decoration',
                 [round(a/b,3) for a,b in zip(box(s),(w,h,w,h))]] for s in l.shapes]}
                for i,l in enumerate(layout_list(pr))]}

def document(path):
    ext=path.suffix.lower()
    if ext=='.pdf':
        if pdf:
            with pdf.open(path) as d:
                if d.needs_pass: raise ValueError('encrypted PDF')
                return [p.get_text('text',sort=True) for p in d]
        return subprocess.check_output(['pdftotext','-layout',str(path),'-'],timeout=60).decode('utf8').split('\f')
    if ext=='.pptx':
        return ['\n'.join(sh.text for sh in s.shapes if sh.has_text_frame) for s in Presentation(path).slides]
    if ext=='.docx':
        import zipfile, xml.etree.ElementTree as ET
        with zipfile.ZipFile(path) as z:
            tree=ET.fromstring(z.read('word/document.xml'))
        return ['\n'.join(n.text or '' for n in tree.iter() if n.tag.endswith('}t'))]
    return path.read_text(encoding='utf-8-sig').split('\f')

def evidence(spec, base, cache, warn):
    p=(base/spec['file']).resolve()
    r=dict(spec)
    try:
        if p not in cache: cache[p]=(digest(p),document(p))
        r['sha256'],pages=cache[p]
        k=int(spec.get('page',1))
        if not 1<=k<=len(pages): raise ValueError('page out of range')
        query=normalize(spec.get('quote',''))
        r['match']='found' if query and query in normalize(pages[k-1]) else 'review'
        if r['match']!='found': warn.append('check excerpt or visual source '+spec['ref'])
    except Exception as e:
        r.update(match='unreadable',reason=str(e)); warn.append('read failed '+str(e))
    return r

def lines(t, size, width):
    return sum(max(1, math.ceil(sum(1 if unicodedata.east_asian_width(c) in 'WF' else .56 for c in line)
                  *size/max(1,width-8))) for line in str(t).split('\n'))

def paint(sh, content, size, floor, warn, font=None, accent=False, bold=False, inherit=False, color=None):
    w,h=sh.width/12700,sh.height/12700
    if not inherit:
        while size>floor and lines(content,size,w)*size*1.34>h-2: size-=1
        if lines(content,size,w)*size*1.34>h-2: warn.append('tight text '+str(content)[:55])
    tf=sh.text_frame;tf.clear();tf.word_wrap=True
    if not inherit:
        tf.margin_left=tf.margin_right=Pt(3);tf.margin_top=tf.margin_bottom=Pt(0)
        tf.auto_size=None;tf.vertical_anchor=MSO_ANCHOR.MIDDLE
    p=tf.paragraphs[0];p.text=str(content).replace('\n','\v')
    if not inherit:
        p.space_after=p.space_before=Pt(0);p.line_spacing=1.05
        p.alignment=PP_ALIGN.LEFT
        for run in p.runs:
            f=run.font;f.size=Pt(size);f.bold=bold
            if font:f.name=font
            if color:f.color.rgb=RGBColor.from_string(color)
            else:f.color.theme_color=Theme.ACCENT_1 if accent else Theme.TEXT_1

def picture(s, src, rect, base, warn):
    p=base/src['file']
    if p.suffix.lower()=='.pdf':
        if not pdf: raise RuntimeError('PyMuPDF needed for PDF crops')
        with pdf.open(p) as d:
            k=int(src['page'])
            if k<1 or k>len(d): raise ValueError('figure page')
            page=d[k-1]; clip=pdf.Rect(src['clip']) if 'clip' in src else page.rect
            if clip.is_empty or not page.rect.contains(clip): raise ValueError('figure crop outside page')
            z=min(3,3600/max(clip.width,clip.height))
            raw=page.get_pixmap(matrix=pdf.Matrix(z,z),clip=clip,alpha=False).tobytes('png')
    else: raw=p.read_bytes()
    from PIL import Image
    with Image.open(io.BytesIO(raw)) as im: iw,ih=im.size
    x,y,w,h=rect; scale=min(w/iw,h/ih)
    if 914400/scale<120: warn.append('low effective image resolution')
    pic=s.shapes.add_picture(io.BytesIO(raw),int(x+(w-iw*scale)/2),int(y+(h-ih*scale)/2),int(iw*scale),int(ih*scale))
    pic.name='Evidence | '+src['caption'][:90]
    return {'source_sha256':digest(p),'pixels':[iw,ih],'effective_ppi':round(914400/scale)}

def table(s, rows, rect, warn):
    if not rows or not rows[0] or any(len(r)!=len(rows[0]) for r in rows):raise ValueError('ragged table')
    t=s.shapes.add_table(len(rows),len(rows[0]),*rect).table
    for j,row in enumerate(rows):
        for k,value in enumerate(row):
            cell=t.cell(j,k);cell.text=str(value)
            size=min(18,max(12,int(rect[3]/12700/len(rows)/2)))
            if lines(value,size,rect[2]/12700/len(row)) * size * 1.35 > rect[3]/12700/len(rows)-6:
                warn.append('tight table cell '+str(value)[:35])
            cell.text_frame.paragraphs[0].font.size=Pt(size)
    t.first_row=True

def export(deck, out, pages, warn):
    exe=shutil.which('soffice') or shutil.which('libreoffice')
    if not exe and Path('C:/Program Files/LibreOffice/program/soffice.exe').exists():
        exe='C:/Program Files/LibreOffice/program/soffice.exe'
    if not exe: raise RuntimeError('LibreOffice not found')
    with tempfile.TemporaryDirectory() as td:
        subprocess.run([exe,'-env:UserInstallation='+Path(td).as_uri()+'/profile','--headless',
                        '--convert-to','pdf','--outdir',td,str(deck)],check=True,timeout=100,capture_output=True)
        f=out/(deck.stem+'.pdf');shutil.copyfile(Path(td)/f.name,f)
    res={'pdf':f.name,'sha256':digest(f)}
    if not pdf: warn.append('inspect PDF manually with pdftotext/pdftoppm');return res
    with pdf.open(f) as doc:
        if len(doc)!=len(pages):warn.append('render page count changed')
        res['pages']=len(doc);res['fonts']=sorted({font[3] for p in doc for font in p.get_fonts()})
        for i,p in enumerate(doc):
            p.get_pixmap(matrix=pdf.Matrix(1.35,1.35),alpha=False).save(str(out/f'page-{i+1:02}.png'))
            if i>=len(pages):continue
            content=normalize(p.get_text())
            for key in ['claim','citation']:
                if normalize(pages[i][key]) not in content:warn.append(f'page {i+1} check rendered {key}')
            if '\ufffd' in content or '□' in content:warn.append(f'page {i+1} inspect missing glyph')
    return res

def build(spec, base, out):
    out=out.resolve();out.mkdir(exist_ok=True,parents=True)
    path=(base/spec['template']).resolve() if spec.get('template') else None
    pr=Presentation(path) if path else Presentation()
    ls=layout_list(pr); w,h=pr.slide_width,pr.slide_height
    logs=[];warnings=[];cache={}
    if spec.get('count',len(spec['pages']))!=len(spec['pages']): raise ValueError('page count mismatch')
    if not path:warnings.append('default theme, verify template requirement')
    # Generate only from a template. Never apply this to an existing deck that must be edited.
    original=len(pr.slides)
    for old in list(pr.slides._sldIdLst):
        pr.part.drop_rel(old.rId);pr.slides._sldIdLst.remove(old)
    if not spec['pages']:raise ValueError('empty plan')
    for number,q in enumerate(spec['pages'],1):
        warn=[];claim=q['claim'];points=q.get('points',[]);sources=q['sources']
        refs=[evidence(e,base,cache,warn) for e in sources]
        if not refs:warn.append('no evidence')
        if not q.get('notes','').strip() or normalize(claim)==normalize(q['notes']):warn.append('weak speaker notes')
        cite='  ·  '.join(dict.fromkeys(r['ref'] for r in refs))
        values=' '.join([claim,*points,str(q.get('table','')),q.get('figure',{}).get('caption','')])
        nums=lambda t:set(re.findall(r'[−-]?\d+(?:[.,]\d+)?%?',unicodedata.normalize('NFKC',t).replace('−','-')))
        check=nums(values)-nums(' '.join(r.get('quote','')+' '+r['ref'] for r in refs))
        if check: warn.append('verify numerals against figures/source '+', '.join(sorted(check)))
        idx=int(q.get('layout',spec.get('layout',1 if len(ls)>1 else 0)))
        if not 0<=idx<len(ls): raise ValueError(f'page {number} layout index {idx}')
        s=pr.slides.add_slide(ls[idx]);title=s.shapes.title
        locked={PH.FOOTER,PH.DATE,PH.SLIDE_NUMBER,PH.HEADER}
        for ph in list(s.placeholders):
            if ph.placeholder_format.type not in locked|{PH.TITLE,PH.CENTER_TITLE}:
                ph._element.getparent().remove(ph._element)
        def rect(v):return tuple(round(a*b) for a,b in zip(v,(w,h,w,h)))
        font=spec.get('font');ink=spec.get('ink')
        def label(name,text,r,sz,minimum,accent=False,bold=False):
            sh=s.shapes.add_textbox(*r);sh.name=name
            paint(sh,text,sz,minimum,warn,font,accent,bold,color=ink)
            return sh
        if title is None:
            title=label('Claim',claim,rect([.058,.04,.884,.14]),30,20,False,True)
        else:
            paint(title,claim,30,21,warn,inherit=True)
        top=max(.20,(title.top+title.height)/h+.026)
        x,y,bw,bh=rect(q.get('body',spec.get('body',[.061,top,.878,.83-top])))
        if bh<=0 or bw<=0: raise ValueError('supply valid body area')
        if y<title.top+title.height:warn.append('body touches title')
        visual=q.get('figure') or q.get('table')
        if q.get('figure') and q.get('table'):raise ValueError('use one main visual')
        if not points and not visual:warn.append('no supporting detail')
        pw=int(bw*.36) if visual else bw
        if points:
            gap=round(h*.019)
            cap=min(int(.17*h), (bh-gap*(len(points)-1))//len(points))
            if cap<=0:raise ValueError('too many points')
            sy=y+max(0,(bh-(cap+gap)*len(points)+gap)//2)
            for k,t in enumerate(points):
                label(f'Argument {k+1}',t,(x,sy+(cap+gap)*k,pw,cap),22 if visual else 25,16,k==0,k==0)
        meta={}
        if visual:
            vx=x+int(bw*.402) if points else x
            titlebar=q['figure']['caption'] if 'figure' in q else q.get('caption','')
            caption_h=round(.082*h) if titlebar else 0
            r=(vx,y,x+bw-vx,bh-caption_h)
            if 'figure' in q:
                try:meta=picture(s,q['figure'],r,base,warn)
                except Exception as e:warn.append('missing figure '+str(e))
            else:table(s,q['table'],r,warn)
            if titlebar:label('Evidence caption',titlebar,(vx,y+bh-caption_h,r[2],caption_h),14,11)
        cr=rect(q.get('citation_box',spec.get('citation_box',[.061,.85,.878,.06])))
        if cr[1]<y+bh: warn.append('citation intersects body')
        label('Source locator',cite,cr,13,10)
        note=q['notes']+'\n\n'+cite
        if q.get('limit'):note+='\n'+q['limit']
        nf=s.notes_slide.notes_text_frame
        if nf is not None:nf.text=note
        else:warn.append('template lacks note placeholder')
        for sh in s.shapes:
            a,b,c,d=box(sh)
            if a<0 or b<0 or a+c>w+100 or b+d>h+100:warn.append('outside canvas '+sh.name)
        logs.append({**q,'slide':number,'layout_used':[idx,ls[idx].name],'citation':cite,'sources':refs,
                     'visual_checks':meta,'checks':warn})
        warnings+=['p%d '%number+t for t in warn]
    deck=out/'talk.pptx'
    if path==deck:raise ValueError('cannot overwrite source')
    pr.save(deck)
    again=Presentation(deck)
    for i,s in enumerate(again.slides):
        if not s.has_notes_slide or not s.notes_slide.notes_text_frame or normalize(logs[i]['notes']) not in normalize(s.notes_slide.notes_text_frame.text):
            warnings.append('check saved notes p'+str(i+1))
    report={'case_id':spec['case_id'],'deck':deck.name,'template_sha256':digest(path) if path else None,
            'change':f'Replaced {original} template sample slides with {len(logs)} authored slides',
            'deck_sha256':digest(deck),'python_pptx':pptx.__version__,'canvas_emu':[w,h],
            'audience':spec.get('audience'),'goal':spec.get('goal'),'pages':logs,'review':warnings,
            'status':'partial','uncertainty':spec.get('uncertainty',[])}
    save(out/'evidence.json',report)
    try:report['preview']=export(deck,out,logs,warnings)
    except Exception as e:warnings.append('render failed '+str(e))
    report['status']='review' if not warnings else 'partial'
    save(out/'evidence.json',report)
    print(json.dumps(dict(slides=len(logs),preview=report.get('preview',{}).get('pdf'),review=warnings),ensure_ascii=False))
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['inspect','index','build']);p.add_argument('input',type=Path)
    p.add_argument('dest',type=Path,nargs='?',default=Path('out'));a=p.parse_args()
    if a.action=='inspect':print(json.dumps(inspect(Presentation(a.input)),ensure_ascii=False,indent=2))
    elif a.action=='index':
        a.dest.mkdir(exist_ok=True,parents=True)
        for i,t in enumerate(document(a.input),1):
            (a.dest/f'p{i:03}.txt').write_text(t,encoding='utf8')
            print(i,len(t),t[:65].strip())
    else:build(json.loads(a.input.read_text(encoding='utf-8-sig')),a.input.resolve().parent,a.dest)

