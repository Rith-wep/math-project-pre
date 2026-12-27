import assert from 'node:assert/strict'
import {read,hash} from '../schemas/cases.js'
import {signature} from '../reporters/report.js'

// require deliberate dataset and registry changes
export function checkBaseline(all,known){
 const historical=all.filter(t=>t.source==='phase1')
 const index=read('baselines/phase1.json')
 const passing=read('baselines/passing.json')
 assert(hash(historical)===index.dataset&&historical.length===509,'historical data changed')
 assert(hash(all)===passing.dataset,'review dataset checksum before accepting changes')
 for(const [id,x] of Object.entries(known)){
  assert(x.reason.trim()&&x.findings.length&&x.findings.every(k=>/^MATH-\d{3}$/.test(k)),id)
  assert(x.issues.length&&/^[a-f0-9]{64}$/.test(x.signature)&&!passing.passed[id],id)
  assert(!x.issues.some(k=>['EXCEPTION','TIMEOUT'].includes(k)),id)
 }
 assert.deepEqual(Object.keys({...passing.passed,...known}).sort(),all.map(t=>t.id).sort())
}

// hold previously passing outputs for review on any non-timing drift
export function enforce(report,all){
 const passing=read('baselines/passing.json')
 assert(report.dataset===hash(all),'gate requires the entire population')
 const drift=report.rows.filter(r=>passing.passed[r.id]&&signature(r)!==passing.passed[r.id]).map(r=>r.id)
 assert(!drift.length,'changed passing observations: '+drift.join(', '))
 for(const key of ['unexpected','newPass','changed']){
  assert(!report.gate[key].length,key+' requires review: '+report.gate[key].join(', '))
 }
}
