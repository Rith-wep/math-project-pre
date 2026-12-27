import {registerHooks} from 'node:module'
import {createInterface} from 'node:readline'
import {performance} from 'node:perf_hooks'
import {readFileSync} from 'node:fs'

if(!process.permission||process.permission.has('net')||process.permission.has('fs.write'))throw Error('offline restrictions required')
const base=new URL('../../backend/src/',import.meta.url)
const env=new URL('config/env.js',base).href
const log=new URL('utils/logger.js',base).href
registerHooks({
 // replace configuration and log transports before loading application modules
 load(url,context,next){
  if(url===env)return {format:'module',shortCircuit:true,source:'export const env={nodeEnv:"test"}'}
  if(url===log)return {format:'module',shortCircuit:true,source:'export const logger={info:Boolean,warn:Boolean,error:Boolean,debug:Boolean}'}
  return next(url,context)
 }
})
const {solveLocally,isLibraryCacheSafeSolution}=await import('../../backend/src/services/localSolvers/core.js')
const {solverService,getSolverEngine}=await import('../../backend/src/services/solverService.js')
const detectors=await import('../../backend/src/utils/expressionDetectors.js')
const {attachGeminiVerification}=await import('../../backend/src/utils/geminiVerification.js')
const {normalizeSolverInputExpression}=await import('../../frontend/src/shared/utils/solverInput.js')
const {sanitizeLatex,stripLatexForPlainResult}=await import('../../frontend/src/shared/utils/latex.js')
const {buildGraphData}=await import('../../frontend/src/solve/graph.js')
const solvers={}
for(const name of ['symbolic','algebra','geometry'])Object.assign(solvers,await import('../../backend/src/services/localSolvers/'+name+'Solvers.js'))
const order=[...readFileSync(new URL('services/localSolvers/core.js',base),'utf8').matchAll(/= (try\w+)\(normalizedExpression\)/g)].map(m=>m[1])

// replay first-match routing separately from the timed computation
function route(q){
 try{
  if(/^(?:\d+|[a-z])$/i.test(q))return 'identity'
  for(const name of order)if(solvers[name](q))return name
  return 'no hit'
 }catch{return 'caught in replay'}
}

// isolate orchestrator checks from providers and persistence
async function integration(q){
 const shadow=Object.create(solverService)
 // return an empty synthetic library
 shadow.findSolutionInLibrary=async()=>null
 // discard writes in the isolated process
 shadow.saveSolutionToLibrary=async()=>undefined
 // signal external fallback without generating any answer
 shadow.generateRawText=async()=>{throw Error('AI_BLOCKED')}
 try{
  const result=await shadow.solveLibraryBackedExpression(q)
  return {engine:getSolverEngine(result),answer:result.final_answer}
 }catch(error){return {engine:error.message==='AI_BLOCKED'?'AI_BLOCKED':'ORCHESTRATION_ERROR'}}
}

// collect synthetic compatibility and eligibility evidence
function cache(t){
 const a=t.input,b=t.other
 const local=solveLocally(a)
 const stored={...(local||{question_text:a,expression:a}),assumptions:t.conditions[0]?.split(' vs ')[0]}
 const key=detectors.normalizeExpressionForLibrary,search=detectors.buildLibrarySearchExpression
 return {a,b,key:key(a),other:key(b),search:search(a),otherSearch:search(b),answer:local?.final_answer,
  eligible:isLibraryCacheSafeSolution(a,local),compatible:solverService.isCompatibleCachedSolution(b,stored),
  refresh:solverService.shouldRefreshCachedSolution(local),wrongEligible:isLibraryCacheSafeSolution(a,{final_answer:'999',verified:false})}
}

// collect raw outputs without passing reference answers to the solver
async function execute(t){
 const q=t.input
 if(t.suite==='cache')return {candidate:'library',cache:cache(t)}
 if(t.suite==='verification')return {candidate:'verifier',flag:attachGeminiVerification(q,{final_answer:t.candidate}).verified??null}
 if(t.suite==='graph')return {candidate:'graph',points:await buildGraphData(q)}
 const ui=normalizeSolverInputExpression(q)
 const input=t.source==='phase1'?q:ui
 const start=performance.now()
 const solution=solveLocally(input)
 const solverMs=performance.now()-start
 let normalized,intent,direct
 try{
  normalized=detectors.normalizeExpressionInput(input)
  intent=detectors.classifyProblemIntent(normalized)
  direct=detectors.shouldRouteDirectlyToAi(normalized)
 }catch{normalized=null}
 const answer=solution?.final_answer||''
 const orchestration=t.source==='development'?await integration(ui):undefined
 return {candidate:normalized?route(normalized):'invalid',ui,normalized,intent,direct,solution,solverMs,
  display:stripLatexForPlainResult(answer)||sanitizeLatex(answer),orchestration}
}

process.send('ready')
for await(const line of createInterface({input:process.stdin})){
 try{
  const t=JSON.parse(line)
  const start=performance.now()
  const output=await execute(t)
  process.send({...output,adapterMs:performance.now()-start})
 }catch(error){process.send({error:'EXCEPTION',reason:error.name})}
}
