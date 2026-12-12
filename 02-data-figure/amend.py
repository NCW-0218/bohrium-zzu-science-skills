"""Small, fail-closed, ID-scoped edit of a supplied SVG without flattening the source."""
import argparse, hashlib, io, json, math, re, shutil, subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from PIL import Image

PAINT = {"fill", "stroke", "stroke-width", "font-size", "font-weight", "opacity",
         "x", "y", "cx", "cy", "r", "x1", "x2", "y1", "y2", "width", "height", "transform", "d"}


def hash_bytes(b):
    return hashlib.sha256(b).hexdigest()


def safe(root):
    """Only standalone local vector art. Review complex mixed-media files in their native editor."""
    if root.tag.rsplit("}",1)[-1] != "svg":
        raise ValueError("Expected an SVG")
    for obj in root.iter():
        if not isinstance(obj.tag,str):
            continue
        kind = obj.tag.rsplit("}",1)[-1]
        if kind in {"script","foreignObject","image","animate","set","animateTransform","iframe"}:
            raise ValueError("Unsupported active or mixed art: "+kind)
        for key,val in obj.attrib.items():
            key=key.rsplit("}",1)[-1].lower()
            if key.startswith("on") or key=="base" or (key in ("href","src") and not val.startswith("#")):
                raise ValueError("Unsupported script or external reference")
        styles = " ".join(obj.attrib.values())+(" "+(obj.text or "") if kind=="style" else "")
        if re.search(r"@import|url\s*\(\s*['"+'"'+r"]?(?!#)|javascript:|expression\s*\(",styles,flags=re.I):
            raise ValueError("Standalone local vector definitions required")


def getindex(root):
    items = [e for e in root.iter() if e.get("id")]
    lut = {e.get("id"):e for e in items}
    if len(items)!=len(lut):
        raise ValueError("Nonunique SVG ID")
    return lut


def apply(root, edits):
    ids = getindex(root)
    for step in edits:
        target = ids[step["id"]]
        attr,old,new = step["field"],step["from"],step["to"]
        if not isinstance(old,str) or not old or not isinstance(new,str) or new==old:
            raise ValueError("Use exact strings for distinct from/to values")
        count = 0
        for elem in target.iter():
            if not isinstance(elem.tag,str):
                continue
            if attr=="text" and elem.tag.rsplit("}",1)[-1] in ("text","tspan") and elem.text==old:
                elem.text=new
                count+=1
            elif attr in PAINT:
                if elem.get(attr)==old:
                    elem.set(attr,new)
                    count+=1
                if "style" in elem.attrib:
                    if any(c in new for c in ";{}"):
                        raise ValueError("Supply one style value")
                    pattern = r"((?:^|;)\s*"+re.escape(attr)+r"\s*:\s*)"+re.escape(old)+r"(?=\s*(?:;|$))"
                    style,n = re.subn(pattern,lambda m:m.group(1)+new,elem.get("style"))
                    if n:
                        elem.set("style",style)
                        count+=n
        if count != step.get("expect",1) or count==0:
            raise ValueError(f"Expected a unique match or explicit expect count for {step['id']}.{attr}; got {count}")
    if getindex(root).keys()!=ids.keys():
        raise ValueError("ID drift")
    safe(root)
    return len(ids)


def render(svg,pdf,png,dpi,audit):
    if shutil.which("inkscape"):
        audit["renderer"]="Inkscape"
        for dst in [pdf,png]:
            subprocess.run(["inkscape",str(svg.resolve()),"--export-area-page",
                            "--export-filename="+str(dst.resolve()),"--export-dpi="+str(dpi)],check=True,timeout=80)
    else:
        try:
            import cairosvg
        except (ImportError,OSError):
            try:
                import pymupdf as fitz
            except ImportError:
                import fitz
            audit["renderer"]="MuPDF fallback"
            audit["issues"].append("Verify fonts, CSS, masks and markers; MuPDF has limited SVG support")
            with fitz.open(stream=svg.read_bytes(),filetype="svg") as source:
                pdf.write_bytes(source.convert_to_pdf())
                source[0].get_pixmap(dpi=dpi).save(str(png))
        else:
            audit["renderer"]="CairoSVG"
            raw=svg.read_bytes()
            cairosvg.svg2pdf(bytestring=raw,write_to=str(pdf))
            cairosvg.svg2png(bytestring=raw,write_to=str(png),scale=dpi/96)
    with Image.open(png) as image:
        image.load()
        audit["pixels"]=image.size
        audit["mode"]=image.mode
        if all(a==b for a,b in image.convert("RGB").getextrema()):
            audit["issues"].append("Blank PNG")
        if not image.info.get("dpi"):
            image.save(png,format="PNG",dpi=(dpi,dpi))
    if not pdf.read_bytes().startswith(b"%PDF"):
        raise ValueError("No valid PDF header")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("original",type=Path)
    parser.add_argument("edits",type=Path)
    parser.add_argument("prefix",type=Path)
    parser.add_argument("--dpi",type=int,default=300)
    args=parser.parse_args()
    def out(ext):
        return args.prefix.with_name(args.prefix.name+"."+ext)
    args.prefix.parent.mkdir(parents=True,exist_ok=True)
    if any(out(ext).resolve() in {args.original.resolve(),args.edits.resolve()} for ext in ["svg","pdf","png","edit.json"]):
        parser.error("Use a new prefix")
    if not 36<=args.dpi<=2400:
        parser.error("Inspect requested DPI")
    original=args.original.read_bytes()
    if re.search(rb"<!ENTITY",original,re.I):
        raise ValueError("XML entities unsupported")
    for _,(prefix,uri) in ET.iterparse(io.BytesIO(original),events=["start-ns"]):
        if not re.fullmatch("ns[0-9]+",prefix):
            ET.register_namespace(prefix,uri)
    root=ET.fromstring(original,parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    safe(root)
    edits=json.loads(args.edits.read_text(encoding="utf-8-sig"))
    if not isinstance(edits,list) or not edits:
        raise ValueError("Supply at least one scoped edit")
    initial_texts=[e.text for e in root.findall(".//{*}text")]
    retained = apply(root,edits)
    raw=ET.tostring(root,encoding="utf-8",xml_declaration=True)
    if retained != len(getindex(ET.fromstring(raw))):
        raise ValueError("Serialization lost SVG IDs")
    out("svg").write_bytes(raw)
    report={"parent_sha256":hash_bytes(original),"new_sha256":hash_bytes(raw),"edits":edits,
            "retained_ids":retained,"viewBox":root.get("viewBox"),"requested_dpi":args.dpi,
            "text_nodes_before":len(initial_texts),"text_nodes_after":len(root.findall(".//{*}text")),
            "issues":[],"status":"partial","manual_review":"pending"}
    try:
        render(out("svg"),out("pdf"),out("png"),args.dpi,report)
        report["exports"]={ext:hash_bytes(out(ext).read_bytes()) for ext in ["png","pdf"]}
        report["status"]="review" if report["issues"] else "rendered"
    except Exception as err:
        report["issues"].append(repr(err))
        raise
    finally:
        out("edit.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(report["status"],retained,"IDs retained",report["issues"])


if __name__=="__main__":
    main()
