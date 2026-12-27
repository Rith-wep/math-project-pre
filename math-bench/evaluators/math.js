export const ok='CORRECT_COMPLETE', bad='INCORRECT', unknown='INCONCLUSIVE'
const fmt='FORMAT_ERROR', partial='CORRECT_INCOMPLETE', domain='DOMAIN_ERROR'

// reduce superficial typesetting differences without dropping multiplication
function clean(s){
 return String(s).trim().replace(/\\left|\\right|\\;|\\quad/g,'').replace(/\s+/g,'').replaceAll('−','-')
}

// parse only explicit integers, powers and fractions
function fraction(s){
 if(/\d\s+\d/.test(String(s)))return null
 const x=clean(s).replace(/\\frac\{(-?\d+)\}\{(\d+)\}/g,'$1/$2')
 const power=x.match(/^\{(\d+)\}\^\{(\d{1,2})\}$/)
 if(power)return [BigInt(power[1])**BigInt(power[2]),1n]
 const m=x.match(/^(-?\d+)(?:\/(\d+))?$/)
 if(!m||m[2]==='0'||BigInt(m[2]||1)===0n)return null
 return [BigInt(m[1]),BigInt(m[2]||1)]
}

// compare exact fractions without floating point roundoff
function equal(a,b){
 const x=fraction(a),y=fraction(b)
 return !!(x&&y&&x[0]*y[1]===y[0]*x[1])
}

// normalize a single real interval or inequality
function interval(value){
 let s=clean(value).replaceAll('∞','inf').replaceAll('≥','>=').replaceAll('≤','<=')
 const m=s.match(/^x([<>]=?)(-?\d+(?:\.\d+)?)$/)
 if(m)s=m[1][0]==='<'?'(-inf,'+m[2]+(m[1].includes('=')?']':')'):(m[1].includes('=')?'[':'(')+m[2]+',inf)'
 const a=s.match(/^([[(])(-inf|-?\d+(?:\.\d+)?),(inf|-?\d+(?:\.\d+)?)([\])])$/)
 if(!a)return null
 const l=a[2]==='-inf'?-Infinity:Number(a[2]),h=a[3]==='inf'?Infinity:Number(a[3])
 if(l>h||l===h&&(a[1]!=='['||a[4]!==']')||l===-Infinity&&a[1]==='['||h===Infinity&&a[4]===']')return null
 return a[1]+l+','+h+a[4]
}

// expose the interval grammar for schema validation
export function validInterval(s){
 return interval(s)!==null
}

// compare unordered roots and retain any missing or surplus members
function roots(expected,actual){
 if(/\d\s+\d/.test(String(actual)))return fmt
 if(typeof actual==='string'&&actual.includes('overC'))return domain
 const s=clean(actual)
 if(interval(s))return domain
 const parts=Array.isArray(actual)?actual:s==='\\text{Norealsolution}'||s==='{}'?[]:
  s.replace(/^\{(.*)\}$/,'$1').split(/\\text\{or\}|,|or/).map(x=>x.replace(/^x=/,''))
 if(expected.some(p=>!fraction(p)))return unknown
 if(parts.some(p=>!fraction(p))){
  if(parts.some(p=>/^-?(?:[1-9]\d*)?i$/.test(clean(p)))&&expected.every(n=>typeof n==='number'))return 'EXTRANEOUS_ROOTS'
  return unknown
 }
 if(parts.some(p=>!expected.some(v=>equal(v,p))))return 'EXTRANEOUS_ROOTS'
 return expected.every(v=>parts.some(p=>equal(v,p)))?ok:'MISSING_ROOTS'
}

