from jsonschema import Draft202012Validator
from storage import VERSION, DATA, read, digest, source
import re

TOPICS = {r["id"] for r in read(DATA/"MathematicalTaxonomy.json")["records"]}

TEXT = {"type":"string", "minLength":1, "maxLength":4096}
ID = {"type":"string", "pattern":"^[A-Za-z][A-Za-z0-9_.-]{0,95}$"}
PAGE = {"type":"string", "pattern":"^[A-Za-z][A-Za-z0-9_.-]*-[0-9]{4,}$"}
SHA = {"type":"string", "pattern":"^[a-f0-9]{64}$"}
POS = {"type":"integer","minimum":1}
NUMBER = {"type":"number","exclusiveMinimum":0}
SCORE = {"type":"number","minimum":0,"maximum":1}
TYPES = "cover contents chapter section question subpart solution definition formula theorem proof example exercise instruction objective mistake graph diagram sign variation curriculum blank step expression rule method condition pattern term visual mapping pedagogy concept strategy"
STATES = "pending rendering rendered extracting extracted invalid math_pending needs_review failed accepted superseded"


# constrain a finite vocabulary without coercion
def enum(names):
    return {"enum": names.split()}


# represent unknown information explicitly
def maybe(schema):
    return {"anyOf":[schema, {"type":"null"}]}


# bound arrays even for syntactically valid provider payloads
def many(item, minimum=0):
    return {"type":"array","items":item,"minItems":minimum,"maxItems":256}


# construct closed records with explicit optional properties
def shape(required, **optional):
    return {"type":"object","properties":{**required, **optional},
            "required":list(required),"additionalProperties":False}


# include the protocol revision on every persisted record
def record(**fields):
    return shape(dict(version={"const":VERSION}, **fields))


WORDS, IDS = many(TEXT), many(ID)
BOX = dict(many(SCORE,4), maxItems=4)
CHECK = enum("symbolic numerical contradicted inconclusive unsupported unchecked")
STATUS = enum("pending needs_review accepted rejected reopened superseded")
SCOPE = dict(domain=maybe(TEXT), assumptions=WORDS, units=maybe(TEXT))
QUESTION = dict(label=TEXT, parent=maybe(ID), wording=maybe(TEXT),
                origin=enum("original reproduced teacher reconstructed unknown"),
                given=WORDS, requested=maybe(TEXT), topic=maybe(ID), subtopic=maybe(TEXT),
                intent=maybe(TEXT), dependencies=IDS, visuals=WORDS, expressions=IDS,
                session=maybe(TEXT), stream=maybe(TEXT), **SCOPE)
LAW = dict(name=TEXT, khmer=maybe(TEXT), english=maybe(TEXT), statement=TEXT, expression=ID,
           variables=WORDS, domain=maybe(TEXT), conditions=WORDS, conclusion=TEXT,
           topics=IDS, limitations=WORDS, verification=CHECK)
VISUAL = dict(observed=WORDS, appearance=WORDS, calculated=WORDS, function=maybe(TEXT),
              domain=maybe(TEXT), critical=WORDS, boundaries=WORDS, signs=WORDS,
              increasing=WORDS, decreasing=WORDS, values=WORDS, limits=WORDS,
              discontinuities=WORDS, axes=WORDS, tangents=WORDS, asymptotes=WORDS,
              points=WORDS, dimensions=WORDS, units=maybe(TEXT))
