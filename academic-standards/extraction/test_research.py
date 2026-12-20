import json
import tempfile
import unittest
from unittest.mock import patch, Mock
from urllib.error import HTTPError
from jsonschema import Draft202012Validator
from storage import BASE, VERSION, Path, read, save, digest
from library import settings,page_id,render,source_path
from schemas import SCHEMAS,validate,segment
from providers import DEFAULT,reserve,authorize,retry,simulate,binding,Grant,GATES
from pipeline import completed,identity,process
from mathematics import normalize,check,screen,polynomial
from assessment import reviews,duplicates


# load a fresh response for mutation tests
def sample(pid="S01-0001"):
    return read(BASE/"fixtures"/(pid+".json"))


class ResearchTests(unittest.TestCase):
    # provide isolated checkpoint storage per test
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.docs = read(BASE/"DocumentManifest.json")
        self.page = read(BASE/"PageManifest.json")["S01-0001"]

    # require executable draft schemas and matching revisions
    def test_version(self):
        for s in SCHEMAS.values():
            Draft202012Validator.check_schema(s)
        with self.assertRaises(ValueError):
            validate("page",dict(self.page,version="0"))

    # reject corrupt register and geometry data
    def test_metadata(self):
        for kind,r in [("document",dict(self.docs["S01"],sha256="!")),("page",dict(self.page,physical=0))]:
            with self.assertRaises(ValueError):
                validate(kind,r)
        with self.assertRaises(ValueError):
            source_path(dict(self.docs["S01"],sha256="1"*64))

    # match all expected page identifiers
    def test_index(self):
        pages = read(BASE/"PageManifest.json")
        self.assertEqual(set(pages),{page_id(k,i) for k,r in self.docs.items() for i in range(1,r["pages"]+1)})
        self.assertEqual(page_id("P09",24),"P09-0024")
        with self.assertRaises(ValueError):
            page_id("P09",0)

    # constrain dpi and ordered crop bounds
    def test_settings(self):
        for dpi,rot,box in [(0,0,[0,0,1,1]),(150,55,[0,0,1,1]),(200,0,[1,0,0,1])]:
            with self.assertRaises(ValueError):
                settings(dpi,rot,box)

    # check rotation, storage ceiling, caching and deterministic crops on a real page
    def test_crop(self):
        with patch("library.PRIVATE",self.path):
            cfg = settings(288,90,[.1,.1,.4,.2])
            args = self.docs["S01"],self.page,cfg
            with self.assertRaises(ValueError):
                render(*args,limit_mb=0)
            f,m = render(*args)
            self.assertLess(m["width"],m["height"])
            self.assertEqual(digest(f.read_bytes()),render(*args)[1]["sha256"])

    # reject missing layout or invented status and retain no partial graph
    def test_invalid(self):
        for bad in [None,{},dict(sample(),records=[]),dict(sample(),records=[{}])]:
            with self.assertRaises(ValueError):
                segment(bad,"S01-0001",{})
        for field in ["confidence","page","review","box"]:
            d=sample()
            del d["records"][0][field]
            with self.assertRaises(ValueError):
                segment(d,d["page"],{})

    # ensure providers cannot fabricate teacher approval
    def test_review_guard(self):
        d=sample()
        d["records"][0]["review"]="accepted"
        with self.assertRaises(ValueError):
            segment(d,d["page"],{})

    # reject evidence relabeled to another page
    def test_source(self):
        with self.assertRaises(ValueError):
            segment(sample(),"P02-0204",{})

    # resolve declared continuation only when its predecessor exists
    def test_continuation(self):
        d=sample("S01-0004")
        with self.assertRaises(ValueError):
            segment(d,d["page"],{})
        rows=sample("S01-0003")["records"]
        self.assertTrue(segment(d,d["page"],{r["id"]:r for r in rows}))

    # detect cyclic and dangling dependencies
    def test_dependencies(self):
        d=sample()
        q=next(r for r in d["records"] if r["type"]=="question")
        for target in [q["id"],"unknown"]:
            q["dependencies"]=[target]
            with self.assertRaises(ValueError):
                segment(d,d["page"],{})

    # preserve mathematical operators and their positions
    def test_operators(self):
        self.assertEqual(normalize("−3×(x+2)÷4"),"-3*(x+2)/4")
        for expr in ["√(a/(b/c))","lim(x→0⁺)","lim(x→0⁻)","|x|","∫₀¹x²dx","v⃗","(-x)^2"]:
            self.assertEqual(normalize(expr),expr)
        self.assertNotEqual(normalize("a/b"),normalize("ab"))

    # compare rational arithmetic without binary rounding
    def test_exact(self):
        self.assertEqual(check("1/(2/3)","1.5"),"symbolic")
        self.assertEqual(check("0.1+0.2","0.3"),"symbolic")
        self.assertEqual(check("-3*(x-2)","-3*x+6"),"symbolic")
        self.assertEqual(check("3*x^2-x+4","(x+1)*(3*x-4)"),"contradicted")

    # retain restrictions after apparent cancellation
    def test_domain(self):
        self.assertEqual(check("x/x","1"),"unsupported")
        self.assertEqual(check("x^2","1","candidate","-1","positive"),"contradicted")
        self.assertEqual(check("x^2","1","candidate","1"),"numerical")
        self.assertEqual(check("1","1",units=("m","s")),"inconclusive")
        self.assertEqual(check("1","1",domain="unknown"),"inconclusive")

    # distinguish calculus checks and approximation evidence
    def test_calculus(self):
        self.assertEqual(check("x^3","3*x^2","derivative"),"symbolic")
        self.assertEqual(check("x","x^2/2+3","antiderivative"),"symbolic")
        self.assertEqual(check("1/3","0.333333","approximation",tolerance="0.000001"),"numerical")

    # fail closed on program text and pathological input
    def test_safety(self):
        for bad in ["eval(x)","x+","__import__('os')","(x","x"*1025]:
            with self.assertRaises(ValueError):
                screen(bad)
        for bad in ["x^99999","x//2","x(1)","2;3","1/0","2+*3","x.__class__"]:
            self.assertEqual(check(bad,"2"),"unsupported")

    # retain both occurrences when hashes coincide
    def test_duplicate(self):
        pairs=duplicates({},{"a":self.page,"b":dict(self.page,id="P02-0204",imageHash="a"*64)}, {})
        self.assertFalse(pairs)
        page=dict(self.page,imageHash="a"*64)
        self.assertEqual(duplicates({},{"a":page,"b":dict(page,id="P02-0204")},{})[0]["relation"],"exact")

    # route low confidence and ambiguous content to review
    def test_queue(self):
        r=dict(sample()["records"][0],confidence=.2,ambiguity=["unclear Khmer"])
        self.assertEqual(len(reviews({r["id"]:r},[],[])),4)

    # preserve the previous pointer after failed atomic replacement
    def test_interrupt(self):
        p=self.path/"current.json"
        save(p,{"ok":1})
        with patch("storage.os.replace",side_effect=OSError):
            with self.assertRaises(OSError):
                save(p,{"ok":2})
        self.assertEqual(read(p),{"ok":1})
        self.assertFalse(list(self.path.glob("*.tmp")))
        self.assertFalse(completed({"key":"x","status":"extracting"},"x",self.path))

    # invalidate results after a version or source change
    def test_keys(self):
        args=[self.docs["S01"],"S01-0001",{},"m","p","f","c"]
        key=identity(*args)
        self.assertNotEqual(key,identity(*args,version="2"))
        for i in [0,3,4,5,6]:
            changed=args.copy()
            changed[i]={"sha256":"a"*64} if i==0 else "different"
            self.assertNotEqual(key,identity(*changed))

    # recover from missing results and preserve attempts during replay
    def test_resume(self):
        cfg=dict(DEFAULT,provider="offline",model="fixture")
        args=self.docs["S01"],self.page,dict(dpi=144),{},cfg
        folder=self.path/"hardening"/"offline"/self.page["id"]
        with patch("pipeline.PRIVATE",self.path),patch("library.PRIVATE",self.path):
            self.assertFalse(process(*args,"offline",None)[3])
            self.assertTrue(process(*args,"resume",None)[3])
            state=read(folder/"current.json")
            save(folder/state["id"]/"result.json",b"{")
            self.assertFalse(process(*args,"resume",None)[3])
            self.assertFalse(process(*args,"reprocess",None)[3])
            self.assertEqual(len(list(folder.glob("A*/result.json"))),3)

    # enforce all budgets including retries
    def test_limits(self):
        cfg=dict(DEFAULT,inputRate="1",outputRate="1",ceiling="1",maxTokens=500000,maxRequests=1)
        for i,limits in enumerate([{"maxTokens":1},{"ceiling":"0.001"},{"maxRequests":0}]):
            with self.assertRaises(PermissionError):
                reserve({**cfg,**limits},self.path/str(i))
        reserve(cfg,self.path/"budget")
        with self.assertRaises(PermissionError):
            reserve(cfg,self.path/"budget")

    # keep offline use independent of environment credentials
    def test_approval(self):
        with self.assertRaises(PermissionError):
            authorize(DEFAULT,[],self.docs)

    # simulate the live transport with a temporary image and no external credentials
    def test_adapter(self):
        pid=self.page["id"]
        cfg=dict(DEFAULT,inputRate="1",outputRate="1",ceiling="1",maxTokens=500000,maxRequests=1,
                 approvalId="unit",ownerApproval=True,sourcePermission=True,model="mock",pages=[pid],
                 sources={"S01":self.docs["S01"]["sha256"]})
        image=self.path/"sample.png"
        image.write_bytes(b"fixture")
        body={"usageMetadata":{"totalTokenCount":10,"promptTokenCount":8},
              "candidates":[{"finishReason":"STOP","content":{"parts":[{"text":json.dumps(sample())}]}}]}
        cfg.update(provider="gemini",permissions={"S01":True})
        images={pid:image.read_bytes()}
        grant=Grant("unit",binding(cfg,{pid:digest(images[pid])}))
        fake=Mock(return_value=json.dumps(body).encode())
        args=cfg,self.docs,images,grant,dict.fromkeys(GATES,True),self.path,fake
        self.assertEqual(simulate(*args)[pid],sample())
        self.assertEqual(read(self.path/digest("unit")/"ledger.json")["history"][0]["inputTokens"],8)
        with self.assertRaises(PermissionError):
            simulate(*args)
        fake.assert_called_once()
        with self.assertRaises(PermissionError):
            authorize(dict(cfg,sourcePermission=False),[pid],self.docs)

    # test throttling without network or delay
    def test_rate_limit(self):
        send=Mock(side_effect=[HTTPError("local",429,"rate",{"Retry-After":"3"},None),42])
        wait=Mock()
        self.assertEqual(retry(send,1,wait),42)
        wait.assert_called_once_with(3)

    # exercise failed extraction, retry and preservation of original malformed evidence
    def test_failed_retry(self):
        cfg=dict(DEFAULT,provider="offline",model="fixture")
        args=self.docs["S01"],self.page,dict(dpi=144),{},cfg
        folder=self.path/"hardening"/"offline"/self.page["id"]
        with patch("pipeline.PRIVATE",self.path),patch("library.PRIVATE",self.path):
            with patch("pipeline.offline",return_value={"bad":True}):
                with self.assertRaises(ValueError):
                    process(*args,"offline",None)
            self.assertEqual(read(folder/"current.json")["status"],"invalid")
            self.assertFalse(process(*args,"retry",None)[3])
            self.assertEqual(len(list(folder.glob("A*/run.json"))),2)

    # distinguish conflicts from alternative methods on a single question
    def test_conflicts(self):
        entries=sample()["records"]
        a=next(r for r in entries if r["type"]=="solution")
        graph={r["id"]:r for r in entries}
        for change,expected in [({"exact":"2"},"conflict"),({"method":"another"},"alternative")]:
            graph["other"]=dict(a,id="other",**change)
            self.assertIn(expected,[r["relation"] for r in duplicates({}, {}, graph)])

    # stop timeout retries at the configured limit
    def test_timeout(self):
        send=Mock(side_effect=TimeoutError)
        with self.assertRaises(TimeoutError):
            retry(send,2,Mock())
        self.assertEqual(send.call_count,3)
