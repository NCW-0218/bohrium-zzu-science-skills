"""Apply a reviewed selection of slide edits, preserving source objects where possible."""
import json, sys
from pathlib import Path
from proof import (Presentation, Pt, geom, layouts, snapshot, delta, make_obj, box, validate,
                   write_text, finish, inventory, digest, parts)

def locate(slide, op):
    if "idx" in op:
        return slide.placeholders[op["idx"]]
    pool = slide.shapes
    for entry in op.get("group", []):
        pool = next(s for s in pool if s.shape_id == entry).shapes
    targets = [s for s in pool if s.shape_id == op["id"]]
    if len(targets) != 1:
        raise ValueError(f"Cannot resolve object {op.get('id')}")
    return targets[0]

def span_edit(shape, old, new):
    """Change one bounded fragment without reformatting the rest of its paragraph."""
    if not old or "\n" in old or "\n" in new or shape.text.count(old) != 1:
        raise ValueError("Use a unique single-paragraph anchor; inspect again")
    for p in shape.text_frame.paragraphs:
        full = "".join(r.text for r in p.runs)
        if old not in full or full != p.text:
            continue
        a = full.index(old)
        b = a+len(old)
        pos = 0
        for run in p.runs:
            original = run.text
            nxt = pos+len(original)
            if pos < b and nxt > a:
                prefix = original[:max(a-pos,0)]
                tail = original[max(0,b-pos):]
                run.text = prefix + (new if pos <= a else "") + tail
            pos = nxt
        return
    raise ValueError("Anchor crosses a field or line break, use explicit replacement")

def patch(slide, op):
    mode = op["op"]
    if mode == "add":
        return make_obj(slide,op)
    sh = locate(slide,op)
    if mode == "fragment":
        span_edit(sh,op["old"],op["new"])
    elif mode == "text":
        if "expect" in op and op["expect"] != sh.text:
            raise ValueError("Current text differs from the reviewed revision")
        write_text(sh,op["text"],op.get("size"))
    elif mode == "move":
        sh.left,sh.top,sh.width,sh.height = box(op["pt"])
    elif mode == "cell":
        cell = sh.table.cell(*op["cell"])
        if cell.text != op["old"]:
            raise ValueError("Cell does not match source")
        cell.text = str(op["new"])
    elif mode in ("remove","swap"):
        parent = sh._element.getparent()
        if mode == "swap":
            if op.get("group"):
                raise ValueError("Swap on top-level objects only")
            if op.get("pt") is None and geom(sh) is None:
                raise ValueError("Supply a rectangle")
            obj = make_obj(slide,dict(op, pt=op.get("pt",geom(sh))))
            parent.insert(parent.index(sh._element),obj._element)
        parent.remove(sh._element)
        sh = obj if mode == "swap" else None
    else:
        raise ValueError("Unknown edit operation "+mode)
    return sh

def note(slide, data):
    if "notes" not in data:
        return
    tf = slide.notes_slide.notes_text_frame
    if tf is None:
        raise ValueError("Missing notes body, provide separate script")
    tf.text = data["notes"]

def check_local(before,after,allowed):
    a = {x["id"]:x for x in before["shapes"]}
    b = {x["id"]:x for x in after["shapes"]}
    changed = [k for k,v in a.items() if k not in allowed and b.get(k) != v]
    if changed:
        raise ValueError(f"Unexpected unrelated shape mutations: {changed}")

def run(path,out):
    plan = json.loads(path.read_text(encoding="utf-8"))
    validate(plan)
    base = Path(plan["base"])
    prs = Presentation(str(base))
    if "base_sha256" in plan and digest(base.read_bytes()) != plan["base_sha256"]:
        raise ValueError("Revision differs from original inventory")
    before = snapshot(prs)
    ids = prs.slides._sldIdLst
    original = list(ids)
    slides = list(prs.slides)
    sequence = []
    rows = []
    used = set()
    available = layouts(prs)
    for i,spec in enumerate(plan["pages"],1):
        n = spec.get("from")
        if n is not None:
            if n in used or n < 1 or n > len(slides):
                raise ValueError(f"Bad or repeated source page {n}")
            slide,ident = slides[n-1],original[n-1]
            used.add(n)
        else:
            if not 0 <= spec["layout"] < len(available):
                raise ValueError("Unknown layout, check inventory")
            slide = prs.slides.add_slide(available[spec["layout"]])
            ident = ids[-1]
        sequence.append(ident)
        touched = set()
        changes = []
        for op in spec.get("ops",[]):
            if op["op"] != "add":
                target = locate(slide,op)
                touched.add(op["group"][0] if op.get("group") else target.shape_id)
            obj = patch(slide,op)
            changes.append({"op":op["op"],"result_id":obj.shape_id if obj is not None else None})
        note(slide,spec)
        rows.append({**spec, "page":i, "changes":changes,"touched_original_ids":sorted(touched)})
    drop = set(range(1,len(original)+1)) - used
    if drop != set(plan.get("drop",[])):
        raise ValueError(f"Unaccounted original pages; check page order and approved removals {sorted(drop)}")
    for n in drop:
        ident = original[n-1]
        prs.part.drop_rel(ident.rId)
        ids.remove(ident)
    for ident in sequence:
        ids.append(ident)
    after = snapshot(prs)
    for row,a in zip(rows,after):
        ref = before[row["from"]-1] if row.get("from") else None
        row["diff"] = delta(ref,a)
        if ref:
            row["old_notes"] = ref["notes"]
            check_local(ref,a,row["touched_original_ids"])
    finish(prs,plan,rows,base,out,path.resolve().parent)
    check = snapshot(Presentation(str(out/"deck.pptx")))
    for row,a in zip(rows,check):
        if row.get("from"):
            check_local(before[row["from"]-1],a,row["touched_original_ids"])
    if plan.get("template"):
        target = Path(plan["template"])
        src,dst = parts(target),parts(out/"deck.pptx")
        changed = [k for k,v in src.items() if dst.get(k) != v]
        print("Template master/layout/theme differences (verify):",changed)
    print("Dropped original pages", sorted(drop))

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("python revise.py reviewed-plan.json output-dir")
    run(Path(sys.argv[1]),Path(sys.argv[2]))

