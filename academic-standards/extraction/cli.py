import argparse
from contextlib import contextmanager
import json
import os
import zipfile
from storage import BASE, PRIVATE, Path, read, save
from library import documents,index,page_id,render,settings
from pipeline import batch
from providers import DEFAULT,plan,require_gates
from storage import WORK,digest
from snapshots import publish,snapshot
from admin import summary,technical_gates
from review import decide
from schemas import SCHEMAS,validate


# serialize runs and release the os lock automatically on interruption
@contextmanager
def exclusive():
    PRIVATE.mkdir(exist_ok=True)
    with (PRIVATE/"lock").open("a+b") as stream:
        stream.seek(0)
        if os.name=="nt":
            import msvcrt
            msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield


# verify index coverage and avoid carrying old image status to changed sources
def manifests(docs,rebuild=False):
    dp,pp = BASE/"DocumentManifest.json",BASE/"PageManifest.json"
    previous = read(dp) if dp.exists() else {}
    old = read(pp) if pp.exists() else {}
    if not rebuild and previous!=docs:
        raise ValueError("run manifest before processing")
    pages = index(docs) if rebuild else old
    for key,doc in docs.items():
        validate("document",doc)
        for i in range(1,doc["pages"]+1):
            pid = page_id(key,i)
            r = validate("page",pages[pid])
            if r["source"]!=key or r["id"]!=pid or r["physical"]!=i:
                raise ValueError("manifest linkage")
            if rebuild and previous.get(key)==doc and pid in old:
                cached=validate("page",old[pid])
                if cached["id"]!=pid or cached["source"]!=key or cached["physical"]!=i:
                    raise ValueError("stale overlay")
                if cached["printed"] is not None:
                    r["printed"]=cached["printed"]
                validate("page",r)
    if len(pages)!=sum(d["pages"] for d in docs.values()):
        raise ValueError("unexpected pages")
    if rebuild:
        publish(WORK/"index",dict(documents=docs,pages=pages,schemas=SCHEMAS))
    return pages


ARTIFACTS={"ReviewQueue","Checks","Metrics","Duplicates","Pages","Keys","Records"}


# parse explicit offline commands and decline external execution
def arguments():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",nargs="?",default="plan",choices=
        "registry manifest inspect render plan offline live resume retry reprocess validate reviews duplicates metrics replay admin decide".split())
    for option in ("page","source","issue","reviewer","evidence","status","archive-hash"):
        parser.add_argument("--"+option)
    parser.add_argument("--dataset",choices=["offline","replay"],default="offline")
    parser.add_argument("--dpi",type=int)
    parser.add_argument("--rotation",type=int,default=0)
    parser.add_argument("--crop",nargs=4,type=float,default=[0,0,1,1])
    parser.add_argument("--cache-mb",type=int,default=160)
    parser.add_argument("--max-pages",type=int,default=17)
    for option in ("archive","labels","config"):
        parser.add_argument("--"+option,type=Path)
    parser.add_argument("--execute-approved",action="store_true")
    return parser.parse_args()


# reject unsupported live requests before loading images or credentials
def main(args):
    action=args.action
    if args.execute_approved or action=="live":
        require_gates(technical_gates())
        raise PermissionError("offline-only build")
    selection=read(BASE/"PilotSelection.json")["pages"]
    if action=="plan":
        cfg={**DEFAULT,**(read(args.config) if args.config else {})}
        result=plan(cfg,len(selection))
        from providers import check_budget
        try:
            check_budget(cfg,{},len(selection))
            result["affordable"]=True
        except (PermissionError,KeyError,ValueError):
            result["affordable"]=False
        return dict(result,sent=0,authorized=False)
    if args.config:
        raise PermissionError("pricing files only allowed for planning")
    if action in ("registry","manifest"):
        docs=documents()
        return dict(documents=len(docs),pages=len(manifests(docs,action=="manifest")))
    docs=read(BASE/"DocumentManifest.json")
    pages=read(BASE/"PageManifest.json")
    if action=="inspect":
        return docs[args.source]
    if action=="render":
        spec=next(s for s in selection if s["page"]==args.page)
        page=pages[args.page]
        cfg=settings(args.dpi or spec["dpi"],args.rotation,args.crop)
        return render(docs[page["source"]],page,cfg,args.cache_mb)[1]
    dataset="replay" if action=="replay" else args.dataset
    folder=WORK/dataset
    if action in ("metrics","reviews","duplicates","admin","decide"):
        progress=read(folder/"progress.json") if (folder/"progress.json").exists() else {}
        if progress.get("status")!="complete":
            if action=="admin":
                return summary(docs,pages,selection,progress,{})
            raise ValueError("no complete batch")
        pointer=read(folder/"snapshots/current.json")
        if pointer["id"]!=progress["generation"]:
            raise ValueError("incomplete publication")
        payload=snapshot(folder/"snapshots",ARTIFACTS)
        if action=="admin":
            return summary(docs,pages,selection,progress,payload["Metrics"])
        if action=="decide":
            issue=next(r for r in payload["ReviewQueue"] if r["id"]==args.issue)
            decide(WORK/"reviews",issue,args.status,args.reviewer or "",args.evidence or "")
            return dict(saved=True,refresh="regenerate queue with offline or replay")
        name={"metrics":"Metrics","reviews":"ReviewQueue","duplicates":"Duplicates"}[action]
        return payload[name]
    cfg=dict(DEFAULT,provider=dataset,model="manual",maxPages=args.max_pages,cacheMB=args.cache_mb)
    if args.labels:
        cfg["labels"]=read(args.labels)
    if dataset=="replay":
        if not args.archive or not args.archive_hash:
            raise ValueError("archive and pinned manifest hash required")
        archive=read(args.archive/"manifest.json")
        if digest(archive)!=args.archive_hash or set(archive["entries"])!={s["page"] for s in selection}:
            raise ValueError("archive mismatch")
        cfg.update(archiveRoot=args.archive,archive=archive,model=archive["model"])
    return batch(docs,pages,selection,cfg,action)


if __name__=="__main__":
    try:
        with exclusive():
            print(json.dumps(main(arguments()),indent=2,ensure_ascii=False))
    except (Exception,KeyboardInterrupt) as exc:
        raise SystemExit(type(exc).__name__+" - operation stopped, inspect private progress and gates") from None
