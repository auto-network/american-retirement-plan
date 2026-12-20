# How the model and site were reviewed

The author developed this proposal with AI assistance. Reviewers compared the Python and JavaScript projections, checked the cash flows independently and tested the assembled calculator at phone and desktop widths.

## Automated checks

Run `bash tests/models.sh` for the calculations and `npm test` for the built page. The browser test loads a local copy, including when it checks a link to a shared plan.

| Check | What it compares | Result |
|---|---|---|
| `verify_model.js` | The Python and JavaScript engines, year by year, across 33 settings | 46,695 checks, 0 failures |
| `verify_launch.py` | Model runs launched in 2027 and in 2028, compared with each other and with hand calculations | 84,877 comparisons, 0 failures |
| `verify_waiting.py` | Mortality, inheritance and spending. Money is conserved, and spending never changes taxes or support. | 69,453 comparisons, 0 failures |
| `verify_spending.py` | All twelve spending rules, both launch years | 83,235 comparisons, 0 failures |
| `finance.py` | Personal figures, account balances, discounting and financing dates, recomputed from direct cash flows. Public support comes from the engine. | 5,120 comparisons, 0 failures |
| `verify_multipliers.js` | Python and JavaScript spending comparisons with both tax ledgers held fixed | 17,916 checks, 0 failures |
| `site.cjs` | Defaults, seven personal earnings bands, the weekly employer minimum, wage comparisons at all 11 returns in both dollar views, contribution rate, asset test, cost of waiting, retirement age, transition goal, shared link, offline file and personal input privacy | Passed at 390 and 1366 pixels |

## Errors found by review and fixed

**Model**
- **Early recipients.** Recipients below the retirement age were paid every year to 2100, although no new claim can start before 65 after launch. Now only people already collecting at launch are paid.
- **The $1,000 seed.** It was priced in the wrong year's dollars, and a newborn's seed was dropped when the launch deposit was turned off. Both are corrected.
- **Launch deposits by age.** The launch deposit was spread evenly over ages 0–119, which gave people 65 and older 46% of it instead of about 18%. It now follows the population by age.
- **Survivors spending the money of the dead.** Pooled accounts let surviving members spend the balances of members who had died. Deaths are now modelled each year, and balances pass to heirs.
- **Inheritance never spent.** Inherited money was held apart and never spent. It now joins the heirs' own accounts and follows the same spending rule.
- **Disability tax.** The accounts were funded with the full 12.4%, including the 1.8% that pays for disability. They now replace only the 10.6% retirement and survivor tax.
- **Wealth test and account offset.** The $1-per-$15 reduction was applied before the payroll-funded limit, which made it about $0.74 per $15. What an account could pay was scaled down the same way. Both now reduce support dollar for dollar.
- **Employer's first $10.** A worker one step above the minimum briefly paid more and the employer less. The match now runs continuously from the first dollar.
- **Final tax year.** The last year collected a full year's tax and left an unneeded surplus. It now collects only what is needed.

**Figures on the site**
- **Monthly income.** Two pages gave the same person different monthly incomes. One divided a full year's investment gain by twelve; the other allowed for money leaving at midyear. Both now use the midyear withdrawal that keeps the savings' buying power.
- **One return.** Some lessons kept 10% after the reader chose another return, and the 10.5% default was first set in the page rather than in the model's inputs, so the audit described a different state. The return is now one setting in the inputs, used everywhere and audited.
- **Social Security above the wage cap.** The wage comparison let Social Security benefits keep rising above the cap. They now stop at the cap.
- **Payroll taxes over a career.** In future dollars, the total was valued at the last year's prices instead of the dollars actually paid each year. It now adds the dollars actually paid.
- **One year of payroll taxes.** The text and the chart grew the same payment from amounts in two different years' dollars. Both now start from the amount on screen.
- **Valuation dates.** Debt and savings were valued on different bases, and a transition cost was shown in 2100 dollars although it is paid mostly in the first two decades. They now share one basis, and the transition is shown at its 2027 value.

## Limits of this review

- Model reviews cannot show how readers understand the pages.
- Tests at phone widths use a desktop browser. They do not cover every device or screen reader.
- The model's limits are listed in [METHODS.md](METHODS.md#limits).
