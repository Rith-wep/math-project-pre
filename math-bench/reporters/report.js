import {read,hash} from '../schemas/cases.js'
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs'
import {execFileSync} from 'node:child_process'
import {isDeepStrictEqual as same} from 'node:util'
import assert from 'node:assert/strict'
import {metrics,timing} from './metrics.js'
import {classify,failures} from '../evaluators/classify.js'
import {timeout} from '../runners/isolated.js'
const old=read('baselines/phase1.json')
const rules=hash(['evaluators/math.js','evaluators/classify.js','evaluators/graph.js','reporters/metrics.js','reporters/report.js','schemas/cases.js','baselines/phase1.json','runners/isolated.js','adapters/offline.js'].map(p=>readFileSync(p,'utf8').replaceAll('\r\n','\n')))

// attach historical reviews only to the exact reviewed output
export function score(t,raw){
 const result=classify(t,raw)
 let historical=null,domainPass=null
 if(t.source==='phase1'&&!raw.error){
  const unchanged=t.suite==='answer'?hash(raw.solution)===old.solutions[t.id]:
   t.suite==='graph'?hash(raw.points)===old.graphs[Number(t.id.slice(1))-1]:
   t.suite==='verification'?t.original.flag===raw.flag:same(t.original,raw.cache)
  if(unchanged){
   historical=t.original.outcome??'match'
   const sample=old.review[t.id]
   domainPass=sample?.domain??null
   if(sample?.step!==undefined){
    result.step=sample.step?'PASS':'INVALID_STEPS'
    if(!sample.step&&!result.tags.includes('INVALID_STEPS'))result.tags.push('INVALID_STEPS')
   }
  }
 }
 return {id:t.id,suite:t.suite,version:t.version,domain:t.domain,difficulty:t.difficulty,
  family:t.family,notation:t.notation,category:t.category??t.suite,candidate:raw.candidate??'failed',
  policy:t.abstain,truth:t.suite==='verification'?t.expected.value:null,domainPass,historical,...result,raw}
}

// record source revisions and local changes without disclosing file contents
function repository(dir){
 // leave each index untouched
 const git=(...args)=>execFileSync('git',['--no-optional-locks','-C',dir,...args],{encoding:'utf8'}).trim()
 return {revision:git('rev-parse','HEAD'),dirty:!!git('status','--porcelain')}
}

// omit timing noise from a regression signature
export function signature(row){
 const {solverMs,adapterMs,...output}=row.raw
 return hash({output,outcome:row.outcome,tags:row.tags})
}

// keep failures attached to their reviewed inputs and precise signatures
export function review(rows,known){
 const result={known:[],unexpected:[],newPass:[],changed:[]}
 for(const row of rows){
  const entry=known[row.id],issues=failures(row)
  if(issues.length){
   if(entry&&same(entry.issues,issues)&&entry.signature===signature(row))result.known.push(row.id)
   else result.unexpected.push(row.id)
  }else if(entry)result.newPass.push(row.id)
  else if(row.version==='phase1-1'&&row.historical===null)result.changed.push(row.id)
 }
 return result
}

// build a versioned report from raw observations
export function build(items,run,known){
 const rows=items.map((t,i)=>score(t,run.raw[i]))
 const engine=Object.fromEntries(['..','../backend','../frontend'].map(d=>[d,repository(d)]))
 const versions={}
 for(const [d,n] of [['backend','nerdamer'],['backend','zod'],['frontend','mathjs'],['frontend','katex']]){
  versions[n]=read('../'+d+'/node_modules/'+n+'/package.json').version
 }
 return {schema:1,created:new Date().toISOString(),rules,dataset:hash(items),engine,
  registry:hash(known),versions:[...new Set(items.map(t=>t.version))],
  runtime:{node:process.version,platform:process.platform,arch:process.arch,versions,timeout,network:false},
  startupMs:run.startupMs,cold:{id:rows[0].id,ms:rows[0].raw.solverMs??rows[0].raw.adapterMs??null},
  warm:timing(run.samples),samples:run.samples,rows,metrics:metrics(rows),gate:review(rows,known)}
}

// validate raw shape before recomputing all derived classifications
function validateRaw(t,r){
 assert(r&&typeof r==='object')
 if(r.error){assert(['TIMEOUT','EXCEPTION'].includes(r.error));return}
 assert(Number.isFinite(r.adapterMs)&&r.adapterMs>=0&&typeof r.candidate==='string')
 if(t.suite==='answer'){
  assert(Number.isFinite(r.solverMs)&&r.solverMs>=0)
  assert(r.solution===null||typeof r.solution?.final_answer==='string')
  assert(typeof r.display==='string'&&typeof r.ui==='string')
 }else if(t.suite==='verification')assert([true,false,null].includes(r.flag))
 else if(t.suite==='graph')assert(Array.isArray(r.points)&&r.points.every(p=>Number.isFinite(p.x)&&Number.isFinite(p.y)))
 else assert(['compatible','wrongEligible','refresh','eligible'].every(k=>typeof r.cache?.[k]==='boolean'))
}

