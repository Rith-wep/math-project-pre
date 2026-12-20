import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock,patch
from urllib.error import HTTPError
from jsonschema import Draft202012Validator
from storage import BASE,VERSION,save,read,digest,decode
from providers import DEFAULT,Grant,binding,GATES,simulate,envelope,require_gates,LIMIT
from mathematics import check,normalize
from schemas import segment,validate
from pipeline import interpret,completed,recover,batch
from assessment import duplicates,reviews,report
from groups import GroupIndex
from review import restore,decide,events
from evaluation import evaluate
from snapshots import publish,snapshot
from admin import contract,summary
import cli


# read only manual development fixtures
def sample(pid="S01-0001"):
    return read(BASE/"fixtures"/(pid+".json"))


# prepare a simulated two-part envelope without keys or network access
def wire(response,usage=True):
    text=json.dumps(response,ensure_ascii=False)
    obj=dict(candidates=[dict(finishReason="STOP",content=dict(parts=[dict(text=text[:5]),dict(text=text[5:])]))])
    if usage:
        obj["usageMetadata"]=dict(totalTokenCount=20,promptTokenCount=15)
    return json.dumps(obj).encode()


class Hardening(unittest.TestCase):
    # isolate every mutation and ledger
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.docs=read(BASE/"DocumentManifest.json")
        self.pages=read(BASE/"PageManifest.json")
        self.selection=read(BASE/"PilotSelection.json")["pages"]
        self.ids=[s["page"] for s in self.selection]
        self.pid=self.ids[0]
        self.images={k:b"fixture" for k in self.ids}
        sources={self.pages[k]["source"] for k in self.ids}
        self.cfg=dict(DEFAULT,approvalId="offline-test",ownerApproval=True,model="mock",provider="gemini",
                      maxRequests=17,maxTokens=7000000,ceiling="7",inputRate="1",outputRate="1",
                      permissions=dict.fromkeys(sources,True),pages=self.ids,
                      sources={s:self.docs[s]["sha256"] for s in sources})
        # return fixture bytes without any request client
        def answer(page,body,timeout):
            return wire(sample(page))
        self.fake=Mock(side_effect=answer)

    # freeze a simulated grant over this exact page order
    def grant(self):
        return Grant(self.cfg["approvalId"],binding(self.cfg,{k:digest(v) for k,v in self.images.items()}))

    # invoke only an injected in-memory exchange
    def run_mock(self,grant=None):
        return simulate(self.cfg,self.docs,self.images,grant or self.grant(),dict.fromkeys(GATES,True),self.root,self.fake)

    # prove full affordability before any reservation
    def test_T01(self):
        for change in [dict(maxRequests=1),dict(ceiling="0.41"),dict(maxTokens=408192),dict(retries=1)]:
            with patch.dict(self.cfg,change),self.assertRaises(PermissionError):
                self.run_mock()
        self.fake.assert_not_called()

    # invalidate pricing, scope, rights, prompt and model drift
    def test_T02(self):
        grant=self.grant()
        for change in [dict(model="other"),dict(ceiling="8"),dict(provider="other"),dict(outputRate="2"),
                       dict(pages=self.ids[::-1]),dict(permissions={}),dict(sources={})]:
            with patch.dict(self.cfg,change),self.assertRaises(PermissionError):
                self.run_mock(grant)
        with patch("providers.PROMPT_ID","changed"),self.assertRaises(PermissionError):
            self.run_mock(grant)
        with patch.dict(self.images,{self.pid:b"other"}),self.assertRaises(PermissionError):
            self.run_mock(grant)
        self.fake.assert_not_called()

    # accept supported multi-part candidates and reject unsafe partial forms
    def test_T03(self):
        self.assertEqual(envelope(wire(sample())),sample())
        for data in [b"{}",b"x"*(LIMIT+1),wire(sample()).replace(b"STOP",b"MAX_TOKENS")]:
            with self.assertRaises((ValueError,KeyError)):
                envelope(data)

    # count neither invented blank blocks nor duplicate pages as independent evidence
    def test_T04(self):
        graph={}
        pages={}
        for pid in self.ids:
            b=dict(sample(pid)["records"][0],kind="blank",continuation=None,text=None)
            graph[b["id"]]=b
            pages[pid]=dict(self.pages[pid],blank=False)
        self.assertEqual(evaluate(graph,pages)["states"],{"failed":17})
        for p in pages.values():
            p["blank"]=True
        self.assertEqual(evaluate(graph,pages)["states"],{"blank":17})

    # keep operator role and require precision evidence
    def test_T05(self):
        self.assertNotEqual(normalize("u×v"),normalize("u*v"))
        self.assertEqual(check("1/3","0.33","approximation"),"inconclusive")
        for mode,expected in [("half_even","contradicted"),("half_up","numerical")]:
            rule=dict(mode=mode,digits=2,evidence="explicit rounding")
            self.assertEqual(check("-1.225","-1.23","approximation",precision=rule),expected)
        for mode in ("absolute","relative"):
            self.assertEqual(check("1/3","0.33","approximation",precision=dict(mode=mode,tolerance="0.02",evidence="given")),"numerical")

    # discard provider-derived parser claims while preserving the input
    def test_T06(self):
        d=sample()
        r=next(i for i in d["records"] if i["type"]=="expression")
        r.update(original="√x",parsed="untrusted")
        rows,_=interpret(d,d["page"],{})
        self.assertIsNone(next(i for i in rows if i["id"]==r["id"])["parsed"])
        self.assertEqual(r["parsed"],"untrusted")

    # reject incompatible provenance and duplicate json keys
    def test_T07(self):
        for field,bad in [("session","2100"),("topic","invented"),("stream","fake")]:
            d=sample()
            next(i for i in d["records"] if i["type"]=="subpart")[field]=bad
            with self.assertRaises(ValueError):
                segment(d,d["page"],{},self.docs["S01"])
        d=sample()
        d["records"][0]["kind"]="blank"
        with self.assertRaises(ValueError):
            segment(d,d["page"],{})
        for raw in [b'{"a":2,"a":1}',b'{"value":NaN}']:
            with self.assertRaises(ValueError):
                decode(raw)

    # reject incompatible cross-page predecessors
    def test_T08(self):
        d=sample("S01-0004")
        prev=dict(sample("S01-0003")["records"][0],kind="blank")
        with self.assertRaises(ValueError):
            segment(d,d["page"],{prev["id"]:prev})

    # check long khmer prose all the way through atomic publication
    def test_T09(self):
        for length in [1024,1025,4096]:
            d=sample()
            d["records"][0]["text"]="ក"*length
            rows,checks=interpret(d,self.pid,{})
            graph={r["id"]:r for r in rows}
            output=report(self.docs,{self.pid:dict(self.pages[self.pid],blank=False)},graph,checks,[self.pid],self.root)
            publish(self.root,output)
            self.assertEqual(snapshot(self.root,output),output)

    # keep verification identifiers in bounds
    def test_T10(self):
        d=sample()
        next(r for r in d["records"] if r["id"].endswith(".middle"))["id"]=self.pid+"."+"e"*87
        rows,checks=interpret(d,self.pid,{})
        self.assertTrue(checks)
        validate("page",dict(self.pages[self.pid],id="P100-0001",source="P100"))

    # reject incomplete artifacts despite a matching checksum
    def test_T11(self):
        key="A"+"1"*32
        result=dict(run=key)
        state=dict(id=key,key="k",status="needs_review",artifact=digest(result))
        save(self.root/key/"result.json",result)
        save(self.root/key/"needs_review.json",state)
        self.assertFalse(completed(state,"k",self.root))

    # persist reviewer history and deduplicate reasons across regeneration
    def test_T12(self):
        row=dict(sample()["records"][0],ambiguity=["unclear","unclear"])
        graph={row["id"]:row}
        queue=reviews(graph,[],[])
        self.assertEqual(len(queue),len({q["id"] for q in queue}))
        self.assertEqual(len(queue),3)
        for new in ["accepted","reopened","rejected","superseded"]:
            issue=restore(self.root,queue,graph,[])[0]
            decide(self.root,issue,new,"test reviewer","test evidence")
        self.assertEqual(restore(self.root,queue,graph,[])[0]["status"],"superseded")
        self.assertEqual(len(events(self.root,issue["id"])),4)
        self.assertTrue(all(q["status"]=="pending" for q in read(BASE/"reports/ReviewQueue.json")))

    # compare rational answers before declaring a conflict
    def test_T13(self):
        graph={r["id"]:r for r in sample("P03-0072")["records"]}
        sol=next(r for r in graph.values() if r["type"]=="solution")
        graph["other"]=dict(sol,id="other",exact="10/18")
        self.assertIn("equivalent",[g["conflict"] for g in duplicates({}, {},graph)])

    # match by region, semantics and observable labels independently of provider keys
    def test_T14(self):
        from evaluation import features
        pid="P03-0072"
        graph={r["id"]:r for r in sample(pid)["records"]}
        page=dict(self.pages[pid],blank=False)
        items=[features(r,graph) for r in graph.values()]
        labels=dict(annotator="synthetic",version="1.0.0",pages={pid:dict(imageHash=page["imageHash"],blank=False,
            items=[{k:v for k,v in r.items() if v is not None} for r in items])})
        sol=next(r for r in graph.values() if r["type"]=="solution")
        key=sol["question"]
        graph["renamed"]=dict(graph.pop(key),id="renamed")
        sol["question"]="renamed"
        self.assertEqual(evaluate(graph,{pid:page},labels)["states"],{"matched":1})
        sol["steps"]=[]
        next(r for r in graph.values() if r["type"]=="expression")["original"]="20*36"
        graph["extra"]=dict(sol,id="extra")
        result=evaluate(graph,{pid:page},labels)
        self.assertEqual(result["states"],{"failed":1})
        self.assertGreater(result["scores"]["unexpected"],0)
        self.assertGreater(result["scores"]["omitted"],0)

    # update one group without rebuilding unrelated signatures
    def test_T15(self):
        index=GroupIndex()
        for n in range(100):
            index.add("text","same",str(n),"P100-0001")
        self.assertEqual(len(list(index.records())),1)
        index.retire("0")
        self.assertEqual(len(next(index.records())["members"]),99)

    # rehearse a complete live-shaped batch then replay with no transport
    def test_T16(self):
        responses=self.run_mock()
        self.assertEqual(len(responses),17)
        archive=dict(format="gemini",model="mock",entries={})
        for pid in responses:
            raw=wire(responses[pid])
            save(self.root/(pid+".json"),raw)
            page=self.pages[pid]
            archive["entries"][pid]=dict(sourceHash=self.docs[page["source"]]["sha256"],
                imageHash=page["imageHash"],responseHash=digest(raw))
        cfg=dict(provider="replay",model="mock",archive=archive,archiveRoot=self.root,maxPages=17)
        with patch("pipeline.PRIVATE",self.root),patch("library.PRIVATE",self.root),patch("socket.socket",side_effect=AssertionError),patch.dict("os.environ",{},clear=True):
            result=batch(self.docs,self.pages,self.selection,cfg,"replay")
            self.assertEqual(result["valid"],17)
            self.assertEqual(result["metrics"]["records"],75)
            self.assertEqual(result["metrics"]["states"],{"unscored":17})
            self.assertEqual(batch(self.docs,self.pages,self.selection,cfg,"replay")["skipped"],17)
            save(self.root/(self.pid+".json"),b"{")
            with self.assertRaises(ValueError):
                batch(self.docs,self.pages,self.selection,cfg,"replay")

    # recover a broken pointer without loading a provider
    def test_T17(self):
        from pipeline import process
        with patch("pipeline.PRIVATE",self.root),patch("library.PRIVATE",self.root):
            args=self.docs["S01"],self.pages[self.pid],self.selection[0],{},dict(provider="offline",model="m")
            key=process(*args,"offline",None)[4]
            folder=self.root/"hardening/offline"/self.pid
            save(folder/"current.json",b"{")
            self.assertTrue(recover(folder,key))
            self.assertIsNone(recover(folder,"stale"))

    # reject an invalid legacy overlay before publication
    def test_T18(self):
        docs={"S01":dict(self.docs["S01"],pages=1)}
        save(self.root/"DocumentManifest.json",docs)
        save(self.root/"PageManifest.json",{self.pid:dict(self.pages[self.pid],review="broken")})
        with patch("cli.BASE",self.root),patch("cli.WORK",self.root),patch("cli.index",return_value={self.pid:self.pages[self.pid]}):
            with self.assertRaises(ValueError):
                cli.manifests(docs,True)

    # resolve explicit conditions, reject contradictory or unresolved constraints
    def test_T19(self):
        d=sample("P03-0072")
        g={r["id"]:r for r in d["records"]}
        step=next(r for r in g.values() if r["type"]=="step")
        g[step["input"]]["original"]="x"
        g[step["output"]]["original"]="0"
        d["records"].append(dict(version=VERSION,type="condition",id=d["page"]+".cond",
            page=d["page"],block=step["block"],confidence=1,review="pending",statement="x=0",appliesTo=step["id"]))
        for conditions,want in [([],"symbolic"),(["x=1"],"inconclusive"),(["x>0"],"inconclusive")]:
            step["conditions"]=conditions
            _,checks=interpret(d,d["page"],{})
            self.assertEqual(next(c["result"] for c in checks if c["target"]==step["id"]),want)

    # ensure ambiguous dispatches remain charged and permanently blocked
    def test_T20(self):
        cases=[b"{",wire(sample(),False),b"x"*(LIMIT+1),TimeoutError(),KeyboardInterrupt(),HTTPError("test",429,"rate",{},None)]
        for i,value in enumerate(cases):
            self.cfg["approvalId"]=str(i)
            self.fake=Mock(side_effect=[value])
            with self.assertRaises((ValueError,KeyError,TimeoutError,KeyboardInterrupt,HTTPError)):
                self.run_mock()
            folder=self.root/digest(str(i))
            self.assertTrue(read(folder/"ledger.json")["pending"])
            if isinstance(value,bytes):
                self.assertEqual((folder/"1/response.json").read_bytes(),value)
            with self.assertRaises(PermissionError):
                self.run_mock()
            self.fake.assert_called_once()

    # distinguish candidate evidence, domains and unsupported proof claims
    def test_T21(self):
        self.assertEqual(check("|-3|","3"),"symbolic")
        self.assertEqual(check("x","1","candidate","-1"),"contradicted")
        self.assertEqual(check("1/0","0"),"unsupported")
        self.assertEqual(check("x*x","x^2",domain="complex"),"symbolic")
        self.assertEqual(check("x","x","solution_set"),"inconclusive")
        self.assertEqual(check("x","x","implication"),"inconclusive")
        self.assertEqual(check("x","x",domain="integer"),"inconclusive")

    # inject failure at every snapshot write including the pointer
    def test_T22(self):
        old={"queue":[1],"metrics":[2]}
        publish(self.root,old)
        for fail in range(4):
            calls=[]
            # interrupt one stage before atomic replacement
            def write(path,value):
                calls.append(path)
                if len(calls)==fail+1:
                    raise OSError("interrupted")
                save(path,value)
            with patch("snapshots.save",side_effect=write),self.assertRaises(OSError):
                publish(self.root,dict(old,queue=[3]))
            self.assertEqual(snapshot(self.root,old),old)

    # verify every readiness gate blocks independently and forbid private dashboard fields
    def test_admin(self):
        for k in GATES:
            with self.assertRaises(PermissionError):
                require_gates({**dict.fromkeys(GATES,True),k:False})
        data=summary(self.docs,self.pages,self.selection,{}, {})
        self.assertFalse(Draft202012Validator(contract()).is_valid(dict(data,path="private")))
        self.assertIn("offlineOnly",data["blocked"])

    # compare independently keyed regions and penalize wrong reading order
    def test_regions(self):
        from evaluation import score
        label=dict(type="question",label="I",order=1,box=[0,0,.5,.5])
        self.assertEqual(score([label],[dict(label,box=[0,0,.51,.51])]),([],[]))
        for candidate in [dict(label,order=2),dict(label,box=[.6,.6,.9,.9])]:
            self.assertEqual(score([label],[candidate]),([label],[candidate]))
        self.assertEqual(score([label],[]),([label],[]))
        with self.assertRaises(ValueError):
            evaluate({"key":{"page":"P100-9999"}},{self.pid:self.pages[self.pid]})

    # isolate the evaluation family from duplicate document occurrences
    def test_families(self):
        pages={}
        labels=dict(annotator="test",version="1.0.0",pages={})
        graph={}
        for pid in ("P22-0057","P24-0057"):
            pages[pid]=dict(self.pages[pid],blank=False)
            labels["pages"][pid]=dict(imageHash=pages[pid]["imageHash"],blank=False,
                                       items=[dict(type="expression",original="absent")])
            graph.update({r["id"]:r for r in sample(pid)["records"]})
        result=evaluate(graph,pages,labels)
        self.assertEqual(result["annotatedFamilies"],1)
        self.assertEqual(result["scores"]["omitted"],1)

    # reserve an entire retry window and retry only confirmed free throttles
    def test_retry_window(self):
        self.cfg.update(maxRequests=34,maxTokens=14000000,ceiling="14",retries=1)
        free=HTTPError("mock",429,"wait",{},None)
        free.confirmed_zero_charge=True
        self.fake=Mock(side_effect=[free]+[wire(sample(pid)) for pid in self.ids])
        self.assertEqual(len(self.run_mock()),17)
        self.assertEqual(self.fake.call_count,18)
        state=read(self.root/digest(self.cfg["approvalId"])/"ledger.json")
        self.assertFalse(state["pending"])
        self.assertEqual(len(state["history"]),18)

    # stop for corrupted usage or invoice drift after a simulated dispatch
    def test_usage(self):
        for i,update in enumerate([{"cost":"99"},{"usageMetadata":{}},{"usageMetadata":{"totalTokenCount":999999,"promptTokenCount":1}}]):
            self.cfg["approvalId"]="u"+str(i)
            self.fake=Mock(return_value=json.dumps({**decode(wire(sample())),**update}).encode())
            with self.assertRaises((ValueError,KeyError)):
                self.run_mock()
            with self.assertRaises(PermissionError):
                self.run_mock()
            self.fake.assert_called_once()

    # verify the offline cli cannot dispatch regardless of supplied arguments
    def test_gate(self):
        for command in [["live"],["replay","--execute-approved"]]:
            with patch("sys.argv",["cli",*command]),patch("socket.socket",side_effect=AssertionError),self.assertRaises(PermissionError):
                cli.main(cli.arguments())

    # interrupt each page phase and resume without accepting partial work
    def test_boundaries(self):
        import pipeline
        original=pipeline.transition
        for stage in ("rendered","extracting","extracted","math_pending","needs_review"):
            folder=self.root/stage
            # interrupt after persisting this specific phase
            def interrupt(where,state,status):
                original(where,state,status)
                if status==stage:
                    raise KeyboardInterrupt
            cfg=dict(provider="offline",model="m")
            args=self.docs["S01"],self.pages[self.pid],self.selection[0],{},cfg
            with patch("pipeline.PRIVATE",folder),patch("library.PRIVATE",self.root):
                with patch("pipeline.transition",side_effect=interrupt),self.assertRaises(KeyboardInterrupt):
                    pipeline.process(*args,"offline",None)
                rows,_,_,reused,_=pipeline.process(*args,"resume",None)
                self.assertEqual(reused,stage=="needs_review")
                self.assertTrue(rows)
