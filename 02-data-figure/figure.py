"""Map CSV/TSV, Excel, or JSON cells to individual vector marks. See SKILL.md."""
import csv
import math
import re
from pathlib import Path

from proof import INK, PALETTE, plt, read, run, sha
from matplotlib.colors import to_hex, Normalize
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from matplotlib.cm import ScalarMappable

MARKERS = "os^DvpPX"
HATCHES = ["", "///", "....", "\\\\", "--", "++", "xx", "oo"]


def number(value, ref):
    try:
        n = float(value)
        if not math.isfinite(n) or isinstance(value, bool):
            raise ValueError
        return n
    except (ValueError, TypeError) as err:
        raise ValueError(f"{ref} expected a finite numeric value, got {value!r}") from err


def table(cfg, audit):
    file = Path(cfg["file"])
    p = str(file)
    audit["sources"][p] = sha(file)
    suffix = file.suffix.lower()
    rowno = int(cfg.get("header", 1))
    if rowno < 1:
        raise ValueError("header is a one-based record number")
    if suffix == ".json":
        rows = read(file)
        for k in cfg.get("keys", []):
            rows = rows[k]
        if not isinstance(rows, list) or not rows or any(not isinstance(r, dict) for r in rows):
            raise ValueError("JSON must select a nonempty array of objects")
        return [(i, row) for i, row in enumerate(rows)]
    if suffix in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        wb = load_workbook(file, read_only=True, data_only=True)
        sheet = cfg["sheet"]
        cells = list(wb[sheet].values)
        wb.close()
    else:
        with file.open(encoding=cfg.get("encoding", "utf-8-sig"), newline="") as handle:
            cells = list(csv.reader(handle, delimiter=cfg.get("sep", "\t" if suffix == ".tsv" else ",")))
    names = [str(v).strip() if v is not None else "" for v in cells[rowno-1]]
    if "" in names or len(names) != len(set(names)):
        raise ValueError(p+" has empty or duplicated column names. Select the correct header or create a mapped extract.")
    rows = []
    for i, values in enumerate(cells[rowno:], rowno+1):
        if not values or all(v in ("", None) for v in values):
            audit["issues"].append(f"{p} blank record {i} skipped")
            continue
        if len(values) != len(names):
            raise ValueError(f"{p} record {i} has {len(values)} cells for {len(names)} columns")
        rows.append((i, dict(zip(names, values))))
    return rows


