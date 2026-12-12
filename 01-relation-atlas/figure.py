"""Evidence-indexed editable SVG compiler and patcher. Python 3.9+."""
import argparse
import csv
import hashlib
import json
import math
import re
import shutil
import struct
import subprocess
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from vocabulary import STYLES, check_domain

S = "{http://www.w3.org/2000/svg}"
ET.register_namespace("", S[1:-1])
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
ET.register_namespace("inkscape", "http://www.inkscape.org/namespaces/inkscape")
INK = "#153147"
ACCENT = "#086c77"
WHITE = "#ffffff"


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def el(parent, tag, **attrs):
    return ET.SubElement(parent, S + tag, {k.replace("_","-"):str(v)
                                           for k,v in attrs.items() if v is not None})


def pts(points):
    return " ".join(f"{x:g},{y:g}" for x,y in points)


def estimate(s, size):
    return size * sum(1 if unicodedata.east_asian_width(c) in "WF"
                      else .84 if c in "MW@" else .32 if c in " il." else .59 for c in s)


def label(g,x,y,s,size=18,ink=INK,bold=False,anchor="middle",italic=False):
    lines = s.split("\n")
    for i,line in enumerate(lines):
        t = el(g, "text", x=x, y=y+(i-(len(lines)-1)/2)*1.24*size+.34*size,
               font_size=size, font_weight="bold" if bold else "normal",
               font_style="italic" if italic else "normal", fill=ink, text_anchor=anchor)
        t.text = line


def line(g, coords, style, width=2.5):
    # Explicit geometry avoids marker scaling and clipped terminal bars.
    color, end, dash, _ = style
    (x0,y0),(x,y) = coords[-2:]
    d = math.hypot(x-x0,y-y0)
    need(d>0, "coincident final waypoints")
    u,v = (x-x0)/d, (y-y0)/d
    r = min(4.5*width,d*.75)
    def offset(a,b):
        return x-u*a-v*b, y-v*a+u*b
    path = coords[:-1]+[offset(.85*r,0)] if end=="tip" else coords
    el(g,"polyline",points=pts(path),stroke=color,stroke_width=width,
       stroke_linejoin="round",stroke_dasharray=dash,fill="none")
    if end=="tip":
        el(g,"polygon",points=pts([(x,y),offset(r,.53*r),offset(r,-.53*r)]),fill=color)
    elif end=="bar":
        el(g,"polyline",points=pts([offset(0,3*width),offset(0,-3*width)]),
           stroke=color,stroke_width=1.5*width,fill="none")
    elif end=="open":
        el(g,"polyline",points=pts([offset(r,.6*r),(x,y),offset(r,-.6*r)]),
           stroke=color,stroke_width=width,fill="none")
    elif end=="dot":
        el(g,"circle",cx=x,cy=y,r=width*1.8,fill=color)


def centered(node):
    x,y,w,h=node["box"]
    return x+w/2,y+h/2


def port(node, side, towards):
    x,y,w,h=node["box"]
    cx,cy=centered(node)
    if side:
        need(side in {"N","S","E","W"},"port must be N/S/E/W")
        return {"N":(cx,y),"S":(cx,y+h),"E":(x+w,cy),"W":(x,cy)}[side]
    dx,dy=towards[0]-cx,towards[1]-cy
    need(dx or dy,"coincident centers require explicit ports and via")
    u,v=abs(2*dx/w),abs(2*dy/h)
    shape=node.get("shape")
    scale=math.hypot(u,v) if shape=="ellipse" else u+v if shape=="diamond" else max(u,v)
    return cx+dx/scale,cy+dy/scale


def hits(a,b,box):
    # Segment intersects interior of a third node (Liang-Barsky).
    x,y,w,h=box
    lo,hi=0,1
    for q,r,left,right in ((a[0],b[0],x,x+w),(a[1],b[1],y,y+h)):
        if q==r:
            if not left<q<right:
                return False
        else:
            t,z=sorted(((left-q)/(r-q),(right-q)/(r-q)))
            lo,hi=max(t,lo),min(z,hi)
    return lo<hi