FIELDS = {
    "document":dict(id=ID, aliases=IDS, filename=TEXT, remoteFilename=maybe(TEXT), path=TEXT,
                    sha256=SHA, documentVersion=SHA, pages=POS, title=TEXT, type=TEXT,
                    year={"type":["string","integer","null"]}, stream=TEXT, grade=maybe(TEXT),
                    publicationYear=maybe(TEXT), adoption=enum("unconfirmed current superseded"),
                    authentication=TEXT, rights=TEXT),
    "page":dict(id=PAGE, source=ID, physical=POS, printed=maybe(POS), width=NUMBER, height=NUMBER,
                rotation={"enum":[0,90,180,270]}, rendering=enum("pending rendered failed"),
                extraction=enum(STATES), review=STATUS, aliases=many(PAGE), imageHash=maybe(SHA),
                processingVersion=TEXT),
    "block":dict(kind=enum(TYPES), order=POS, text=maybe(TEXT), box=maybe(BOX),
                 continuation=maybe(ID), ambiguity=WORDS),
    "question":QUESTION, "subpart":QUESTION, "formula":LAW, "theorem":LAW, "rule":LAW,
    "expression":dict(original=TEXT, latex=maybe(TEXT), normalized=maybe(TEXT), parsed=maybe(TEXT),
                      exact=maybe(TEXT), approximate=maybe(TEXT), variables=WORDS, **SCOPE),
    "solution":dict(question=ID, method=TEXT, alternatives=WORDS, formulas=IDS, conditions=WORDS,
                    steps=many(ID,1), khmer=WORDS, exact=maybe(TEXT), approximate=maybe(TEXT),
                    units=maybe(TEXT), tables=WORDS, graphs=WORDS, diagrams=WORDS,
                    discrepancies=WORDS, correction=maybe(TEXT), verification=CHECK, academicReview=STATUS),
    "step":dict(order=POS, input=ID, output=ID, transformation=enum("equivalence implication approximation definition"),
                rule=TEXT, assumptions=WORDS, conditions=WORDS, dependencies=IDS, khmer=maybe(TEXT),
                proposed=maybe(TEXT), verification=CHECK, limitations=WORDS),
    "definition":dict(name=TEXT, statement=TEXT, domain=maybe(TEXT)),
    "method":dict(name=TEXT, strategy=TEXT, conditions=WORDS, question=ID),
    "condition":dict(statement=TEXT, appliesTo=ID),
    "pattern":dict(description=TEXT, examples=IDS),
    "term":dict(khmer=TEXT, meaning=maybe(TEXT)),
    "visual":VISUAL,
    "objective":dict(description=TEXT, prerequisites=WORDS, competency=maybe(TEXT)),
    "mapping":dict(grade=maybe(TEXT), stream=maybe(TEXT), publication=maybe(TEXT), chapter=maybe(TEXT),
                   topic=TEXT, objective=maybe(TEXT), competency=maybe(TEXT), prerequisites=WORDS,
                   method=maybe(TEXT), assessment=maybe(TEXT), adoption=enum("unconfirmed current superseded")),
    "pedagogy":dict(objectives=WORDS, prerequisites=WORDS, sequence=WORDS, introductions=WORDS,
                    examples=WORDS, explanations=WORDS, misconceptions=WORDS, activities=WORDS,
                    assessment=WORDS, terminology=WORDS, expectations=WORDS),
    "review":dict(id=ID, page=PAGE, target=ID, reason=TEXT, status=STATUS),
    "verification":dict(id=ID, target=ID, result=CHECK, limitations=WORDS),
    "duplicate":dict(id=ID, left=ID, right=ID, relation=enum("exact near alternative conflict overlap"),
                     basis=TEXT),
    "run":dict(id=ID, provider=enum("offline gemini"), model=TEXT, prompt=TEXT, page=PAGE,
               key=SHA, status=enum(STATES), image=SHA, sourceHash=SHA)
}
ADMIN = {"document","page","review","verification","duplicate","run"}


# generate a portable discriminated schema set for provider and file validation
def schemas():
    out = {}
    for name, fields in FIELDS.items():
        if name not in ADMIN:
            fields = dict(id=ID, type={"const":name}, page=PAGE, confidence=SCORE, review=STATUS,
                          **({} if name=="block" else {"block":ID}), **fields)
        out[name] = record(**fields)
    out["step"]["properties"]["precision"] = shape(
        dict(mode=enum("half_even half_up absolute relative"), evidence=TEXT),
        digits={"type":"integer","minimum":0,"maximum":18},
        tolerance={"type":"string","pattern":r"^0[.][0-9]{1,18}$"})
    out["response"] = record(page=PAGE, records=many({"oneOf":[{"$ref":"#/$defs/"+n}
                                      for n in sorted(FIELDS.keys()-ADMIN)]},1))
    out["response"]["$defs"] = {n:out[n] for n in sorted(FIELDS.keys()-ADMIN)}
    return out


SCHEMAS = schemas()
VALIDATORS = {k:Draft202012Validator(v) for k,v in SCHEMAS.items()}


# reject unexpected document fields and broken mathematical identifiers
def validate(name, value):
    if name not in VALIDATORS or not VALIDATORS[name].is_valid(value):
        raise ValueError(f"invalid {name} record")
    if name=="document" and value["sha256"]!=value["documentVersion"]:
        raise ValueError("document hash mismatch")
    if name=="page" and (value["rendering"]=="rendered")!=(value["imageHash"] is not None):
        raise ValueError("image status mismatch")
    return value