def plot_panel(ax, cfg, pane, audit, extra):
    panel = f"panel-{pane+1}"
    elements = audit["elements"]
    rows = table(cfg, audit)
    xcol, series = cfg["x"], cfg["series"]
    kind = cfg["kind"]
    if kind not in {"bar", "line", "scatter", "heatmap"}:
        raise ValueError("kind must be bar / line / scatter / heatmap")
    if not series or len({s["label"] for s in series}) != len(series):
        raise ValueError("Each series needs a unique label")
    if cfg.get("axis_source") is None:
        audit["issues"].append(panel+" supply axis_source for units and labels")
    if kind == "bar" and cfg.get("yscale", "linear") != "linear":
        raise ValueError("A bar requires a linear axis and a visible zero baseline")
    if kind == "heatmap" and any(k in cfg for k in ["xlim","ylim","yscale","xscale"]):
        raise ValueError("Heatmaps use explicit row and series order; use clim to set colors")
    if kind != "heatmap" and len(series) > len(PALETTE):
        raise ValueError("Split into panels with <=8 series per panel")
    ax.set_gid(panel)
    ax.set_title(cfg.get("title", ""), loc="left", pad=10, fontweight="bold", wrap=False)
    ax.set_xlabel(cfg["xlabel"])
    ax.set_ylabel(cfg["ylabel"])
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(length=3, width=.7)
    categorical = kind in {"bar", "heatmap"} or cfg.get("categorical", False)
    if categorical and cfg.get("xscale","linear") != "linear":
        raise ValueError("Do not log-transform a category")
    keys = []
    result = []
    legend = []
    colors = set()
    missing = cfg.get("missing", ["", "NA", "N/A", "NaN", None])
    for j, s in enumerate(series):
        color = to_hex(s.get("color", PALETTE[j % len(PALETTE)]))
        if kind != "heatmap" and color in colors:
            raise ValueError("Repeated series color in "+panel)
        colors.add(color)
        marker = s.get("marker", MARKERS[j % len(MARKERS)])
        hatch = s.get("hatch", HATCHES[j % len(HATCHES)])
        has_error = "error" in s or "low" in s or "high" in s
        if has_error and (not s.get("error_type") or kind == "heatmap" or ("error" in s and ("low" in s or "high" in s))):
            raise ValueError("Supply an error_type and either symmetric error or bounds for a non-heatmap series")
        vals, seen = [], set()
        for i, row in rows:
            if not all(str(row[k]) == str(v) for k, v in s.get("where", {}).items()):
                continue
            ident = f"{panel}-series-{j+1}-row-{i}"
            rawx, rawy = row[xcol], row[s["y"]]
            link = {"file": cfg["file"], "sheet": cfg.get("sheet"), "keys": cfg.get("keys", []),
                    "record": i, "x_field": xcol, "y_field": s["y"], "x_raw": str(rawx), "y_raw": str(rawy),
                    "source": str(row[cfg["locator"]]) if "locator" in cfg else cfg.get("origin", cfg["file"])}
            if rawx in missing:
                raise ValueError(f"{ident} missing {xcol}, cannot place")
            x = str(rawx) if categorical else number(rawx, ident+" x")
            if categorical and x not in keys:
                keys.append(x)
            if kind != "scatter" and x in seen:
                raise ValueError(f"{ident} duplicated {x!r}, separate groups or use scatter instead of silent aggregation")
            seen.add(x)
            if rawy in missing:
                audit.setdefault("missing", []).append(link)
                vals.append((x, None, ident, link))
                continue
            y = number(rawy, ident+" y")
            if "error" in s:
                e = number(row[s["error"]], ident+" error")
                if e < 0:
                    raise ValueError(ident+" negative error")
                link.update(low=y-e, high=y+e, error_field=s["error"], error_type=s["error_type"])
            elif has_error:
                lo = number(row[s["low"]], ident+" lower bound")
                hi = number(row[s["high"]], ident+" upper bound")
                if not lo <= y <= hi:
                    raise ValueError(ident+" bounds do not bracket the estimate")
                link.update(low=lo, high=hi, low_field=s["low"], high_field=s["high"], error_type=s["error_type"])
            if "n" in s:
                n = number(row[s["n"]], ident+" n")
                if n <= 0 or not n.is_integer():
                    raise ValueError(ident+" n must be a positive integer")
                link.update(n=int(n), n_field=s["n"])
            if cfg.get("yscale") == "log" and link.get("low", y) <= 0:
                raise ValueError(ident+" cannot show nonpositive y or error on log axis")
            if cfg.get("xscale") == "log" and x <= 0:
                raise ValueError(ident+" cannot show nonpositive x on log axis")
            vals.append((x, y, ident, link))
        if not any(v[1] is not None for v in vals):
            raise ValueError(f"{panel} {s['label']} no valid values")
        if kind == "line" and not categorical:
            vals.sort(key=lambda v:v[0])
        result.append((s, color, marker, hatch, vals))
    if categorical and "order" in cfg:
        if len(cfg["order"]) != len(keys) or set(cfg["order"]) != set(keys):
            raise ValueError("order must include each displayed x label exactly once")
        keys = cfg["order"]
    if kind == "heatmap":
        values = [val[1] for *_, vs in result for val in vs if val[1] is not None]
        lo, hi = cfg.get("clim", [min(values), max(values)])
        if lo > min(values) or hi < max(values) or lo >= hi:
            raise ValueError("Choose a nonempty clim enclosing the full data range")
        scale = ScalarMappable(norm=Normalize(lo, hi), cmap=cfg.get("cmap", "viridis"))
        cb = ax.figure.colorbar(scale, ax=ax, fraction=.045, pad=.03)
        cb.set_label(cfg["color_label"])
        cb.solids.set_rasterized(False)
        ax.set_facecolor("#E4E8EA")
        ax.set_yticks(range(len(series)), labels=[s["label"] for s in series])
        ax.set_xlim(-.5,len(keys)-.5)
        ax.set_ylim(len(series)-.5,-.5)
        audit.setdefault("scales", {})[panel] = {"clim":[lo,hi], "cmap":scale.cmap.name,
                                                 "label": cfg["color_label"], "empty":"gray"}
    else:
        ax.set_axisbelow(True)
        ax.grid(axis="y", linewidth=.5, color="#DDE4E8")
        ax.set_xscale(cfg.get("xscale","linear"))
        ax.set_yscale(cfg.get("yscale","linear"))
        ax.margins(y=.12, x=.07)
    if categorical:
        ax.set_xticks(range(len(keys)), labels=keys)
    if cfg.get("rotation"):
        plt.setp(ax.get_xticklabels(), rotation=cfg["rotation"], ha="right", rotation_mode="anchor")
    for j, (s, color, marker, hatch, vals) in enumerate(result):
        group = f"{panel}-series-{j+1}"
        width = .8 / len(result)
        def xp(x):
            v = keys.index(x) if categorical else x
            return v + (j - (len(series)-1)/2)*width if kind == "bar" else v
        if kind == "line":
            if categorical:
                by_x = {x:y for x,y,_,_ in vals}
                xs, ys = list(range(len(keys))), [by_x.get(x) for x in keys]
            else:
                xs, ys = [x for x,*_ in vals], [y for _,y,*_ in vals]
            if sum(y is not None for y in ys) > 1:
                ax.plot(xs,ys, lw=1.4,color=color,ls=s.get("ls","-"),gid=group+"-line",zorder=2)
        if kind != "heatmap":
            label = s["label"]
            if "error_type" in s:
                label += " (" + s["error_type"] + ")"
            if kind == "bar":
                legend.append(Patch(facecolor=color, edgecolor=INK, hatch=hatch, label=label))
            else:
                legend.append(Line2D([], [], marker=marker, color=color, markersize=5, lw=1.4,
                                     ls=s.get("ls","-") if kind == "line" else "none", label=label))
        for x, y, ident, link in vals:
            if y is None:
                continue
            xx, yy = xp(x), j if kind == "heatmap" else y
            if kind == "bar":
                bar = ax.bar(xx,y,width=width*.93,color=color,edgecolor=INK,linewidth=.55,hatch=hatch,zorder=2)[0]
                bar.set_gid(ident)
            elif kind == "heatmap":
                color = to_hex(scale.to_rgba(y))
                ax.add_patch(Rectangle((xx-.5,yy-.5),1,1,ec="white",lw=.7,fc=color,gid=ident))
            else:
                ax.plot(xx,yy,ls="none",marker=marker,ms=s.get("ms",5.5),color=color,
                        markeredgecolor="white",markeredgewidth=.6,gid=ident,zorder=4)
            elements[ident] = dict(link, kind=kind, panel=pane, xy=[float(xx),float(yy)], value=y,
                                   label=s["label"], color=color)
            if "low" in link:
                ax.plot([xx,xx],[link["low"],link["high"]],color=INK,marker="_",ms=6,
                        gid=ident+"-error",lw=.85,zorder=3)
                elements[ident+"-error"] = {"parent":ident, "bounds":[link["low"],link["high"]]}
            if cfg.get("labels") or ("n" in link and cfg.get("show_n")):
                label = (format(y,cfg.get("format",".4g")) if cfg.get("labels") else "")
                if "n" in link and cfg.get("show_n"):
                    label = (label+"  n="+str(link["n"])).strip()
                if kind == "heatmap":
                    red, green, blue, _ = scale.to_rgba(y)
                    ink = "white" if .21*red+.72*green+.07*blue < .55 else "#101A20"
                    ax.text(xx,yy,label,ha="center",va="center",color=ink,gid=ident+"-label")
                else:
                    neg = kind == "bar" and y < 0
                    anchor = link.get("low" if neg else "high",y)
                    ax.annotate(label,(xx,anchor),xytext=(0,-5 if neg else 5),textcoords="offset points",
                                va="top" if neg else "bottom",ha="center",fontsize="small",gid=ident+"-label")
                elements[ident+"-label"] = {"parent":ident,"display":label}
    if kind != "heatmap":
        if kind == "bar":
            ax.axhline(0, color=INK, lw=.8)
        for axis in ["x","y"]:
            if axis+"lim" in cfg:
                limits = cfg[axis+"lim"]
                if not limits[0] < limits[1] or (axis=="y" and kind=="bar" and not limits[0] <= 0 <= limits[1]):
                    raise ValueError("Bad limits or truncated bar baseline")
                getattr(ax,"set_"+axis+"lim")(limits)
        lg = ax.legend(handles=legend,loc="upper center",bbox_to_anchor=(.5,-cfg.get("legend_gap",.25)),
                       ncol=cfg.get("legend_cols", min(len(series),3)),frameon=False,fontsize="small")
        for j, t in enumerate(lg.get_texts()):
            ident = f"{panel}-series-{j+1}-legend"
            t.set_gid(ident)
            elements[ident] = {"y":series[j]["y"], "color":result[j][1], "label":t.get_text(),
                               "filter":series[j].get("where",{})}
    extra.append(ax)
    audit.setdefault("axes",{})[panel] = {"xlabel":cfg["xlabel"],"ylabel":cfg["ylabel"],
        "axis_source":cfg.get("axis_source"), "xlim":[float(v) for v in ax.get_xlim()],
        "ylim":[float(v) for v in ax.get_ylim()], "xscale":ax.get_xscale(), "yscale":ax.get_yscale()}


