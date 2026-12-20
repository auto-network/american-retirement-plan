"""American Retirement Plan transition simulation.

The browser engine mirrors these calculations. Wealth is individual after
the spouse split. Deposits stop at retirement, when withdrawals begin.
The financing ledger includes opening deposits and public payments.
Amounts are in billions. Real amounts use 2026 prices.
"""
from bisect import bisect_left
from functools import lru_cache
import json
import math
from pathlib import Path
from statistics import NormalDist

HERE = Path(__file__).parent
I = json.load(open(HERE / "site" / "inputs.json"))
D = I["defaults"]
DEFAULTS = dict(spending="gain", ret=D["ret"], infl=D["infl"], growth=D["growth"], cap=D["cap"], seed_launch=D["seed_launch"], wealth_per_dollar=D["wealth_per_dollar"],
                rate=D["rate"], rate_below=D["rate_below"], budget=D["budget"], takeup=1.0, payable=True)
MARRIED_SHARE = 0.6     # estimated share of people aged 65 or older who file jointly
NQ = 100                # wealth quantiles
EARN_START = 18


def annuity(r, n):
    """Cost at retirement of $1/yr for n years, paid through the year (mid-year timing). r = 0 safe."""
    if abs(r) < 1e-9:
        return float(n)
    return (1 - (1 + r) ** -n) / r * (1 + r) ** 0.5


def replace_income(*, target, support, **_):
    """Voluntary spending for a group, separate from the support entitlement."""
    return max(0., target - support)


def with_floor(fraction):
    """A spending scenario, independent of public support and eligibility."""
    def draw(**group):
        return max(replace_income(**group), fraction * group["available"])
    return draw


def spending_rule(name, real_return, retirement_age, launch):
    """Return a request against the balance available halfway through the year."""
    if name == "gain":
        return with_floor(real_return / (1 + real_return))
    if name == "replace":
        return replace_income
    if name in ("floor1", "floor2", "floor3", "floor4"):
        return with_floor(int(name[-1]) / 100)
    if name in ("x1.5", "x2", "x3", "x4", "x5"):
        multiple = float(name[1:])
        return lambda target, support, **_: max(0., multiple * target - support)
    if name == "term":
        # Recompute the level payment for the remaining years after each transfer.
        def draw(available, age, year, **_):
            left = max(1, 21 - min(age - retirement_age, year - launch))
            return available / (math.sqrt(1 + real_return) * annuity(real_return, left))
        return draw
    raise ValueError("Unknown spending rule")


def launch_shares(table, under, total, births, boundary=65):
    """Share of the launch population at each age.

    Age 0 is the year's births. Ages 1 to 64 follow life-table survivors from
    equal male and female starting populations, scaled to the rest of the
    population under 65. Older ages are scaled to the population 65 and older."""
    male = female = 1.
    alive = []
    for qm, qf in table:
        alive.append(male + female)
        male *= 1-qm
        female *= 1-qf
    young, old = sum(alive[1:boundary]), sum(alive[boundary:])
    return [(births if age == 0 else a * ((under-births)/young if age < boundary else (total-under)/old)) / total
            for age, a in enumerate(alive)]


def mortality(table):
    # Weight male and female death rates by survivors from equal starting populations.
    male = female = 1.
    rates = []
    for qm, qf in table:
        rates.append((male*qm + female*qf) / (male + female))
        male *= 1-qm
        female *= 1-qf
    rates[-1] = 1.
    return rates


def run(settings=None, withdrawal=None):
    """Solve for the last collection year and the share of that year's taxes needed."""
    s = dict(DEFAULTS, **(settings or {}))
    launch = s.get("launch", I["base"][0][0])
    if launch not in {row[0] for row in I["base"]}:
        raise ValueError("Launch outside the projection")
    last, fraction = launch - 1, 1.0
    while True:
        result = _project(s, last, fraction, withdrawal)
        if "accounts" in result:
            return result
        last, fraction = result["sunset"], result["final_fraction"]


