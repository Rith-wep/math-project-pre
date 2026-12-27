// evaluate the independent formulas for the declared grid
function reference(name,x){
 switch(name){
  case 'square':return x*x
  case 'horizontal':return 3
  case 'sin':return Math.sin(x)
  case 'cos':return Math.cos(x)
  case 'power':return 2**x
  case 'log':return Math.log(x)
  case 'sqrt':return Math.sqrt(x)
  case 'abs':case 'piecewise':return Math.abs(x)
  case 'line':return x/2+1
  case 'roots':return x*x-4
  case 'reciprocal':return 1/x
  case 'shiftpole':return 1/(x-.5)
  case 'vertex':return (x-.5)**2
  case 'tan':return Math.tan(x)
  case 'degrees':return .5
  default:return NaN
 }
}

// compare geometry independently of chart appearance
export function graph(name,points){
 if(!points.length)return 'UNSUPPORTED'
 if(points.some(p=>!Number.isFinite(p.x)||!Number.isFinite(p.y)))return 'FORMAT_ERROR'
 const has=(x,y)=>points.some(p=>p.x===x&&Math.abs(p.y-y)<.000501)
 if(name==='vertical'||name==='twovertical'){
  const xs=name==='vertical'?[2]:[-2,2]
  return points.every(p=>xs.includes(p.x))&&xs.every(x=>new Set(points.filter(p=>p.x===x).map(p=>p.y)).size>=2)?'PASS':'RESIDUAL'
 }
 if(name==='circle')return points.every(({x,y})=>Math.abs(x*x+y*y-25)<.01)&&[5,-5].every(v=>has(v,0)&&has(0,v))?'PASS':'RELATION_ERROR'
 if(name==='intersection')return has(0,0)&&points.every(({x,y})=>Math.abs(x)===Math.abs(y))&&[-1,1].every(x=>has(x,1)&&has(x,-1))?'PASS':'INTERSECTION_ERROR'
 if(points.some(({x,y})=>!Number.isFinite(reference(name,x))||Math.abs(reference(name,x)-y)>.000501))return 'DOMAIN_ERROR'
 for(let x=-10;x<=10;x++)if(Number.isFinite(reference(name,x))&&!has(x,reference(name,x)))return 'MISSING_SAMPLE'
 const poles={reciprocal:[0],shiftpole:[.5],tan:[-2.5,-1.5,-.5,.5,1.5,2.5].map(k=>k*Math.PI)}
 for(const pole of poles[name]||[]){
  if(points.some((p,i)=>i&&points[i-1].x<pole&&p.x>pole&&points[i-1].segment===p.segment))return 'POLE_BRIDGED'
 }
 if(name==='vertex'&&!has(.5,0))return 'VERTEX_MISSED'
 if(name==='roots'&&(!has(2,0)||!has(-2,0)))return 'MISSING_ROOTS'
 return 'PASS'
}