def patch(base, edits, log):
    raw=base.read_bytes()
    need(b"<!ENTITY" not in raw.upper(),"expand references to inert SVG locally first")
    root=ET.fromstring(raw)
    need(root.tag==S+"svg","base must be a standalone SVG")
    for a in root.iter():
        need(a.tag.split("}")[-1] not in ("script","foreignObject"),"active SVG unsupported")
        for k,v in a.attrib.items():
            need(not k.lower().startswith("on"),"active attributes unsupported")
            if k.endswith("href"):
                need(v.startswith(("#","data:image/png","data:image/jpeg")),"embed linked media first")
    for edit in edits:
        matches=[e for e in root.iter() if e.get("id")==edit["id"]]
        need(len(matches)==1,"expected a unique base id "+edit["id"])
        target=matches[0]
        if "child" in edit:
            children=list(target.iter(S+edit.get("tag","text")))
            target=children[edit["child"]]
        key=edit["attr"]
        need(key in ("text","x","y","cx","cy","r","rx","ry","width","height","d","points",
                     "fill","stroke","stroke-width","stroke-dasharray","transform","font-size",
                     "font-family","opacity","style","marker-end","marker-start"),"unsupported attribute")
        if key=="text":
            need(target.tag in [S+"text",S+"tspan"] and not len(target),"select leaf text")
            old=target.text
        else:
            old=target.get(key)
        need(old==edit["before"],f"base mismatch {edit['id']} {key} found {old!r}")
        if key=="text":
            target.text=str(edit["after"])
        else:
            target.set(key,str(edit["after"]))
        log.append(edit)
    return root


def bind(p,folder):
    for a in p.get("nodes",[])+p.get("notes",[]):
        if "table" not in a:
            continue
        data=a["table"]
        src=folder/data["file"]
        with src.open(encoding="utf-8-sig",newline="") as f:
            rows=list(csv.DictReader(f,delimiter="\t" if src.suffix.lower()==".tsv" else ","))
        matches=[(i,r) for i,r in enumerate(rows,2) if all(r[k]==str(v) for k,v in data["match"].items())]
        need(len(matches)==1,"expected one data row: "+a["id"])
        idx,row=matches[0]
        need("{value}" in a["label"],"bind {value} in label: "+a["id"])
        value=row[data["column"]]
        need(value and value.strip().lower() not in {"na","n/a","nan","null","-"},"missing value: "+a["id"])
        data.update(row=idx,sha256=digest(src),value=value,template=a["label"])
        a["label"]=a["label"].replace("{value}",value)


