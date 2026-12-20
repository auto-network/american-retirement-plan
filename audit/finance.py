"""Run python3 audit/finance.py to regenerate the independent dollar checks.

The historical schedule remains a regression check. The published series
uses the current spending rule for both launch dates.
The comparisons use direct cash flows and Treasury yields. No site code runs.
"""
from math import fsum, isclose, prod
from pathlib import Path
import json
import runpy

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent / "model"
engine = runpy.run_path(str(ENGINE / "model.py"))
_run = engine["run"]
def run(settings):
    return _run(settings, "historical")

inputs = json.loads((ENGINE / "site/inputs.json").read_text())
D = inputs["defaults"]
base = {r[0]: r for r in inputs["base"]}
years = list(base)
start, end = years[0], years[-1]
now = start - 1
discount = {y: 1 / prod(1 + base[i][6] for i in range(start, y + 1)) for y in [now, *years]}
price = 1 + D["infl"]
growth = 1 + D["growth"]
gross = 1 + D["ret"]
retire = D["retirement_age"]
duration = D["withdrawal_end_age"] - retire
max_rate = 0.106
combined_rate = 0.124
cap = D["cap"]
cost_rate = dict(inputs["cost_rate"])
taxable_pay = {y: base[y][1] * 100 / cost_rate[y] for y in years}
excess_pay = {y: taxable_pay[y] * gain / 100 / combined_rate for y, gain, *_ in inputs["uncapped"]}
checks = 0


def close(a, b):
    global checks
    if not isclose(a, b, rel_tol=1e-10, abs_tol=1e-7):
        raise AssertionError((a, b))
    checks += 1


def scaled(row, factor):
    return {k: x * factor for k, x in row.items()}


def annuity(n, ret):
    return fsum((price / ret) ** (t + .5) for t in range(n))


def tax_share(y, plan):
    if y == plan["sunset"]:
        return plan["final_fraction"]
    return float(plan["sunset"] is None or y < plan["sunset"])


# Independent 2023 SSA taxable payroll (millions) per worker (thousands).
# The under-20 average represents the first two working years.
age_means = ([97582 / 10934] * 2 + [1391162 / 38417] * 10 +
             [2383769 / 39588] * 10 + [2345128 / 34170] * 10 +
             [2155160 / 31455] * 10 + [376600 / 5913] * 2 + [459139 / 7644] * 3)
career_mean = fsum(age_means) / len(age_means)


def household(age, wage, mode, plan, low=.032, high=.064, ret=gross, seed_launch=True):
    # Wage deposits use midyear timing. The $10 minimum arrives at each week's end.
    n = retire - age
    year = now + n
    seed = 1000 if seed_launch or age == 0 else 0
    flows = {}
    deposits = []
    for t in range(n):
        y = start + t
        working = age + t >= 18
        band = age_means[min(age + t - 18, len(age_means) - 1)] if working else 0
        annual = wage * band / career_mean
        eligible = min(annual, cap) * growth ** t
        rate = {"fixed": .092, "full": max_rate, "floor": 0}[mode]
        floor = 520 / price ** (t + 1)
        own = eligible * rate / 2
        dep = own + max(floor, min(eligible * max_rate / 2, own + floor))
        if own == 0:
            deposits.extend(10 * ret ** (n - t - week / 52) for week in range(1, 53))
        else:
            deposits.append(dep * price ** (t + .5) * ret ** (n - t - .5))
        old = eligible * max_rate
        temp = (eligible * low + max(annual - cap, 0) * growth ** t * high
                if working else 0) * tax_share(y, plan)
        paid = dep if working else 0
        employee = own
        flows[y] = dict(employee=employee, employer=paid - employee, deposits=paid,
                        oldTax=old, tempTax=temp, kept=old / 2 - employee,
                        family=dep - paid, seed=seed / price if y == start else 0)
    totals = {}
    for key, weights in (("realSum", dict.fromkeys(flows, 1)), ("today", discount)):
        totals[key] = {k: fsum(row[k] * weights[y] for y, row in flows.items())
                       for k in flows[start]}
    totals["pv2027"] = scaled(totals["today"], price / discount[start])
    close(totals["pv2027"]["seed"], seed)
    totals["nominal"] = scaled(totals["today"], price ** n / discount[year])
    # Scheduled monthly benefits use the model's aggregate effective tax rate.
    m = min(wage, cap) / 12
    b1, b2 = (D[b] * D["awi_lag"] for b in ("B1", "B2"))
    pia = .9 * min(m, b1) + .32 * max(0, min(m, b2) - b1) + .15 * max(0, m - b2)
    row = base[year]
    check = pia * inputs["adj"][str(retire)] * growth ** max(0, 60 - age) * (1 - (row[3] - row[4]) / row[1])
    balance = seed * ret ** n + fsum(deposits)
    # Solve for the midyear amount that restores the opening balance by year end.
    half = (ret / price) ** .5
    earnings = (balance * half - balance / half) / 12
    close((balance * half - 12 * earnings) * half, balance)
    nominal = dict(balance=balance, earnings=earnings, check=check * price ** n)
    annual_draw = balance / annuity(duration, ret)
    # Reinvest and withdraw to the ending age to confirm the draw depletes principal.
    left = balance
    for i in range(duration):
        left = left * ret - annual_draw * price ** (i + .5) * ret ** .5
    close(left / balance, 0)
    return dict(age=age, wage=wage, mode=mode, year=year, annualReturn=ret - 1,
                nominal=nominal, today=scaled(nominal, price ** -n),
                real2027=scaled(nominal, price ** (start - year)), treasury=totals)


