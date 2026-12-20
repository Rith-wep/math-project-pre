from time import perf_counter
import tracemalloc
from storage import WORK,save
from groups import GroupIndex


# measure incremental indexing and materialization on one deliberately hot signature
def measure(n: int) -> dict:
    tracemalloc.start()
    started=perf_counter()
    index=GroupIndex()
    for i in range(n):
        page=f"P100-{i+1:04d}"
        index.add("normalized content","common",page+".b",page)
    records=list(index.records())
    elapsed=perf_counter()-started
    peak=tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert len(records)==1 and len(records[0]["members"])==n
    return dict(occurrences=n,groups=len(records),members=n,seconds=round(elapsed,4),
                pythonPeakBytes=peak,hypotheticalPairs=n*(n-1)//2)


if __name__=="__main__":
    results=[measure(n) for n in (100,1000,10000,100000)]
    save(WORK/"scale.json",results)
    print(results)
