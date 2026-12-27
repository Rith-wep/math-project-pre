import {load,read} from './schemas/cases.js'
import {run} from './runners/isolated.js'
import {build,compare,verify,write} from './reporters/report.js'
import {checkBaseline,enforce} from './runners/gate.js'
import {fileURLToPath} from 'node:url'
import {writeFileSync,mkdirSync} from 'node:fs'
process.chdir(fileURLToPath(new URL('.',import.meta.url)))

// accept only explicit selectors and never silently broaden a run
function select(all,args){
 let name='latest',items=all
 while(args.length){
  const key=args.shift(),value=args.shift()
  if(!value)throw Error('missing selector value')
  if(key==='--out')name=value
  else if(['--domain','--id','--suite','--version'].includes(key))items=items.filter(t=>t[key.slice(2)]===value)
  else throw Error('unknown option '+key)
 }
 if(!items.length)throw Error('no matching cases')
 return {items,name}
}

// run only the requested offline checks
async function main(args){
 const all=load(),known=read('baselines/known.json')
 const command=args[0]&&!args[0].startsWith('--')?args.shift():'run'
 if(command==='validate'||command==='gate')checkBaseline(all,known)
 if(command==='validate')return console.log(all.length,'valid cases')
 if(command==='compare'){
  if(args.length!==2)throw Error('provide two report paths')
  const [a,b]=args.map(path=>verify(read(path),all))
  const transitions=compare(a,b)
  const delta={from:a.created,to:b.created,dataset:a.dataset,rules:a.rules,transitions}
  mkdirSync('runs',{recursive:true})
  writeFileSync('runs/comparison.json',JSON.stringify(delta,null,2))
  console.log(transitions.length,'transitions')
  if(transitions.length)console.table(transitions)
  return
 }
 if(!['gate','run'].includes(command))throw Error('invalid command')
 const {items,name}=select(all,args)
 const report=build(items,await run(items),known)
 verify(report,all)
 write(report,name)
 if(command==='gate')enforce(report,all)
}

// keep failures concise and return a nonzero status to automation
try{await main(process.argv.slice(2))}catch(error){
 console.error(error.message.slice(0,1500))
 process.exitCode=1
}
