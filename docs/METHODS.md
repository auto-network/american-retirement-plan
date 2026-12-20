# Methods

The [Python model](../model/model.py) and [browser model](../model/site/model.js) read the same [inputs](../model/site/inputs.json). The verification scripts compare the two projections year by year. The model tracks national cash flows in billions of 2026 dollars. [SOURCES.md](SOURCES.md) lists the data sources.

## Data

| Input | Source |
|---|---|
| Payroll, scheduled benefits, program income and Treasury real yields, 2027–2100 | [2026 Social Security Trustees Report](https://www.ssa.gov/oact/tr/2026/), intermediate assumptions |
| Earnings by age, and claiming ages | [SSA Annual Statistical Supplement](https://www.ssa.gov/policy/docs/statcomps/supplement/) |
| Wage distribution | [SSA wage statistics](https://www.ssa.gov/cgi-bin/netcomp.cgi), 2023 |
| Net worth of retirees | Federal Reserve, [Changes in U.S. Family Finances from 2019 to 2022](https://www.federalreserve.gov/publications/files/scf23.pdf#page=18) (Survey of Consumer Finances 2022). Lognormal with the median for families headed by someone aged 65–74 ($410,000). The spread (sigma 1.55) is a model assumption chosen to approximate the survey's distribution. |
| Mortality | SSA 2023 period life table; men and women from equal starting weights |
| Population at launch | 340 million in total, 280 million under 65, and 3.6 million births a year |
| Removing the wage cap | [SSA Office of the Chief Actuary](https://www.ssa.gov/oact/solvency/provisions/tables/table_run137.html): a 12.4% tax on wages above the cap with no added benefit |

## Assumptions

Readers can change most of these defaults on the site.

- **Returns.** Investments return 10.5% a year before inflation. That is the average annual return of the S&P 500 with dividends reinvested from 1959 through 2025. The return is the same every year. Eligible funds may charge up to 0.1% a year in fees and expenses, and the model assumes none. One return applies everywhere on the site, from the first lesson to the national model. It can be changed from 7% to 12% in steps of 0.5%.
- **Economy.** Inflation is 2.5% and real wage growth is 1.2%.
- **Work.** People start work at 18 and retire at 65. Hours worked do not change when the payroll tax ends.
- **Saving.**
  - By default, every worker saves the maximum their employer will match. The national contribution slider scales participation. The fraction of workers saving the full amount equals the selected rate divided by 5.3%. Employers deposit the weekly minimum for the rest. Shared plans store the fraction of workers saving the full amount.
  - The $10 weekly minimum rises with inflation in the national figures. The personal example uses a fixed $10 each week.
- **Wealth test.**
  - 60% of retirees file jointly and split net worth equally with a spouse.
  - The same net-worth distribution applies at every wage level.
  - Cell shading illustrates how common each combination is among retirement benefit recipients aged 65 and older in the Federal Reserve’s 2025 Survey of Consumer Finances (`scf2025s.zip` and `scfp2025excel.zip`). The calculation splits nonnegative household wealth equally between partners and scales annual benefits by the opening payroll coverage ratio. It uses survey weights across all five imputations and counts recipients within $50,000 of the indicated wealth and $2,500 of the indicated benefit. Shading varies with the square root of that count relative to the busiest cell. These weights affect only the display.
- **Launch deposit by age.**
  - Age 0 is the year's 3.6 million births.
  - Ages 1–64 follow life-table survivors, scaled to the other 276.4 million people under 65.
  - Ages 65 and older follow life-table survivors, scaled to the 60 million people in that group.

## Social Security baseline

- Each year's cost is the Trustees' projected cost of retirement and survivor benefits, including administration. Part of each benefit returns to the government as income tax, so the model subtracts an estimate of that tax: the program's non-payroll income, assigned in proportion to the retirement and survivor share of costs. It does not calculate each recipient's tax.
- These benefits are funded by 10.6 of the 12.4 payroll tax points.
- The site shows the yearly gaps two ways:
  - added up after adjusting for inflation, without interest: $81.1 trillion in 2027 dollars ($492 trillion in 2100 dollars);
  - borrowed by the Treasury at the Trustees' projected rates: $971.0 trillion of debt with interest in 2100.

## Accounts

- Accounts are tracked by birth year, wage group and saving choice.
- Wage deposits are the national payroll allocated by age. During the transition tax years, deposits total 10.6% minus the below-cap rate. The $10 weekly minimum is added for people without wages.
- Deaths each year follow the life table. Each balance passes to the person's children, assumed to be 30 years younger (with a minimum age of zero), in the same group, after that year's spending.

## Spending in retirement

- By default, each retirement-age group withdraws the larger of two amounts, limited to its balance:
  - its benefit gap: the payroll-funded benefit minus public support;
  - the real investment gain on its balance, which keeps the balance's purchasing power intact.
- Other rules can be chosen in the site's Preferences:
  - the benefit gap only;
  - at least 1%, 2%, 3% or 4% of the balance;
  - 1.5, 2, 3, 4 or 5 times the payroll-funded benefit, minus public support;
  - a level payment that spends the balance over 21 years.
- The choice never changes public support, taxes, debt or the last tax year.

## Personal examples

- The personal lessons follow one newborn who saves $10 a week from birth to 65, at the selected return.
- **Earnings by age.** For personal account projections, the typical wage is the average across ages 18–64 before wage growth. For each age band, divide 2023 taxable earnings by the number of workers in [SSA tables 4.B13 and 4.B5](https://www.ssa.gov/policy/docs/statcomps/supplement/2025/4b.html). Scale the results so the 47 annual weights average one. The under-20 group represents ages 18–19. These averages describe workers of different ages in one year. An individual's earnings may follow a different path.
- **Contributions.** Apply the weight for each year's age, then wage growth and the annual wage cap. Even if the employer's percentage falls below $10 a week, the employer deposits $10 a week. The one-year payroll example uses the selected typical wage. The national projection still allocates total payroll by age.
- **Monthly income.** Each year the account withdraws, at midyear, the largest amount that leaves its buying power unchanged at year end. Monthly income is one twelfth of that withdrawal. Withdrawing it never spends the savings.
- **Social Security for comparison.** The full scheduled benefit for a job paying $50,000 a year today, with wages rising 1.2% a year above inflation, after the national average tax on benefits in the claim year.
- At the defaults the newborn has $839,988 at 65 in 2027 buying power ($4,079,437 in future dollars). The account pays $5,262 a month against Social Security's $3,680.
- **Wage comparison.** For wages from $25,000 to $200,000, the site compares the same monthly income with the Social Security benefit at that wage. Benefits stop rising at the wage cap. At the defaults, $10 a week pays more than Social Security up to a wage of $84,471. Over a career at that wage, the retirement and survivor payroll taxes the plan replaces add up to $712,703 in 2027 dollars, without interest.

## Support for today's retirees

- Support starts from the benefit payroll taxes can fund for that year.
- People already retired at launch have almost nothing in the new account, so nothing is subtracted for it. The account deduction applies to people who retire later.
- Then two amounts are subtracted, and support stops at zero:
  - what the person's new account could pay, dollar for dollar. That amount is the level real payment that would spend the account from 65 to 86.
  - $1 a year for every $15 of net worth.

## Transition financing

- One ledger holds each year's support to today's retirees and the $1,000 seeds, less the two transition taxes.
- The Treasury borrows at the Trustees' projected real yields.
- Taxes are collected until the reserve covers every remaining payment modelled through 2100. The final year collects only the share of a full year's tax that is needed, with the same fraction on both rates. Lower taxes in that year raise deposits. The calculation repeats until the final year and its share stop changing.
- Seed costs are gross. Under the plan no one receives two federal seeds. Children born in 2025–2026 may already hold the existing federal $1,000 at launch, and some 2027–2028 newborns may receive it under current law. The data do not show how many, so the model counts every seed and does not subtract them.

## Valuation

- A total of national payments over many years is the sum of each year's real amount times that year's discount factor. The discount factor uses the Trustees' projected Treasury rates. The total is then carried to the selected year, or to the end of 2027, at the same rates and 2.5% inflation.
- A balance at a date is shown in that date's dollars, or divided by inflation to give 2027 buying power.
- The cumulative shortfall adds the inflation-adjusted yearly gaps without interest. The career payroll tax comparison also omits interest. It sums each payment in 2027 purchasing power or in the dollars paid that year.

## National comparison

- With 2027 dollars selected, savings appear on two different bases, on purpose:
  - in the combined comparison, the balance is discounted to the end of 2027, like the payments it is added to;
  - in the separate savings view, the balance is adjusted for inflation only (2027 buying power).

  For example, the same projected 2100 balance has a present value of $283.05 trillion and purchasing power of $1,324.1 trillion at the default settings.

- For any end year, the site compares two totals, both valued at the same date:
  - what the plan has paid to retirees (withdrawals plus public support), plus the savings still held;
  - the Social Security benefits that payroll taxes could fund over the same years.
- Money paid out leaves the balance, so nothing is counted twice.

## Cost of waiting

- The plan is run twice, once starting in 2027 and once in 2028. Each run solves its own taxes and support.
- The result is the difference in account balances at the end of 2100. Payments to retirees are reported separately.
- It describes one pair of start years. It is not an annual loss.

## Limits

- **Lost income tax.** The transition ledger does not include income tax revenue lost because contributions are deductible and withdrawals are untaxed. Including it would lengthen the transition taxes.
- **Full saving.** National balances assume every worker saves the full matched amount. Lower participation gives smaller balances and longer transition taxes.
- **Steady returns.** Real returns vary from year to year. The model does not price market risk.
- **Wealth and wages.** Net worth is independent of wages in the model.
- **Pooled groups.** Accounts are pooled within groups. There are no individual family trees or death dates.
- **Population.**
  - Births and the population projection follow the inputs and do not respond to the plan.
  - The launch-age estimate follows the life table and does not capture differences in generation size.
- **Wider economy.** The model does not estimate effects on economic output or on other household saving.