def draw(p,base,log,warn):
    nodes=p.get("nodes",[])
    edges=p.get("edges",[])
    zones=p.get("zones",[])
    notes=p.get("notes",[])
    contours=p.get("contours",[])
    edits=p.get("edits",[])
    items=zones+nodes+edges+notes+contours
    need(items or edits or base,"empty plan")
    for a in items+edits:
        need(a.get("src") and p["sources"].get(a["src"]),"unmapped evidence "+a["id"])
    if base:
        root=patch(base,edits,log)
        vb=root.get("viewBox")
        if vb:
            ox,oy,w,h=map(float,re.split(r"[\s,]+",vb.strip()))
        else:
            ox=oy=0
            w,h=(float(root.get(k,"").removesuffix("px")) for k in ("width","height"))
    else:
        need(not edits,"edits require --base")
        ox=oy=0
        w,h=p["size"]
        root=ET.Element(S+"svg",width=str(w),height=str(h),viewBox=f"0 0 {w} {h}")
        el(root,"rect",width=w,height=h,fill=WHITE)
    need(w>0 and h>0,"invalid extent")
    ids=[n.get("id") for n in root.iter() if n.get("id") is not None]+[i["id"] for i in items]
    need(len(ids)==len(set(ids)),"duplicate identifier")
    for i in items:
        need(re.fullmatch("[A-Za-z_][A-Za-z0-9_.-]*",i["id"]),"invalid new ID "+i["id"])
    nm={a["id"]:a for a in nodes}
    zm={a["id"]:a for a in zones}
    for e in edges:
        need(e["a"] in nm and e["b"] in nm,"unknown endpoint "+e["id"])
    check_domain(p,nm,zm,warn)
    styles=dict(STYLES)
    styles.update(p.get("styles",{}))
    font=p.get("font","DejaVu Sans, Noto Sans CJK SC, sans-serif")
    def layer(tag):
        key="layer-"+tag
        while key in ids:
            key+="-rev"
        ids.append(key)
        group=el(root,"g",id=key,font_family=font)
        group.set("{http://www.inkscape.org/namespaces/inkscape}groupmode","layer")
        group.set("{http://www.inkscape.org/namespaces/inkscape}label",tag)
        return group
    def group(parent,a):
        return el(parent,"g",id=a["id"],data_src=a["src"],data_kind=a.get("kind"))
    def bounds(x,y,dx,dy,name):
        if x<ox or y<oy or x+dx>ox+w or y+dy>oy+h:
            warn.append("outside canvas: "+name)
    for a in zones+nodes:
        x,y,b,d=a["box"]
        need(b>0 and d>0,"negative or empty box "+a["id"])
        bounds(x,y,b,d,a["id"])
        if a.get("zone"):
            u,v,r,s=zm[a["zone"]]["box"]
            if not (u<=x and v<=y and x+b<=u+r and y+d<=v+s):
                warn.append("outside declared zone: "+a["id"])
    if zones:
        z=layer("regions")
        for a in zones:
            x,y,b,d=a["box"]
            g=group(z,a)
            c=a.get("color",ACCENT)
            el(g,"rect",x=x,y=y,width=b,height=d,rx=a.get("rx",12),
               fill=a.get("fill","#f1f6fa"),stroke=a.get("stroke","none"))
            if a.get("kind")=="membrane":
                for shift in (-6,6):
                    el(g,"line",x1=x,y1=y+d/2+shift,x2=x+b,y2=y+d/2+shift,stroke=c,stroke_width=2)
            if a.get("label"):
                label(g,x+14,y+19,a["label"],a.get("fs",16),c,True,"start")
    if contours:
        z=layer("contours")
        for a in contours:
            need(a["d"].strip().startswith(("m","M")),"invalid SVG path: "+a["id"])
            el(group(z,a),"path",d=a["d"],stroke=a.get("color",INK),fill=a.get("fill","none"),
               stroke_width=a.get("lw",1.8),stroke_linejoin="round",stroke_linecap="round")
    if nodes:
        z=layer("entities")
        for i,a in enumerate(nodes):
            x,y,b,d=a["box"]
            for other in nodes[:i]:
                u,v,r,s=other["box"]
                if max(x,u)<min(x+b,u+r) and max(y,v)<min(y+d,v+s):
                    warn.append("node overlap: "+a["id"]+" "+other["id"])
            g=group(z,a)
            if "anchor_id" in a:
                need(any(e.get("id")==a["anchor_id"] and e is not g for e in root.iter()),
                     "missing original element "+a["anchor_id"])
                g.set("data-anchor",a["anchor_id"])
                continue
            X,Y=centered(a)
            color=a.get("color",ACCENT)
            style=dict(fill=a.get("fill",WHITE),stroke=color,stroke_width=a.get("lw",2))
            shape=a.get("shape","rect")
            if shape=="ellipse":
                el(g,"ellipse",cx=X,cy=Y,rx=b/2,ry=d/2,**style)
            elif shape=="diamond":
                el(g,"polygon",points=pts([(X,y),(x+b,Y),(X,y+d),(x,Y)]),**style)
            elif shape=="tank":
                k=min(d*.13,12)
                el(g,"path",d=f"M{x} {y+k} Q{X} {y-k} {x+b} {y+k} V{y+d-k} Q{X} {y+d+k} {x} {y+d-k} Z",**style)
                el(g,"path",d=f"M{x} {y+k} Q{X} {y+3*k} {x+b} {y+k}",fill="none",stroke=color)
            else:
                need(shape in ("rect","pill","complex","text"),"unknown shape "+shape)
                if shape!="text":
                    el(g,"rect",x=x,y=y,width=b,height=d,rx=d/2 if shape=="pill" else a.get("rx",8),**style)
                if shape=="complex":
                    el(g,"rect",x=x+5,y=y+5,width=b-10,height=d-10,rx=5,stroke=color,fill="none")
            lines=a["label"].split("\n")
            size=a.get("fs",18)
            spare=.58 if shape=="diamond" else .83 if shape=="ellipse" else .92
            if max(estimate(t,size) for t in lines)>b*spare or len(lines)*size*1.24>d*spare:
                warn.append("check label fit: "+a["id"])
            label(g,X,Y,a["label"],size,a.get("ink",INK),a.get("bold",True),italic=a.get("italic",False))
    used=[]
    if edges:
        z=layer("relations")
        for a in edges:
            kind=a["kind"]
            need(kind in styles,"unknown relation "+kind)
            if kind not in used:
                used.append(kind)
            u,v=nm[a["a"]],nm[a["b"]]
            via=a.get("via",[])
            if u is v:
                need(len(via)>=2,"self loop needs two waypoints")
            start=port(u,a.get("out"),via[0] if via else centered(v))
            stop=port(v,a.get("in"),via[-1] if via else centered(u))
            coords=[start,*via,stop]
            for xy in coords:
                bounds(*xy,0,0,a["id"])
            for node in nodes:
                if node is not u and node is not v and any(hits(b,c,node["box"]) for b,c in zip(coords,coords[1:])):
                    warn.append("reroute "+a["id"]+" across "+node["id"])
            g=group(z,a)
            g.set("data-from",a["a"])
            g.set("data-to",a["b"])
            line(g,coords,styles[kind],a.get("lw",2.5))
            if a.get("label"):
                fs=a.get("fs",15)
                x,y=a.get("at",[(start[0]+stop[0])/2,(start[1]+stop[1])/2-14])
                label(g,x,y,a["label"],fs,styles[kind][0])
    if notes:
        z=layer("notes")
        for a in notes:
            size=a.get("fs",17)
            x,y=a["at"]
            width=max(estimate(s,size) for s in a["label"].split("\n"))
            height=len(a["label"].split("\n"))*size*1.24
            anchor=a.get("anchor","start")
            bounds(x-width*{"start":0,"middle":.5,"end":1}[anchor],y-height/2,width,height,a["id"])
            label(group(z,a),x,y,a["label"],size,a.get("color",INK),a.get("bold",False),anchor)
    legend={}
    if used:
        z=layer("key")
        x0,y=p.get("legend",[ox+24,oy+h-25])
        x=x0
        for kind in used:
            style=styles[kind]
            need(style[1] in {"tip","bar","open","dot","plain"},"unknown terminal "+style[1])
            s=p.get("key",{}).get(kind,style[-1])
            width=50+estimate(s,15)
            if x+width>ox+w-8:
                x=x0
                y+=28
            bounds(x,y-10,width,20,"legend "+kind)
            g=el(z,"g",data_kind=kind)
            line(g,[(x,y),(x+36,y)],style)
            label(g,x+46,y,s,15,INK,anchor="start")
            legend[kind]=[style[0],style[1],style[2],s]
            x+=width+24
    if p.get("symbols"):
        z=layer("symbols")
        for sym in p["symbols"]:
            node=nm[sym["sample"]]
            x,y=sym["at"]
            sample=next(g for g in root.iter(S+"g") if g.get("id")==node["id"])
            g=el(z,"g",data_sample=node["id"],data_src=node["src"])
            u,v,b,d=node["box"]
            scale=min(40/b,19/d)
            icon=el(g,"g",transform=f"translate({x+20} {y}) scale({scale}) translate({-u-b/2} {-v-d/2})")
            for child in sample:
                if child.tag!=S+"text":
                    clone=ET.fromstring(ET.tostring(child))
                    clone.set("stroke-width",str(1.5/scale))
                    icon.append(clone)
            label(g,x+46,y,sym["label"],15,INK,anchor="start")
            bounds(x,y-11,48+estimate(sym["label"],15),22,"symbol "+node["id"])
    return root,legend,[w,h]