def _project(settings, last, fraction, withdrawal):
    s = dict(DEFAULTS, **(settings or {}))
    ACCOUNT_AGE = s.get("retirement_age", D["retirement_age"])
    R = (1 + s["ret"]) / (1 + s["infl"]) - 1
    G = 1 + s["growth"]
    SS_CAP, CAP = D["cap"], s["cap"]
    B1, B2 = D["B1"] * D["awi_lag"], D["B2"] * D["awi_lag"]

    def pia(w):
        a = min(w, SS_CAP) / 12
        return 12 * (0.9 * min(a, B1) + 0.32 * max(0, min(a, B2) - B1) + 0.15 * max(0, a - B2))

    def benefit_at_claim(w, age):
        return pia(w) * G ** max(0, 60 - age)

    years = [r[0] for r in I["base"] if r[0] >= s.get("launch", 2027)]
    gs = lambda y: (G / (1 + D["growth"])) ** (y - 2026)
    base = {r[0]: dict(oasdi=r[1] * gs(r[0]), oasi=r[2] * gs(r[0]), income=r[3] * gs(r[0]), payroll=r[4] * gs(r[0]),
                       gdp=r[5] * gs(r[0]), ry=r[6], wage=r[7] * gs(r[0])) for r in I["base"]}
    N = lambda y: (1 + s["infl"]) ** (y - 2026)

    # Social Security benefits and payroll taxes in constant 2026 dollars
    baseline = []
    for y in years:
        b = base[y]
        back = (b["income"] - b["payroll"]) * b["oasi"] / b["oasdi"]
        real = b["oasi"] - back
        tax = b["payroll"] * 10.6 / 12.4
        baseline.append(dict(year=y, promised=b["oasi"], taxed_back=back, real=real, payroll_tax=tax,
                             paid_by_tax=min(tax, real), shortfall=max(0.0, real - tax)))
    targets = [r["paid_by_tax" if s["payable"] else "real"] for r in baseline]

    # The same wage cap limits deposits and sets the threshold for the above-cap tax.
    cost_rate = dict(I["cost_rate"])
    gain = {r[0]: r[1] for r in I["uncapped"]}
    def taxable_share(c23):
        tot = sum(r["aggregate"] for r in I["wages2023"])
        return sum(r["workers"] * min(r["average"], c23) for r in I["wages2023"]) / tot
    cap_ratio = taxable_share(I["cap2023"] * CAP / D["cap"]) / taxable_share(I["cap2023"])
    taxable, above = {}, {}
    for y in years:
        p = base[y]["oasdi"] / (cost_rate[y] / 100)
        a = p * gain[y] / 100 / 0.124
        taxable[y] = p * cap_ratio
        above[y] = a + p - taxable[y]

    EARN = I["earn_by_age"]
    EARN_TOTAL = sum(EARN)
    cohort_pay = sum(c * min(e, CAP) for c, e, _ in I["groups"])
    K = [e / EARN_TOTAL * taxable[years[0]] * 1e9 / cohort_pay for e in EARN]
    mix = {}
    for c, p in I["claim_mix"].items():
        mix[max(int(c), ACCOUNT_AGE)] = mix.get(max(int(c), ACCOUNT_AGE), 0.0) + p
    ADJ = {int(k): v for k, v in I["adj"].items()}
    AFd = annuity(R, D["withdrawal_end_age"] - ACCOUNT_AGE)

    def savings_rate(year):
        share = fraction if year == last else float(year < last)
        return 0.106 - s["rate_below"] * share if s["budget"] else 0.106

    seed = 1000 / N(2027)

    def own_at(earn, launch, full):
        first = years[0] + max(0, -launch)
        bal = seed if s["seed_launch"] or launch <= 0 else 0.0
        start = max(launch, 0)
        for t, a in enumerate(range(start, ACCOUNT_AGE)):
            pay = savings_rate(first + t) * min(earn, CAP) * G ** t * K[a] if (full and a >= EARN_START) else 0.0
            dep = max(520.0, pay)
            bal = bal * (1 + R) + dep * (1 + R) ** 0.5
        return bal

    # The asset test splits joint net worth equally between spouses.
    nd = NormalDist()
    hh = [D["wealth_median"] * math.exp(D["wealth_sigma"] * nd.inv_cdf((i + 0.5) / NQ)) for i in range(NQ)]
    persons = [(w / 2, MARRIED_SHARE / NQ) for w in hh] + [(w, (1 - MARRIED_SHARE) / NQ) for w in hh]

    # Each year's funding share changes the wealth cutoff. Sum the weights
    # and assets below any cutoff without scanning all 200 values per cell.
    assets, weights, weighted_assets = [], [0.], [0.]
    for wealth, weight in sorted(persons):
        assets.append(wealth)
        weights.append(weights[-1] + weight)
        weighted_assets.append(weighted_assets[-1] + wealth * weight)
    ratio = s["wealth_per_dollar"]
    branches = [(full, share) for full, share in ((True, s["takeup"]), (False, 1-s["takeup"])) if share]

    @lru_cache(None)
    def cohort(age):
        # Keep both benefits and net worth at 2026 wage levels for the asset test.
        rows = []
        for count, earn, _ in I["groups"]:
            scheduled = pia(earn)
            for full, pb in branches:
                capacity = 0. if age >= ACCOUNT_AGE else own_at(earn, age, full) / AFd / G**max(0, 60-max(0, age))
                claims = []
                for c, p in mix.items():
                    ben = scheduled * ADJ[c]
                    claims.append((count*p*pb, ben, capacity))
                rows.append(((earn, full), claims))
        return rows

    def cells(age, coverage):
        num = den = ppl = pden = 0.
        shares = {}
        for key, claims in cohort(age):
            target = public = 0.
            for count, ben, capacity in claims:
                payable = max(0., ben * coverage - capacity)
                target += count * ben * coverage
                pden += count
                if payable <= 0:
                    continue
                if ratio:
                    n = bisect_left(assets, payable * ratio)
                    # Sum max(0, payable - wealth / ratio) over eligible people.
                    public += count * max(0., payable * weights[n] - weighted_assets[n] / ratio)
                    ppl += count * weights[n]
                else:
                    public += count * payable
                    ppl += count
            shares[key] = (target, public)
            num += public
            den += target
        return num/den, ppl/pden, {key: (x/den, z/den) for key, (x,z) in shares.items()}

    def eligible(current_age, elapsed):
        return current_age >= ACCOUNT_AGE or current_age - elapsed >= 62

    # Already retired recipients share the same calculation without a capacity offset.
    C, benefits = [], []
    for t, row in enumerate(baseline):
        coverage = targets[t] / row["promised"]
        retired = cells(ACCOUNT_AGE, coverage)
        by_age = {}
        for age, _ in I["recipient_ages"]:
            if eligible(age, t):
                by_age[age] = retired if age < ACCOUNT_AGE or age-t >= ACCOUNT_AGE else cells(age-t, coverage)
        C.append(by_age)
        benefits.append(targets[t] * sum(w * by_age[x][0] for x,w in I["recipient_ages"] if x in by_age))
    cohort.cache_clear()
    initial = D["pop_all"] if s["seed_launch"] else D["births"]
    bonuses = [seed * (initial if t == 0 else D["births"]) / 1e9 for t in range(len(years))]
    cost = [b + g for b, g in zip(benefits, bonuses)]

    # One ledger: debt > 0 owed, < 0 reserve. Rate runs until the reserve covers all remaining costs.
    pv_after = [0.0] * len(years)
    acc = 0.0
    for i in range(len(years) - 1, -1, -1):
        pv_after[i] = acc
        acc = (acc + cost[i]) / (1 + base[years[i]]["ry"])
    debt, collect, path = 0.0, [], []
    collect_above, collect_below = [], []
    sunset = cleared = None
    final_fraction = 1.0
    for i, y in enumerate(years):
        ra = rb = 0.0
        debt = debt * (1 + base[y]["ry"]) + cost[i]
        if sunset is None:
            ra, rb = s["rate"] * above[y], s["rate_below"] * taxable[y]
            needed = debt + pv_after[i]
            if 0 < ra + rb and needed <= ra + rb:
                sunset = y
                final_fraction = max(0., needed / (ra + rb))
                ra *= final_fraction
                rb *= final_fraction
            debt -= ra + rb
        # Roll cash forward after collection ends. Ignore only sub-dollar roundoff
        # in the final balance (the ledger is in billions).
        if sunset is not None and y == years[-1] and abs(debt) < 1e-9:
            debt = 0.0
        collect.append(ra + rb); collect_above.append(ra); collect_below.append(rb)
        path.append(debt)
        if cleared is None and debt <= 0 and i > 0:
            cleared = y
    # A smaller final tax raises deposits, changing future support. Only run the
    # household spending strategy once both the year and its fraction agree.
    if s["budget"] and s["rate_below"] and (last != (sunset or years[-1]) or abs(fraction-final_fraction) > 1e-13):
        return dict(sunset=sunset or years[-1], final_fraction=final_fraction)
    nominal_path = [d * N(y) for d, y in zip(path, years)]
    peak_i = max(range(len(years)), key=lambda i: nominal_path[i])
    transition = dict(benefits=benefits, bonuses=bonuses, cost=cost, collect=collect, collect_above=collect_above, collect_below=collect_below, debt=path,
                      sunset=sunset, final_fraction=final_fraction, cleared=cleared, peak_nominal=max(0.0, nominal_path[peak_i]), peak_year=years[peak_i],
                      end_nominal=nominal_path[-1])

    # Track savings separately for each cohort.
    launch_share = launch_shares(I["mortality_2023"], D["pop_u65"], D["pop_all"], D["births"])
    nonwork = D["pop_u65"] - D["workers_u65"] * s["takeup"]
    rule = None
    if withdrawal != "historical":
        rule = withdrawal or spending_rule(s["spending"], R, ACCOUNT_AGE, years[0])
    accounts = []
    bal, payout = {}, {}
    pay_weights = dict(I["recipient_ages"])
    death = mortality(I["mortality_2023"]) if rule else None
    headcount = sum(g[0] for g in I["groups"])
    # A common deposit follows people. Wage deposits follow capped earnings.
    bands = [(earn, full, n*pb/headcount, n*min(earn,CAP)/cohort_pay if full else 0.)
             for n, earn, _ in I["groups"] for full,pb in branches]
    if rule is None:
        bands = [(None, None, 1., 1.)]
    # Shares are fractions of bequest dollars by recipient age at year-end.
    heirs = s.get("heir_ages", I.get("heir_ages")) if rule else ()
    if rule and heirs is not None and (not heirs or any(type(age) is not int or not 0 <= age < len(death)-1
                                  or not math.isfinite(w) or w < 0 for age, w in heirs)
                 or abs(sum(w for age, w in heirs)-1) > 1e-12):
        raise ValueError("Supply living heir ages and dollar shares summing to one")
    half = math.sqrt(1+R)
    adult_weight = sum(EARN[EARN_START:ACCOUNT_AGE]) / EARN_TOTAL
    for t, y in enumerate(years):
        worker_pool = savings_rate(y) * taxable[y]
        if y <= last:
            worker_pool = max(worker_pool, 520 * D["workers_u65"] / 1e9 / adult_weight)
        target = targets[t]
        contrib = withdraw = excess = short = 0.
        transfers = [0.] * len(bands)
        for a0 in range(-t, 120):
            age = a0 + t
            if rule and age >= len(death):
                continue
            common = bonuses[t] * launch_share[age] if t == 0 and s["seed_launch"] else (bonuses[t] if age == 0 else 0.)
            wages = 0.
            if age < ACCOUNT_AGE:
                common += 520 * nonwork / ACCOUNT_AGE / 1e9
                if age >= EARN_START:
                    wages = s["takeup"] * worker_pool * EARN[age] / EARN_TOTAL
            contrib += common + wages
            for j, (earn, full, people, pay) in enumerate(bands):
                key = (a0,j)
                opening = bal.get(key,0.)
                deposit = common*people + wages*pay
                if age < ACCOUNT_AGE:
                    closing = opening*(1+R) + deposit
                else:
                    opening += deposit
                    mid = opening*half
                    if rule is None:
                        amount = min(mid, payout.setdefault(key, opening/AFd))
                    else:
                        share, kept = C[t][age][2][earn,full] if age in C[t] else (0., 0.)
                        need = target * pay_weights.get(age,0.)
                        gap = max(0.,need*(share-kept))
                        requested = max(0., rule(year=y, age=age, earnings=earn, full=full,
                                                target=need*share, support=need*kept, available=mid))
                        amount = min(mid,requested)
                        short += max(0.,gap-amount)
                        excess += max(0.,amount-gap)
                    closing = (mid-amount)*half
                    withdraw += amount
                transfer = closing * death[age] if rule else 0.
                transfers[j] += transfer
                bal[key] = closing - transfer
                if rule and heirs is None:
                    # Ages run youngest first. The recipient has already passed
                    # this year's spending and mortality steps, including age 0.
                    bal[max(0, age - 30) - t, j] += transfer
        # Credit only survivors, after all spending and deaths for this year.
        # Each recipient's normal age and withdrawal rule apply next year.
        for age, inheritance_share in heirs or ():
            for j, amount in enumerate(transfers):
                bal[age-t,j] += inheritance_share * amount
        row = dict(year=y, contributions=contrib, withdrawals=withdraw, balance=sum(bal.values()))
        if rule is not None:
            early = target * sum(w*(1-C[t][x][0] if eligible(x,t) else 1)
                                 for x,w in pay_weights.items() if x < ACCOUNT_AGE)
            row.update(target=target, support=benefits[t], unmet=early+short,
                       before_retirement=early, retirement_gap=short, above_target=excess,
                       transferred=sum(transfers))
        accounts.append(row)

    # Population: one definition, every age group
    groups = [("Retired, 80+", 80, 200), (f"Retired, {ACCOUNT_AGE}–79", ACCOUNT_AGE, 79), (f"Age 55–{ACCOUNT_AGE - 1}", 55, ACCOUNT_AGE - 1), ("Age 45–54", 45, 54), ("Under 45", -200, 44)]
    population = []
    for t, r in enumerate(baseline):
        y = r["year"]
        n_total = r["real"] * 1e9 / (D["avg_benefit_2026"] * base[y]["wage"])
        row = dict(year=y)
        for name, lo, hi in groups:
            ppl = ben = 0.0
            for x, w in I["recipient_ages"]:
                a = x - t
                if lo <= a <= hi and eligible(x, t):
                    ppl += w * C[t][x][1]
                    ben += w * C[t][x][0]
            row[name] = dict(people=ppl * n_total / 1e6, benefits=ben * targets[t])
        population.append(row)

    # Point values in 2100 dollars
    d = 0.0
    for r in baseline:
        d = d * (1 + base[r["year"]]["ry"]) + r["shortfall"]
    baseline_debt_2100 = d * N(2100)
    plan_debt_2100 = max(0.0, transition["end_nominal"])
    stakes = dict(
        savings=accounts[-1]["balance"] * N(2100),
        baseline_debt_2100=baseline_debt_2100,
        plan_debt_2100=plan_debt_2100,
        debt_avoided=baseline_debt_2100 - plan_debt_2100,
        gdp2100=base[2100]["gdp"] * N(2100),
    )
    return dict(settings=s, years=years, R=R, baseline=baseline, accounts=accounts, population=population,
                groups=[g[0] for g in groups], transition=transition, stakes=stakes)


