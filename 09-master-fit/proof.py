"""PPTX inventory, native objects, per-page change evidence and real Office proofing."""
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
from zipfile import ZipFile
from io import BytesIO
from itertools import combinations
import collections.abc
import json, os, re, shutil, subprocess, sys, unicodedata, posixpath
from lxml import etree
from pptx import Presentation
from pptx.util import Pt
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.enum.text import MSO_VERTICAL_ANCHOR
from pptx.enum.chart import XL_CHART_TYPE
from pptx.chart.data import CategoryChartData
from PIL import Image, ImageOps

def digest(value):
    return sha256(value).hexdigest()

def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

def geom(shape):
    vals = [shape.left, shape.top, shape.width, shape.height]
    return [round(z/12700, 2) for z in vals] if None not in vals else None

def placeholder(s):
    if not s.is_placeholder:
        return {}
    p = s.placeholder_format
    return {"idx": p.idx, "type": str(p.type).split()[0]}

def inventory(shape):
    d = dict(id=shape.shape_id, name=shape.name, pt=geom(shape), **placeholder(shape))
    if shape.has_text_frame:
        d["text"] = shape.text
    if shape.has_table:
        d["table"] = [[c.text for c in row.cells] for row in shape.table.rows]
    if shape.has_chart:
        try:
            d["chart"] = [[s.name, list(s.values)] for s in shape.chart.series]
            d["categories"] = [str(c.label) for c in shape.chart.plots[0].categories]
        except Exception as e:
            d["chart_read_error"] = str(e)
    if hasattr(shape, "image"):
        d["image_hash"] = digest(shape.image.blob)
    if hasattr(shape, "shapes"):
        d["group"] = [inventory(s) for s in shape.shapes]
    d["xml_hash"] = digest(etree.tostring(shape._element, method="c14n"))
    return d

def snapshot(prs):
    return [{"page": n, "part": str(s.part.partname), "layout": str(s.slide_layout.part.partname),
             "master": str(s.slide_layout.slide_master.part.partname),
             "shapes": [inventory(sh) for sh in s.shapes],
             "notes": ((s.notes_slide.notes_text_frame.text if s.notes_slide.notes_text_frame else None)
                       if s.has_notes_slide else None)}
            for n, s in enumerate(prs.slides, 1)]

def layouts(prs):
    return [l for m in prs.slide_masters for l in m.slide_layouts]

def inspect(path):
    p = Presentation(str(path))
    print(json.dumps({"sha256": digest(path.read_bytes()), "size_pt": [p.slide_width.pt, p.slide_height.pt],
       "themes":themes(path), "layouts": [{"index": i, "name": l.name, "part": str(l.part.partname),
                    "master": str(l.slide_master.part.partname),
                    "slots": [dict(pt=geom(s), **placeholder(s)) for s in l.placeholders]}
                    for i, l in enumerate(layouts(p))], "slides": snapshot(p)}, ensure_ascii=False, indent=2))

def themes(path):
    """Resolve theme ownership instead of treating a new notes theme as slide drift."""
    result = {}
    with ZipFile(path) as z:
        for k in z.namelist():
            if not (k.endswith(".rels") and k.startswith(("ppt/slideMasters/","ppt/notesMasters/"))):
                continue
            parser = etree.XMLParser(resolve_entities=False, no_network=True)
            for rel in etree.fromstring(z.read(k),parser):
                if not rel.get("Type","").endswith("/theme") or rel.get("TargetMode") == "External":
                    continue
                dest = posixpath.normpath(posixpath.join(posixpath.dirname(posixpath.dirname(k)),
                                                         rel.get("Target"))).lstrip("/")
                root = etree.fromstring(z.read(dest),parser)
                colors = {}
                for c in root.findall(".//{*}clrScheme/*"):
                    if len(c):
                        colors[etree.QName(c).localname] = c[0].get("lastClr",c[0].get("val"))
                fonts = {}
                for family in ("majorFont","minorFont"):
                    for font in root.findall(".//{*}"+family+"/*"):
                        tag = font.get("script",etree.QName(font).localname)
                        if tag in ("latin","ea","Hans","Hant","Jpan","Hang") and font.get("typeface"):
                            fonts[family+"."+tag] = font.get("typeface")
                result[k] = dict(theme=dest,colors=colors,fonts=fonts)
    return result

def parts(path):
    with ZipFile(path) as z:
        if z.testzip():
            raise ValueError("Damaged PPTX archive")
        return {k: digest(z.read(k)) for k in z.namelist() if k.startswith(
                ("ppt/slideMasters/", "ppt/slideLayouts/", "ppt/theme/"))}

