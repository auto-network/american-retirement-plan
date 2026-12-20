"""Run from model with python3 verify_launch.py. No network dependencies."""
import json
import math
import subprocess
from pathlib import Path
import model as M


def launch_population(table, under, total, births):
    """Launch population shares by age, restated for the checks."""
    men = women = 1.
    alive = []
    for qm, qf in table:
        alive.append(men + women)
        men, women = men * (1 - qm), women * (1 - qf)
    young, old = sum(alive[1:65]), sum(alive[65:])
    return [(births if age == 0 else n * ((under - births) / young if age < 65 else (total - under) / old)) / total
            for age, n in enumerate(alive)]

LAUNCH = launch_population(M.I["mortality_2023"], M.D["pop_u65"], M.D["pop_all"], M.D["births"])

root = Path(__file__).parent
cases = [{}, {'rate_below':.034}, {"rate_below": .01, "rate": .062, "retirement_age": 67},
         {"ret": .07, "seed_launch": False}, {"ret": .12}, {"takeup": 0},
         {"takeup": .5}, {"rate": 0, "rate_below": 0}, {"rate_below": .124},
         {"wealth_per_dollar": 0, "growth": 0, "cap": 100000}, {"ret": .04, "infl": .04}]
# Synthetic shares exercise recipients on both sides of the retirement boundary.
# No population assumption is implied by these tests.
fixture = {"heir_ages": [[40,.5],[64,.25],[70,.25]]}
js = """
const m=require('./site/model.js'), I=require('./site/inputs.json'), s=JSON.parse(process.argv[1]);
const c=m.compare(I,s,2027,2028,m.replaceIncome);
const assert=require('node:assert/strict');
for(const r of [c.first,c.second]){
  const zero=m.run(I,r.settings,()=>0);
  assert.deepEqual(zero.transition,r.transition);
  assert(zero.accounts.every(x=>!x.withdrawals));
}
console.log(JSON.stringify(c));
"""
checks = 0


def close(x, y, label=''):
    global checks
    checks += 1
    if x is None or isinstance(x, (int, str)):
        assert x == y, (label, x, y)
    else:
        assert math.isclose(x, y, rel_tol=1e-9, abs_tol=1e-6), (label, x, y)


def match(a, b, label=''):
    if isinstance(a, dict):
        for k in a:
            match(a[k], b[k], label+'.'+k)
    elif isinstance(a, list):
        close(len(a),len(b))
        for x,y in zip(a,b):
            match(x,y,label)
    else:
        close(a,b,label)


def audit(r):
    t = r['transition']
    s = r['settings']
    launch = s['launch']
    close(r['years'][0],launch)
    close(len(r['accounts']),2101-launch)
    assert r['years'] == list(range(launch,2101))
    d = M.D
    years = {row[0]:row for row in M.I['base']}
    retire = s.get('retirement_age',d['retirement_age'])
    g = 1+r['R']
    debt = balance = 0.
    for i,a in enumerate(r['accounts']):
        y = a['year']
        collecting = t['sunset'] is None or y<=t['sunset']
        share = t['final_fraction'] if y == t['sunset'] else float(collecting)
        close(t['bonuses'][i],(d['pop_all'] if not i and s['seed_launch'] else d['births'])/1e6/(1+s['infl']))
        if s['cap']==d['cap'] and s['growth']==d['growth']:
            payroll=years[y][1]*100/dict(M.I['cost_rate'])[y]
            close(t['collect_below'][i],payroll*s['rate_below']*share)
            close(t['collect_above'][i],payroll*dict((v[0],v[1]) for v in M.I['uncapped'])[y]/12.4*s['rate']*share)
            earn=M.I['earn_by_age']
            fraction=sum(earn[18:retire])/sum(earn)
            wages=payroll*(.106-(s['rate_below']*share))*fraction
            contributions=max(wages,520*d['workers_u65']/1e9)*s['takeup']
            contributions+=520*(d['pop_u65']-d['workers_u65']*s['takeup'])/1e9
            close(a['contributions'],contributions+t['bonuses'][i])
        debt=debt*(1+years[y][6])+a['support']+t['bonuses'][i]-t['collect'][i]
        close(t['debt'][i],debt)
        close(a['target'],min(r['baseline'][i]['real'],r['baseline'][i]['payroll_tax']))
        close(a['target'],a['support']+a['withdrawals']+a['unmet'])
        assert min(a['withdrawals'],a['unmet'],a['balance'])>=0
        # Only a launch grant to people already retired earns a full year immediately.
        grant=t['bonuses'][i]*sum(LAUNCH[retire:]) if i==0 and s['seed_launch'] else 0
        balance=balance*g+a['contributions']+grant*(g-1)-a['withdrawals']*math.sqrt(g)
        close(balance,a['balance'],'account conservation')
        assert -1e-7<=a['transferred']<=a['balance']+1e-6
        if not collecting:
            close(t['collect'][i],0.)
    if t['sunset']:
        close(debt, 0., 'funded transition must end with no surplus')
        k=t['sunset']-launch
        assert 0 < t['final_fraction'] <= 1
        for j in (k-1,k):
            if j<0: continue
            assets=-t['debt'][j]
            for i in range(j+1,len(t['cost'])):
                assets=assets*(1+years[launch+i][6])-t['cost'][i]
            assert (assets>=-1e-6)==(j==k)


def test():
    for case in cases:
        settings = dict(case, spending="replace")
        py=M.compare(settings)
        js_out=json.loads(subprocess.check_output(['node','-e',js,json.dumps(settings)],cwd=root))
        match(py,js_out)
        for r in [py['first'],py['second']]:
            audit(r)
        for v in py['change']:
            close(v['income'],-v['unmet'])
        close(py['balance_2100'],py['first']['stakes']['savings']-py['second']['stakes']['savings'])
        print('passed',case,flush=True)
    early=M.compare(dict(spending="replace"))
    a=early['first']
    assert (a['transition']['sunset'],early['second']['transition']['sunset'])==(2043,2044)
    close(early['change'][0]['prelaunch_gap'],-a['baseline'][0]['shortfall'])
    zero=M.run(a['settings'],lambda **k:0.)
    assert zero['transition']==a['transition'] and all(not x['withdrawals'] for x in zero['accounts'])
    assert zero['accounts'][-1]['balance']>a['accounts'][-1]['balance']
    assert M.compare(dict(spending="replace"),first=2028,second=2028)['balance_2100']==0
    close(M.compare(dict(spending="replace"),first=2028,second=2027)['balance_2100'],-early['balance_2100'])
    assert M.replace_income(target=30,support=10)==20
    assert M.replace_income(target=10,support=30)==0
    seen=set()
    def probe(**k):
        assert k['age']>=65
        gap=M.replace_income(**k)
        if gap>0:seen.add(k['available']>=gap)
        return gap
    assert M.run(dict(spending="replace"),probe)['accounts']==a['accounts'] and seen=={False,True}
    print(checks,'comparisons plus cash-flow, payoff, independent spending and launch assertions passed.')


if __name__=='__main__':
    test()