def compare(settings=None, first=2027, second=2028, withdrawal=None):
    """Two independent runs. All annual records are in billions of 2026 dollars."""
    runs = [run(dict(settings or {}, launch=y), withdrawal)
            for y in (first, second)]
    anchor = min(runs, key=lambda r: r['years'][0])
    rows = []
    for r in runs:
        ledger = {row['year']: row for row in r['accounts']}
        for b in anchor['baseline']:
            if b['year'] in ledger:
                continue
            # Until launch, payroll-funded benefits continue under Social Security.
            ss = b['paid_by_tax'] if r['settings']['payable'] else b['real']
            ledger[b['year']] = dict(year=b['year'], balance=0., withdrawals=0., contributions=0.,
                                     transferred=0., support=ss,
                                     target=ss, unmet=0., prelaunch_gap=b['shortfall'])
        rows.append(ledger)
    change = []
    for y in anchor['years']:
        a, b = (row[y] for row in rows)
        delta = {key: a.get(key,0.) - b.get(key,0.) for key in
                 ('balance','transferred','withdrawals','support','prelaunch_gap','unmet','contributions',
                  'before_retirement','retirement_gap','above_target')}
        change.append(dict(year=y, income=delta['withdrawals']+delta['support'], **delta))
    price = 1+anchor['settings']['infl']
    return dict(first=runs[0], second=runs[1], change=change,
                balance_2100=change[-1]['balance']*price**(2100-2026),
                balance_real2027=change[-1]['balance']*price)


if __name__ == "__main__":
    import sys
    r = run(json.loads(sys.argv[1]) if len(sys.argv) > 1 else None)
    t, st = r["transition"], r["stakes"]
    print(f"settings {r['settings']}")
    print(f"Undiscounted totals in 2026 dollars: benefits {sum(t['benefits'])/1000:.2f}T, seeds {sum(t['bonuses'])/1000:.2f}T")
    print(f"Debt cleared {t['cleared']}, rate ends {t['sunset']}, peak {t['peak_nominal']/1000:.2f}T ({t['peak_year']}), "
          f"2100 balance {t['end_nominal']/1000:.2f}T nominal")
    print("2100 values (trillions of dollars): " + ", ".join(f"{k} {v/1000:,.1f}" for k, v in st.items()))
