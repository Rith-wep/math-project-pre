from collections import defaultdict
import re
import unicodedata
from mathematics import check
from storage import REVISION,digest,source


# preserve operator roles while indexing full unicode source text
def fingerprint(text):
    return unicodedata.normalize("NFC",text.strip()).replace("−","-")


class GroupIndex:
    # maintain a reverse map for incremental occurrence replacement
    def __init__(self):
        self.groups=defaultdict(dict)
        self.keys=defaultdict(set)

    # retire old memberships without deleting primary evidence
    def retire(self,key):
        for group in self.keys.pop(key,set()):
            del self.groups[group][key]
            if not self.groups[group]:
                del self.groups[group]

    # upsert one typed occurrence into a stable fingerprint bucket
    def add(self,basis,value,key,page,answer=None,method=None):
        group=(basis,digest(value))
        self.groups[group][key]=(page,answer,method)
        self.keys[key].add(group)

    # emit a single membership list per shared key
    def records(self):
        for (basis,fp),bucket in sorted(self.groups.items()):
            if len(bucket)<2:
                continue
            members=sorted(bucket)
            relation="overlap"
            status="unchecked"
            if basis.endswith("checksum"):
                relation="exact"
            elif basis=="expression shape":
                relation="near"
            elif basis=="same question":
                methods={v[2] for v in bucket.values()}
                relation="alternative" if len(methods)>1 else "overlap"
                answers=sorted({v[1] for v in bucket.values() if v[1]})
                checks={check(answers[0],a) for a in answers[1:]}
                if "contradicted" in checks:
                    relation,status="conflict","candidate"
                elif checks:
                    status="equivalent" if checks=={"symbolic"} else "unresolved"
            yield dict(id="G"+digest([basis,fp]),fingerprint=fp,basis=basis,
                       canonical=members[0],members=members,references=[bucket[k][0] for k in members],
                       relation=relation,conflict=status,version=REVISION)


# collect bounded signatures for one revised occurrence
def index_row(index,key,r,graph):
    index.retire(key)
    kind=r["type"]

    # attach the physical page to every evidence signature
    def put(basis,value):
        index.add(basis,value,key,r["page"])

    if kind=="expression":
        text=fingerprint(r["original"])
        put("normalized expression",text)
        if len(text)>5:
            put("expression shape",re.sub(r"[0-9]+","#",text))
    if kind=="block" and r["text"]:
        put("normalized content",fingerprint(r["text"]))
    if kind=="solution":
        put("method",r["method"])
        steps=[graph[i] for i in r["steps"]]
        put("worked steps",[(s["rule"],fingerprint(graph[s["input"]]["original"]),
                             fingerprint(graph[s["output"]]["original"])) for s in steps])
        index.add("same question",r["question"],key,r["page"],r["exact"],r["method"])
    if kind in ("formula","rule","theorem"):
        put("formula",fingerprint(r["statement"]))
    if kind in ("question","subpart") and r["expressions"]:
        put("question identity",[r["label"],r["session"],[fingerprint(graph[i]["original"]) for i in r["expressions"]]])


# scope page evidence to the caller's current batch
def duplicates(docs,pages,graph):
    index=GroupIndex()
    for doc in docs.values():
        for key in [doc["id"],*doc["aliases"]]:
            index.add("file checksum",doc["sha256"],key,key)
    for page in pages.values():
        if page["imageHash"]:
            index.add("page checksum",page["imageHash"],page["id"],page["id"])
    for key,r in graph.items():
        index_row(index,key,r,graph)
    return list(index.records())
