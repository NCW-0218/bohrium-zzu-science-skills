"""Measured export and version ledger for an Agent-authored scientific figure."""
from __future__ import annotations
import argparse, copy, hashlib, json, os, re, sys, warnings
from pathlib import Path
from xml.etree import ElementTree as ET

os.environ.setdefault("MPLBACKEND", "Agg")
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager, text
from PIL import Image, ImageStat

INK = "#183046"
TEAL = "#00796F"
AMBER = "#BB4D14"
PALETTE = [TEAL, AMBER, "#375DA8", "#914D87", "#716120", "#374758", "#8C3C3C", "#398AAB"]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def dump(obj, path):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8")


def edit(spec, patch):
    """Replace only existing fields. No accidental additions due to misspelling."""
    changes = {}
    for field, value in patch.items():
        if not field.startswith("/"):
            raise ValueError("Expected slash path, e.g. /series/0/color")
        target = spec
        keys = [k.replace("~1", "/").replace("~0", "~") for k in field[1:].split("/")]
        for k in keys[:-1]:
            target = target[int(k) if isinstance(target, list) else k]
        key = int(keys[-1]) if isinstance(target, list) else keys[-1]
        changes[field] = {"from": copy.deepcopy(target[key]), "to": value}
        target[key] = value
    return changes


def configure(spec, report):
    installed = {f.name for f in font_manager.fontManager.ttflist}
    requested = spec.get("font")
    if requested and requested not in installed:
        report["issues"].append("Font unavailable: " + requested)
    candidates = [requested, "Noto Sans CJK SC", "Source Han Sans SC", "Microsoft YaHei",
                  "WenQuanYi Zen Hei", "SimHei", "Arial Unicode MS", "DejaVu Sans"]
    fonts = list(dict.fromkeys(f for f in candidates if f in installed))
    if not requested and not re.search(r"[\u3000-\u9fff]", json.dumps(spec, ensure_ascii=False)):
        fonts = ["DejaVu Sans"] + [f for f in fonts if f != "DejaVu Sans"][:1]
    report["font_preference"] = fonts
    mpl.rcParams.update({"font.family": fonts, "font.size": spec.get("fontsize", 9),
                         "text.parse_math": False, "axes.unicode_minus": False,
                         "svg.fonttype": "none", "svg.hashsalt": "proof-v1",
                         "pdf.fonttype": 42, "path.simplify": False, "savefig.bbox": None,
                         "text.color": INK, "axes.labelcolor": INK, "axes.titlecolor": INK,
                         "xtick.color": INK, "ytick.color": INK, "axes.edgecolor": INK})


def inspect_labels(fig, report):
    fig.canvas.draw()
    # Stop backend-specific layout changes after the first measure.
    if fig.get_layout_engine() is not None:
        fig.set_layout_engine("none")
        fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    boxes = []
    collisions = []
    inactive_ticks = set()
    for a in fig.axes:
        for axis in (a.xaxis, a.yaxis):
            lo, hi = sorted(axis.get_view_interval())
            for tick in axis.get_major_ticks() + axis.get_minor_ticks():
                if not axis.get_visible() or not (lo <= tick.get_loc() <= hi):
                    inactive_ticks.update([tick.label1,tick.label2])
    for t in fig.findobj(text.Text):
        if t in inactive_ticks:
            continue
        if not (t.get_visible() and t.get_text().strip() and t.get_alpha() != 0):
            continue
        b = t.get_window_extent(renderer)
        if b.width < .5 or b.height < .5:
            continue
        label = t.get_gid() or t.get_text()[:60]
        if (b.x0 < -1 or b.x1 > fig.bbox.width+1 or b.y0 < -1 or b.y1 > fig.bbox.height+1):
            report["issues"].append("Outside canvas: "+label)
        for old, o in boxes:
            if min(o.x1, b.x1) - max(o.x0, b.x0) > 1 and min(o.y1, b.y1) - max(o.y0, b.y0) > 1:
                collisions.append([label, old])
        boxes.append((label, b))
    report.update(label_count=len(boxes), possible_collisions=collisions[:50])
    if collisions:
        report["issues"].append(f"{len(collisions)} label bounding boxes intersect; inspect actual render")


def probe_svg(path, report):
    root = ET.parse(path).getroot()
    elements = [e for e in root.iter() if "id" in e.attrib]
    index = {e.get("id"): e for e in elements}
    if len(index) != len(elements):
        report["issues"].append("Duplicate SVG IDs")
    texts = list(root.iter("{*}text")) or root.findall(".//{*}text")
    report["svg"] = {"viewBox": root.get("viewBox"), "text_nodes": len(texts),
                     "images": len(root.findall(".//{*}image")), "unique_ids": len(index)}
    if not texts:
        report["issues"].append("No live SVG text")
    missing = set(report["elements"]).difference(index)
    if missing:
        report["issues"].append("Missing SVG IDs: " + ", ".join(sorted(missing)[:20]))
    return index


