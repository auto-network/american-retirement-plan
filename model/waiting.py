"""Run all five launch comparisons and export annual and year-end results."""
import csv
import json
import sys
from pathlib import Path
import model


def write(directory, heir_ages=None):
    directory.mkdir(exist_ok=True, parents=True)
    (directory / 'heir_ages.json').write_text(json.dumps(heir_ages)+'\n')
    years = {row[0]: row for row in model.I["base"]}
    with (directory / "scenarios.csv").open("w") as sf, (directory / "annual.csv").open("w") as af:
        summary, annual = csv.writer(sf), csv.writer(af)
        summary.writerow(["first_start","second_start","floor_percent",
                          "first_last_tax","second_last_tax","first_2100","second_2100",
                          "difference_2100",
                          "difference_real_2027","income_difference_pv_2027"])
        annual.writerow(["floor_percent","year","early_balance","late_balance","early_transferred",
                         "late_transferred","early_deposits","late_deposits","early_withdrawals",
                         "late_withdrawals","early_public","late_public","early_retirement_gap",
                         "late_retirement_gap","early_before_retirement","late_before_retirement",
                         "early_above_target","late_above_target","balance_difference","income_difference"])
        for start in (2027,2028,2040,2060):
            for percent in range(5):
                pair=model.compare({"heir_ages":heir_ages},first=start, second=start+1, withdrawal=model.with_floor(percent/100))
                a,b=pair["first"],pair["second"]
                price=1+a["settings"]["infl"]
                pv=0
                factor=price/1000
                for y in range(2028,start+1):
                    factor/=1+years[y][6]
                for i,d in enumerate(pair["change"]):
                    if i:
                        factor/=1+years[d["year"]][6]
                    pv+=d["income"]*factor
                    if start!=2027:
                        continue
                    e=a["accounts"][i]
                    l=b["accounts"][i-1] if i else dict(support=e["target"])
                    amounts=[v.get("balance",0) for v in (e,l)]
                    for k in ("transferred","contributions","withdrawals","support","retirement_gap",
                              "before_retirement","above_target"):
                        amounts.extend(v.get(k,0) for v in (e,l))
                    amounts.extend([d["balance"],d["income"]])
                    annual.writerow([percent,d["year"],*[x*price/1000 for x in amounts]])
                total=pair["balance_2100"]/1000
                row=[start,start+1,percent,a["transition"]["sunset"],b["transition"]["sunset"],
                     a["stakes"]["savings"]/1000,b["stakes"]["savings"]/1000,
                     total,pair["balance_real2027"]/1000,pv]
                summary.writerow(row)
                print(start,percent,*[round(x,3) for x in row[7:]],flush=True)


if __name__=="__main__":
    if len(sys.argv) not in (2,3):
        raise SystemExit('Usage: python3 waiting.py OUTPUT [HEIR_AGES.json]')
    write(Path(sys.argv[1]),json.loads(Path(sys.argv[2]).read_text()) if len(sys.argv)==3 else None)
