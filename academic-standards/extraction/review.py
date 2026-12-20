from datetime import datetime, timezone
from storage import digest, read, save, BASE, REVISION

TRANSITIONS={
    "pending":{"accepted","rejected","superseded"},
    "accepted":{"reopened","superseded"},
    "rejected":{"reopened","superseded"},
    "reopened":{"accepted","rejected","superseded"},
    "superseded":set()
}


# apply operator-supplied reviewer attribution to an exact issue revision under the cli lock
def decide(folder,issue,status,reviewer,evidence):
    if issue["axis"]=="legacy":
        raise ValueError("historical issues are read-only")
    if not reviewer.strip() or not evidence.strip():
        raise ValueError("reviewer and evidence required")
    history=events(folder,issue["id"])
    previous=history[-1]["status"] if history else "pending"
    if status not in TRANSITIONS[previous] or issue["status"]!=previous:
        raise ValueError("invalid or stale review transition")
    event=dict(version=REVISION,id=issue["id"],target=issue["target"],axis=issue["axis"],
               reviewer=reviewer,evidence=evidence,status=status,previous=previous,
               revision=len(history)+1,at=datetime.now(timezone.utc).isoformat())
    save(folder/issue["id"]/f"{event['revision']:08d}.json",event)


# validate immutable revision order before restoring a decision
def events(folder,key):
    if not key.startswith("R") or not key[1:].isalnum():
        raise ValueError("invalid issue id")
    result=[]
    state="pending"
    for file in sorted((folder/key).glob("*.json")):
        event=read(file)
        if event["id"]!=key or event["revision"]!=len(result)+1 or event["previous"]!=state or event["status"] not in TRANSITIONS[state]:
            raise ValueError("invalid review history")
        result.append(event)
        state=event["status"]
    return result


# retain the original queue alongside revision-specific decisions
def restore(folder,queue,graph,archive=None):
    issues={}
    for r in archive if archive is not None else read(BASE/"reports/ReviewQueue.json"):
        issues[r["id"]]=dict(r,axis="legacy",historical=True)
    for r in queue:
        key="R"+digest([r["target"],r["reason"],r["axis"],graph[r["target"]]])
        issues[key]=dict(r,id=key,historical=False)
    catalog=folder/"catalog.json"
    prior=read(catalog) if catalog.exists() else {}
    for key,value in prior.items():
        issues.setdefault(key,dict(value,historical=True))
    save(catalog,issues)
    for key,r in issues.items():
        history=events(folder,key)
        if history:
            r["status"]=history[-1]["status"]
    return list(issues.values())
