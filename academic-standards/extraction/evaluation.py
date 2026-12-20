from collections import Counter
from mathematics import check

ROLES={"question","subpart","solution","expression","step","visual","formula","term","mapping","pedagogy"}
FIELDS={"label","original","wording","method","exact","statement","khmer","kind","observed",
        "signs","points","meaning","topic","rule","questionLabel","stepCount","continuation",
        "order","text","type","box","inputText","outputText"}


# compare normalized page rectangles without relying on arbitrary block names
def overlap(a,b):
    if not a or not b:
        return 0
    area=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    return area/((a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-area)


# resolve links to their observable content before evaluation
def features(r,graph):
    block=graph[r.get("block",r["id"])]
    data={k:v for k,v in r.items() if k in FIELDS}
    data.update(box=block["box"],order=block["order"])
    if r["type"]=="block":
        previous=graph.get(r["continuation"])
        data["continuation"]=[previous["page"],previous["kind"],previous["order"]] if previous else None
    if r["type"]=="solution":
        data.update(questionLabel=graph[r["question"]]["label"],stepCount=len(r["steps"]))
    if r["type"]=="step":
        data.update(inputText=graph[r["input"]]["original"],outputText=graph[r["output"]]["original"])
    return data


# require matching labeled properties and optionally a localized source region
def matches(label,item):
    return all(overlap(item.get(k),v)>=.5 if k=="box" else k in item and item[k]==v
               for k,v in label.items())


# match constrained references first and account for every unmatched occurrence
def score(labels,predicted):
    remaining=list(predicted)
    missed=[]
    for target in sorted(labels,key=len,reverse=True):
        if target.get("type") not in ROLES|{"block","definition","theorem","rule","objective","condition","pattern","method"} or set(target)-FIELDS or len(target)<2:
            raise ValueError("invalid evaluation label")
        found=next((i for i,v in enumerate(remaining) if matches(target,v)),None)
        if found is None:
            missed.append(target)
        else:
            remaining.pop(found)
    return missed,remaining


# separate image coverage, manual annotations and independent evidence families
def evaluate(graph,pages,labels=None):
    if labels and (labels.get("version")!="1.0.0" or not labels.get("annotator") or not set(labels["pages"])<=set(pages)):
        raise ValueError("unknown or foreign annotations")
    if any(r["page"] not in pages for r in graph.values()):
        raise ValueError("foreign prediction")
    counts=Counter()
    evaluations={}
    families=set()
    measured=Counter()
    detected=Counter()
    for pid,page in pages.items():
        items=[features(r,graph) for r in graph.values() if r["page"]==pid]
        roles=Counter(i["type"] for i in items)
        blank=len(items)==1 and items[0].get("kind")=="blank"
        expected=(labels or {}).get("pages",{}).get(pid)
        image=page["imageHash"]
        if not image:
            raise ValueError("missing render hash")
        if not items or blank!=page["blank"] or not blank and not any(roles[k] for k in ROLES):
            status="failed"
        elif blank:
            status="blank"
        else:
            status="unscored"
        result=dict(status=status,detected=dict(roles))
        detected.update(roles)
        if expected:
            if type(expected["blank"])!=bool or not isinstance(expected["items"],list):
                raise ValueError("invalid evaluation page")
            if expected["imageHash"]!=image or (not expected["blank"] and not expected["items"]):
                raise ValueError("unbound or empty annotation")
            missed,extra=score(expected["items"],items)
            if status=="failed" or missed or extra or expected["blank"]!=blank:
                result["status"]="failed"
            elif not blank:
                result["status"]="matched"
            result.update(omitted=dict(Counter(x["type"] for x in missed)),
                          unexpected=dict(Counter(x["type"] for x in extra)))
            if image not in families:
                families.add(image)
                remaining=list(missed)
                for target in expected["items"]:
                    kind=target["type"]
                    hit=target not in remaining
                    if not hit:
                        remaining.remove(target)
                    measured[kind+"Expected"]+=1
                    measured[kind+"Matched"]+=int(hit)
                    if kind=="expression" and "original" in target:
                        counts["transcriptions"]+=1
                        counts["exact"]+=int(hit)
                        if not hit and any(i["type"]=="expression" and check(target["original"],i["original"])=="symbolic" for i in extra):
                            counts["possibleEquivalent"]+=1
                    if target.get("continuation"):
                        counts["continuations"]+=1
                        counts["linked"]+=int(hit)
                counts["omitted"]+=len(missed)
                counts["unexpected"]+=len(extra)
        evaluations[pid]=result
    return dict(detected=dict(detected),annotatedCounts=dict(measured),pageEvaluation=evaluations,annotatedFamilies=len(families),scores=dict(counts),
                academicApproved=0,states=dict(Counter(i["status"] for i in evaluations.values())))
