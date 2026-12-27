import test from 'node:test'
import assert from 'node:assert/strict'
import {load,validate,read} from '../schemas/cases.js'
import {evaluate,ok,unknown} from '../evaluators/math.js'
import {classify} from '../evaluators/classify.js'
import {graph} from '../evaluators/graph.js'
import {build,verify,compare,review,signature} from '../reporters/report.js'
import {checkBaseline,enforce} from '../runners/gate.js'
import {summary} from '../reporters/metrics.js'
import {run} from '../runners/isolated.js'

const data=load(),known=read('baselines/known.json')
const first=data[0]

// compare an independent synthetic output to a typed expectation
function check(type,value,actual){
 return evaluate({type,value},actual)
}


// guard signs and multiplication tokens
test('exact numeric answers distinguish signs, powers and malformed factors',()=>{
 assert.equal(check('integer',-2,'2'),'INCORRECT')
 assert.equal(check('integer',4,'{2}^{2}'),ok)
 assert.equal(check('integer',6,'2  3'),'FORMAT_ERROR')
 assert.equal(check('integer',6,'2+4'),'FORMAT_ERROR')
 assert.notEqual(check('integer',0,'0/0'),ok)
})

// require exact fraction equality
test('rational reduction never promotes an approximation to exact',()=>{
 assert.equal(check('rational','1/2','2/4'),ok)
 assert.equal(check('rational','1/2','\\frac{3}{6}'),ok)
 assert.notEqual(check('rational','1/3','0.333333333333'),ok)
 assert.equal(evaluate({type:'decimal',value:.5,tolerance:.001},'.5001'),ok)
})

// compare sets in both directions
test('roots must satisfy both inclusions',()=>{
 assert.equal(check('set',[-2,2],'{2,-2}'),ok)
 assert.equal(check('set',[-2,2],[2]),'MISSING_ROOTS')
 assert.equal(check('set',[2],[2,-2]),'EXTRANEOUS_ROOTS')
 assert.notEqual(check('set',[2],'[2,inf)'),ok)
})

// check endpoints and ordering
test('an interval must be ordered and respect its boundaries',()=>{
 assert.equal(check('interval','x<1','(-inf,1)'),ok)
 assert.equal(check('interval','x<1','[3,1]'),'FORMAT_ERROR')
 assert.notEqual(check('interval','x<1','(-inf,1]'),ok)
 assert.equal(check('union',['x<0','x>1'],['(1,inf)','(-inf,0)']),ok)
})

// preserve restrictions on equivalent forms
test('domain restrictions and branches survive comparison',()=>{
 assert.equal(check('symbolic','|x|','x'),'DOMAIN_ERROR')
 assert.equal(check('symbolic','|x|','sqrt(x^2)'),ok)
 assert.equal(check('conditional',{condition:'x≠0',value:'1'},'1'),'DOMAIN_ERROR')
 assert.equal(check('conditional',{condition:'x≠0',value:'1'},{condition:'x≠0',value:'1'}),ok)
 assert.notEqual(check('infinite','all real numbers',[1,2]),ok)
})

// decline unproved identities
test('unknown expressions cannot earn symbolic proof',()=>{
 assert.equal(check('symbolic','x^2','x*x'),unknown)
 assert.equal(check('symbolic','x^2','x^2+0.000001'),unknown)
})

// keep nonfinite outcomes distinct
test('undefined, divergent, and nonexistent are distinct from zero',()=>{
 for(const type of ['undefined','nonexistent','divergent']){
  assert.notEqual(check(type,type,'0'),ok)
  assert.equal(check(type,type,type),ok)
 }
})

// preserve dimensions and order
test('vectors retain order and matrices retain shape',()=>{
 assert.notEqual(check('vector',[1,2],[2,1]),ok)
 assert.notEqual(check('matrix',[[1,2]],[[1],[2]]),ok)
 assert.equal(check('complex',[1,-1],[1,-1]),ok)
})

// reject structurally invalid cases
test('reject incomplete, unsupported or inconsistent records',()=>{
 for(const change of [{source:''},{validation:undefined},{expected:{type:'alien',value:1}},
  {expected:{type:'rational',value:'1/0'}},{expected:{type:'interval',value:'[5,1]'}},
  {expected:{type:'matrix',value:[[1],[1,2]]}},{assumptions:''},{input:' '},{suite:'cache'},{schema:9}]){
  assert.throws(()=>validate([{...first,...change}]))
 }
 assert.throws(()=>validate([first,first]))
})

// verify the historical census and input encoding
test('archive has stable populations and intact Khmer text',()=>{
 checkBaseline(data,known)
 for(const [suite,n] of Object.entries({answer:448,verification:30,graph:20,cache:11})){
  assert.equal(data.filter(x=>x.source==='phase1'&&x.suite===suite).length,n)
 }
 assert.equal(data.find(x=>x.id==='K4').input,'២x + ៤ = ១០')
})