def draw(spec, audit):
    panels = spec.get("panels",[{}])
    cols = max(1,int(spec.get("cols",min(2,len(panels)))))
    rows = math.ceil(len(panels)/cols)
    size = spec.get("size_mm",[max(150,96*cols), 104*rows])
    fig, aa = plt.subplots(rows,cols,squeeze=False,layout="constrained",
                           figsize=[v/25.4 for v in size],dpi=120)
    fig.get_layout_engine().set(w_pad=.11,h_pad=.12,wspace=.09,hspace=.09)
    if spec.get("heading"):
        fig.suptitle(spec["heading"],fontweight="bold")
    if spec.get("note"):
        fig.supxlabel(spec["note"],fontsize="small",ha="center")
    axes = []
    for i, ax in enumerate(aa.flat):
        if i < len(panels):
            plot_panel(ax, {**spec, **panels[i]}, i, audit, axes)
        else:
            ax.remove()
    if audit.get("missing"):
        audit["issues"].append("Review recorded missing cells; no zero substitution")
    fig.proof_axes = axes
    return fig


def verify(fig, nodes, audit):
    """Independently read exported mark coordinates, in SVG points, not merely plot arguments."""
    passed, mismatched, reverse, worst = 0, [], {}, 0
    scale = 72 / fig.dpi
    for ident, link in audit["elements"].items():
        if "xy" not in link or ident not in nodes:
            continue
        e = nodes[ident]
        ax = fig.proof_axes[link["panel"]]
        def svg(x, y):
            xpx, ypx = ax.transData.transform((x,y))
            return float(xpx*scale), float((fig.bbox.height-ypx)*scale)
        x, y = link["xy"]
        expected = svg(x,y)
        left,right = ax.get_xlim()
        bottom,top = sorted(ax.get_ylim())
        if not (left<=x<=right and bottom <= link.get("low",y) <=link.get("high",y)<=top):
            audit["issues"].append("Clipped by axis: "+ident)
        if link["kind"] in ("bar","heatmap"):
            path = e.find(".//{*}path")
            nums = [float(t) for t in re.findall(r"[-+.0-9eE]+",path.get("d"))]
            actual = ((nums[0]+nums[2])/2, nums[5] if link["kind"]=="bar" else (nums[1]+nums[5])/2)
            styles = " ".join(n.get("style","") for n in e.iter())
        else:
            use = e.find(".//{*}use")
            if use is None:
                mismatched.append(ident)
                continue
            actual = (float(use.get("x")),float(use.get("y")))
            styles = use.get("style","")
        delta = math.dist(actual, expected)
        if "low" in link:
            p = nodes[ident+"-error"].find("./{*}path")
            bounds = [float(t) for t in re.findall(r"[-+.0-9eE]+",p.get("d"))]
            delta = max(delta, math.dist(bounds[:2], svg(x,link["low"])), math.dist(bounds[2:4], svg(x,link["high"])))
        worst = max(worst,delta)
        if "url(#" in styles and "fill: url(#" in styles:
            key = re.search(r"fill: url\(#([^)]+)\)",styles).group(1)
            styles += ET_color(nodes[key])
        if delta > .02 or link["color"] not in styles:
            mismatched.append(ident)
        else:
            passed += 1
        key = "|".join(str(link[k]) for k in ["file","sheet","keys","record","y_field"])
        reverse.setdefault(key,[]).append(ident)
    audit["svg_probe"] = {"passed":passed,"mismatched":mismatched,"max_delta_pt":worst}
    audit["cell_to_ids"] = reverse
    if mismatched or not passed:
        audit["issues"].append(f"Check SVG mark position or color: {mismatched[:8]}")


def ET_color(elem):
    return " ".join(str(att) for n in elem.iter() for att in n.attrib.values())


if __name__ == "__main__":
    run("data-figure/v1",draw,verify)
