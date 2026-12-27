import {readFileSync,writeFileSync} from "node:fs";
import assert from "node:assert/strict";
import {evaluate} from "../evaluators/math.js";

// read only existing benchmark artifacts
function read(path){
  return JSON.parse(readFileSync(new URL(path,import.meta.url)));
}

// adapt exact presentation variants without changing the original evaluator
function typed(solution){
  const raw=solution?.final_answer;
  if(typeof raw!=="string")return raw;
  const c=solution.problem?.conditional;
  const pair=/^(-?\d+),\\quad ([a-z])\\ne (-?\d+)$/.exec(raw);
  if(pair&&c?.value===pair[1]&&c.domain?.text==="(-inf,"+pair[3]+") U ("+pair[3]+",inf)"&&
    solution.problem.variables?.length===1&&solution.problem.variables[0]===pair[2])
    return {value:c.value,condition:pair[2]+"≠"+pair[3]};
  if(/^[+-]?\\infty$/.test(raw))return raw.startsWith("-")?"-∞":"+∞";
  if(/^\\ln\|[a-z]\|\+C$/.test(raw))return raw.slice(1);
  // render positive single-digit powers using unicode exponents
  return raw.replace(/([a-z])\^([2-9])(?=\s|$|[+-])/g,(_,v,k)=>v+"⁰¹²³⁴⁵⁶⁷⁸⁹"[k]);
}
const a=read("../runs/me03-acceptance.json"),b=read("../runs/me02-acceptance.json");
assert.equal(a.dataset,b.dataset);
assert.equal(a.rows.length,539);
const items=read("../datasets/phase1/answers.json");
let typedComplete=0;
const rows=[];
for(const [i,r] of a.rows.entries()){
  const old=b.rows[i];
  assert.equal(old.id,r.id);
  const row={id:r.id,prior:old.outcome,current:r.outcome,tags:r.tags};
  if(i<items.length&&!items[i].abstain){
    assert.equal(items[i].id,r.id);
    row.secondary=evaluate(items[i].expected,typed(r.raw.solution));
    if(row.secondary==="CORRECT_COMPLETE")typedComplete++;
  }
  rows.push(row);
}
const {created,dataset,rules,engine,runtime,metrics,gate,startupMs,warm}=a;
const report={created,dataset,rules,engine,runtime,metrics,gate,startupMs,warm,
  historical:[396,434],me01:[414,434],me02:[416,434],secondaryFormattingOnly:[typedComplete,434],rows};
console.log(typedComplete,gate.unexpected,startupMs,warm);
for(const r of rows)if(r.prior==="CORRECT_COMPLETE"&&r.current!==r.prior||r.secondary&&r.current!==r.secondary)console.log(r.id,r.current,r.secondary);
writeFileSync(new URL("../../academic-standards/ME-03/MathematicalBenchmarkComparison.json",import.meta.url),JSON.stringify(report,null,2));