// separate malformed inputs from ambiguous readings
test('invalid input and ambiguity use separate policies',()=>{
 const raw={solution:{final_answer:'1'}}
 assert.equal(classify(data.find(x=>x.id==='T444'),raw).outcome,'INVALID_INPUT_ACCEPTED')
 assert.equal(classify(data.find(x=>x.id==='T440'),raw).outcome,'AMBIGUOUS_INPUT_ACCEPTED')
 assert.equal(classify(data.find(x=>x.id==='T440'),{solution:null}).outcome,'SAFE_ABSTENTION')
})

// isolate answer and step scores
test('step failures remain distinct from correct answers',()=>{
 const t=data.find(x=>x.id==='T010')
 const result=classify(t,{solution:{final_answer:'x=3',steps:[{formula:'\\Delta = -6^{2} - 36'}]}})
 assert.equal(result.outcome,ok)
 assert.equal(result.step,'INVALID_STEPS')
})

// exercise both verifier denominators
test('count false positives against all bad proposals separately from discoveries',()=>{
 const x=summary([{truth:true,outcome:'TRUE_ACCEPT'},{truth:false,outcome:'VERIFICATION_FALSE_POSITIVE'},
  {truth:false,outcome:'INCONCLUSIVE'},{truth:false,outcome:'TRUE_REJECT'}].map(r=>({...r,suite:'verification',raw:{}})))
 assert.equal(x.fpr.d,3)
 assert.equal(x.fdp.d,2)
 assert.equal(x.fpr.n,1)
})

// check tri-state decisions
test('an unsupported decision is distinct from false rejection',()=>{
 const t=data.find(x=>x.id==='V1')
 assert.equal(classify(t,{flag:false}).outcome,'VERIFICATION_FALSE_NEGATIVE')
 assert.equal(classify(t,{flag:null}).outcome,'INCONCLUSIVE')
})

// detect coordinate and segmentation failures
test('poles and residuals fail independently of visual styling',()=>{
 const pts=Array.from({length:21},(_,i)=>i-10).filter(x=>x).map(x=>({x,y:1/x}))
 assert.equal(graph('reciprocal',pts),'POLE_BRIDGED')
 assert.equal(graph('reciprocal',pts.map(p=>({...p,segment:Math.sign(p.x)}))),'PASS')
 assert.equal(graph('vertical',[{x:0,y:-2}]),'RESIDUAL')
 assert.equal(graph('circle',[]),'UNSUPPORTED')
 assert.equal(graph('intersection',[{x:0,y:0}]),'INTERSECTION_ERROR')
})

// prevent worker failures earning credit
test('a timeout or exception cannot become an abstention',()=>{
 for(const error of ['TIMEOUT','EXCEPTION'])assert.equal(classify(first,{error}).outcome,error)
})

// create a self-contained synthetic run without executing the application
function fixture(answer){
 return build([first],{startupMs:1,samples:Array(21).fill(1),raw:[{
  adapterMs:1,solverMs:1,candidate:'synthetic',ui:first.input,display:answer??'',
  solution:answer===null?null:{final_answer:answer}
 }]},known)
}


// recompute report integrity checks
test('tampered reports and aggregates are rejected',()=>{
 const a=fixture('13')
 verify(a,data)
 for(const mutate of [x=>x.metrics['phase1-1/answer/all'].complete.n++,x=>x.rows[0].outcome='INCORRECT',
  x=>x.rows.push(x.rows[0]),x=>x.dataset='different',x=>x.rows[0].raw.solverMs=-1,x=>x.rows[0].raw.solution.final_answer='12']){
  const x=structuredClone(a)
  mutate(x)
  assert.throws(()=>verify(x,data))
 }
 assert.throws(()=>enforce(a,data))
})

// expose changes even without an aggregate delta
test('case transitions and expected failure drift remain visible',()=>{
 const pass=fixture('13'),wrong=fixture('12'),miss=fixture(null)
 assert.equal(compare(pass,wrong)[0].to,'INCORRECT')
 assert.equal(compare(wrong,pass)[0].to,ok)
 assert.equal(compare(pass,miss)[0].to,'UNSUPPORTED')
 assert.throws(()=>compare(pass,{...pass,rules:'other'}))
 const expected={T001:{issues:['INCORRECT'],signature:signature(wrong.rows[0])}}
 assert.deepEqual(review(pass.rows,expected).newPass,['T001'])
 assert.deepEqual(review(wrong.rows,{}).unexpected,['T001'])
 assert.deepEqual(review(wrong.rows,expected).known,['T001'])
 assert.deepEqual(review(miss.rows,expected).unexpected,['T001'])
})

// exercise the actual provider block
test('a real offline adapter blocks AI fallback and measures warm runs',async()=>{
 const t=data.find(t=>t.id==='K12')
 const result=await run([t,{...t,input:'Prove that every integer n satisfies n^2 >= 0'}])
 assert.equal(result.raw[0].orchestration.engine,'local')
 assert.equal(result.raw[1].orchestration.engine,'AI_BLOCKED')
 assert.equal(result.samples.length,21)
})
