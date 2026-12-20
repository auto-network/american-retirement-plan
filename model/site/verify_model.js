// Year-by-year check of site/model.js against model.py, across normal and extreme settings.
const fs = require('fs'), {execFileSync} = require('child_process'), M = require('./model.js');
const I = JSON.parse(fs.readFileSync(__dirname + '/inputs.json'));
const CASES = [
  {}, {ret: 0.07}, {rate: 0}, {wealth_per_dollar: 0, rate: 0}, {wealth_per_dollar: 5, rate: 0.124}, {ret: 0.04, infl: 0.04},
  {ret: 0.04, infl: 0.05}, {infl: 0.05}, {growth: 0}, {growth: 0.03}, {cap: 100000}, {cap: 400000}, {takeup: 0.5}, {takeup: 0}, {rate_below: 0.02}, {rate: 0.08, rate_below: 0.01, wealth_per_dollar: 30}, {payable: false},
];
const budget = {budget:true, rate_below:0.032, rate:0.064, wealth_per_dollar:15};
CASES.push({seed_launch:false},{seed_launch:false,ret:.07},{seed_launch:false,rate_below:.01,rate:.062},{...budget,budget:false},{...budget,retirement_age:67,rate_below:.01,rate:.062},budget, {...budget,retirement_age:67}, {...budget,rate_below:0.01,rate:0.062}, {...budget,rate_below:0.034},
  {...budget,rate_below:0.124}, {...budget,rate:0}, {...budget,takeup:0.5},
  {...budget,ret:0.07}, {...budget,ret:0.12}, {...budget,wealth_per_dollar:0}, {...budget,takeup:0});
