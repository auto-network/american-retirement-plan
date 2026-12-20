// Run with the directory produced by multipliers.py.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const I=require('./inputs.json'),m=require('./model.js');
const rows=name=>fs.readFileSync(path.join(process.argv[2],name+'.csv'),'utf8').trim().split(/\r?\n/).slice(1).map(l=>l.split(','));
const series=rows('yearly'),summary=rows('multipliers');
let checks=0;
function check(a,b){assert(Math.abs(a-b)<1e-7,a+' vs '+b);checks++;}
assert.equal(summary.length,12);
const settings={heir_ages:JSON.parse(fs.readFileSync(path.join(process.argv[2],'heir_ages.json'),'utf8'))};
const def=m.compare(I,settings);
for(const [base,n,...values] of summary){
 const k=m.compare(I,settings,2027,2028,({target,support})=>base==='benchmark'?n*target-support:n*(target-support));
 const a=k.first,b=k.second;
 for(const key of ['first','second'])assert.deepEqual(k[key].transition,def[key].transition);
 const price=1+I.defaults.infl;
 let div=1,ex=0,ey=0,missing=0,payGap=0,net=0,older=0,younger=0;
 const annual=series.filter(v=>v[0]===base&&v[1]===n);
 assert.equal(annual.length,74);
 for(const [i,z] of annual.entries()){
  const x=a.accounts[i],y=b.accounts[i-1]||{support:x.target,transferred:0,balance:0,withdrawals:0,above_target:0,unmet:0};
  const inc=x.support+x.withdrawals-y.support-y.withdrawals;
  const cols=[x.balance,y.balance,x.transferred,y.transferred,x.withdrawals,y.withdrawals,x.support,y.support,
     x.above_target,y.above_target,x.unmet,y.unmet,x.target,inc,x.balance-y.balance,x.retirement_gap,y.retirement_gap??0,x.before_retirement,y.before_retirement??0];
  check(x.year,+z[2]);cols.forEach((v,j)=>check(v*price/1000,+z[j+3]));
  if(i)div*=1+I.base[i][6];
  const weight=price/div/1000;
  ex+=x.above_target*weight;ey+=y.above_target*weight;missing+=x.unmet*weight;
  older+=x.retirement_gap*weight;younger+=x.before_retirement*weight;
  payGap+=inc*weight;net+=(x.withdrawals+x.support-x.target)*weight;
 }
 const x=a.accounts.at(-1),y=b.accounts.at(-1),end=a.N(2100)/1000;
 const vals=[a.stakes.savings/1000,b.stakes.savings/1000,(x.balance-y.balance)*end,
   (x.balance-y.balance)*price/1000,ex,ey,ex-ey,payGap,net,missing,
   k.change[0].income*price/1000,older,younger];
 assert.equal(values.length,vals.length);
 vals.forEach((v,i)=>check(v,+values[i]));
}
console.log(checks,'cross-checks passed. All public ledgers unchanged.');