# enforce evidence boundaries and explicit references in reading order
def segment(response, page, prior, metadata=None):
    digest(response)
    if not isinstance(response,dict) or response.get("page") != page or response.get("version") != VERSION or set(response)!= {"page","version","records"}:
        raise ValueError("response envelope")
    rows = response["records"]
    if not isinstance(rows,list) or not 1 <= len(rows) <= 256:
        raise ValueError("record count")
    graph = dict(prior)
    order = set()
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get("type"),str):
            raise ValueError("malformed record")
        kind = r["type"]
        if kind in ADMIN or kind not in FIELDS:
            raise ValueError("unexpected type")
        validate(kind,r)
        academic_fields(r, metadata)
        if r["page"] != page or not r["id"].startswith(page+".") or r["id"] in graph:
            raise ValueError("wrong or repeated evidence id")
        if r["review"]!="pending" or r.get("verification","unchecked")!="unchecked" or r.get("academicReview","pending")!="pending" or r.get("adoption","unconfirmed")!="unconfirmed":
            raise ValueError("provider cannot approve evidence")
        if kind=="block":
            b = r["box"]
            if r["order"] in order or (b and (b[0]>=b[2] or b[1]>=b[3])):
                raise ValueError("layout")
            order.add(r["order"])
        graph[r["id"]] = r
    if not order:
        raise ValueError("missing layout")
    blanks = [r for r in rows if r.get("kind")=="blank"]
    if blanks and (len(rows)!=1 or blanks[0]["text"]):
        raise ValueError("mixed blank page")
    edges = {}
    owned = {step:r["id"] for r in prior.values() if r["type"]=="solution" for step in r["steps"]}
    for r in rows:
        edges[r["id"]] = []
        for field, types in LINKS.items():
            targets = r.get(field)
            if not targets or (field=="examples" and r["type"]=="pedagogy"):
                continue
            for key in targets if isinstance(targets,list) else [targets]:
                target = graph.get(key)
                if not target or source(target["page"])!=source(page) or (types and target["type"] not in types):
                    raise ValueError(f"broken link {field}")
                if field=="block" and target["page"]!=page:
                    raise ValueError("foreign block")
                if field=="continuation" and (int(target["page"].rsplit("-",1)[1])+1!=int(page.rsplit("-",1)[1]) or target["kind"]!=r["kind"] or r["kind"]=="blank"):
                    raise ValueError("invalid continuation")
                if field in ("parent","dependencies"):
                    if r["type"]=="step" and (target["type"]!="step" or target["order"]>=r["order"]):
                        raise ValueError("step dependency")
                    if r["type"]!="step" and target["type"]=="step":
                        raise ValueError("question dependency")
                    edges[r["id"]].append(key)
        if r["type"]=="subpart" and not r["parent"]:
            raise ValueError("missing parent")
        if "block" in r:
            role = graph[r["block"]]["kind"]
            if role in ("cover","contents","blank") or (r["type"] in ROLE and role not in ROLE[r["type"]]):
                raise ValueError("incompatible block role")
        if r["type"]=="condition" and graph[r["appliesTo"]]["type"] not in ("question","subpart","solution","step","expression","formula","theorem","rule","method"):
            raise ValueError("unsupported condition target")
        if r["type"]=="solution":
            for step in r["steps"]:
                if step in owned:
                    raise ValueError("step already assigned")
                owned[step] = r["id"]
            indices = [graph[k]["order"] for k in r["steps"]]
            if indices!=sorted(set(indices)):
                raise ValueError("step order")
    for r in rows:
        if r["type"]=="step" and any(owned.get(d)!=owned.get(r["id"]) for d in r["dependencies"]):
            raise ValueError("unrelated step dependency")
    while edges:
        ready = [k for k,v in edges.items() if not set(v).intersection(edges)]
        if not ready:
            raise ValueError("cyclic dependency")
        for k in ready:
            del edges[k]
    return sorted(rows,key=lambda r:graph[r.get("block",r["id"])]["order"])


LINKS = {"block":["block"], "continuation":["block"], "parent":["question","subpart"],
         "dependencies":["step","question","subpart"], "question":["question","subpart"],
         "input":["expression"], "output":["expression"], "expression":["expression"],
         "expressions":["expression"], "steps":["step"], "formulas":["formula","theorem","rule"],
         "appliesTo":[], "examples":[]}

ROLE = {
    "step":{"solution","proof","example","step"},
    "solution":{"solution","proof","example"},
    "question":{"question","subpart","solution","example","exercise"},
    "subpart":{"question","subpart","solution","example","exercise"},
    "visual":{"visual","graph","diagram","variation","sign","example","solution"},
    "mapping":{"mapping","curriculum","objective"},
    "pedagogy":{"instruction","pedagogy","example","mistake","objective"},
}


# check claims against the registered source and controlled taxonomy
def academic_fields(row, metadata):
    if row["type"] in ("question","subpart"):
        if row["topic"] is not None and row["topic"] not in TOPICS:
            raise ValueError("unregistered topic")
        session = row["session"]
        if session:
            if not re.fullmatch(r"(19|20)[0-9]{2}(?:-(?:first|second))?",session):
                raise ValueError("invalid session")
            years = re.findall(r"[12][0-9]{3}",str((metadata or {}).get("year","")))
            if years and not min(years)<=session[:4]<=max(years):
                raise ValueError("session outside edition")
    if set(row.get("topics",[]))-TOPICS:
        raise ValueError("unknown topic")
    stream = row.get("stream")
    if stream is not None and stream not in ("science","social science","unknown","unassigned"):
        raise ValueError("unknown stream")
    if metadata:
        if metadata["id"]!=source(row["page"]):
            raise ValueError("foreign source")
        if stream and metadata["stream"] in ("science","social science") and stream!=metadata["stream"]:
            raise ValueError("stream mismatch")
        if row.get("grade") and metadata.get("grade") in ("10","11","12") and row["grade"]!=metadata["grade"]:
            raise ValueError("grade mismatch")
    if "precision" in row:
        p=row["precision"]
        rounding=p["mode"].startswith("half")
        if row["transformation"]!="approximation" or ("digits" in p)!=rounding or ("tolerance" in p)==rounding:
            raise ValueError("precision policy")
