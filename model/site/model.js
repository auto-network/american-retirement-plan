/* American Retirement Plan model. Python reference: model.py. */
(function (root) {
  'use strict';
  const sum = a => a.reduce((p, v) => p + v, 0);
  const MARRIED_SHARE = 0.6, NQ = 100, EARN_START = 18;

  // The same 100 normal quantiles as model.py. Approximating them here
  // shifted the final debt in the 2028 comparison beyond the test tolerance.
  // Generated with NormalDist().inv_cdf((i + 0.5) / 100) for i in range(100).
  const wealthQuantiles = [
    -2.5758293035489, -2.17009037758456, -1.9599639845400538, -1.8119106729525978, -1.6953977102721358,
    -1.5981931399228173, -1.5141018876192833, -1.4395314709384557, -1.3722038089987258, -1.310579112168129,
    -1.2535654384704509, -1.200358858030859, -1.1503493803760079, -1.1030625561995975, -1.058121617684777,
    -1.015222033217028, -0.974113877059309, -0.9345892910734802, -0.8964733640019162, -0.8596173642419114,
    -0.8238936303385576, -0.7891916526582223, -0.7554150263604693, -0.7224790519280627, -0.690308823933034,
    -0.6588376927361879, -0.6280060144375696, -0.5977601260424784, -0.5680514983389829, -0.5388360302784503,
    -0.5100734569685947, -0.4817268495847302, -0.4537621901698793, -0.4261480078412781, -0.39885506564233686,
    -0.3718560893850747, -0.34512553147047226, -0.31863936396437514, -0.2923748962268042, -0.26631061320409494,
    -0.24042603114230793, -0.21470156800174453, -0.1891184262727925, -0.16365848623314122, -0.1383042079614045,
    -0.11303854064456507, -0.08784483789587168, -0.06270677794321383, -0.037608287661255936, -0.012533469508069278,
    0.012533469508069278, 0.037608287661255936, 0.06270677794321383, 0.08784483789587182, 0.11303854064456521,
    0.13830420796140463, 0.16365848623314108, 0.18911842627279238, 0.2147015680017444, 0.24042603114230793,
    0.26631061320409494, 0.2923748962268042, 0.31863936396437514, 0.34512553147047226, 0.3718560893850747,
    0.39885506564233686, 0.42614800784127826, 0.4537621901698796, 0.48172684958473033, 0.5100734569685945,
    0.5388360302784502, 0.5680514983389827, 0.5977601260424784, 0.6280060144375696, 0.6588376927361879,
    0.690308823933034, 0.7224790519280627, 0.7554150263604693, 0.7891916526582223, 0.8238936303385576,
    0.8596173642419117, 0.8964733640019159, 0.9345892910734798, 0.974113877059309, 1.015222033217028,
    1.058121617684777, 1.1030625561995975, 1.1503493803760079, 1.200358858030859, 1.2535654384704509,
    1.310579112168129, 1.3722038089987263, 1.439531470938456, 1.514101887619284, 1.5981931399228169,
    1.6953977102721358, 1.8119106729525971, 1.9599639845400536, 2.17009037758456, 2.5758293035489,
  ];
  const annuity = (r, n) => Math.abs(r) < 1e-9 ? n : (1 - Math.pow(1 + r, -n)) / r * Math.pow(1 + r, 0.5);

  function replaceIncome({target, support}) { return Math.max(0, target - support); }

  function withFloor(fraction) {
    return group => Math.max(replaceIncome(group), fraction*group.available);
  }

  function spendingRule(name, R, retire, launch) {
    if (name==='gain') return withFloor(R/(1+R));
    if (name==='replace') return replaceIncome;
    if (/^floor[1-4]$/.test(name)) return withFloor(+name.slice(-1)/100);
    if (/^x(1\.5|[2-5])$/.test(name)) return ({target,support})=>Math.max(0,+name.slice(1)*target-support);
    if (name==='term') return ({available,age,year})=>{
      const left=Math.max(1,21-Math.min(age-retire,year-launch));
      return available/(Math.sqrt(1+R)*annuity(R,left));
    };
    throw Error('Unknown spending rule');
  }

  // Share of the launch population at each age: the year's births at age 0, then
  // life-table survivors from equal male and female starting populations, scaled
  // to the rest of the population under 65 and to the population 65 and older.
  function launchShares(table, under, total, births, boundary=65) {
    let male=1, female=1;
    const alive=table.map(([qm,qf])=>{const a=male+female; male*=1-qm; female*=1-qf; return a;});
    const young=alive.slice(1,boundary).reduce((x,y)=>x+y,0), old=alive.slice(boundary).reduce((x,y)=>x+y,0);
    return alive.map((a,age)=>(age===0?births:a*(age<boundary?(under-births)/young:(total-under)/old))/total);
  }

  function mortality(table) {
    let male=1, female=1;
    const rates=table.map(([qm,qf])=>{
      const rate=(male*qm+female*qf)/(male+female);
      male*=1-qm;
      female*=1-qf;
      return rate;
    });
    rates[rates.length-1]=1;
    return rates;
  }

  function run(I, settings, withdrawal = null) {
    // The final tax changes deposits, which affect later support.
    const launch = settings?.launch ?? I.base[0][0];
    if (!I.base.some(r => r[0] === launch)) throw Error('Launch outside the projection');
    let last = launch - 1, fraction = 1;
    while (true) {
      const out = project(I, settings, last, fraction, withdrawal);
      if (out.accounts) return out;
      last = out.sunset;
      fraction = out.final_fraction;
    }
  }

  function project(I, settings, last, fraction, withdrawal) {
    const D = I.defaults;
    const s = Object.assign({spending:"gain",ret: D.ret, infl: D.infl, growth: D.growth, cap: D.cap, seed_launch: D.seed_launch, wealth_per_dollar: D.wealth_per_dollar, rate: D.rate, rate_below: D.rate_below, budget: D.budget, takeup: 1, payable: true}, settings || {});
    const ACCOUNT_AGE = s.retirement_age ?? D.retirement_age;
    const R = (1 + s.ret) / (1 + s.infl) - 1, G = 1 + s.growth;
    const SS_CAP = D.cap, CAP = s.cap, B1 = D.B1 * D.awi_lag, B2 = D.B2 * D.awi_lag;
    const pia = w => { const a = Math.min(w, SS_CAP) / 12; return 12 * (0.9 * Math.min(a, B1) + 0.32 * Math.max(0, Math.min(a, B2) - B1) + 0.15 * Math.max(0, a - B2)); };
    const benefitAtClaim = (w, age) => pia(w) * Math.pow(G, Math.max(0, 60 - age));

    const years = I.base.map(r => r[0]).filter(y => y >= (s.launch ?? 2027));
    const gs = y => Math.pow(G / (1 + D.growth), y - 2026);
    const base = {};
    I.base.forEach(r => { const k = gs(r[0]); base[r[0]] = {oasdi: r[1] * k, oasi: r[2] * k, income: r[3] * k, payroll: r[4] * k, gdp: r[5] * k, ry: r[6], wage: r[7] * k}; });
    const N = y => Math.pow(1 + s.infl, y - 2026);

    const baseline = years.map(y => {
      const b = base[y], back = (b.income - b.payroll) * b.oasi / b.oasdi, real = b.oasi - back, tax = b.payroll * 10.6 / 12.4;
      return {year: y, promised: b.oasi, taxed_back: back, real, payroll_tax: tax, paid_by_tax: Math.min(tax, real), shortfall: Math.max(0, real - tax)};
    });
    const targets = baseline.map(r => s.payable ? r.paid_by_tax : r.real);

    const costRate = Object.fromEntries(I.cost_rate), gain = Object.fromEntries(I.uncapped.map(r => [r[0], r[1]]));
    const tot23 = sum(I.wages2023.map(r => r.aggregate));
    const taxableShare = c23 => sum(I.wages2023.map(r => r.workers * Math.min(r.average, c23))) / tot23;
    const capRatio = taxableShare(I.cap2023 * CAP / D.cap) / taxableShare(I.cap2023);
    const taxable = {}, above = {};
    years.forEach(y => { const p = base[y].oasdi / (costRate[y] / 100), a = p * gain[y] / 100 / 0.124; taxable[y] = p * capRatio; above[y] = a + p - taxable[y]; });

    const EARN = I.earn_by_age, EARN_TOTAL = sum(EARN);
    const cohortPay = sum(I.groups.map(g => g[0] * Math.min(g[1], CAP)));
    const K = EARN.map(e => e / EARN_TOTAL * taxable[years[0]] * 1e9 / cohortPay);
    const mixMap = new Map();
    Object.entries(I.claim_mix).forEach(([c, p]) => { const k = Math.max(+c, ACCOUNT_AGE); mixMap.set(k, (mixMap.get(k) || 0) + p); });
    const mix = [...mixMap.entries()];
    const ADJ = I.adj, AFd = annuity(R, D.withdrawal_end_age - ACCOUNT_AGE);

    const savingsRate = year => 0.106 - (s.budget ? s.rate_below * (year === last ? fraction : Number(year < last)) : 0);
    const seed = 1000 / N(2027);
    function ownAt(earn, launch, full) {
      const first = years[0] + Math.max(0, -launch), start = Math.max(launch, 0);
      let bal = s.seed_launch || launch <= 0 ? seed : 0;
      for (let t = 0, a = start; a < ACCOUNT_AGE; t++, a++) {
        const pay = (full && a >= EARN_START) ? savingsRate(first + t) * Math.min(earn, CAP) * Math.pow(G, t) * K[a] : 0;
        const dep = Math.max(520, pay);
        bal = bal * (1 + R) + dep * Math.pow(1 + R, 0.5);
      }
      return bal;
    }

    const hh = wealthQuantiles.map(z => D.wealth_median * Math.exp(D.wealth_sigma * z));
    const persons = hh.map(w => [w / 2, MARRIED_SHARE / NQ]).concat(hh.map(w => [w, (1 - MARRIED_SHARE) / NQ]));

    // The funding share changes each year. Cumulative weights and wealth
    // give the sum of payments below any cutoff in a single lookup.
    persons.sort((a,b) => a[0]-b[0]);
    const mass = [0], assets = [0], ratio = s.wealth_per_dollar;
    for (const [wealth, weight] of persons) {
      mass.push(mass.at(-1) + weight);
      assets.push(assets.at(-1) + wealth * weight);
    }
    const branches = [[true, s.takeup], [false, 1-s.takeup]].filter(([,p]) => p);
    const cohorts = new Map();
    function cohort(age) {
      if (cohorts.has(age)) return cohorts.get(age);
      const rows = [];
      for (const [count, earn] of I.groups) {
        const scheduled = pia(earn);
        for (const [full,pb] of branches) {
          // Put benefits and withdrawal capacity on the same wage basis as wealth.
          const capacity = age >= ACCOUNT_AGE ? 0 :
            ownAt(earn,age,full) / AFd / G ** Math.max(0,60-Math.max(0,age));
          rows.push(mix.map(([c,p]) => {
            const ben = scheduled * ADJ[c];
            return [count*p*pb, ben, capacity];
          }));
        }
      }
      cohorts.set(age,rows);
      return rows;
    }
    function cells(age, coverage) {
      let num = 0, den = 0, ppl = 0, pden = 0;
      const shares = [];
      for (const claims of cohort(age)) {
        let target = 0, support = 0;
        for (const [count, ben, capacity] of claims) {
          const payable = Math.max(0, ben * coverage - capacity);
          target += count * ben * coverage;
          pden += count;
          if (payable <= 0) continue;
          if (ratio) {
            let n = 0, hi = persons.length;
            while (n < hi) {
              const mid = (n + hi) >>> 1;
              if (persons[mid][0] < payable * ratio) n = mid + 1;
              else hi = mid;
            }
            // Sum max(0, payable - wealth / ratio) over eligible people.
            support += count * Math.max(0, payable * mass[n] - assets[n] / ratio);
            ppl += count * mass[n];
          } else {
            support += count * payable;
            ppl += count;
          }
        }
        shares.push([target,support]);
        num += support;
        den += target;
      }
      return [num/den, ppl/pden, shares.map(([x,z]) => [x/den,z/den])];
    }

    const eligible = (age, t) => age >= ACCOUNT_AGE || age - t >= 62;
    const C = [];
    const benefits = baseline.map((row,t) => {
      const coverage = targets[t] / row.promised;
      const retired = cells(ACCOUNT_AGE,coverage), byAge = {};
      let share = 0;
      for (const [age,w] of I.recipient_ages) {
        if (!eligible(age,t)) continue;
        byAge[age] = age < ACCOUNT_AGE || age-t >= ACCOUNT_AGE ? retired : cells(age-t,coverage);
        share += w * byAge[age][0];
      }
      C.push(byAge);
      return targets[t] * share;
    });
    const initial = s.seed_launch ? D.pop_all : D.births;
    const bonuses = years.map((y, t) => seed * (t === 0 ? initial : D.births) / 1e9);
    const cost = benefits.map((b, i) => b + bonuses[i]);

    const pvAfter = new Array(years.length).fill(0);
    let acc = 0;
    for (let i = years.length - 1; i >= 0; i--) { pvAfter[i] = acc; acc = (acc + cost[i]) / (1 + base[years[i]].ry); }
    let debt = 0, sunset = null, cleared = null; const collect = [], path = [], collectAbove = [], collectBelow = [];
    let finalFraction = 1;
    years.forEach((y, i) => {
      let ra = 0, rb = 0;
      debt = debt * (1 + base[y].ry) + cost[i];
      if (sunset === null) {
        ra = s.rate * above[y]; rb = s.rate_below * taxable[y];
        const needed = debt + pvAfter[i];
        if (ra + rb > 0 && needed <= ra + rb) {
          sunset = y;
          finalFraction = Math.max(0, needed / (ra + rb));
          ra *= finalFraction; rb *= finalFraction;
        }
        debt -= ra + rb;
      }
      if (sunset !== null && y === years.at(-1) && Math.abs(debt) < 1e-9) debt = 0;
      collect.push(ra + rb); collectAbove.push(ra); collectBelow.push(rb); path.push(debt);
      if (cleared === null && debt <= 0 && i > 0) cleared = y;
    });
    if (s.budget && s.rate_below && (last !== (sunset || years.at(-1)) || Math.abs(fraction-finalFraction)>1e-13))
      return {sunset:sunset || years.at(-1), final_fraction:finalFraction};
    const nominalPath = path.map((d, i) => d * N(years[i]));
    let pi = 0; nominalPath.forEach((v, i) => { if (v > nominalPath[pi]) pi = i; });
    const transition = {benefits, bonuses, cost, collect, collect_above: collectAbove, collect_below: collectBelow, debt: path, sunset, final_fraction:finalFraction, cleared,
      peak_nominal: Math.max(0, nominalPath[pi]), peak_year: years[pi], end_nominal: nominalPath[nominalPath.length - 1], nominal_path: nominalPath};

    const nonwork = D.pop_u65 - D.workers_u65 * s.takeup;
    // Spending cannot change support, the collection window or the saving budget.
    const rule = withdrawal!=='historical'
      ? withdrawal || spendingRule(s.spending,R,ACCOUNT_AGE,years[0]) : null;
    const bal = {}, payout = {}, accounts = [];
    const weights = Object.fromEntries(I.recipient_ages);
    const launchShare=launchShares(I.mortality_2023, D.pop_u65, D.pop_all, D.births);
    const death = rule ? mortality(I.mortality_2023) : null;
    const heads = sum(I.groups.map(r => r[0]));
    const bands = rule ? I.groups.flatMap(([n,earn]) => branches.map(([full,p]) =>
      [earn,full,n*p/heads,full ? n*Math.min(earn,CAP)/cohortPay : 0])) : [[null,null,1,1]];
    const half = Math.sqrt(1+R);
    const heirs = rule ? (s.heir_ages ?? I.heir_ages) : [];
    if (rule && heirs!=null && (!heirs.length || heirs.some(([age,w]) =>
        !Number.isInteger(age) || age<0 || age>=death.length-1 || !Number.isFinite(w) || w<0)
        || Math.abs(sum(heirs.map(x=>x[1]))-1)>1e-12))
      throw Error('Supply living heir ages and dollar shares summing to one');
    const adultWeight = sum(EARN.slice(EARN_START, ACCOUNT_AGE)) / EARN_TOTAL;
    years.forEach((y,t) => {
      const workerPool = Math.max(savingsRate(y)*taxable[y],y<=last ? 520*D.workers_u65/1e9/adultWeight : 0);
      const target = targets[t];
      let contrib=0, withdraw=0, excess=0, short=0;
      const transfers=bands.map(()=>0);
      for (let a0=-t; a0<120; a0++) {
        const age=a0+t;
        if (rule && age>=death.length) continue;
        let common=t===0 && s.seed_launch ? bonuses[t]*launchShare[age] : (age===0 ? bonuses[t] : 0);
        let wages=0;
        if (age<ACCOUNT_AGE) {
          common+=520*nonwork/ACCOUNT_AGE/1e9;
          if (age>=EARN_START) wages=s.takeup*workerPool*EARN[age]/EARN_TOTAL;
        }
        contrib+=common+wages;
        const balances=bal[a0] ??= bands.map(() => 0);
        for (let j=0;j<bands.length;j++) {
          const [earn,full,people,pay]=bands[j];
          const deposit=common*people+wages*pay;
          let closing;
          if (age<ACCOUNT_AGE) {
            closing=balances[j]*(1+R)+deposit;
          } else {
            const opening=balances[j]+deposit, mid=opening*half;
            let amount;
            if (!rule) {
              payout[a0] ??= opening/AFd;
              amount=Math.min(mid,payout[a0]);
            } else {
              const [share,kept]=C[t][age]?.[2][j] ?? [0,0], need=target*(weights[age] || 0);
              const gap=Math.max(0,need*(share-kept));
              const requested=Math.max(0,rule({year:y,age,earnings:earn,full,target:need*share,support:need*kept,available:mid}));
              amount=Math.min(mid,requested);
              short+=Math.max(0,gap-amount);
              excess+=Math.max(0,amount-gap);
            }
            closing=(mid-amount)*half;
            withdraw+=amount;
          }
          const transfer=rule ? closing*death[age] : 0;
          transfers[j]+=transfer;
          balances[j]=closing-transfer;
          // Younger recipients have already passed the mortality step this year.
          if (rule && heirs==null) bal[Math.max(0,age-30)-t][j]+=transfer;
        }
      }
      // Credit living recipients after all year-end deaths, within each band.
      for (const [age,fraction] of heirs || []) {
        const recipients=bal[age-t];
        transfers.forEach((amount,j)=>{recipients[j]+=fraction*amount;});
      }
      const row={year:y,contributions:contrib,withdrawals:withdraw,balance:sum(Object.values(bal).map(sum))};
      if (rule) {
        let early=0;
        for (const [x,w] of I.recipient_ages) {
          if (x<ACCOUNT_AGE) early+=w*(eligible(x,t)?1-C[t][x][0]:1);
        }
        early*=target;
        Object.assign(row,{target,support:benefits[t],unmet:early+short,
          before_retirement:early,retirement_gap:short,above_target:excess,
          transferred:sum(transfers)});
      }
      accounts.push(row);
    });

    const groupsDef = [['Retired, 80+', 80, 200], [`Retired, ${ACCOUNT_AGE}–79`, ACCOUNT_AGE, 79], [`Age 55–${ACCOUNT_AGE-1}`, 55, ACCOUNT_AGE-1], ['Age 45–54', 45, 54], ['Under 45', -200, 44]];
    const population = baseline.map((r, t) => {
      const y = r.year, nTotal = r.real * 1e9 / (D.avg_benefit_2026 * base[y].wage), row = {year: y};
      groupsDef.forEach(([name, lo, hi]) => {
        let ppl = 0, ben = 0;
        for (const [x, w] of I.recipient_ages) { const a = x - t; if (a >= lo && a <= hi && eligible(x, t)) { ppl += w * C[t][x][1]; ben += w * C[t][x][0]; } }
        row[name] = {people: ppl * nTotal / 1e6, benefits: ben * targets[t]};
      });
      return row;
    });

    let d = 0; baseline.forEach(r => { d = d * (1 + base[r.year].ry) + r.shortfall; });
    const baselineDebt = d * N(2100), planDebt = Math.max(0, transition.end_nominal);
    const stakes = {
      savings: accounts[accounts.length - 1].balance * N(2100),
      baseline_debt_2100: baselineDebt, plan_debt_2100: planDebt, debt_avoided: baselineDebt - planDebt,
      gdp2100: base[2100].gdp * N(2100),
    };
    return {settings: s, years, R, N, baseline, accounts, population, groups: groupsDef.map(g => g[0]), transition, stakes,
      personal: {R, G, CAP, AF: AFd, pia, benefitAtClaim}};
  }

  function compare(I, settings={}, first=2027, second=2028, withdrawal=null) {
    const runs=[first,second].map(launch=>run(I,{...settings,launch},withdrawal));
    const anchor=first<=second?runs[0]:runs[1];
    const change=anchor.baseline.map(b=>{
      const [a,l]=runs.map(r=>{
        const i=b.year-r.years[0];
        if(i>=0)return r.accounts[i];
        return {support:r.settings.payable?b.paid_by_tax:b.real,prelaunch_gap:b.shortfall};
      });
      const row={year:b.year};
      for(const key of ['balance','transferred','withdrawals','support','prelaunch_gap','unmet','contributions','before_retirement','retirement_gap','above_target'])
        row[key]=(a[key]??0)-(l[key]??0);
      row.income=row.withdrawals+row.support;
      return row;
    });
    const balance=change.at(-1).balance;
    return {first:runs[0],second:runs[1],change,balance_2100:balance*anchor.N(2100),
            balance_real2027:balance*anchor.N(2027)};
  }

  root.ARAModel = {run,replaceIncome,withFloor,spendingRule,compare,launchShares};
  if (typeof module !== 'undefined') module.exports = root.ARAModel;
})(typeof window !== 'undefined' ? window : globalThis);