def delta(old, new):
    a = {x["id"]: x for x in old["shapes"]} if old else {}
    b = {x["id"]: x for x in new["shapes"]}
    return {"object_changes": [{"before": a.get(i), "after": b.get(i)}
           for i in sorted(set(a) | set(b)) if a.get(i) != b.get(i)],
           "notes_changed": not old or old["notes"] != new["notes"],
           "layout_before": old["layout"] if old else None, "layout_after": new["layout"]}

def box(values):
    if len(values) != 4 or min(values[2:]) <= 0:
        raise ValueError("Expected x y width height in points")
    return [Pt(v) for v in values]

def write_text(shape, value, size=None):
    if not shape.has_text_frame:
        raise ValueError("Not a text container")
    tf = shape.text_frame
    tf.text = str(value)
    if size:
        tf.auto_size = MSO_AUTO_SIZE.NONE
        tf.word_wrap = True
        for p in tf.paragraphs:
            p.font.size = Pt(size)
    return shape

def make_obj(slide, obj):
    x,y,w,h = box(obj["pt"])
    shapes = slide.shapes
    if "text" in obj:
        sh = write_text(shapes.add_textbox(x,y,w,h), obj["text"], obj.get("size",18))
    elif "table" in obj:
        cells = obj["table"]
        if not cells or not cells[0] or any(len(row) != len(cells[0]) for row in cells):
            raise ValueError("Need rectangular table with header")
        sh = shapes.add_table(len(cells),len(cells[0]),x,y,w,h)
        for i,row in enumerate(cells):
            for j,value in enumerate(row):
                cell = sh.table.cell(i,j)
                cell.text = str(value)
                cell.vertical_anchor = MSO_VERTICAL_ANCHOR.MIDDLE
                for p in cell.text_frame.paragraphs:
                    p.font.size = Pt(obj.get("size",16))
    elif "chart" in obj:
        c = obj["chart"]
        data = CategoryChartData()
        data.categories = c["labels"]
        for series in c["series"]:
            if len(series["values"]) != len(c["labels"]):
                raise ValueError("Chart category/value mismatch")
            data.add_series(series["name"], series["values"], number_format=c.get("format","General"))
        kind = {"column":XL_CHART_TYPE.COLUMN_CLUSTERED, "line":XL_CHART_TYPE.LINE_MARKERS,
                "bar": XL_CHART_TYPE.BAR_CLUSTERED}[c.get("type","column")]
        sh = shapes.add_chart(kind,x,y,w,h,data)
        chart = sh.chart
        chart.has_legend = len(c["series"]) > 1
        for key,axis in (("x",chart.category_axis),("y",chart.value_axis)):
            if c.get(key):
                axis.has_title = True
                axis.axis_title.text_frame.text = c[key]
        if c.get("title"):
            chart.has_title = True
            chart.chart_title.text_frame.text = c["title"]
    else:
        src = obj["image"]
        raw = src if isinstance(src,bytes) else Path(src).read_bytes()
        image = Image.open(BytesIO(raw))
        if image.getexif().get(274,1) != 1:
            out = BytesIO()
            ImageOps.exif_transpose(image).save(out,"PNG")
            raw = out.getvalue()
            image = Image.open(BytesIO(raw))
        W,H = image.size
        k = min(w/W,h/H)
        iw,ih = int(k*W),int(k*H)
        sh = shapes.add_picture(BytesIO(raw),x+(w-iw)//2,y+(h-ih)//2,iw,ih)
    if obj.get("name"):
        sh.name = obj["name"]
    return sh

def validate(plan):
    if not plan["case_id"] or not plan["pages"] or len(plan["pages"]) != plan["count"]:
        raise ValueError("Wrong case id or page count")
    if sum(p["seconds"] for p in plan["pages"]) != plan["seconds"]:
        raise ValueError("Rebalance seconds against talk budget")
    for i,p in enumerate(plan["pages"],1):
        for k in ("claim","sources","role","reason"):
            if not p.get(k):
                raise ValueError(f"page {i} missing {k}")
        if p["seconds"] <= 0:
            raise ValueError(f"page {i} time must be positive")

def audit(prs):
    out = []
    W,H = prs.slide_width.pt, prs.slide_height.pt
    for n,slide in enumerate(prs.slides,1):
        boxes = []
        for s in slide.shapes:
            if s.has_text_frame and not s.text.strip():
                continue
            pos = geom(s)
            if not pos:
                out.append([n,s.shape_id,"unresolved geometry"])
                continue
            x,y,w,h = pos
            if x < -1 or y < -1 or x+w > W+1 or y+h > H+1:
                out.append([n,s.shape_id,"outside page",pos])
            if s.has_text_frame:
                tf = s.text_frame
                need = 0
                for p in tf.paragraphs:
                    pt = max([r.font.size.pt for r in p.runs if r.font.size] or
                             [p.font.size.pt if p.font.size else 18])
                    units = sum(1 if unicodedata.east_asian_width(c) in "WF" else .54 for c in p.text)
                    import math
                    need += max(1,math.ceil(units*pt/max(1,w-12))) * 1.15*pt
                if need > h+1:
                    out.append([n,s.shape_id,"estimated text overflow",round(need,1),h])
            if s.has_text_frame or s.has_table or s.has_chart or hasattr(s,"image"):
                boxes.append((s.shape_id,x,y,x+w,y+h,w*h))
        for a,b in combinations(boxes,2):
            inter = max(0,min(a[3],b[3])-max(a[1],b[1]))*max(0,min(a[4],b[4])-max(a[2],b[2]))
            if inter > .07 * min(a[-1],b[-1]):
                out.append([n,a[0],b[0],"overlap candidate"])
    return out

def compact(t):
    return re.sub(r"\s","",unicodedata.normalize("NFKC",t))

def render(deck, pages, work):
    exe = os.getenv("SOFFICE") or shutil.which("libreoffice") or shutil.which("soffice")
    if not exe:
        raise RuntimeError("LibreOffice unavailable. Set SOFFICE and retry")
    with TemporaryDirectory(dir=work) as temp:
        tmp = Path(temp).resolve()
        proc = subprocess.run([exe,"-env:UserInstallation="+(tmp/"profile").as_uri(),"--headless",
            "--convert-to","pdf:impress_pdf_Export","--outdir",str(tmp),str(deck.resolve())],
            capture_output=True, timeout=100)
        src = tmp/deck.with_suffix(".pdf").name
        if proc.returncode or not src.exists():
            raise RuntimeError((proc.stdout+proc.stderr).decode(errors="replace")[-900:])
        pdf = deck.with_suffix(".pdf")
        shutil.copyfile(src,pdf)
    summary = {"file": pdf.name,"sha256":digest(pdf.read_bytes()),"pages":[]}
    try:
        import pymupdf as fitz
    except ImportError:
        try:
            import fitz
        except ImportError:
            subprocess.run(["pdftoppm","-scale-to","1152","-png",str(pdf),str(deck.parent/"preview")],
                           check=True,timeout=60)
            summary["manual_text_review"] = True
            summary["png"] = sorted(f.name for f in deck.parent.glob("preview-*.png"))
            return summary
    with fitz.open(pdf) as doc:
        summary["pdf_count"] = len(doc)
        for j,p in enumerate(doc):
            f = deck.parent / f"preview-{j+1:02}.png"
            scale = 1152/p.rect.width
            p.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).save(str(f))
            text = compact(p.get_text())
            expected = []
            if j < len(pages):
                for s in pages[j]["shapes"]:
                    expected += s.get("text","").splitlines()
                    expected.extend(str(c) for row in s.get("table",[]) for c in row)
            summary["pages"].append({"png":f.name,"fonts": sorted(set(font[3] for font in p.get_fonts())),
                "image_count":len(p.get_image_info()), "check_missing_text":[t for t in expected
                if compact(t) and compact(t) not in text]})
        summary["count_match"] = len(doc) == len(pages)
    return summary