def accounts(launch, plan, low, seed_launch):
    # Follow each birth year separately, including a postponed opening date.
    out = {y: dict(balance=0., income=0., contrib=0.) for y in years}
    earn = inputs["earn_by_age"]
    weights = [x / sum(earn) for x in earn]
    nonwage = 520 * (D["pop_u65"] - D["workers_u65"]) / retire / 1e9
    af = annuity(duration, gross)
    initial = D["pop_all"] if seed_launch else 0
    # Launch population by age: survivors in the 2023 life table, scaled separately
    # to the population under 65 and to the population 65 and older.
    survivors, alive = [1., 1.], []
    for qm, qf in inputs["mortality_2023"]:
        alive.append(sum(survivors))
        survivors = [survivors[0] * (1 - qm), survivors[1] * (1 - qf)]
    under, over = sum(alive[1:65]), sum(alive[65:])
    at_launch = [D["births"] if age == 0 else
                 n * ((D["pop_u65"] - D["births"]) / under if age < 65 else (D["pop_all"] - D["pop_u65"]) / over)
                 for age, n in enumerate(alive)]
    for birth in range(launch - 119, end + 1):
        first = max(birth, launch)
        people = (initial * at_launch[launch - birth] / D["pop_all"] if first == launch and seed_launch
                  else (D["births"] if birth == first else 0))
        opening = people / 1e6 / price
        bal = 0
        for y in range(first, end + 1):
            age = y - birth
            dep = opening if y == first else 0
            if age < retire:
                dep += nonwage
                if age >= 18:
                    pool = taxable_pay[y] * (max_rate - low * tax_share(y, plan))
                    assert pool * sum(weights[18:retire]) >= 520 * D["workers_u65"] / 1e9
                    dep += pool * weights[age]
                bal = bal * gross / price + dep
            else:
                bal += dep
                if age == retire or first == y:
                    payment = bal / af
                    first_payment = y
                # Independent cash flow check. Each funded cohort receives the full schedule.
                draw = payment if y - first_payment < duration else 0
                bal = bal * gross / price - draw * (gross / price) ** 0.5
                if y - first_payment == duration - 1:
                    close(bal, 0)
                    bal = 0
                out[y]["income"] += draw
            out[y]["balance"] += bal
            out[y]["contrib"] += dep
    return out


def check_capacity(low, seed_launch, no_test):
    # Without the wealth test, the second year isolates the first group
    # reaching retirement with a year of savings. Older recipients have no offset.
    ages = dict(inputs["recipient_ages"])
    for t in (0, 1):
        _, system, scheduled, revenue, payroll, *_ = base[start+t]
        funded = min(scheduled * (1-(revenue-payroll)/system), payroll*max_rate/combined_rate)
        eligible = fsum(weight for age, weight in ages.items() if age-t >= 62)
        expected = funded * eligible
        if t:
            weights = inputs["earn_by_age"]
            pay = fsum(n*min(earn, cap) for n,earn,_ in inputs["groups"])
            wage_scale = taxable_pay[start]*1e9*weights[retire-1]/fsum(weights)/pay
            seed = 1000/price if seed_launch else 0
            payments, benefits = [], []
            for n, earn, _ in inputs["groups"]:
                wage = min(earn, cap)
                deposit = max(520, (max_rate-low)*wage*wage_scale)
                balance = seed*gross/price + deposit*(gross/price)**.5
                capacity = balance/annuity(duration, gross)
                a = wage/12
                b1, b2 = (D[b]*D["awi_lag"] for b in ("B1","B2"))
                annual = 12*(.9*min(a,b1)+.32*max(0,min(a,b2)-b1)+.15*max(0,a-b2))
                for claim, share in inputs["claim_mix"].items():
                    benefit = annual*inputs["adj"][str(max(retire,int(claim)))]
                    benefits.append(n*share*benefit)
                    payments.append(n*share*max(0,benefit*funded/scheduled-capacity))
            expected += ages[retire]*(scheduled*fsum(payments)/fsum(benefits)-funded)
        close(no_test[t], expected)