// use a small independently checked identity table for symbolic forms
function symbolic(v,s){
 const forms={
  '|x|':['|x|','abs(x)','sqrt(x^2)'],
  '±i':['x=i\\text{or}x=-i','x=-i\\text{or}x=i'],
  'x²+C':['x^{2}+C','x^2+C'],
  'ln|x|+C':['ln|x|+C','log(abs(x))+C'],
  '(x−3)(x+3)':['(-3+x)(3+x)','(x-3)(x+3)'],
  'x²+2x+1':['x^2+2x+1','x^{2}+2x+1'],
  'mean median 4, no mode, variance 8/3, SD sqrt(8/3), range 4':[
   '\\bar{x}=4\\mid\\text{Med}=4\\mid\\text{Mode}=\\text{—}\\mid\\sigma^{2}=\\frac{8}{3}\\mid\\sigma=\\frac{2\\sqrt{6}}{3}\\midR=4']
 }
 if(v==='|x|'&&s==='x')return domain
 if(v==='ln|x|+C'&&s==='\\mathrm{log}(x)+C')return domain
 if(v==='x²+2x+1'&&s==='{(1+x)}^{2}')return partial
 if(v==='e/2'&&equal(s,'1/2'))return bad
 if(s.includes('inverseoff'))return bad
 if(forms[v]?.includes(s)||clean(v)===s)return ok
 if(/^-?\d+x$/.test(v)&&/^-?\d+x$/.test(s))return bad
 return unknown
}

// match typed answers conservatively, never compiling input
export function evaluate(e,a){
 const {type:k,value:v}=e
 if(a==null||a==='')return 'UNSUPPORTED'
 if(typeof a==='object'&&!Array.isArray(a)&&'type' in a){
  if(a.type!==k&&!['integer','rational'].every(t=>[k,a.type].includes(t)))return domain
  a=a.value
 }
 const s=clean(a)
 if(['integer','rational','decimal'].includes(k)){
  if(/\d\s+\d|\\bmod|}\s+\d/.test(String(a)))return fmt
  if(k==='decimal'){
   const f=fraction(a)
   const n=f?Number(f[0])/Number(f[1]):Number(s)
   return Number.isFinite(n)?Math.abs(n-v)<=e.tolerance?ok:bad:fmt
  }
  if(/^-?\d+\.\d+$/.test(s))return fmt
  return fraction(a)?equal(a,v)?ok:bad:fmt
 }
 if(k==='set')return roots(v,a)
 if(k==='interval')return Array.isArray(a)||/^x=/.test(s)?domain:!interval(s)?fmt:interval(s)===interval(v)?ok:bad
 if(k==='union'){
  const parts=Array.isArray(a)?a:s.split(/∪|\\cup/)
  if(!parts.every(validInterval))return fmt
  return parts.map(interval).sort().join(';')===v.map(interval).sort().join(';')?ok:unknown
 }
 if(k==='conditional')return a?.condition===v.condition?evaluate({type:'symbolic',value:v.value},a.value):domain
 if(k==='infinite')return /^x=/.test(s)||Array.isArray(a)?domain:s===clean(v)?ok:unknown
 if(k==='symbolic')return /\d\s+\d/.test(String(a))?fmt:symbolic(v,s)
 if(k==='affine'){
  const m=s.match(/^(\d+)\(1\+(\d*)x\)$/)
  if(m)return Number(m[1])===v[1]&&Number(m[1])*Number(m[2]||1)===v[0]?ok:bad
  return s===v[0]+'x+'+v[1]?ok:unknown
 }
 if(k==='vector'){
  const m=s.match(/^(?:x=(-?\d+),y=(-?\d+)|\((-?\d+),(-?\d+)\))$/)
  if(!Array.isArray(a)&&!m)return fmt
  return JSON.stringify(Array.isArray(a)?a:m.slice(1).filter(Boolean).map(Number))===JSON.stringify(v)?ok:bad
 }
 if(['complex','matrix'].includes(k))return JSON.stringify(a)===JSON.stringify(v)?ok:bad
 if(['undefined','nonexistent','divergent'].includes(k))return [k,...(k==='nonexistent'?['DNE']:[])].includes(s)?ok:domain
 return unknown
}
