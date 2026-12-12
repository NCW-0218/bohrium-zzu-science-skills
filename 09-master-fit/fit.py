"""Read source objects, map them into live target layouts and audit every disposition."""
from pathlib import Path
import json,sys
from copy import deepcopy
from proof import (geom,placeholder,layouts,inventory,make_obj,write_text,validate,snapshot,
                   Presentation,finish,digest,box)

def material(sh):
    if sh.has_text_frame:
        return {"text":sh.text}
    if sh.has_table:
        if any(c.is_merge_origin or c.is_spanned for c in sh.table.iter_cells()):
            raise ValueError("Do not flatten a merged table. Plan its interpretation separately")
        return {"table":[[c.text for c in r.cells] for r in sh.table.rows]}
    if sh.has_chart:
        c = sh.chart
        kind = str(c.chart_type).split()[0]
        known = {"COLUMN_CLUSTERED":"column", "BAR_CLUSTERED":"bar","LINE_MARKERS":"line"}
        if kind not in known or len(c.plots) != 1:
            raise ValueError("Need a supported categorical chart with one plot or separate resourcing")
        if c.plots[0].categories.depth != 1:
            raise ValueError("Do not flatten hierarchical category labels")
        spec = {"type":known[kind],"labels":[cat.label for cat in c.plots[0].categories],
                "series":[dict(name=s.name,values=list(s.values)) for s in c.series]}
        for key,axis in (("x",c.category_axis),("y",c.value_axis)):
            if axis.has_title and axis.axis_title.has_text_frame:
                spec[key] = axis.axis_title.text_frame.text
        if c.has_title and c.chart_title.has_text_frame:
            spec["title"] = c.chart_title.text_frame.text
        codes = set(c._chartSpace.xpath(".//c:val//c:formatCode/text()"))
        if len(codes) > 1 or c._chartSpace.xpath(".//c:errBars|.//c:trendline|.//c:logBase"):
            raise ValueError("Mixed formats, error bars, trend or log axis need individual handling")
        if codes:
            spec["format"] = codes.pop()
        return {"chart":spec}
    if hasattr(sh,"image"):
        if any(getattr(sh,"crop_"+s,0) for s in ("top","bottom","left","right")):
            raise ValueError("Cropped: verify the intended panel and supply that asset explicitly")
        return {"image":sh.image.blob}
    raise ValueError("Requires manual transfer (group, media, shape, equation or SmartArt)")

def read_object(start,op):
    p,i = op["take"]
    if not start or not 1 <= p <= len(start.slides):
        raise ValueError("Missing starting slide")
    hits = [s for s in start.slides[p-1].shapes if s.shape_id == i]
    if len(hits) != 1:
        raise ValueError(f"Cannot resolve {p}/{i}")
    return hits[0]

def slot_type(sh):
    return placeholder(sh)["type"]

def insert(slide,item,start,consumed):
    op = dict(item)
    info = {}
    if "take" in op:
        s = read_object(start,op)
        consumed.add(tuple(op["take"]))
        info["input"] = inventory(s)
        if not any(k in op for k in ("text","table","image","chart")):
            op.update(material(s))
        elif not op.get("why"):
            raise ValueError("Explain changes when replacing source content")
    if sum(k in op for k in ("text","table","image","chart")) != 1:
        raise ValueError("One object per slot")
    anchor = None
    if "idx" in op:
        try:
            anchor = slide.placeholders[op["idx"]]
        except KeyError:
            # Footer/date/number are latent in many Office templates.
            proto = slide.slide_layout.placeholders.get(idx=op["idx"])
            if proto is None:
                raise
            slide.shapes.clone_placeholder(proto)
            anchor = slide.placeholders[op["idx"]]
        info["target"] = {**placeholder(anchor),"pt":geom(anchor)}
    if anchor is not None and "text" in op:
        if not anchor.has_text_frame or slot_type(anchor) in {"PICTURE","CHART","MEDIA_CLIP","TABLE"}:
            raise ValueError("Select a text-compatible placeholder")
        obj = write_text(anchor,op["text"],op.get("size"))
        if "pt" in op:
            if not op.get("why"):
                raise ValueError("Explain placeholder constraint override")
            obj.left,obj.top,obj.width,obj.height = box(op["pt"])
        info["binding"] = "text in live placeholder"
    else:
        if anchor is not None:
            if not geom(anchor) and not op.get("pt"):
                raise ValueError("Cannot resolve inherited slot dimensions, supply pt")
            op.setdefault("pt",geom(anchor))
            category = next(k for k in ("image","table","chart") if k in op)
            if slot_type(anchor) not in {"OBJECT",{"image":"PICTURE","chart":"CHART","table":"TABLE"}[category]}:
                if not op.get("why"):
                    raise ValueError("Incompatible slot. Explain static fallback or choose a content slot")
                info["binding"] = "native object at slot bounds; no dynamic placeholder"
            else:
                info["binding"] = "native object with target placeholder index and fitted transform"
        else:
            if not op.get("why"):
                raise ValueError("Explain fallback positions outside slots")
            info["binding"] = "manual fallback"
        obj = make_obj(slide,op)
        if anchor is not None:
            if info["binding"].startswith("native object with"):
                ph = anchor._element.xpath("./p:nvSpPr/p:nvPr/p:ph")[0]
                obj._element.xpath("./*/p:nvPr")[0].insert(0,deepcopy(ph))
            anchor._element.getparent().remove(anchor._element)
    info.update(id=obj.shape_id,pt=geom(obj),why=op.get("why"))
    return info

