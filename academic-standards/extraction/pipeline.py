import uuid
import re
from copy import deepcopy
from storage import BASE, PRIVATE, VERSION, REVISION, digest, read, save, source, decode
from library import render, settings
from schemas import validate, segment
from mathematics import verify
from assessment import report
from snapshots import publish


# fingerprint the reader, selected evidence and relevant earlier source context
def identity(doc,page,config,model,prompt,fixture,context,version=REVISION):
    code=[digest((BASE/name).read_bytes()) for name in (
        "library.py","mathematics.py","schemas.py","pipeline.py","storage.py")]
    return digest([version,code,doc,page,config,model,prompt,fixture,context])


# validate both byte-level evidence and the derived result before reuse
def completed(state,key,folder):
    try:
        if not isinstance(state,dict) or state["key"]!=key or state["status"]!="needs_review":
            return False
        if not re.fullmatch("A[a-f0-9]{32}",state["id"]):
            return False
        location=folder/state["id"]
        result=read(location/"result.json")
        raw=(location/"raw.json").read_bytes()
        meta=result["image"]
        request=read(location/"run.json")
        if request["key"]!=key or request["page"]!=folder.name or request["image"]!=meta["sha256"]:
            return False
        return (state==read(location/"needs_review.json") and state["artifact"]==digest(result)
                and result["run"]==state["id"] and result["key"]==key
                and result["raw"]==digest(raw) and bool(result["records"])
                and result["page"]==folder.name and result["provider"]==folder.parent.name
                and isinstance(meta["blank"],bool) and isinstance(result["checks"],list)
                and bool(re.fullmatch("[a-f0-9]{64}",meta["sha256"])))
    except (OSError,ValueError,KeyError,TypeError):
        return False


# scan terminal markers after interrupted pointer replacement
def recover(folder,key):
    markers=[folder/"current.json",*sorted(folder.glob("A*/needs_review.json"),
                                         key=lambda p:p.stat().st_mtime_ns,reverse=True)]
    for file in markers:
        try:
            state=read(file)
        except (OSError,ValueError):
            continue
        if completed(state,key,folder):
            if file!=markers[0]:
                save(markers[0],state)
            return state
    return None


# persist an immutable transition before moving the working pointer
def transition(folder,state,status):
    state["status"]=status
    save(folder/state["id"]/(status+".json"),state)
    save(folder/"current.json",state)


# validate a detached working copy and derive only local mathematical fields
def interpret(response,pid,prior,doc=None):
    rows=segment(deepcopy(response),pid,prior,doc)
    graph={**prior,**{r["id"]:r for r in rows}}
    checks=verify(rows,graph)
    for item in checks:
        validate("verification",item)
    return rows,checks


# retain original fixture bytes for repeatable interpretation
def offline(pid,image,attempt,config):
    raw=(BASE/"fixtures"/(pid+".json")).read_bytes()
    save(attempt/"raw.json",raw)
    return decode(raw)


# validate a frozen archive's source, page, image and response bindings
def archive_entry(root,archive,pid,doc,meta):
    item=archive["entries"][pid]
    if item["sourceHash"]!=doc["sha256"] or item["imageHash"]!=meta["sha256"]:
        raise ValueError("stale archived evidence")
    raw=(root/(pid+".json")).read_bytes()
    if digest(raw)!=item["responseHash"]:
        raise ValueError("changed archived response")
    return raw


# decode saved bytes through a pure parser without initializing a transport
def replay(raw,format_name):
    if format_name=="gemini":
        from providers import envelope
        return envelope(raw)
    if format_name=="fixture":
        return decode(raw)
    raise ValueError("unknown archived format")