def national(low, high, seed_launch=True):
    settings = dict(seed_launch=seed_launch, rate_below=low, rate=high, wealth_per_dollar=15, budget=True)
    ref = run(settings)
    tr = ref["transition"]
    benefits = dict(zip(years, tr["benefits"]))
    no_test = run(dict(settings, wealth_per_dollar=0))["transition"]["benefits"]
    check_capacity(low, seed_launch, no_test)
    initial = D["pop_all"] if seed_launch else D["births"]
    grants = {y: (initial if y == start else D["births"]) * price ** (y - start) / 1e6 / price ** (y - now) for y in years}
    total_cost = fsum((benefits[y] + grants[y]) * discount[y] for y in years)
    annual = {}
    paid = collected = 0.
    sunset = cleared = None
    final_fraction = 1.
    for i, y in enumerate(years):
        _, system, scheduled, revenue, payroll, *_ = base[y]
        benefit_tax = scheduled * (revenue - payroll) / system
        tax = payroll * 10.6 / 12.4
        promise = scheduled - benefit_tax
        gap = max(0, promise - tax)
        below = above = 0.
        if sunset is None:
            below, above = low * taxable_pay[y], high * excess_pay[y]
            # Independently stop receipts when their discounted sum reaches total cost.
            full = (below + above) * discount[y]
            if collected + full >= total_cost:
                sunset = y
                final_fraction = (total_cost - collected) / full
                above *= final_fraction
                below *= final_fraction
        cost = benefits[y] + grants[y]
        paid += cost * discount[y]
        collected += (below + above) * discount[y]
        debt = (paid - collected) / discount[y]
        if abs(debt) < 1e-9:  # Less than one dollar in a ledger kept in billions.
            debt = 0.
        if cleared is None and collected >= paid:
            cleared = y
        annual[y] = dict(double=benefit_tax, promise=promise, tax=tax, gap=gap,
                         below=below, above=above, receipts=below + above, benefits=benefits[y],
                         seeds=grants[y], owed=no_test[i], cost=cost, debt=max(0, debt), reserve=max(0, -debt))
        for actual, expected in [(gap, ref["baseline"][i]["shortfall"]), (cost, tr["cost"][i]),
                                 (below, tr["collect_below"][i]), (above, tr["collect_above"][i]),
                                 (debt, tr["debt"][i])]:
            close(actual, expected)
    assert sunset == tr["sunset"]
    close(final_fraction, tr["final_fraction"])
    close(collected, total_cost)
    close(tr["end_nominal"], 0.)
    close(debt, 0.)
    if any(row["debt"] > 0 for row in annual.values()):
        assert cleared == tr["cleared"]
    else:
        cleared = None
    last = max(y for y in years if benefits[y] > 0)
    main = accounts(start, dict(sunset=sunset, final_fraction=final_fraction), low, seed_launch)
    later = run(dict(settings, launch=start + 1))
    late = accounts(start + 1, later["transition"], low, seed_launch)
    for i, y in enumerate(years):
        annual[y].update(main[y], lateBalance=late[y]["balance"], lateIncome=late[y]["income"])
        for k, v in zip(("balance", "income", "contrib"), ("balance", "withdrawals", "contributions")):
            close(main[y][k], ref["accounts"][i][v])
            if i:
                close(late[y][k], later["accounts"][i-1][v])
    launches = engine["compare"](settings)
    for i, y in enumerate(years):
        row = launches["first"]["accounts"][i]
        delta = launches["change"][i]
        close(row["support"], annual[y]["benefits"])
        close(row["contributions"], main[y]["contrib"])
        annual[y].update(balance=row["balance"], income=row["withdrawals"],
                         lateBalance=row["balance"] - delta["balance"],
                         lateIncome=row["withdrawals"] - delta["withdrawals"],
                         supportDifference=delta["support"], payable=min(annual[y]["tax"], annual[y]["promise"]))
    stocks = {"balance", "lateBalance", "debt", "reserve"}
    pv = {k: fsum(annual[y][k] * discount[y] for y in ([end] if k in stocks else years))
          for k in annual[start]}
    pv["net"] = pv["gap"] - pv["debt"]
    pv["balanceDifference"] = pv["balance"] - pv["lateBalance"]
    pv["withdrawalDifference"] = pv["income"] - pv["lateIncome"]
    to_end = price ** (end - now) / discount[end]
    close(pv["net"] * to_end, ref["stakes"]["debt_avoided"])

    def view(factor):
        return dict(scaled(pv, factor / 1000),
                    annual={y: scaled(row, factor * discount[y] / 1000) for y, row in annual.items()})

    v2027 = view(price / discount[start])
    # Revalue each annual flow directly from its own date to the end of 2027.
    for key in ("income", "gap", "tax", "promise", "receipts", "cost", "balance"):
        value = fsum(annual[y][key] * price / prod(1 + base[i][6] for i in range(start + 1, y + 1))
                     for y in ([end] if key in stocks else years))
        close(value / 1000, v2027[key])
    peak = max(years, key=lambda y: annual[y]["debt"] * price ** (y - now))
    return dict(settings=settings, sunset=sunset, final_fraction=final_fraction, cleared=cleared, lastBenefit=last,
                firstZero=last + 1, peakYear=peak, peakNominal=annual[peak]["debt"] * price ** (peak - now) / 1000,
                crossing=next(y for y in years if annual[y]["income"] + annual[y]["benefits"] >= annual[y]["payable"]),
                point={y: dict(nominal=scaled(row, price ** (y - now) / 1000),
                              real2027=scaled(row, price / 1000)) for y, row in annual.items()},
                today=view(1), pv2027=v2027, y2100=view(to_end))


