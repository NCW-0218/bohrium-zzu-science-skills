"""Signed relation grammar. A reported association has no causal endpoint."""
STYLES = {
    "activation": ("#126259","tip",None,"Activation"),
    "inhibition": ("#b33f12","bar",None,"Inhibition"),
    "binding": ("#4e5084","plain",None,"Binding"),
    "association": ("#526b80","plain","3 4","Association"),
    "modification": ("#693795","dot",None,"Modification"),
    "transport": ("#065d9f","open","8 4","Transport"),
    "indirect": ("#126259","tip","5 4","Indirect activation"),
    "indirect-inhibition": ("#b33f12","bar","5 4","Indirect inhibition"),
    "proposed": ("#775730","open","2 4","Proposed direction"),
    "recruitment": ("#703774","open",None,"Recruitment"),
    "transition": ("#2f4c6c","tip",None,"State change")
}


def check_domain(p,nodes,zones,warn):
    names={}
    for a in nodes.values():
        if not a.get("kind"):
            warn.append("specify entity type: "+a["id"])
        k=(a.get("species"),a["label"])
        if k in names and names[k]!=a.get("kind"):
            warn.append("gene/protein or type ambiguity: "+a["id"])
        names[k]=a.get("kind")
        if a.get("transmembrane") and zones.get(a.get("zone"),{}).get("kind")!="membrane":
            warn.append("check receptor at membrane: "+a["id"])
    signs={}
    for e in p.get("edges",[]):
        a,b,k=e["a"],e["b"],e["kind"]
        if k in {"activation","inhibition","indirect","indirect-inhibition"}:
            idx=(a,b,e.get("condition"))
            signs.setdefault(idx,set()).add("-" if "inhibition" in k else "+")
            if len(signs[idx])>1:
                warn.append("opposite signs in same context: "+e["id"])
            if not e.get("basis"):
                warn.append("record evidence for direction and sign: "+e["id"])
        if k=="transport" and (not nodes[a].get("zone") or not nodes[b].get("zone")
                               or nodes[a]["zone"]==nodes[b]["zone"]):
            warn.append("check transport compartments: "+e["id"])
        if k=="modification" and not e.get("label"):
            warn.append("label modification or mark type unknown: "+e["id"])
        if k=="binding" and any(t in e.get("label","") for t in ("→","activates","激活")):
            warn.append("binding alone does not establish direction: "+e["id"])
