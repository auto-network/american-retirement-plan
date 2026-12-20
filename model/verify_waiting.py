"""Check mortality, withdrawal floors and financing independently of the page."""
import json
import math
import subprocess
import model as m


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

LAUNCH = launch_population(m.I["mortality_2023"], m.D["pop_u65"], m.D["pop_all"], m.D["births"])
import verify_launch as v

js = """
const m=require('./site/model.js'), I=require('./site/inputs.json');
const [n,heir_ages]=JSON.parse(process.argv[1]);
const pair=m.compare(I,{heir_ages},2027,2028,m.withFloor(n/100));
console.log(JSON.stringify(pair));
"""


def check(run):
    t=run['transition']
    g=1+run['R']
    assets=0
    for i,a in enumerate(run['accounts']):
        gift=t['bonuses'][0]*sum(LAUNCH[run['settings'].get('retirement_age',65):]) if not i and run['settings']['seed_launch'] else 0
        assets=assets*g+a['contributions']+gift*(g-1)-a['withdrawals']*math.sqrt(g)
        v.close(assets,a['balance'])
        v.close(a['unmet'],a['before_retirement']+a['retirement_gap'])
        v.close(a['target']+a['above_target'],a['unmet']+a['support']+a['withdrawals'])
        assert min(a['above_target'],a['retirement_gap'],a['before_retirement'])>=0


def test():
    # Equal male and female initial populations, then a different survivor mix.
    v.match(m.mortality([[.2,0],[0,.1],[.2,.3]]),[.1,.1/1.8,1.])
    v.close(m.with_floor(.01)(target=20,support=14,available=1000),10)
    v.close(m.with_floor(.01)(target=30,support=14,available=1000),16)
    v.close(m.with_floor(.01)(target=30,support=14,available=0),16)
    schedules={}
    for heirs in (v.fixture["heir_ages"], [[65,1.0]]):
        for n in range(5):
            p=m.compare({"heir_ages":heirs}, withdrawal=m.with_floor(n/100))
            j=json.loads(subprocess.check_output(['node','-e',js,json.dumps([n,heirs])],cwd=v.root))
            v.match(p,j)
            for key in ('first','second'):
                r=p[key]
                check(r)
                assert schedules.setdefault(key,r['transition'])==r['transition']
                if n:
                    assert r['accounts'][-1]['above_target']>0
            for row in p['change']:
                v.close(row['income'],row['above_target']-row['unmet'])
            v.close(p['balance_2100'],p['first']['stakes']['savings']-p['second']['stakes']['savings'])
            print('passed',n,'percent, test recipient ages',heirs,flush=True)
    full=m.run(v.fixture,lambda **k:k['available'])
    zero=m.run(v.fixture,lambda **k:0)
    assert full['transition']==zero['transition']==schedules['first']
    assert full['accounts'][-1]['withdrawals']>full['accounts'][-1]['target']
    # With launch seed off, isolate the newborn group's first-year bequest
    # Hold wages fixed so the smaller final tax cannot change worker deposits.
    original=m.D['births']
    try:
        newborn=m.run({**v.fixture,'seed_launch':False,'launch':2100,'budget':False},m.replace_income)
        m.D['births']=0
        without=m.run({**v.fixture,'seed_launch':False,'launch':2100,'budget':False},m.replace_income)
    finally:
        m.D['births']=original
    gift=original*1000/1.025/1e9
    v.close(newborn['accounts'][0]['transferred']-without['accounts'][0]['transferred'],
            gift*(.006015+.005125)/2)
    v.close(newborn['accounts'][0]['balance']-without['accounts'][0]['balance'],gift)
    # Retirees draw everything. Only a transfer to someone who can draw
    # next year changes the next year's total, by its mid-year value.
    def by_age(age):
        return m.run({"launch":2098, "heir_ages":[[age,1.0]]},lambda **k:k["available"])
    younger,older=by_age(63),by_age(64)
    assert younger["transition"]==older["transition"]
    x,y=younger["accounts"],older["accounts"]
    assert x[0]==y[0] and x[0]["transferred"]>0
    half=math.sqrt(1+younger["R"])
    v.close(y[1]["withdrawals"]-x[1]["withdrawals"],x[0]["transferred"]*half)
    v.close(x[1]["balance"]-y[1]["balance"],x[0]["transferred"]*half**2)
    # A second transfer from a dying heir is credited exactly once.
    q=m.mortality(m.I["mortality_2023"])[64]
    v.close(x[1]["transferred"]-y[1]["transferred"],x[0]["transferred"]*half**2*q)
    v.close(x[2]["withdrawals"]-y[2]["withdrawals"],
            (x[0]["transferred"]*half**2*(1-q)-y[1]["transferred"])*half)
    for shares in ([], [[64,.8]], [[64,-.5],[65,1.5]], [[119,1.]]):
        try:
            m.run({"launch":2100,"heir_ages":shares},m.replace_income)
        except ValueError as error:
            assert "heir ages" in str(error)
        else:
            raise AssertionError(shares)
    print(v.checks,'comparisons plus spending, conservation and unchanged financing assertions passed.')


if __name__=='__main__':
    test()