def fixed_curve(rate):
    """The standalone example starts at birth in 2026. Deposits stop at retirement."""
    nominal, real2027 = [], []
    weekly_factor = (1 + rate) ** (1 / 52)
    account = 1000
    for age in range(retire + 1):
        # Grow each deposit from the end of its week to the selected birthday.
        paid = age * 52
        balance = 1000 * (1 + rate) ** age + fsum(
            10 * (1 + rate) ** (age - week / 52) for week in range(1, paid + 1))
        nominal.append(balance)
        real2027.append(balance * price ** (start - now - age))
        # A weekly ledger provides an independent balance for each birthday.
        if age:
            for _ in range(52):
                account = account * weekly_factor + 10
        close(balance, account)
        close(real2027[-1], account * price / price ** age)
    return dict(rate=rate, nominal=nominal, real2027=real2027)


def verify():
    national_cases = dict(default=national(.032, .064), prior=national(.01, .062), noLaunch=national(.032, .064, False))
    assert national_cases["default"]["sunset"] == 2043
    assert national_cases["prior"]["sunset"] == 2059
    plan = national_cases["default"]
    profiles = {"newborn": (0, 50000, "floor"), "newbornFull": (0, 50000, "full"),
                "age27": (27, 50000, "full"), "age27Fixed": (27, 50000, "fixed"),
                "age27Floor": (27, 50000, "floor"), "age27High": (27, 172500, "fixed"),
                "age27HighFull": (27, 172500, "full"), "age27Over": (27, 250000, "fixed")}
    people = {k: household(*args, plan) for k, args in profiles.items()}
    people["newbornNoLaunch"] = household(0, 50000, "floor", national_cases["noLaunch"], seed_launch=False)
    people["workerNoLaunch"] = household(27, 50000, "full", national_cases["noLaunch"], seed_launch=False)
    close(people["newbornNoLaunch"]["nominal"]["balance"], people["newborn"]["nominal"]["balance"])
    close(national_cases["noLaunch"]["point"][start]["nominal"]["seeds"], D["births"] / 1e9)
    people["age27Prior"] = household(27, 50000, "fixed", national_cases["prior"], .01, .062)
    for key, ret in (("newbornLow", 1.07), ("newbornHigh", 1.12)):
        people[key] = household(0, 50000, "floor", plan, ret=ret)
    weekly = fsum(10 * gross ** (w / 52) for w in range(retire * 52))
    seed = 1000 * gross ** retire
    close(round(weekly + seed), 4079437)
    close(round(people["newborn"]["nominal"]["earnings"]), 25554)
    close(round(people["age27"]["nominal"]["earnings"]), 22115)
    close(round(people["age27"]["nominal"]["balance"]), 3530458)
    close(round(people["age27Fixed"]["nominal"]["balance"]), 3252854)
    close(people["age27Prior"]["nominal"]["balance"], people["age27Fixed"]["nominal"]["balance"])
    curves = [fixed_curve(points / 1000) for points in range(70, 121, 5)]
    by_rate = {curve["rate"]: curve for curve in curves}
    close(by_rate[D["ret"]]["nominal"][retire], weekly + seed)
    close(round(by_rate[.10]["nominal"][retire]), 3157868)
    for curve in curves:
        worker = household(0, 50000, "floor", plan, ret=1 + curve["rate"])
        for view in ("nominal", "real2027"):
            close(curve[view][retire], worker[view]["balance"])
    result = dict(household=people, national=national_cases, baseYear=now,
                  retirementAge=retire,
                  nationalUnits="trillions", householdUnits="dollars",
                  pv2027Factor=price / discount[start], price2027Factor=price,
                  monthly=["earnings", "check"], treasuryFactor=price ** (end - now) / discount[end],
                  fixedCurve=curves)
    path = HERE / "finance.json"
    path.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(f"{checks} numeric comparisons passed. Wrote {path.name}.")


if __name__ == "__main__":
    verify()
