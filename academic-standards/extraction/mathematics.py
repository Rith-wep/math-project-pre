import ast
from storage import digest
from collections import defaultdict
from fractions import Fraction
import re
from time import monotonic


# canonicalize only equivalent glyphs and preserve the source separately
def normalize(text):
    if not isinstance(text,str) or not 0 < len(text) <= 1024:
        raise ValueError("expression size")
    raw = text.strip().translate(str.maketrans("−÷","-/"))
    return re.sub(r"(?<=\d)×(?=[(\d])","*",raw)


# refuse untrusted program syntax and malformed grouping before symbolic work
def screen(text):
    text = normalize(text)
    if not text or re.search(r"__|[;'\x22\x60#]|[a-zA-Z]\.[a-zA-Z]|\b(import|exec|eval|open|lambda)\b",text):
        raise ValueError("unsafe syntax")
    stack = []
    for char in text:
        if char in "([{":
            stack.append(char)
        if len(stack)>24:
            raise ValueError("nesting")
        if char in ")]}" and (not stack or stack.pop() != "([{"[")]}".index(char)]):
            raise ValueError("grouping")
    if stack or text.endswith(("+","-","/","*","^","=")):
        raise ValueError("incomplete")
    return text


# cap rational sizes and polynomial degree after every operation
def bounded(poly):
    if any(i>24 or max(v.numerator.bit_length(),v.denominator.bit_length())>512 for i,v in poly.items()):
        raise OverflowError("complexity")
    return {i:v for i,v in poly.items() if v}


# multiply sparse exact coefficient vectors
def multiply(a,b):
    out = {}
    for i,u in a.items():
        for j,v in b.items():
            out[i+j] = out.get(i+j,0)+u*v
    return bounded(out)


# interpret only a tiny arithmetic grammar without evaluating code
def polynomial(raw):
    text = screen(raw)
    if text.startswith("|") and text.endswith("|") and text.count("|")==2:
        constant = polynomial(text[1:-1])
        if set(constant)-{0}:
            raise NotImplementedError
        return bounded({0:abs(constant.get(0,Fraction(0)))})
    if len(text)>256 or not re.fullmatch(r"[0-9x.+*/^() \t-]+",text) or "//" in text or "**" in text:
        raise NotImplementedError
    tree = ast.parse(text.replace("^","**"), mode="eval")
    stop = monotonic()+.1
    if sum(1 for _ in ast.walk(tree))>96:
        raise OverflowError

    # translate a whitelisted subtree with exact decimal literals
    def visit(node):
        if monotonic()>stop:
            raise TimeoutError
        if isinstance(node,ast.Constant) and type(node.value) in (float,int):
            return bounded({0:Fraction(ast.get_source_segment(text.replace("^","**"),node))})
        if isinstance(node,ast.Name) and node.id=="x":
            return {1:Fraction(1)}
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.USub,ast.UAdd)):
            return multiply({0: -1 if isinstance(node.op,ast.USub) else 1},visit(node.operand))
        if not isinstance(node,ast.BinOp):
            raise NotImplementedError
        a,b = visit(node.left),visit(node.right)
        if isinstance(node.op,(ast.Add,ast.Sub)):
            sign = 1 if isinstance(node.op,ast.Add) else -1
            return bounded({i:a.get(i,0)+sign*b.get(i,0) for i in a.keys()|b.keys()})
        if isinstance(node.op,ast.Mult):
            return multiply(a,b)
        if isinstance(node.op,ast.Div) and set(b)=={0}:
            return multiply(a,{0:1/b[0]})
        if isinstance(node.op,ast.Pow) and set(b)<={0}:
            power = b.get(0,Fraction(0))
            if power.denominator!=1 or not 1<=power<=12:
                raise NotImplementedError
            result = {0:Fraction(1)}
            for _ in range(int(power)):
                result = multiply(result,a)
            return result
        raise NotImplementedError

    return visit(tree.body)


# round an exact rational without a binary floating point conversion
def rounded(value, digits, mode):
    scale = 10**digits
    low, tail = divmod(abs(value)*scale, 1)
    up = tail>Fraction(1,2) or (tail==Fraction(1,2) and (mode=="half_up" or low%2))
    return Fraction((low+int(bool(up)))*(-1 if value<0 else 1),scale)


# require a sourced precision rule and compare against the original exact value
def approximate(a,b,policy):
    if not policy or not policy.get("evidence","").strip():
        return "inconclusive"
    mode = policy["mode"]
    if mode in ("half_even","half_up"):
        if type(policy.get("digits"))!=int or not 0<=policy["digits"]<=18:
            return "inconclusive"
        ok = rounded(a,policy["digits"],mode)==b
    elif mode in ("absolute","relative"):
        if not re.fullmatch(r"0\.[0-9]{1,18}",policy.get("tolerance","")):
            return "inconclusive"
        tolerance = Fraction(policy["tolerance"])
        if tolerance==0 or (a==0 and mode=="relative"):
            return "inconclusive"
        ok = abs(a-b)<=tolerance*(abs(a) if mode=="relative" else 1)
    else:
        return "inconclusive"
    return "numerical" if ok else "contradicted"


