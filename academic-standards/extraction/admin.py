from jsonschema import Draft202012Validator
from storage import REVISION,BASE,WORK,read
from providers import GATES
from schemas import shape

COUNT={"type":"integer","minimum":0}
FLAG={"type":"boolean"}
ENUM_STATES=["pending","accepted","rejected","superseded","reopened","needs_review"]


# constrain all public counts to fixed keys and exclude arbitrary provider strings
def counts(names):
    return shape({k:COUNT for k in names})


# declare a closed read-only aggregate contract for future authenticated consumers
def contract():
    return shape(dict(
        version={"const":REVISION},health={"enum":["idle","running","complete","interrupted"]},
        library=counts(["documents","pages","selectedSources","selectedPages"]),
        documents=counts(["represented","pending","complete"]),
        pages=counts(["rendered","pending","needsReview"]),
        progress=counts(["attempted","rendered","received","valid","skipped"]),
        completeness=counts(["matched","blank","failed","unscored"]),
        observations=counts(["question","subpart","expression","step","solution","visual","term","formula"]),
        evaluation=counts(["omitted","unexpected","transcriptions","exact","continuations","linked"]),
        verificationCoverage=counts(["steps","decided","approved"]),
        verification=counts(["symbolic","numerical","contradicted","unsupported","unchecked","inconclusive"]),
        reviews=counts(ENUM_STATES),benchmarks=counts(["research","bench","backend","failed"]),
        provider={"enum":["disabled"]},spending=counts(["liveRequests","reservedMicroUnits","unresolved"]),
        gates=shape(dict.fromkeys(GATES,FLAG)),
        blocked={"type":"array","items":{"enum":list(GATES)+["offlineOnly"]},"uniqueItems":True},
        knowledge=shape(dict(schema={"const":"1.0.0"},release={"const":"provisional"},
                             revision={"const":REVISION},academicApproved=COUNT))
    ))


# bind technical evidence to this exact source revision and refuse stale results
def technical_gates():
    from storage import file_hash
    receipt=WORK/"tests.json"
    gates=dict.fromkeys(GATES,False)
    if receipt.exists():
        data=read(receipt)
        if data["files"]=={p.name:file_hash(p) for p in BASE.glob("*.py")} and data["failed"]==0:
            for name in ("spending","schema","normalization","recovery","replay","reviewIntegrity"):
                gates[name]=True
    return gates


# generate only sanitized summaries from the current completed generation
def summary(docs,pages,selection,progress,metrics):
    gates=technical_gates()
    spec=contract()
    result=dict(version=REVISION,health=progress.get("status","idle"),provider="disabled",
                gates=gates,blocked=[k for k,v in gates.items() if not v]+["offlineOnly"],
                knowledge=dict(schema="1.0.0",revision=REVISION,release="provisional",academicApproved=0))
    represented=len({pages[r["page"]]["source"] for r in selection})
    valid=progress.get("valid",0)
    if metrics and metrics["states"].get("matched",0)==len(selection) and valid==len(selection):
        gates["completeness"]=True
        result["blocked"].remove("completeness")
    evidence=read(WORK/"tests.json") if gates["schema"] else {}
    verdicts=metrics.get("checks",{})
    observations=metrics.get("detected",{})
    fields=dict(observations=observations,evaluation=metrics.get("scores",{}),
                verificationCoverage=dict(steps=observations.get("step",0),
                    decided=sum(verdicts.get(k,0) for k in ("symbolic","numerical","contradicted")),approved=0),
                library=dict(documents=len(docs),pages=len(pages),selectedSources=represented,selectedPages=len(selection)),
                documents=dict(represented=represented,pending=len(docs)),progress=progress,
                pages=dict(rendered=progress.get("rendered",0),pending=len(pages)-valid,needsReview=valid),
                completeness=metrics.get("states",{}),verification=metrics.get("checks",{}),
                reviews=metrics.get("reviewStates",{}),benchmarks=evidence,spending={})
    for name,values in fields.items():
        result[name]={k:values.get(k,0) for k in spec["properties"][name]["properties"]}
    Draft202012Validator(spec).validate(result)
    return result
