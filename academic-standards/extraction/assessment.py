from collections import Counter
from storage import VERSION, digest
from schemas import validate
from groups import duplicates
from review import restore
from evaluation import evaluate


# keep mathematical, educational and rights decisions independent
def reviews(graph, checks, pairs):
    queue = []

    # retain the precise occurrence and reason for each open issue
    def flag(key,reason,axis="mathematical"):
        queue.append(dict(validate("review",dict(id="R"+digest([key,reason,axis])[:32],version=VERSION,
                                            page=graph[key]["page"],target=key,reason=reason,status="pending")),axis=axis))

    seen = set()
    for key,r in graph.items():
        if r["page"] not in seen:
            flag(key,"source authentication","source")
            flag(key,"teacher review","educational")
            seen.add(r["page"])
        for issue in r.get("ambiguity",[])+r.get("discrepancies",[]):
            flag(key,issue)
        if r["confidence"]<.75:
            flag(key,"low confidence "+r["type"])
        if r.get("continuation"):
            flag(key,"confirm continuation")
        if r["type"] in ("question","subpart") and not r["wording"]:
            flag(key,"missing wording or reconstruction")
        if r["type"] in ("mapping","term","visual","pedagogy"):
            flag(key,{"mapping":"curriculum adoption","term":"Khmer wording","visual":"visual constraints",
                      "pedagogy":"teaching interpretation"}[r["type"]])
        if r.get("conditions") or r.get("assumptions"):
            flag(key,"unverified conditions")
    for c in checks:
        if c["result"]!="symbolic":
            flag(c["target"],c["result"]+" "+c["limitations"][0])
    for d in pairs:
        if d["relation"]=="conflict":
            for key in d["members"]:
                flag(key,"conflicting answers")
    return list({r["id"]:r for r in queue}.values())



# assemble one complete report in memory before snapshot publication
def report(docs,pages,graph,checks,selected,ledger,labels=None):
    current={k:pages[k] for k in selected}
    groups=duplicates(docs,current,graph)
    queue=restore(ledger,reviews(graph,checks,groups),graph)
    metrics=evaluate(graph,current,labels)
    metrics.update(records=len(graph),checks=dict(Counter(c["result"] for c in checks)),
                   reviewStates=dict(Counter(q["status"] for q in queue)),
                   reviews=len(queue),groups=len(groups))
    return {"ReviewQueue":queue,"Duplicates":groups,"Metrics":metrics,"Checks":checks}
