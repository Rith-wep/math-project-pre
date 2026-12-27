import {createRequire} from 'node:module'
import {readFileSync,readdirSync} from 'node:fs'
import {createHash} from 'node:crypto'
import {validInterval} from '../evaluators/math.js'
const {z}=createRequire(new URL('../../backend/package.json',import.meta.url))('zod')
const text=z.string().refine(s=>!!s.trim())
const number=z.number().finite()
const scalar=z.union([text,number])
const list=z.array(number).min(1)
const types={
 integer:z.number().int(),rational:z.string().regex(/^-?\d+\/[1-9]\d*$/),
 decimal:number,symbolic:text,set:z.array(scalar),interval:text.refine(validInterval),
 union:z.array(text.refine(validInterval)).min(1),infinite:text,
 conditional:z.strictObject({value:scalar,condition:text}),
 complex:z.tuple([number,number]),affine:z.tuple([number,number]),vector:list,
 matrix:z.array(list).min(1).refine(rows=>rows.every(row=>row.length===rows[0].length)),
 undefined:text,nonexistent:text,divergent:text,invalid:text,ambiguous:text,unsupported:text,
 graph:z.enum('square vertical reciprocal circle horizontal sin power log sqrt shiftpole vertex tan abs intersection roots twovertical degrees piecewise cos line'.split(' ')),
 verdict:z.boolean(),compatible:z.boolean()
}
const expected=z.discriminatedUnion('type',Object.entries(types).map(([type,value])=>
 z.strictObject({type:z.literal(type),value,...(type==='decimal'?{tolerance:number.positive()}:{})})))
export const record=z.strictObject({
 id:z.string().regex(/^[A-Za-z][\w-]+$/),schema:z.literal(1),version:text,
 suite:z.enum(['answer','verification','cache','graph']),domain:text,difficulty:text,
 family:text,subtopic:text,notation:text,modality:text,input:z.string().min(1).refine(s=>!!s.trim()),
 task:text,variables:z.array(text),assumptions:text,space:text,expected,conditions:z.array(text),
 verification:z.enum(['not-required','accept','reject']),abstain:z.boolean(),steps:z.array(text),
 source:text,validation:text,findings:z.array(z.string().regex(/^MATH-\d{3}$/)),
 category:text.optional(),candidate:text.optional(),other:text.optional(),original:z.record(text,z.unknown()).optional()
}).refine(t=>{
 const kind=t.expected.type
 if(t.suite==='verification')return kind==='verdict'&&!!t.candidate&&t.verification===(t.expected.value?'accept':'reject')
 if(t.verification!=='not-required')return false
 if(t.suite==='cache')return kind==='compatible'&&!!t.other
 if(t.suite==='graph')return kind==='graph'
 return !!t.category&&!['verdict','compatible','graph'].includes(kind)&&
  (!['invalid','ambiguous'].includes(kind)||t.abstain)&&
  (!t.abstain||['invalid','ambiguous','undefined','unsupported'].includes(kind))
},'inconsistent suite or expectation')

// reject repeated identifiers across all populations
export function validate(items){
 const parsed=z.array(record).nonempty().parse(items)
 if(new Set(parsed.map(t=>t.id)).size!==parsed.length)throw Error('duplicate identifier')
 return parsed
}

// keep holdout data out of routine runs
export function load(){
 const items=[]
 for(const group of ['phase1','development','regression','real-world']){
  const dir='datasets/'+group+'/'
  for(const name of readdirSync(dir).sort().filter(s=>s.endsWith('.json'))){
   const rows=read(dir+name)
   if(!Array.isArray(rows)||!rows.length)throw Error(name)
   items.push(...rows)
  }
 }
 return validate(items)
}

// read a local json artifact
export function read(path){
 return JSON.parse(readFileSync(path,'utf8'))
}

// fingerprint a stable json representation
export function hash(value){
 return createHash('sha256').update(JSON.stringify(value)).digest('hex')
}
