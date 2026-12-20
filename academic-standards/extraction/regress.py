import os
import re
import subprocess
import sys
from storage import BASE,WORK,file_hash,save
from cli import exclusive


# capture only count summaries from the local test runners
def count(folder, command, pattern):
    run=subprocess.run(command,cwd=folder,capture_output=True,timeout=180,check=True,
                       env={**os.environ,"PYTHONUTF8":"1","NO_COLOR":"1"})
    output=(run.stdout+run.stderr).decode("utf-8","replace")
    match=re.search(pattern,output)
    if not match or int(match[1])<1:
        raise ValueError("test counts unavailable")
    return int(match[1])


# invalidate stale receipts before running the four local suites
def regression():
    receipt=WORK/"tests.json"
    save(receipt,dict(failed=1,files={}))
    files={p.name:file_hash(p) for p in BASE.glob("*.py")}
    python=[sys.executable,"-B","-m","unittest","-q"]
    original=count(BASE,python+["test_research"],r"Ran (\d+) tests")
    additional=count(BASE,python+["test_hardening"],r"Ran (\d+) tests")
    bench=count(BASE.parents[1]/"math-bench",["node","--test","tests/*.test.js"],r"pass\s+(\d+)")
    names=["solverRegression","solverResponse","verificationUnit","problemIntent"]
    backend=count(BASE.parents[1]/"backend",["node","--test"]+[f"tests/{n}.test.js" for n in names],r"pass\s+(\d+)")
    result=dict(original=original,hardening=additional,research=original+additional,
                bench=bench,backend=backend,failed=0)
    save(receipt,dict(result,files=files))
    print(result)


if __name__=="__main__":
    with exclusive():
        regression()