# run only offline evidence paths and retain failed attempts for diagnosis
def process(doc,page,spec,prior,config,action,context):
    pid=page["id"]
    provider=config["provider"]
    if provider not in ("offline","replay"):
        raise PermissionError("external transport disabled")
    folder=PRIVATE/"hardening"/provider/pid
    cfg=settings(spec["dpi"],0,[0,0,1,1])
    image,meta=render(doc,page,cfg,config.get("cacheMB",160))
    if provider=="replay":
        archive=config["archive"]
        raw=archive_entry(config["archiveRoot"],archive,pid,doc,meta)
        wire=archive["format"]
        evidence=digest([archive,digest(raw)])
    else:
        wire="fixture"
        evidence=digest((BASE/"fixtures"/(pid+".json")).read_bytes())
    key=identity(doc,pid,[cfg,meta],config["model"],wire,evidence,context)
    state=recover(folder,key)
    if state and action!="reprocess":
        attempt=folder/state["id"]
        result=read(attempt/"result.json")
        response=replay((attempt/"raw.json").read_bytes(),wire)
        rows,checks=interpret(response,pid,prior,doc)
        if result["records"]==rows and result["checks"]==checks and meta==result["image"]:
            return rows,checks,meta,True,key
    if action=="validate":
        raise ValueError("missing or stale checkpoint "+pid)
    run="A"+uuid.uuid4().hex
    attempt=folder/run
    state=dict(id=run,key=key)
    transition(folder,state,"rendered")
    try:
        save(attempt/"run.json",dict(version=REVISION,provider=provider,page=pid,key=key,
                                      sourceHash=doc["sha256"],image=meta["sha256"],format=wire))
        transition(folder,state,"extracting")
        if provider=="replay":
            save(attempt/"raw.json",raw)
            response=replay(raw,wire)
        else:
            response=offline(pid,image,attempt,config)
        transition(folder,state,"extracted")
        rows,checks=interpret(response,pid,prior,doc)
        transition(folder,state,"math_pending")
        result=dict(run=run,key=key,page=pid,image=meta,provider=provider,records=rows,
                    raw=digest((attempt/"raw.json").read_bytes()),checks=checks)
        if provider=="offline" and result["raw"]!=evidence:
            raise ValueError("fixture changed during run")
        save(attempt/"result.json",result)
        state["artifact"]=digest(result)
        transition(folder,state,"needs_review")
        return rows,checks,meta,False,key
    except Exception as exc:
        state["error"]=type(exc).__name__
        transition(folder,state,"invalid" if state["status"]=="extracted" else "failed")
        raise


# retain progress separately from the last complete report generation
def batch(docs,pages,selection,config,action):
    ids=[s["page"] for s in selection]
    if not 0<len(ids)<=min(20,config["maxPages"]) or len(set(ids))!=len(ids):
        raise ValueError("page budget")
    provider=config["provider"]
    if provider not in ("offline","replay"):
        raise PermissionError("transport disabled")
    output=PRIVATE/"hardening"/provider
    graph,checks,context,current,keys={},[],{},{},{}
    progress=dict(attempted=0,rendered=0,received=0,valid=0,skipped=0,status="running")
    for spec in selection:
        pid=spec["page"]
        page=pages[pid]
        src=page["source"]
        progress["attempted"]+=1
        save(output/"progress.json",progress)
        try:
            rows,result,meta,reused,key=process(docs[src],page,spec,graph,config,action,context.get(src))
        except BaseException:
            progress["status"]="interrupted"
            save(output/"progress.json",progress)
            raise
        keys[pid]=key
        context[src]=digest([key,rows])
        graph.update({r["id"]:r for r in rows})
        checks.extend(result)
        current[pid]=dict(page,rendering="rendered",extraction="needs_review",review="pending",
                          imageHash=meta["sha256"],blank=meta["blank"])
        for field in ("rendered","received","valid"):
            progress[field]+=1
        progress["skipped"]+=int(reused)
    try:
        payload=report(docs,current,graph,checks,ids,PRIVATE/"hardening"/"reviews",config.get("labels"))
        payload.update(Pages=current,Keys=keys,Records=graph)
        generation=publish(output/"snapshots",payload)
    except BaseException:
        progress["status"]="interrupted"
        save(output/"progress.json",progress)
        raise
    progress.update(status="complete",generation=generation)
    save(output/"progress.json",progress)
    return dict(progress,metrics=payload["Metrics"])
