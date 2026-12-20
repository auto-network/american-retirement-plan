"""Compare voluntary account withdrawals across launch dates. No policy defaults change."""
import csv
import json
import sys
from pathlib import Path
from math import isclose, sqrt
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

def spending(multiple, base):
    def draw(*,target,support,**_):
        private = max(0.,target-support)
        if base == 'private':
            return multiple*private
        # Each extra multiple is an additional full benchmark paid privately.
        return private+(multiple-1)*target
    return draw

def calculate(folder,heir_ages=None):
    folder.mkdir(parents=True,exist_ok=True)
    price=1+m.DEFAULTS['infl']
    end=price**(2100-2026)/1000
    pv={}
    factor=price/1000
    for year,*fields in m.I['base']:
        if year>2027:
            factor/=1+fields[5]
        pv[year]=factor
    # The verifier needs the exact allocation used for these data.
    (folder/'heir_ages.json').write_text(json.dumps(heir_ages)+'\n')
    schedules={}
    with (folder/'multipliers.csv').open('w') as f,(folder/'yearly.csv').open('w') as g:
        table,years=csv.writer(f),csv.writer(g)
        table.writerow(['base','multiple','early_total_2100','late_total_2100','difference_total_2100','difference_total_real2027',
                        'early_above_benchmark_pv2027','late_above_benchmark_pv2027','difference_above_benchmark_pv2027',
                        'difference_all_payments_pv2027','early_net_vs_benchmark_pv2027','early_unmet_pv2027',
                        'early_first_year_income_difference',
                        'early_retirement_gap_pv2027','early_below_age_gap_pv2027'])
        years.writerow(['base','multiple','year','early_balance','late_balance','early_transferred','late_transferred',
                        'early_withdrawals','late_withdrawals','early_public','late_public','early_above_benchmark',
                        'late_above_benchmark','early_unmet','late_unmet','annual_benchmark','income_difference','balance_difference',
                         'early_retirement_gap','late_retirement_gap','early_below_age_gap','late_below_age_gap'])
        for base in ('benchmark','private'):
            for n in (1,1.5,2,3,4,5):
                p=m.compare({'heir_ages':heir_ages},withdrawal=spending(n,base))
                a,b=p['first'],p['second']
                for r in (a,b):
                    assert schedules.setdefault(r['years'][0],r['transition'])==r['transition']
                    balance=0
                    for i,row in enumerate(r['accounts']):
                        grant=r['transition']['bonuses'][0]*sum(LAUNCH[m.D['retirement_age']:]) if i==0 else 0
                        balance=balance*(1+r['R'])+grant*r['R']+row['contributions']-row['withdrawals']*sqrt(1+r['R'])
                        assert isclose(balance,row['balance'],rel_tol=1e-9,abs_tol=1e-6)
                        assert isclose(row['withdrawals']+row['support']-row['target'],row['above_target']-row['unmet'],abs_tol=1e-6)
                for i,d in enumerate(p['change']):
                    e=a['accounts'][i]
                    l=b['accounts'][i-1] if i else dict(support=e['target'])
                    cols=[v.get('balance',0) for v in (e,l)]
                    for key in ['transferred','withdrawals','support','above_target','unmet']:
                        cols.extend(v.get(key,0) for v in (e,l))
                    cols.extend([e['target'],d['income'],d['balance'],e['retirement_gap'],l.get('retirement_gap',0),
                                 e['before_retirement'],l.get('before_retirement',0)])
                    years.writerow([base,n,d['year'],*[x*price/1000 for x in cols]])
                def total(rows,key):
                    return sum(v[key]*pv[v['year']] for v in rows)
                x,y=a['accounts'][-1],b['accounts'][-1]
                ex,ey=total(a['accounts'],'above_target'),total(b['accounts'],'above_target')
                short=total(a['accounts'],'unmet')
                cells=[x['balance']*end,y['balance']*end,
                       p['balance_2100']/1000,p['balance_real2027']/1000,ex,ey,ex-ey,total(p['change'],'income'),
                       ex-short,short,p['change'][0]['income']*price/1000,
                       total(a['accounts'],'retirement_gap'),total(a['accounts'],'before_retirement')]
                table.writerow([base,n,*cells])
                print(base,n,*[round(v,3) for v in cells],flush=True)
if __name__=='__main__':
    if len(sys.argv) not in (2,3):
        raise SystemExit('Usage: python3 multipliers.py OUTPUT [HEIR_AGES.json]')
    calculate(Path(sys.argv[1]),json.loads(Path(sys.argv[2]).read_text()) if len(sys.argv)==3 else None)