const pyScript = [
  'import json, sys',
  "sys.path.insert(0, '.')",
  'import model',
  'cases = json.loads(sys.argv[1])',
  'out = []',
  'for c in cases:',
  '    r = model.run(c); t = r["transition"]',
  '    out.append(dict(benefits=t["benefits"], cost=t["cost"], deposits=[a["contributions"] for a in r["accounts"]], collect=t["collect"], collect_below=t["collect_below"], collect_above=t["collect_above"], final_fraction=t["final_fraction"], debt=t["debt"], sunset=t["sunset"], cleared=t["cleared"],',
  '        peak=t["peak_nominal"], peak_year=t["peak_year"], balance=[a["balance"] for a in r["accounts"]], withdrawals=[a["withdrawals"] for a in r["accounts"]],',
  '        group_cost=[[row[g]["benefits"] for g in r["groups"]] for row in r["population"]], people=[[row[g]["people"] for g in r["groups"]] for row in r["population"]], stakes=r["stakes"]))',
  'print(json.dumps(out))',
].join('\n');
const py = JSON.parse(execFileSync('python3', ['-c', pyScript, JSON.stringify(CASES)], {cwd: __dirname + '/..', maxBuffer: 1 << 28}).toString());
let worst = 0, fails = 0, checks = 0;
const rel = (a, b) => Math.abs(a - b) / Math.max(1, Math.abs(b));
CASES.forEach((c, k) => {
  const j = M.run(I, c), t = j.transition, p = py[k];
  if (Object.values(j.stakes).some(v => !Number.isFinite(v))) { console.log('FAIL non-finite stakes', JSON.stringify(c)); fails++; }
  const arrs = [['deposits', j.accounts.map(a => a.contributions), p.deposits], ['benefits', t.benefits, p.benefits], ['cost', t.cost, p.cost], ['collect', t.collect, p.collect], ['collect_below', t.collect_below, p.collect_below], ['collect_above', t.collect_above, p.collect_above], ['final_fraction',[t.final_fraction],[p.final_fraction]], ['debt', t.debt, p.debt],
    ['balance', j.accounts.map(a => a.balance), p.balance], ['withdrawals', j.accounts.map(a => a.withdrawals), p.withdrawals],
    ['group_cost', j.population.map(r => j.groups.map(g => r[g].benefits)).flat(), p.group_cost.flat()],
    ['people', j.population.map(r => j.groups.map(g => r[g].people)).flat(), p.people.flat()]];
  let caseWorst = 0;
  for (const [n, a, b] of arrs) for (let i = 0; i < b.length; i++) {
    const e = rel(a[i], b[i]); caseWorst = Math.max(caseWorst, e); checks++;
    if (!Number.isFinite(e) || e > 1e-6) { fails++; if (fails < 8) console.log('FAIL', JSON.stringify(c), n, i, a[i], b[i]); }
  }
  for (const key of Object.keys(p.stakes)) {
    const e = rel(j.stakes[key], p.stakes[key]); checks++; caseWorst = Math.max(caseWorst, e);
    if (!Number.isFinite(e) || e > 1e-6) { fails++; console.log('FAIL', JSON.stringify(c), 'stakes', key, j.stakes[key], p.stakes[key]); }
  }
  for (const key of ['sunset', 'cleared', 'peak_year']) {
    checks++;
    if (t[key] !== p[key]) { fails++; console.log('FAIL', JSON.stringify(c), key, t[key], p[key]); }
  }
  worst = Math.max(worst, caseWorst);
  console.log((caseWorst > 1e-6 ? '!! ' : 'ok ') + JSON.stringify(c).padEnd(30) + ' rate ends ' + String(t.sunset).padEnd(5) +
    ' peak $' + (t.peak_nominal / 1000).toFixed(1) + 'T  savings 2100 $' + (j.stakes.savings / 1000).toFixed(2) + ' trillion  worst ' + caseWorst.toExponential(1));
});
// Independent acceptance values. Equal ports alone would also agree on an incorrect rule.
const assert = require('node:assert/strict');
// Retain the independently checked 10% scenarios.
const timing = [
  [65,.032,.064,2044,9.341], [65,.01,.062,2060,8.749],
  [67,.032,.064,2043,9.074], [67,.01,.062,2059,8.498]
];
for (const [retirement_age,rate_below,rate,year,cost] of timing) {
  const run = M.run(I,{ret:.10,retirement_age,rate_below,rate});
  const t = run.transition;
  assert.equal(t.sunset,year);
  const k=year-2027;
  assert(t.final_fraction>0 && t.final_fraction<1);
  assert(t.collect.slice(k+1).every(x=>x===0));
  if(retirement_age===65 && rate===.064)
    assert.equal(+t.final_fraction.toFixed(6),.030500);
  // Reconstruct every payment from actual revenue and annual interest.
  let cash=0;
  for(let i=0;i<t.cost.length;i++){
    cash=cash*(1+I.base[i][6])+t.collect[i]-t.cost[i];
    assert(Math.abs(cash+t.debt[i])<1e-8);
    if(i>=k)assert(cash>=-1e-8);
  }
  assert(Math.abs(cash)<1e-8 && t.end_nominal===0);
  // Discount each payment to 2027, the first payment year.
  let discount=1;
  const total=t.cost.reduce((sum,c,i)=>{
    if(i)discount/=1+I.base[i][6];
    return sum+c*discount*run.N(2027)/1000;
  },0);
  assert.equal(+total.toFixed(3),cost);
  if(retirement_age===65 && rate_below===.032) {
    assert.equal(Math.round(M.run(I,{ret:.10,retirement_age,rate_below,rate},'historical').stakes.savings/1000),2360);  // launch grant spread by age (life table scaled to the under-65 and 65+ populations)
    assert.equal(+(t.peak_nominal/1000).toFixed(2),.25);
  }
}
// Check the wealth rule in dollars, independently of both implementations.
// One earnings group, one claim age, no spread in household assets.
// 60% of recipients split assets with a spouse, 40% count the full amount.
for (const wealth of [0, 100000, 100015, 300000, 1000000]) {
  const inputs = {...I, groups:[[1,50000,0]], claim_mix:{67:1}, recipient_ages:[[100,1]],
    defaults:{...I.defaults, wealth_median:wealth, wealth_sigma:0}};
  const run = M.run(inputs,{budget:false});
  const ben = run.personal.pia(50000) * I.adj[67];
  for (let t=0;t<=35;t++) {
    const b=run.baseline[t], paid=ben*b.paid_by_tax/b.promised;
    const support=.6*Math.max(0,paid-wealth/30)+.4*Math.max(0,paid-wealth/15);
    const expected=b.promised*support/ben;
    assert.ok(Math.abs(run.transition.benefits[t]-expected)<1e-8);
    const pop=run.population[t];
    const groups=run.groups.map(g=>pop[g]);
    assert.ok(Math.abs(groups.reduce((a,g)=>a+g.benefits,0)-expected)<1e-8);
    const fraction=.6*(paid>wealth/30)+.4*(paid>wealth/15);
    const people=b.real*1000/(I.defaults.avg_benefit_2026*I.base[t][7]);
    assert.ok(Math.abs(groups.reduce((a,g)=>a+g.people,0)-people*fraction)<1e-8);
  }
}
console.log('180 annual wealth cases passed for payments, group totals and recipients.');
// In 2028 a first-time retiree has one year of deposits. Vary only the seed
// to check that an extra dollar of capacity reduces support by a full dollar.
{
  const data = {...I, groups:[[1,50000,0]], claim_mix:{67:1}, recipient_ages:[[65,1]],
    defaults:{...I.defaults, wealth_median:100000, wealth_sigma:0}};
  const growth = (1+I.defaults.ret)/(1+I.defaults.infl);
  const factor = Array.from({length:21},(_,i)=>growth**(-i-.5)).reduce((a,b)=>a+b);
  const runs = [false,true].map(seed_launch=>M.run(data,{takeup:0,seed_launch,budget:false}));
  const scheduled = runs[0].personal.pia(50000)*I.adj[67];
  const b = runs[0].baseline[1];
  const funded = scheduled*b.paid_by_tax/b.promised;
  const support = runs.map(r=>r.transition.benefits[1]*scheduled/b.promised);
  const capacity = 520*Math.sqrt(growth)/factor;
  assert.ok(Math.abs(support[0]-(funded-capacity-(.6*50000+.4*100000)/15))<1e-8);
  assert.ok(Math.abs(support[0]-support[1]-1000*growth/(1+I.defaults.infl)/factor)<1e-8);
  assert.equal(runs[0].transition.benefits[0],runs[1].transition.benefits[0]);
}
// Verify the grant in payment-year dollars, including later births.
for(const seed_launch of [true,false])for(const infl of [0,.025,.05]){
  const run=M.run(I,{infl,seed_launch});
  run.transition.bonuses.forEach((cost,i)=>{
    const people=i===0&&seed_launch?I.defaults.pop_all:I.defaults.births;
    const deposit=1000*(1+infl)**i;
    assert.ok(Math.abs(cost*1e9*run.N(run.years[i])/people-deposit)<1e-8);
  });
}
// Isolate a single recipient age. New 62-year-olds after launch are ineligible.
for(const [age,eligibleYears] of [[62,1],[64,3],[65,74]]){
  const run=M.run({...I,recipient_ages:[[age,1]]},{budget:false,wealth_per_dollar:0});
  run.population.slice(0,4).forEach((row,i)=>{
    for(const key of ['people','benefits'])
      assert.equal(run.groups.some(g=>row[g][key]>0),i<eligibleYears);
    assert.equal(run.transition.benefits[i]>0,i<eligibleYears);
  });
}
console.log('Four rate and retirement-age benchmarks and three eligibility boundaries passed.');
console.log(checks + ' checks across ' + CASES.length + ' settings; ' + fails + ' failures; worst ' + worst.toExponential(1));
process.exit(fails ? 1 : 0);
