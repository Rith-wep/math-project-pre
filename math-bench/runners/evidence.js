import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {readFileSync} from 'node:fs'
import {read,hash,load} from '../schemas/cases.js'

// verify the optional original audit files without rerunning their writers
function evidence(){
 const files=read('baselines/evidence.json')
 for(const f of files){
  assert.equal(createHash('sha256').update(readFileSync('../'+f.path)).digest('hex'),f.sha256,f.path)
 }
 const data=load().filter(x=>x.version==='phase1-1')
 const raw=read('../Phase1/raw.json')
 const cache=read('../Phase1/cache.json')
 const baseline=read('baselines/phase1.json')
 assert.equal(hash(data),baseline.dataset)
 const index=new Map(data.map(t=>[t.id,t]))
 for(const r of raw.rows){
  const t=index.get(r.id)
  assert.equal(t.input,r.q)
  assert.deepEqual(t.original.expected,r.expected)
  assert.equal(t.assumptions,r.assumptions)
  assert.equal(hash(r.r),baseline.solutions[t.id])
 }
 for(const v of raw.checks){
  const t=index.get(v.id)
  assert.deepEqual([t.input,t.candidate,t.expected.value,t.original.flag],[v.q,v.answer,v.correct,v.flag])
 }
 for(const [i,q] of Object.keys(raw.graphs).entries()){
  assert.equal(index.get('G'+(i+1)).input,q)
  assert.equal(hash(raw.graphs[q]),baseline.graphs[i])
 }
 for(const [i,c] of cache.entries())assert.deepEqual(index.get('C'+(i+1)).original,c)
 console.log(files.length,'unaltered evidence files and',data.length,'imported records verified')
}

evidence()
