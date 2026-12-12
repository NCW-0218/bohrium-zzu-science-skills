"""Editable one-page graphical abstract with evidence-linked, typed visual elements."""
import csv
import math
import re
import subprocess
import unicodedata
from pathlib import Path

from matplotlib.patches import Ellipse, FancyArrowPatch, FancyBboxPatch, Rectangle, Polygon
from matplotlib.colors import to_hex
from matplotlib.ticker import MaxNLocator
from proof import AMBER, INK, TEAL, PALETTE, plt, run, sha

SLATE = "#476272"
PALE = "#ECF4F4"
RULE = "#B8CACD"


def norm(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC",text))


def evidence(spec, audit):
    records, cache = {}, {}
    for key, item in spec["sources"].items():
        p = Path(item["file"])
        audit["sources"][str(p)] = sha(p)
        if not item.get("locator"):
            raise ValueError(f"{key} needs a page, row or other locator")
        rec = dict(item)
        rec["quote_status"] = "visual_review_required"
        if item.get("quote"):
            if p not in cache:
                if p.suffix.lower() == ".pdf":
                    try:
                        out = subprocess.run(["pdftotext",str(p.resolve()),"-"],stdout=subprocess.PIPE,
                                             check=True,timeout=30)
                        cache[p] = out.stdout.decode("utf8","replace")
                    except (OSError, subprocess.SubprocessError):
                        cache[p] = None
                else:
                    try:
                        cache[p] = p.read_text(encoding="utf-8-sig")
                    except UnicodeDecodeError:
                        cache[p] = None
            if cache[p] is not None:
                hits = [i for i, page in enumerate(cache[p].split("\f"),1) if norm(item["quote"]) in norm(page)]
                rec["quote_status"] = "matched_text" if hits else "unmatched_text"
                if p.suffix.lower() == ".pdf":
                    rec["text_match_pages"] = hits
                if not hits:
                    audit["issues"].append(f"{key} quote not found after Unicode and whitespace normalization")
            else:
                audit["issues"].append(f"{key} needs visual quote review")
        records[key] = rec
    audit["evidence"] = records


def datum(entry,sources):
    """Read one raw value from a CSV record or accept a documented manual transcription."""
    if "column" in entry:
        src = sources[entry["ref"]]
        with Path(src["file"]).open(encoding=src.get("encoding","utf-8-sig"),newline="") as stream:
            rows = list(csv.reader(stream, delimiter=src.get("sep",",")))
        header = rows[0]
        if len(set(header)) != len(header) or int(entry["row"]) < 2:
            raise ValueError("Expected unique headers and record >=2 (header = record 1)")
        raw = rows[int(entry["row"])-1][header.index(entry["column"])]
        if "value" in entry and float(raw) != float(entry["value"]):
            raise ValueError("Value differs from the selected record for "+entry["label"])
        if "label_column" in entry and rows[int(entry["row"])-1][header.index(entry["label_column"])] != entry["label"]:
            raise ValueError("Row-label mismatch for "+entry["label"])
    else:
        raw = entry["value"]
    n = float(raw)
    if not math.isfinite(n):
        raise ValueError("Supply a finite observation for "+entry["label"])
    return raw,n


def draw(spec, audit):
    evidence(spec,audit)
    records = audit["evidence"]
    w,h = spec.get("size_mm",[180,94])
    fig = plt.figure(figsize=(w/25.4,h/25.4),dpi=130,facecolor="#FFFFFF")
    base = fig.add_axes([0,0,1,1],frameon=False)
    base.set_xlim(0,1)
    base.set_ylim(0,1)
    base.set_axis_off()
    fs = spec.get("fontsize",9)
    lang = spec.get("lang","en")
    default_sections = ["研究方法","主要发现","结论"] if lang=="zh" else ["METHOD", "FINDING","INFERENCE"]
    headings = spec.get("headings",default_sections)
    ledger = audit["elements"]
    def register(obj, ident, data):
        if ident in ledger or not re.fullmatch(r"[A-Za-z_][a-zA-Z0-9_.-]*",ident):
            raise ValueError("Invalid or duplicate semantic id "+ident)
        refs = data.get("refs",[data.get("ref")])
        if not refs or any(k not in records for k in refs):
            raise ValueError(f"Missing source for {ident} ({refs})")
        ledger[ident] = data
        obj.set_gid(ident)
        return obj

    def text(ax,x,y,ident,entry,k=1,ink=INK,align="left",weight="normal",v="center",width=None):
        label = entry["text"]
        obj = ax.text(x,y,label,ha=align,va=v,color=ink,weight=weight,fontsize=fs*k,
                      linespacing=1.2,zorder=6)
        if width:
            box = obj.get_window_extent(fig.canvas.get_renderer())
            if box.width > width*ax.bbox.width:
                audit["issues"].append(f"{ident} exceeds its width; shorten wording or insert a newline")
        return register(obj,ident,entry)
    def rule(x1,y1,x2,y2,color=RULE,lw=.65):
        base.plot([x1,x2],[y1,y2],color=color,lw=lw,zorder=0)
    def panel(box):
        a=fig.add_axes(box,frameon=False)
        a.set_xlim(0,1)
        a.set_ylim(0,1)
        a.set_axis_off()
        return a
    def diagram(block,box,prefix):
        a=panel(box)
        centers = {}
        colors = set()
        kinds = set()
        def shape(c,size,kind,fc,ec,border,z):
            x,y=c
            dx,dy=size
            if not (0<dx<=1 and 0<dy<=1 and dx/2<=x<=1-dx/2 and dy/2<=y<=1-dy/2):
                raise ValueError(f"{prefix} shape outside local panel at {c} size {size}")
            if kind=="oval":
                p = Ellipse((x,y),dx,dy)
            elif kind=="diamond":
                p = Polygon([(x-dx/2,y),(x,y+dy/2),(x+dx/2,y),(x,y-dy/2)])
            elif kind=="rect":
                p = Rectangle((x-dx/2,y-dy/2),dx,dy)
            elif kind=="round":
                p = FancyBboxPatch((x-dx/2,y-dy/2),dx,dy,boxstyle="round,pad=0,rounding_size=.026")
            else:
                raise ValueError("Unknown shape "+kind)
            p.set(facecolor=fc,edgecolor=ec,lw=border,zorder=z)
            a.add_patch(p)
            return p
        for g in block.get("regions",[]):
            x,y=g["at"]
            dx,dy=g["size"]
            bg = shape(g["at"],g["size"],g.get("shape","rect"),g.get("fill",PALE),g.get("edge",RULE),.65,0)
            register(bg,prefix+"-"+g["id"],g)
            if g.get("text"):
                text(a,x-dx/2+.02,y+dy/2-.04,prefix+"-"+g["id"]+"-label",g,.79,SLATE,v="top",width=dx-.04)
        for i,n in enumerate(block["nodes"]):
            ident=prefix+"-"+n["id"]
            x,y=n["at"]
            size=n.get("size",[.26,.24])
            color=n.get("edge",TEAL)
            shape_key=n.get("shape","round")
            node=shape((x,y),size,shape_key,n.get("fill","#F6FAFA"),color,1.1,4)
            register(node,ident,n)
            centers[n["id"]]=(n["at"],node)
            if n.get("text"):
                label=text(a,x,y,ident+"-label",n,n.get("scale",.93),n.get("ink",INK),"center",
                           n.get("weight","normal"),width=size[0]-.01)
                if label.get_window_extent(fig.canvas.get_renderer()).height > a.bbox.height*size[1]:
                    audit["issues"].append(ident+" label taller than node")
        grammar={"step":("-|>","-",SLATE), "activation":("-|>","-",TEAL),
                 "association":("-","--",SLATE),"binding":("-","-",SLATE),
                 "hypothesis":("-|>","--",AMBER), "inhibition":("-[","-",AMBER),
                 "transport":("->","-",SLATE),"exchange":("<->","-",SLATE)}
        for e in block.get("edges",[]):
            start,n1=centers[e["from"]]
            end,n2=centers[e["to"]]
            typ=e["kind"]
            kinds.add(typ)
            style,ls,color=grammar[typ]
            if typ=="inhibition":
                style="-[,widthB=.5,lengthB=0"
            edge=FancyArrowPatch(start,end,patchA=n1,patchB=n2,shrinkA=2,shrinkB=2,
                                 arrowstyle=style,mutation_scale=fs*1.12,linewidth=1.15,
                                 color=color,linestyle=ls,connectionstyle=f"arc3,rad={e.get('bend',0)}",zorder=2)
            a.add_patch(edge)
            ident=prefix+"-"+e["id"]
            register(edge,ident,e)
            if e.get("text"):
                text(a,*e["at"],ident+"-label",e,.8,color,"center")
        for cap in block.get("captions",[]):
            text(a,*cap["at"],prefix+"-"+cap["id"],cap,cap.get("scale",.84),
                 cap.get("ink",SLATE),cap.get("align","center"))
        if kinds and (kinds-{"step"}) and not block.get("captions") and not all(e.get("text") for e in block["edges"]):
            audit["issues"].append(prefix+" explain edge types on the figure")
        audit.setdefault("diagram_grammar",{})[prefix] = {k:grammar[k] for k in sorted(kinds)}

    def quantitative(result, box):
        values = result["values"]
        if len(set(v["label"] for v in values)) != len(values):
            raise ValueError("Use one unique label per comparison")
        raw_y=[datum(item,records) for item in values]
        features = [({"low","high"} <= v.keys()) for v in values]
        if any(("low" in v) != ("high" in v) for v in values):
            raise ValueError("Intervals need both bounds")
        if any(features) and not result.get("error_type"):
            raise ValueError("Intervals need error_type")
        if any(features) and not all(features):
            audit["issues"].append("Only some estimates have intervals; explain this in the figure")
        aa=fig.add_axes(box)
        aa.set_axisbelow(True)
        aa.grid(axis="x",lw=.6,color="#DDE5E7")
        aa.spines[["top","left","right"]].set_visible(False)
        aa.spines["bottom"].set_color(RULE)
        aa.set_yticks(range(len(values)),labels=[entry["label"] for entry in values])
        aa.set_ylim(len(values)-.4,-.6)
        aa.tick_params(axis="y",length=0,labelsize=fs*.92,pad=5)
        aa.tick_params(axis="x",length=2,labelsize=fs*.8,color=RULE)
        aa.xaxis.set_major_locator(MaxNLocator(nbins=4,min_n_ticks=2))
        label=result["axis"]+(" · "+result["error_type"] if any(features) else "")
        aa.set_xlabel(label,fontsize=fs*.88,labelpad=3)
        register(aa.xaxis.label,"result-axis",{**result,"text":label})
        endpoints = [0]
        for i,(item,(raw,val)) in enumerate(zip(values,raw_y)):
            lo,hi=float(item.get("low",val)),float(item.get("high",val))
            if not math.isfinite(lo) or not math.isfinite(hi) or not lo<=val<=hi:
                raise ValueError("Bounds must bracket the observation")
            endpoints.extend([lo,hi])
            ident="result-"+item["id"]
            color=to_hex(item.get("color",TEAL if i==0 else "#768A9B"))
            patch=aa.barh(i,val,height=.48,fc=color,zorder=2)[0]
            record=dict(item,raw=raw,numeric=val,color=color)
            register(patch,ident,record)
            register(aa.get_yticklabels()[i],ident+"-category",{"text":item["label"],"ref":item["ref"]})
            if "low" in item:
                whisker=aa.plot([lo,hi],[i,i],lw=1,color=INK,marker="|",ms=6,zorder=3)[0]
                register(whisker,ident+"-interval",{"ref":item["ref"],"low":lo,"high":hi})
            num = format(val,result["format"]) if "format" in result else str(raw)
            lab=aa.annotate(num,(lo if val<0 else hi,i),xytext=(-4 if val<0 else 4,0),
                            textcoords="offset points",ha="right" if val<0 else "left",va="center",
                            weight="bold",color=INK,fontsize=fs*.94)
            register(lab,ident+"-number",{"ref":item["ref"],"text":num,"parent":ident})
        span=max(endpoints)-min(endpoints) or 1
        lo,hi=result.get("range",[min(endpoints)-(.27*span if min(endpoints)<0 else 0),
                                   max(endpoints)+(.27*span if max(endpoints)>0 else 0)])
        if lo>=hi or lo>min(endpoints) or hi<max(endpoints):
            raise ValueError("Bar scale must include zero and all values and bounds; check units")
        aa.set_xlim(lo,hi)
        aa.axvline(0,linewidth=.8,color=SLATE)
        audit["scale"]={"range":[lo,hi],"axis":label,"baseline":0,"orientation":"horizontal"}

    base.add_patch(Rectangle((.04,.943),.055,.012,fc=TEAL,ec="none"))
    text(base,.04,.867,"question",spec["question"],1.46,INK,weight="bold",width=.92)
    rule(.04,.773,.96,.773)
    wide = w/h >= 1.28
    if wide:
        left=[.035,.27,.432,.39]
        right=[.525,.27,.435,.39]
        qbox=[.642,.37,.305,.265]
        h1,h2=(.04,.714),(.52,.714)
        rule(.49,.27,.49,.734)
    else:
        left=[.05,.513,.90,.195]
        right=[.05,.241,.90,.195]
        qbox=[.26,.305,.66,.121]
        h1,h2=(.05,.736),(.05,.463)
        rule(.04,.495,.96,.495)
    for i,(x,y) in enumerate([h1,h2]):
        base.text(x,y,f"0{i+1}   "+headings[i],ha="left",va="center",weight="bold",
                  color=TEAL if i==0 else AMBER,fontsize=fs*.91)
    diagram(spec["method"],left,"method")
    result=spec["result"]
    if "values" in result:
        quantitative(result,result.get("box",qbox))
    else:
        diagram(result,right,"result")
    base.add_patch(Rectangle((.025,.036),.95,.177,fc=PALE,ec="none"))
    base.add_patch(Rectangle((.025,.036),.006,.177,fc=TEAL,ec="none"))
    base.text(.05,.162,headings[2],fontsize=fs*.79,color=TEAL,weight="bold",ha="left",va="center")
    text(base,.05,.092,"conclusion",spec["conclusion"],1.06,INK,weight="bold",width=.90)
    audit["layout"]="columns" if wide else "rows"
    audit["source_to_ids"]={key:[ident for ident,entry in ledger.items() if key in entry.get("refs",[entry.get("ref")])]
                             for key in records}
    return fig


if __name__=="__main__":
    run("graphical-abstract/v1",draw)
