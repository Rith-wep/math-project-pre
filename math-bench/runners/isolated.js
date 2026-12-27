import {fork} from 'node:child_process'
import {once} from 'node:events'
import {performance} from 'node:perf_hooks'
export const timeout=15000

// start a credential-free process with no network or write capability
async function start(){
 const began=performance.now()
 const child=fork(new URL('../adapters/offline.js',import.meta.url),[],{
  env:{},silent:true,execArgv:['--permission','--allow-fs-read=*','--max-old-space-size=512']
 })
 child.stdout.resume()
 child.stderr.pipe(process.stderr,{end:false})
 const timer=setTimeout(()=>child.kill(),30000)
 try{
  const ready=await Promise.race([once(child,'message'),once(child,'exit')])
  if(ready[0]!=='ready')throw Error('adapter failed to initialize')
  return {child,startupMs:performance.now()-began}
 }finally{clearTimeout(timer)}
}

// enforce per-case deadlines outside synchronous symbolic evaluation
function ask(child,t){
 // resolve only once for the current worker and request
 return new Promise(resolve=>{
  const timer=setTimeout(()=>finish({error:'TIMEOUT'}),timeout)
  // release pending listeners even when the worker stops
  function finish(output){
   clearTimeout(timer)
   child.off('message',finish)
   child.off('exit',failed)
   resolve(output)
  }
  // distinguish premature exit from a normal abstention
  function failed(){finish({error:'EXCEPTION',reason:'worker exit'})}
  child.once('message',finish)
  child.once('exit',failed)
  const {id,input,suite,source,other,conditions,candidate}=t
  child.stdin.write(JSON.stringify({id,input,suite,source,other,conditions,candidate})+'\n')
 })
}

// collect first-use and repeated warm probes apart from scored observations
export async function run(items){
 let {child,startupMs}=await start()
 const samples=[],raw=[]
 try{
  for(const t of items){
   const output=await ask(child,t)
   raw.push(output)
   if(output.error){
    child.kill()
    child=(await start()).child
   }
  }
  if(!raw[0].error)for(let i=0;i<21;i++){
   const replay=await ask(child,items[0])
   if(replay.error)throw Error('warm replay '+replay.error)
   samples.push(replay.solverMs??replay.adapterMs)
  }
  return {startupMs,samples,raw}
 }finally{child.kill()}
}
