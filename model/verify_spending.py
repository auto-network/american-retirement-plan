"""Verify the national payment and balance comparison independently in both engines."""
import csv
import json
import math
from pathlib import Path
import subprocess
import sys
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
from verify_waiting import check

rules = ['gain','replace','floor1','floor2','floor3','floor4','x1.5','x2','x3','x4','x5','term']
js = """
const m=require('./site/model.js'),I=require('./site/inputs.json');
console.log(JSON.stringify(m.compare(I,{spending:process.argv[1]})));
"""

def test():
    # The real gain is withdrawn midway. If the gap is larger, principal falls.
    for rate in (0, .03, (1.1/1.025)-1):
        half=math.sqrt(1+rate)
        fn=m.spending_rule('gain',rate,65,2027)
        draw=fn(available=100*half,target=1,support=1)
        v.close(draw,100*rate/half)
        v.close((100*half-draw)*half,100.)
        v.close(fn(available=100*half,target=20,support=3),17.)
        term=m.spending_rule('term',rate,65,2027)
        balance=100.
        for i in range(21):
            d=term(available=balance*half,age=65+i,year=2027+i)
            v.close(d,100/m.annuity(rate,21))
            balance=(balance*half-d)*half
        v.close(balance,0.)
    # Isolate dollars inherited from each age. Look at what becomes available
    # at 65 after a death at 94 versus 93. Check the lower age bound separately.
    original=m.mortality
    try:
        def isolate(age,retire):
            m.mortality=lambda _: [float(x in (age,119)) for x in range(120)]
            seen={}
            def draw(year,age,available,**kw):
                seen[year,age]=seen.get((year,age),0)+available
                return 0.
            r=m.run({'launch':2098,'retirement_age':retire},draw)
            return seen,r
        ref,r=isolate(119,65)
        for donor in (93,94,95):
            seen,case=isolate(donor,65)
            assert r['transition']==case['transition']
            transfer=case['accounts'][0]['transferred']-r['accounts'][0]['transferred']
            assert transfer>0
            v.close(seen[2099,65]-ref[2099,65], transfer*math.sqrt(1+r['R']) if donor==94 else 0.)
            v.close(seen[2099,66]-ref[2099,66], transfer*math.sqrt(1+r['R']) if donor==95 else 0.)
            v.close(case['accounts'][0]['balance'],r['accounts'][0]['balance'])
        # All transfers from ages below 30 go to newborns, even if that same
        # age also has deaths. They survive until the next annual step.
        _,young=isolate(0,65)
        a,b=young['accounts'][:2]
        v.close(b['transferred']-r['accounts'][1]['transferred'],a['transferred']-r['accounts'][0]['transferred']-young['transition']['bonuses'][0]*LAUNCH[0]+young['transition']['bonuses'][1])
        v.close(b['balance'],a['balance']*(1+young['R'])+b['contributions'])
    finally:
        m.mortality=original

    schedules={}
    output=[]
    for name in rules:
        pair=m.compare({'spending':name})
        v.match(pair,json.loads(subprocess.check_output(['node','-e',js,name],cwd=v.root)))
        for side in ('first','second'):
            run=pair[side]
            assert schedules.setdefault(side,run['transition'])==run['transition']
            check(run)
        a,b=pair['first'],pair['second']
        price=1+a['settings']['infl']
        disc=1.
        payments=[0.,0.]
        for i,row in enumerate(pair['change']):
            if i: disc/=1+m.I['base'][i][6]
            early=a['accounts'][i]
            late=b['accounts'][i-1] if i else dict(support=early['target'],withdrawals=0.)
            for j,x in enumerate((early,late)):
                payments[j]+=(x['support']+x['withdrawals'])*price*disc/1000
            v.close(row['income'],row['above_target']-row['unmet'])
        if name=='gain':
            assert m.compare()['change']==pair['change']
            assert m.compare(first=2028,second=2028)['balance_2100']==0
            v.close(m.compare(first=2028,second=2027)['balance_2100'],-pair['balance_2100'])
        output.append([name,a['stakes']['savings']/1000,b['stakes']['savings']/1000,
            pair['balance_2100']/1000,pair['balance_real2027']/1000,*payments,payments[0]-payments[1]])
        print(name,*[round(x,4) for x in output[-1][1:]],flush=True)
    if len(sys.argv)>1:
        with Path(sys.argv[1]).open('w') as f:
            writer=csv.writer(f,lineterminator="\n")
            writer.writerow(['spending','balance_2027_start_2100','balance_2028_start_2100','difference_2100',
                'difference_real2027','payments_2027_start_pv2027','payments_2028_start_pv2027','difference_payments_pv2027'])
            writer.writerows(output)
    print(v.checks,'comparisons passed across',len(rules),'rules and both launches.')

if __name__=='__main__':
    test()