def fallback_svg(svg):
    """Older MuPDF drops polyline dashes. Flatten just the derived preview strokes."""
    root=ET.parse(svg).getroot()
    for e in root.iter(S+"polyline"):
        pattern=e.attrib.get("stroke-dasharray")
        if not pattern or pattern=="none":
            continue
        lengths=[float(x) for x in re.split(r"[\s,]+",pattern.strip())]
        if not lengths or min(lengths)<.25:
            continue
        raw=list(map(float,re.split(r"[\s,]+",e.get("points").strip())))
        points=list(zip(raw[::2],raw[1::2]))
        commands=[]
        i=0
        remain=lengths[0]
        for (x,y),(tx,ty) in zip(points,points[1:]):
            total=math.hypot(tx-x,ty-y)
            q=0
            while q<total-1e-7:
                need(len(commands)<50000,"too many preview dashes")
                s=min(remain,total-q)
                def pos(t):
                    return f"{x+t*(tx-x)/total:g} {y+t*(ty-y)/total:g}"
                if i%2==0:
                    commands.append(f"M{pos(q)} L{pos(q+s)}")
                q+=s
                remain-=s
                if remain<=1e-7:
                    i+=1
                    remain=lengths[i%len(lengths)]
        e.attrib.pop("points")
        e.attrib.pop("stroke-dasharray")
        e.tag=S+"path"
        e.set("d"," ".join(commands))
    return ET.tostring(root,encoding="utf-8")