def recommend(source,template):
    # Candidate ranking is geometric guidance only. Respect explicitly required layouts.
    types = {"TITLE","CENTER_TITLE","VERTICAL_TITLE"}
    for n,s in enumerate(source.slides,1):
        items = [sh for sh in s.shapes if not sh.has_text_frame or sh.text.strip()]
        words = sum(int(sh.has_text_frame) for sh in items)
        images = len(items)-words
        options = []
        for i,l in enumerate(layouts(template)):
            slots = [q for q in l.placeholders if slot_type(q) not in
                     {"FOOTER","HEADER","DATE","SLIDE_NUMBER"} and geom(q)]
            title = any(slot_type(t) in types for t in slots)
            pic = sum(slot_type(q) in {"OBJECT","PICTURE","CHART","TABLE"} for q in slots)
            deficit = max(0,images-pic)
            spare = len(slots)-len(items)
            penalty = 8*deficit+6*max(0,-spare)+max(0,spare)+4*int(words>0 and not title)
            options.append((penalty,i,l.name))
        print(json.dumps({"page":n,"objects":len(items),"cost_index_layout":sorted(options)[:3]},
                         ensure_ascii=False))

def run(path,out):
    plan = json.loads(path.read_text(encoding="utf-8"))
    validate(plan)
    target = Path(plan["template"])
    prs = Presentation(str(target))
    layout_list = layouts(prs)
    start = Presentation(plan["start"]) if plan.get("start") else None
    source_rows = snapshot(start) if start is not None else []
    source_hash = digest(Path(plan["start"]).read_bytes()) if start is not None else None
    if plan.get("start_sha256",source_hash) != source_hash:
        raise ValueError("The source revision differs from your manifest")
    ids = prs.slides._sldIdLst
    samples = list(ids)
    rows = []
    consumed = set()
    for n,page in enumerate(plan["pages"],1):
        i = page["layout"]
        if not 0 <= i < len(layout_list):
            raise ValueError(f"Layout {i} not in target")
        layout = layout_list[i]
        slide = prs.slides.add_slide(layout)
        slots = [obj["idx"] for obj in page["items"] if "idx" in obj]
        if len(set(slots)) != len(slots):
            raise ValueError("Do not bind one slot twice")
        mapped = [insert(slide,o,start,consumed) for o in page["items"]]
        if page.get("notes_from"):
            sn = page["notes_from"]
            if not 1 <= sn <= len(source_rows):
                raise ValueError("Missing source for notes")
            notes = source_rows[sn-1]["notes"]
        else:
            notes = page.get("notes")
        if notes:
            slide.notes_slide.notes_text_frame.text = notes
        rows.append({**page,"page":n,"source_sha256":source_hash,"layout_name":layout.name,
            "mapping":mapped,"unused_placeholders":[placeholder(x) for x in slide.placeholders
                  if x.placeholder_format.idx not in slots]})
    # Delay discarding sample slides until all new slide parts have unique names.
    for ident in samples:
        prs.part.drop_rel(ident.rId)
        ids.remove(ident)
    all_ids = {(p["page"],s["id"]) for p in source_rows for s in p["shapes"]}
    omit = set()
    for d in plan.get("omit",[]):
        if not d.get("why"):
            raise ValueError("Provide a reason for each omitted source object")
        omit.add(tuple(d["take"]))
    if omit-consumed != omit or omit-all_ids:
        raise ValueError("A consumed or missing source object cannot also be omitted")
    left = sorted(all_ids-consumed-omit)
    if left:
        raise ValueError(f"Unmapped (page,shape) ids: {left}. Map or justify omission")
    if source_rows:
        rows[0]["source_notes"] = {s["page"]:s["notes"] for s in source_rows}
    finish(prs,plan,rows,target,out,path.resolve().parent)
    reloaded = Presentation(str(out/"deck.pptx"))
    for s,row in zip(reloaded.slides,rows):
        if str(s.slide_layout.part.partname) != str(layout_list[row["layout"]].part.partname):
            raise ValueError("Unexpected layout reassignment after reopen")
    print(f"Mapped {len(consumed)} source objects. {len(omit)} explicitly omitted.")
    print("Check omitted objects, references and visual proofs before finalizing.")

if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "suggest":
        recommend(Presentation(sys.argv[2]),Presentation(sys.argv[3]))
    elif len(sys.argv) == 3:
        run(Path(sys.argv[1]),Path(sys.argv[2]))
    else:
        raise SystemExit("python fit.py plan.json output-dir | python fit.py suggest start.pptx target.pptx")