def read_pdf(path, report):
    try:
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
    except ImportError:
        report["pdf"] = {"signature": path.read_bytes()[:5].decode(), "font_audit": "unavailable"}
        return
    with fitz.open(path) as doc:
        p = doc[0]
        fonts = {x[3]: bool(doc.extract_font(x[0])[-1]) for x in p.get_fonts()}
        report["pdf"] = {"pages": len(doc), "size_pt": [p.rect.width, p.rect.height],
                         "embedded": fonts, "live_characters": len(p.get_text())}
        if len(doc) != 1 or not fonts or not all(fonts.values()):
            report["issues"].append("Review PDF pages / embedded fonts")


def run(name, draw, verify=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("recipe", type=Path)
    parser.add_argument("prefix", type=Path, help="Output path without suffix")
    parser.add_argument("--edit", type=Path, help="JSON pointer to replacement value mapping")
    parser.add_argument("--before", type=Path, help="Prior .audit.json for change tracking")
    args = parser.parse_args()
    base = args.prefix
    base.parent.mkdir(parents=True, exist_ok=True)
    def dest(ext):
        return base.with_name(base.name+"."+ext)
    if args.before and args.before.resolve() == dest("audit.json").resolve():
        parser.error("Choose a new prefix for a revision")
    if args.recipe.resolve() == dest("recipe.json").resolve():
        parser.error("Do not overwrite the input recipe")
    r = {"tool": name, "matplotlib": mpl.__version__, "python": sys.version.split()[0],
         "recipe_in_sha256": sha(args.recipe), "issues": [], "elements": {}, "files": {},
         "sources": {}, "manual_review": "pending", "status": "in_progress"}
    try:
        spec = read(args.recipe)
        r["edits"] = edit(spec, read(args.edit)) if args.edit else {}
        dump(spec, dest("recipe.json"))
        configure(spec, r)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("once")
            fig = draw(spec, r)
            inspect_labels(fig, r)
            r["size_mm"] = [round(float(v)*25.4, 4) for v in fig.get_size_inches()]
            dpi = int(spec.get("dpi", 300))
            if dpi <= 0 or float(fig.get_size_inches().prod()) * dpi**2 > 80e6:
                raise ValueError("Check requested size and DPI before allocating PNG")
            for ext in ["svg", "png", "pdf"]:
                try:
                    meta = {"svg": {"Date": None}, "pdf": {"CreationDate": None}, "png": {}}[ext]
                    fig.savefig(dest(ext), dpi=dpi, format=ext, metadata=meta,
                                facecolor=fig.get_facecolor(), transparent=False)
                    r["files"][ext] = {"name": dest(ext).name, "sha256": sha(dest(ext))}
                    if ext == "svg":
                        nodes = probe_svg(dest(ext), r)
                        if verify:
                            verify(fig, nodes, r)
                    elif ext == "png":
                        with Image.open(dest(ext)) as im:
                            im.load()
                            r["png"] = {"size_px": im.size, "dpi": im.info.get("dpi"), "mode": im.mode,
                                        "alpha": im.getchannel("A").getextrema() if "A" in im.getbands() else None}
                            if max(ImageStat.Stat(im.convert("RGB")).stddev) < 1:
                                r["issues"].append("PNG appears blank")
                    else:
                        read_pdf(dest(ext), r)
                except Exception as err:
                    r["issues"].append(f"{ext} export / check: {err!r}")
            r["warnings"] = list(dict.fromkeys(str(w.message) for w in caught))[:30]
            if any("glyph" in msg.lower() or "layout" in msg.lower() for msg in r["warnings"]):
                r["issues"].append("Check font coverage / layout warnings")
        if args.before:
            before = read(args.before)
            if before["tool"] != name:
                raise ValueError("Unrelated prior audit")
            old, new = before["elements"], r["elements"]
            r["revision"] = {"parent_sha256": sha(args.before), "sources_equal": before["sources"] == r["sources"],
                             "added": sorted(set(new)-set(old)), "removed": sorted(set(old)-set(new)),
                             "modified": sorted(k for k in old.keys() & new.keys() if old[k] != new[k]),
                             "retained_ids": len(old.keys() & new.keys())}
        r["status"] = "review" if r["issues"] else "rendered"
    except Exception as e:
        r.update(status="failed", error=repr(e))
        raise
    finally:
        plt.close("all")
        dump(r, dest("audit.json"))
    print(base, r["status"], len(r["elements"]), "elements", r["issues"][:8])