// reject incompatible reports, missing rows and fabricated aggregate metrics
export function verify(report,all){
 assert(report.schema===1&&report.rules===rules&&Number.isFinite(Date.parse(report.created)))
 assert(report.runtime.network===false&&report.runtime.timeout===timeout&&report.runtime.node&&report.runtime.versions.mathjs)
 assert(['nerdamer','mathjs','katex','zod'].every(n=>typeof report.runtime.versions[n]==='string'))
 for(const dir of ['..','../backend','../frontend']){
  const repo=report.engine[dir]
  assert(/^[a-f0-9]{40}$/.test(repo.revision)&&typeof repo.dirty==='boolean')
 }
 assert(report.rows.length>0&&Number.isFinite(report.startupMs)&&report.startupMs>=0)
 const index=new Map(all.map(t=>[t.id,t]))
 const items=report.rows.map(r=>index.get(r.id))
 assert(items.every(Boolean)&&new Set(items).size===items.length&&hash(items)===report.dataset)
 for(const [i,t] of items.entries()){
  const r=report.rows[i]
  validateRaw(t,r.raw)
  assert(same(score(t,r.raw),r),'invalid row '+t.id)
 }
 assert(report.samples.length===(report.rows[0].raw.error?0:21))
 assert(report.samples.every(v=>Number.isFinite(v)&&v>=0)&&same(report.warm,timing(report.samples)))
 const first=report.rows[0]
 assert(same(report.cold,{id:first.id,ms:first.raw.solverMs??first.raw.adapterMs??null}))
 assert(same(metrics(report.rows),report.metrics),'invalid metrics')
 assert(same(report.versions,[...new Set(items.map(t=>t.version))]))
 const known=read('baselines/known.json')
 assert(report.registry===hash(known)&&same(review(report.rows,known),report.gate),'invalid gate')
 return report
}

// report individual transitions, including changes within a failing class
export function compare(a,b){
 assert(a.dataset===b.dataset&&a.rules===b.rules&&a.rows.length===b.rows.length,'incompatible runs')
 const changes=[]
 for(const [i,x] of a.rows.entries()){
  const y=b.rows[i]
  assert(x.id===y.id)
  if(signature(x)!==signature(y))changes.push({id:x.id,from:x.outcome,to:y.outcome,before:x.tags,after:y.tags})
 }
 return changes
}

// persist a readable summary beside the full machine evidence
export function write(report,name){
 assert(/^[\w-]+$/.test(name))
 mkdirSync('runs',{recursive:true})
 const prefix='runs/'+name
 const lines=['# MathVision-Bench offline run',report.created,report.versions.join(', '),'Dataset SHA-256 '+report.dataset,
  'Rules SHA-256 '+report.rules,JSON.stringify(report.engine),JSON.stringify(report.runtime),
  'Startup ms '+report.startupMs+' · first '+JSON.stringify(report.cold)+' · warm '+JSON.stringify(report.warm)]
 for(const [k,s] of Object.entries(report.metrics))if(k.endsWith('/all')){
  lines.push('## '+k,s.n+' cases · median '+s.ms.median+' ms · p95 '+(s.ms.p95??'n/a')+' ms · max '+s.ms.max+' ms · '+s.timeouts+' timeouts')
  lines.push(Object.entries(s.classes).map(([label,n])=>'- '+label.replaceAll('_',' ')+' '+n).join('\n'))
  const rates=Object.entries(s).filter(([,v])=>v?.d>0)
  if(rates.length)lines.push('|Measure|Count|Percent|\n|---|---|---|\n'+rates.map(([label,v])=>'|'+label+'|'+v.n+'/'+v.d+'|'+v.pct+'%|').join('\n'))
  if(s.historicalMatches)lines.push('Historical matches '+s.historicalMatches+' · '+JSON.stringify(s.historicalCounts))
 }
 for(const [key,ids] of Object.entries(report.gate))lines.push('## '+key+' ('+ids.length+')',ids.join(', ')||'None')
 lines.push('## Case outcomes','|ID|Outcome|Secondary|ms|\n|---|---|---|---|')
 lines.push(report.rows.map(r=>'|'+[r.id,r.outcome,r.tags.join(', '),(r.raw.solverMs??r.raw.adapterMs)?.toFixed(3)].join('|')+'|').join('\n'))
 writeFileSync(prefix+'.json',JSON.stringify(report,null,2))
 writeFileSync(prefix+'.md',lines.join('\n\n'))
 console.log(prefix+'.md',report.rows.length,'cases',Object.entries(report.gate).map(([k,v])=>k+'='+v.length).join(' '))
}
