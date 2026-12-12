"""Relationship atlas. Region containment is geometry, never a directional edge."""
STYLES = {
    "sequence": ("#164c79","tip",None,"Sequence"),
    "input": ("#056960","open",None,"Input"),
    "depends": ("#633993","tip","7 4","Dependency"),
    "association": ("#506678","plain","4 3","Association"),
    "positive": ("#176948","tip",None,"Positive effect"),
    "negative": ("#a23712","bar",None,"Negative effect"),
    "inferred": ("#6f5098","open","3 4","Proposed link"),
    "return": ("#a05316","tip","8 3 2 3","Return"),
    "contrast": ("#555963","plain",None,"Comparison")
}


def check_domain(p,nodes,zones,warn):
    for zone in zones.values():
        seen={zone["id"]}
        owner=zone.get("zone")
        while owner:
            if owner in seen or owner not in zones:
                raise ValueError("invalid containment: "+str(owner))
            seen.add(owner)
            owner=zones[owner].get("zone")
    links = set()
    for e in p.get("edges",[]):
        a,b,k=e["a"],e["b"],e["kind"]
        if k=="sequence":
            links.add((a,b))
            if "rank" in nodes[a] and "rank" in nodes[b] and nodes[a]["rank"]>=nodes[b]["rank"]:
                warn.append("check order against source: "+e["id"])
        if k in {"negative","positive"} and not e.get("basis"):
            warn.append("record support for signed effect: "+e["id"])
        if k in {"association","contrast"} and any(t in e.get("label","") for t in ("→","induces","导致")):
            warn.append("check directional language on undirected edge: "+e["id"])
    ready=set(nodes)
    while ready:
        fresh=ready-{b for a,b in links if a in ready}
        if not fresh:
            warn.append("sequence cycle; distinguish sourced return from forward order: "+str(sorted(ready)))
            break
        ready-=fresh
