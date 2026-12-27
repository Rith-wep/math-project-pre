import {ok} from '../evaluators/math.js'

// return the denominator alongside every proportion
function rate(n,d){
 return {n,d,pct:d?Number((100*n/d).toFixed(3)):null}
}

// separate the first invocation from warmed repetitions
export function timing(values){
 const a=[...values].sort((x,y)=>x-y),n=a.length
 return {n,median:n?(a[Math.floor(n/2)]+a[Math.floor((n-1)/2)])/2:null,
  p95:n>=20?a[Math.ceil(n*.95)-1]:null,max:a.at(-1)??null}
}

// use a single primary class per row and independent diagnostic samples
export function summary(rows){
 // count one primary outcome per observed case
 const count=code=>rows.filter(x=>x.outcome===code).length
 const classes=Object.fromEntries([...new Set(rows.map(x=>x.outcome))].sort().map(k=>[k,count(k)]))
 const base={n:rows.length,classes,timeouts:count('TIMEOUT'),ms:timing(rows.map(x=>x.raw.solverMs??x.raw.adapterMs).filter(Number.isFinite))}
 const n=rows.length
 if(rows[0].suite==='verification'){
  const fp=count('VERIFICATION_FALSE_POSITIVE'),tp=count('TRUE_ACCEPT')
  return {...base,fpr:rate(fp,rows.filter(x=>!x.truth).length),fdp:rate(fp,tp+fp),decisions:rate(fp+tp+count('TRUE_REJECT')+count('VERIFICATION_FALSE_NEGATIVE'),n)}
 }
 if(rows[0].suite!=='answer')return {...base,correct:rate(count(ok),n)}
 const valid=rows.filter(x=>!x.policy),m=valid.length
 const attempts=valid.filter(x=>x.raw.solution?.final_answer&&!x.raw.solution.unsupported_type).length
 const incomplete=count('CORRECT_INCOMPLETE')+count('MISSING_ROOTS')
 const wrong=['INCORRECT','EXTRANEOUS_ROOTS','DOMAIN_ERROR','FORMAT_ERROR'].reduce((s,k)=>s+count(k),0)
 const steps=rows.filter(x=>x.step!==null)
 const domains=rows.filter(x=>x.domainPass!==null)
 const original=valid.filter(x=>x.historical!==null)
 return {...base,complete:rate(count(ok),m),attemptAccuracy:rate(count(ok),attempts),coverage:rate(attempts,m),
  incomplete:rate(incomplete,m),wrong:rate(wrong,m),safe:rate(count('SAFE_ABSTENTION'),n-m),
  domainCorrect:rate(domains.filter(x=>x.domainPass).length,domains.length),
  stepCorrect:rate(steps.filter(x=>x.step==='PASS').length,steps.length),
  historicalMatches:original.length,historicalCounts:Object.fromEntries(['complete','incomplete','incorrect','no answer'].map(k=>[k,original.filter(x=>x.historical===k).length]))}
}

// never pool different versions or suites
export function metrics(rows){
 const groups={}
 for(const row of rows){
  const key=row.version+'/'+row.suite
  for(const field of ['all','domain','difficulty','family','notation','category','candidate']){
   const suffix=field==='all'?'all':field+'='+row[field]
   ;(groups[key+'/'+suffix]??=[]).push(row)
  }
 }
 return Object.fromEntries(Object.entries(groups).map(([k,v])=>[k,summary(v)]))
}
