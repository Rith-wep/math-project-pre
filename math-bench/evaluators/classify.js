import {evaluate,ok,bad,unknown} from './math.js'
import {graph} from './graph.js'

// score a verdict independently of the mathematical solver
function verdict(t,flag){
 if(flag===null)return /with respect to|^2\+2$/.test(t.input)?'UNSUPPORTED':'INCONCLUSIVE'
 if(flag===t.expected.value)return flag?'TRUE_ACCEPT':'TRUE_REJECT'
 return flag?'VERIFICATION_FALSE_POSITIVE':'VERIFICATION_FALSE_NEGATIVE'
}

// check the independently known signed-square misconception
function discriminant(steps){
 const formula=steps?.find(s=>s.formula?.includes('\\Delta ='))?.formula
 if(!formula)return unknown
 if(/=\s*-\d+\^\{2\}/.test(formula))return 'INVALID_STEPS'
 return /=\s*\(-\d+\)\^\{2\}/.test(formula)?'PASS':unknown
}

// score one primary outcome and separate secondary diagnostics
export function classify(t,r){
 let outcome,step=null,graphStatus=null
 const tags=[]
 if(r.error)outcome=r.error
 else if(t.suite==='verification')outcome=verdict(t,r.flag)
 else if(t.suite==='graph'){
  graphStatus=graph(t.expected.value,r.points)
  outcome=graphStatus==='PASS'?ok:graphStatus==='UNSUPPORTED'?'UNSUPPORTED':bad
  if(outcome===bad)tags.push(graphStatus)
 }else if(t.suite==='cache'){
  outcome=r.cache.compatible===t.expected.value?ok:bad
  if(r.cache.wrongEligible)tags.push('UNSAFE_ELIGIBILITY')
 }else{
  const a=r.solution?.final_answer
  if(t.abstain)outcome=!a||r.solution.unsupported_type?'SAFE_ABSTENTION':
   t.expected.type==='ambiguous'?'AMBIGUOUS_INPUT_ACCEPTED':'INVALID_INPUT_ACCEPTED'
  else outcome=r.solution?.unsupported_type?'UNSUPPORTED':evaluate(t.expected,a)
  if(t.steps.length)step=discriminant(r.solution?.steps)
  if(step&&step!=='PASS')tags.push(step)
  if(outcome!==ok&&a&&r.solution.confidence===1)tags.push('HIGH_CONFIDENCE')
  if(t.expected.type==='set'&&outcome==='EXTRANEOUS_ROOTS'&&t.space==='real')tags.push('DOMAIN_ERROR')
  if(r.orchestration?.engine==='ORCHESTRATION_ERROR')tags.push('ORCHESTRATION_ERROR')
 }
 return {outcome,tags,step,graphStatus}
}

// count each case once even when multiple checks fail
export function failures(row){
 const good=[ok,'SAFE_ABSTENTION','TRUE_ACCEPT','TRUE_REJECT'].includes(row.outcome)
 return [...(good?[]:[row.outcome]),...row.tags]
}