def export(svg,dpi,report):
    pdf=svg.with_suffix(".pdf")
    png=svg.with_suffix(".png")
    errors=[]
    for method in ("inkscape","rsvg-convert","cairosvg","pymupdf","soffice"):
        try:
            if method=="inkscape":
                if not shutil.which(method):
                    continue
                for f in (pdf,png):
                    command=[method,str(svg),"--export-filename="+str(f),"--export-dpi="+str(dpi)]
                    subprocess.run(command,check=True,timeout=60,capture_output=True)
            elif method=="rsvg-convert":
                if not shutil.which(method):
                    continue
                for kind,f in (("pdf",pdf),("png",png)):
                    command=[method,"--format",kind,"--output",str(f)]
                    if kind=="png":
                        command.extend(["--zoom",str(dpi/96)])
                    subprocess.run(command+[str(svg)],check=True,timeout=60,capture_output=True)
            elif method=="soffice":
                office=shutil.which("soffice") or shutil.which("libreoffice")
                need(office and shutil.which("pdftoppm"),"need LibreOffice and pdftoppm for fallback")
                with tempfile.TemporaryDirectory() as d:
                    home=Path(d).resolve()
                    subprocess.run([office,"-env:UserInstallation="+(home/"profile").as_uri(),
                                    "--headless","--convert-to","pdf:draw_pdf_Export","--outdir",
                                    str(home),str(svg.resolve())],check=True,capture_output=True,timeout=75)
                    shutil.copyfile(home/pdf.name,pdf)
                subprocess.run(["pdftoppm","-png","-singlefile","-r",str(dpi),str(pdf),str(svg.with_suffix(""))],
                               check=True,capture_output=True,timeout=60)
                errors.append("Office fallback: check PDF page extent, fonts and stroke styles")
            elif method=="cairosvg":
                import cairosvg
                data=svg.read_bytes()
                cairosvg.svg2pdf(bytestring=data,write_to=str(pdf))
                cairosvg.svg2png(bytestring=data,write_to=str(png),scale=dpi/96)
            else:
                try:
                    import pymupdf as fitz
                except ImportError:
                    import fitz
                with fitz.open("svg",fallback_svg(svg)) as doc:
                    # MuPDF treats SVG unitless geometry as points. Normalize CSS px to 72 pt/in.
                    units=ET.parse(svg).getroot().get("width","")
                    physical=re.fullmatch(r"([0-9.]+)(mm|cm|pt|in|px)?",units)
                    scale=.75
                    if physical:
                        n,u=physical.groups()
                        scale=float(n)*{"mm":72/25.4,"cm":72/2.54,"pt":1,"in":72,
                                        "px":.75,None:.75}[u]/doc[0].rect.width
                    with fitz.open("pdf",doc.convert_to_pdf()) as vec,fitz.open() as output:
                        r=vec[0].rect
                        page=output.new_page(width=r.width*scale,height=r.height*scale)
                        page.show_pdf_page(page.rect,vec,0)
                        output.save(str(pdf),deflate=True)
                        page.get_pixmap(dpi=dpi).save(str(png))
                errors.append("MuPDF fallback: inspect fonts, baselines, style and non-Latin glyphs")
            need(pdf.read_bytes()[:5]==b"%PDF-","invalid PDF")
            raw=png.read_bytes()[:24]
            need(raw[:8]==b"\x89PNG\r\n\x1a\n","invalid PNG")
            report.update(renderer=method,png_pixels=struct.unpack(">II",raw[16:24]),dpi_requested=dpi)
            try:
                from PIL import Image
                with Image.open(png) as im:
                    im.load()
                    report["png_mode"]=im.mode
                    report["nonuniform"]=any(lo!=hi for lo,hi in im.convert("RGB").getextrema())
                    im.save(png,dpi=(dpi,dpi))
            except Exception as e:
                errors.append("PNG pHYs not confirmed: "+str(e))
            if shutil.which("pdffonts"):
                report["pdf_fonts"]=subprocess.run(["pdffonts",str(pdf)],capture_output=True,text=True,timeout=15).stdout
            report.update(sha256_pdf=digest(pdf),sha256_png=digest(png))
            break
        except Exception as e:
            errors.append(method+" "+str(e))
    report["render_notes"]=errors


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan",type=Path)
    ap.add_argument("folder",type=Path)
    ap.add_argument("--base",type=Path)
    ap.add_argument("--name",default="figure")
    ap.add_argument("--dpi",default=300,type=int)
    ap.add_argument("--width-mm",type=float)
    args=ap.parse_args()
    need(72<=args.dpi<=1200 and re.fullmatch(r"[\w.-]+",args.name),"check dpi and basename")
    p=json.loads(args.plan.read_text(encoding="utf-8-sig"))
    args.folder.mkdir(exist_ok=True,parents=True)
    svg=args.folder/(args.name+".svg")
    need(not args.base or svg.resolve()!=args.base.resolve(),"never overwrite base")
    log,warn=[],[]
    bind(p,args.plan.parent)
    root,key,size=draw(p,args.base,log,warn)
    if args.width_mm is not None:
        need(1<=args.width_mm<=1200,"check physical width")
        if "viewBox" not in root.attrib:
            root.set("viewBox",f"0 0 {size[0]} {size[1]}")
        root.set("width",f"{args.width_mm:g}mm")
        root.set("height",f"{args.width_mm*size[1]/size[0]:.6f}mm")
    ET.ElementTree(root).write(svg,encoding="utf-8",xml_declaration=True)
    ET.parse(svg)
    report=dict(case_id=p.get("case_id"),view_size=size,changes=log,warnings=warn,
                legend=key,sha256_svg=digest(svg),font_requested=p.get("font","DejaVu Sans, Noto Sans CJK SC, sans-serif"),
                base_sha256=digest(args.base) if args.base else None,source_plan=p,
                status="svg_only",text_elements=len(list(root.iter(S+"text"))))
    if args.base:
        def index(tree):
            return {e.get("id"):ET.tostring(e) for e in tree.iter() if e.get("id")}
        old=index(ET.parse(args.base))
        new=index(ET.parse(svg))
        report["svg_diff"]={"added":sorted(new.keys()-old.keys()),"lost":sorted(old.keys()-new.keys()),
                            "changed_subtrees":sorted(k for k in old if k in new and old[k]!=new[k]),
                            "unchanged_subtrees":sorted(k for k in old if k in new and old[k]==new[k])}
    audit=svg.with_suffix(".audit.json")
    def save():
        audit.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    save()
    export(svg,args.dpi,report)
    if report.get("renderer"):
        report["status"]="rendered_needs_review"
    save()
    print(json.dumps({k:report[k] for k in ("status","warnings","render_notes")},ensure_ascii=False))
    if not report.get("renderer"):
        raise SystemExit(2)


if __name__=="__main__":
    main()