def finish(prs, plan, audit_rows, base, out, work):
    out.mkdir(parents=True,exist_ok=True)
    file = out / "deck.pptx"
    if file.exists() or file.with_suffix(".pdf").exists():
        raise FileExistsError("Use a clean revision directory to avoid stale proofs")
    prs.save(str(file))
    check = Presentation(str(file))
    if len(check.slides) != plan["count"]:
        raise ValueError("Reopened slide count mismatch")
    after = snapshot(check)
    src,dst = parts(base),parts(file)
    for row,slide in zip(audit_rows,after):
        row["output"] = slide
    report = {"case_id":plan["case_id"],"tool_revision":"1.0", "input":str(base),
       "input_sha256":digest(base.read_bytes()), "status":"needs_review",
       "seconds":plan["seconds"],"pptx":file.name,"sha256":digest(file.read_bytes()),
       "master_layout_theme_changed_parts":[k for k in sorted(src) if src[k]!=dst.get(k)],
       "added_parts":sorted(set(dst)-set(src)), "theme_bindings":themes(file),
       "geometry_candidates":audit(check),"pages":audit_rows}
    save(out/"proof.json",report)
    save(out/"plan.json",plan)
    try:
        report["render"] = render(file,after,work)
    except Exception as exc:
        report["render_error"] = str(exc)
        print("PPTX saved. Preview incomplete:",exc)
    save(out/"proof.json",report)
    print("Inspect",file,"and proof.json. Geometry candidates:",report["geometry_candidates"])
    print("Check template part changes:",report["master_layout_theme_changed_parts"])
    print("Review PDF text and images, then complete result.json against original contract.")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("python proof.py input.pptx > inventory.json")
    inspect(Path(sys.argv[1]))