# resolve a conservative conjunction of rational point and sign constraints
def scope(conditions, domain):
    point = None
    rules = []
    if domain=="positive":
        rules.append((">",Fraction(0)))
    if domain=="nonzero":
        rules.append(("!=",Fraction(0)))
    for condition in conditions:
        match = re.fullmatch(r"x(=|!=|>|<|>=|<=)([+-]?\d{1,32}(?:/\d{1,32})?)",
                             normalize(condition).replace("≠","!=").replace(" ",""))
        if not match:
            return None,False
        op,raw = match.groups()
        value = Fraction(raw)
        if op=="=":
            if point is not None and point!=value:
                return None,False
            point=value
        else:
            rules.append((op,value))
    if point is None and rules:
        return None,False
    for op,b in rules:
        if (domain=="complex" and op!="!=") or not {"!=":point!=b,">":point>b,"<":point<b,">=":point>=b,"<=":point<=b}[op]:
            return None,False
    return point,True


# evaluate polynomial coefficients only at a validated rational point
def substitute(poly,point):
    return sum((v*point**i for i,v in poly.items()),Fraction(0))


# classify the specific obligation without asserting complete solution sets
def check(left,right,mode="identity",candidate=None,domain="real",units=(None,None),
          tolerance=None,conditions=(),precision=None):
    if mode=="unchecked":
        return "unchecked"
    if mode in ("implication","definition","solution_set"):
        return "inconclusive"
    if units[0]!=units[1] or domain not in ("real","complex","positive","nonzero"):
        return "inconclusive"
    try:
        if conditions and mode!="candidate" and not scope(conditions,domain)[1]:
            return "inconclusive"
        a,b = polynomial(left),polynomial(right)
        if mode=="candidate":
            value=polynomial(candidate)
            if set(value)-{0}:
                return "unsupported"
            x=value.get(0,Fraction(0))
            if (domain=="positive" and x<=0) or (domain=="nonzero" and x==0):
                return "contradicted"
            point,ok=scope([*conditions,"x="+str(x)],domain)
            if not ok:
                return "inconclusive"
            return "numerical" if substitute(a,point)==substitute(b,point) else "contradicted"
        point,valid=scope(conditions,domain)
        if not valid:
            return "inconclusive"
        if mode in ("derivative","antiderivative"):
            if point is not None:
                return "inconclusive"
            if mode=="antiderivative":
                a,b=b,a
            a={i-1:i*v for i,v in a.items() if i}
        elif mode=="approximation":
            if (set(a)|set(b))-{0}:
                return "unsupported"
            if tolerance is not None:
                precision=dict(mode="absolute",tolerance=tolerance,evidence="explicit caller tolerance")
            return approximate(a.get(0,Fraction(0)),b.get(0,Fraction(0)),precision)
        elif mode not in ("identity","equivalence","exact"):
            return "unsupported"
        if point is not None:
            return "symbolic" if substitute(a,point)==substitute(b,point) else "contradicted"
        return "symbolic" if a==b else "contradicted"
    except (ValueError,TypeError,SyntaxError,ArithmeticError,TimeoutError,NotImplementedError):
        return "unsupported"


# gather linked conditions and inherited restrictions before checking a step
def conditions_for(step,graph):
    linked=defaultdict(list)
    subjects={step["id"],step["input"],step["output"]}
    for r in graph.values():
        if r["type"]=="condition":
            linked[r["appliesTo"]].append(r["statement"])
        if r["type"]=="solution" and step["id"] in r["steps"]:
            subjects.add(r["id"])
            key=r["question"]
            while key and key not in subjects:
                subjects.add(key)
                key=graph[key].get("parent")
    terms=[]
    for key in sorted(subjects):
        r=graph[key]
        terms.extend([*linked[key],*r.get("conditions",[]),*r.get("assumptions",[])])
        if r["type"] in ("question","subpart") and r.get("domain") and r["domain"]!=graph[step["input"]]["domain"]:
            terms.append("unresolved inherited domain")
    return terms


# preserve raw provider assertions outside the trusted working copy
def verify(rows,graph):
    results=[]
    for row in rows:
        kind=row["type"]
        result="unchecked"
        reason="no independent rule for this record"
        if kind=="expression":
            row["normalized"]=row["parsed"]=None
            try:
                raw=row["original"]
                row["normalized"]=screen(raw)
                poly=polynomial(raw)
                row["parsed"]=str({i:str(v) for i,v in sorted(poly.items())})
                reason="parse only"
            except (ValueError,SyntaxError,ArithmeticError,NotImplementedError,TimeoutError):
                result,reason="unsupported","outside bounded grammar"
        elif kind=="step":
            a,b=(graph[row[k]] for k in ("input","output"))
            conditions=conditions_for(row,graph)
            reason=row["transformation"]+(" under explicit conditions" if conditions else "")+" only"
            if a["domain"]!=b["domain"]:
                result="inconclusive"
            else:
                result=check(a["original"],b["original"],row["transformation"],domain=a["domain"],
                             units=(a["units"],b["units"]),conditions=conditions,precision=row.get("precision"))
        elif kind not in ("formula","theorem","solution","visual","rule"):
            continue
        results.append(dict(version=row["version"],id="V"+digest(row["id"])[:32],target=row["id"],
                            result=result,limitations=[reason]))
    return results
