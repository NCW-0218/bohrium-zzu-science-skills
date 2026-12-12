"""Apparatus route checks physical channels separately from process dependencies."""
STYLES = {
    "material": ("#056964","tip",None,"Material"),
    "signal": ("#664096","open","7 4","Signal"),
    "energy": ("#9f490b","tip","8 3 2 3","Energy"),
    "mount": ("#4b5d6b","plain",None,"Attachment"),
    "next": ("#133d70","tip",None,"Step order"),
    "return": ("#1b6681","tip","5 3","Return flow"),
    "waste": ("#a73f26","tip","3 3","Waste"),
    "feedback": ("#70406e","open","2 3","Feedback"),
    "depends": ("#525b65","open",None,"Dependency"),
    "unspecified": ("#555b66","plain","4 5","Direction unknown")
}


def check_domain(p,nodes,zones,warn):
    traffic={k:[0,0] for k in nodes}
    occupied=set()
    for e in p.get("edges",[]):
        a,b,k=e["a"],e["b"],e["kind"]
        if k in {"material","waste","return"}:
            traffic[a][1]+=1
            traffic[b][0]+=1
        if k=="next":
            i,j=nodes[a].get("step"),nodes[b].get("step")
            if i is not None and j is not None and int(i)>=int(j):
                warn.append("check step order: "+e["id"])
        if k in {"material","waste","return","signal","energy"}:
            for v,side,role in ((a,e.get("out"),"out"),(b,e.get("in"),"in")):
                if not side and nodes[v].get("ports"):
                    warn.append("specify port on "+v+" for "+e["id"])
                if side:
                    if (v,side) in occupied:
                        warn.append("shared port: "+v+" "+side+"; check split/merge")
                    occupied.add((v,side))
                    ports=nodes[v].get("ports")
                    if ports and ports.get(side) not in ("both",role):
                        warn.append("incompatible port: "+v+" "+side+" "+e["id"])
    for k,(inc,out) in traffic.items():
        role=nodes[k].get("role")
        if role=="source" and (inc or not out) or role=="sink" and (out or not inc):
            warn.append("unexpected material direction: "+k)
        if role=="through" and not (inc and out):
            warn.append("incomplete material path: "+k)
        if role=="split" and (not inc or out<2) or role=="merge" and (inc<2 or not out):
            warn.append("check junction: "+k)
