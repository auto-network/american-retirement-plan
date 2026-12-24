# The American Retirement Plan

A proposal to replace the retirement part of Social Security with a personal retirement account for every American. The site explains it with an interactive walkthrough and a national model you can test.

**Site** [americanretirement.us](https://americanretirement.us)

The calculator illustrates a proposed policy. Results depend on the assumptions you select.

## The plan in brief

- **Accounts.** Every American's account starts with a $1,000 seed. Everyone saves at least $10 a week, and for anyone with a job the employer pays that $10.
- **Matching.** You choose how much of your wages to save, up to 5.3% of wages below the Social Security wage cap. Your employer matches every dollar from the first one, until its own deposits, including its $10 a week, reach 5.3%.
- **Taxes.** Contributions, investment gains and withdrawals are tax-free.
- **Retirement.** Withdrawals start at 65, and your family inherits what is left.
- **What it replaces.** The accounts replace the 10.6% payroll tax that funds Social Security retirement and survivor benefits today. The 1.8% disability insurance tax continues unchanged.
- **Today's retirees** keep, at most, the benefit that payroll taxes can fund, minus $1 a year for every $15 of net worth outside the new account.
- **Paying for the switch.** The model uses two temporary taxes.
  - 3.2% on wages below the cap, taken out of the 10.6%.
  - 6.4% on wages above the cap.
- **When the taxes end.** At these defaults, the last tax is a partial year in 2043, so a child born in 2027 starts work after the tax ends. That date does not include income tax revenue lost because contributions are deductible and withdrawals are untaxed (see [docs/METHODS.md](docs/METHODS.md)).

[docs/PLAN.md](docs/PLAN.md) has every rule. [docs/METHODS.md](docs/METHODS.md) explains the model, [docs/SOURCES.md](docs/SOURCES.md) lists its sources, and [docs/REVIEW.md](docs/REVIEW.md) describes how it was checked.

**What the national figures assume.** Every worker saves the full matched amount, and investments return a steady 10.5% a year before inflation, the S&P 500's average from 1959 through 2025. Fewer savers or lower returns mean smaller balances and longer transition taxes. Both can be changed on the site.

## Build the calculator

Python 3.12 builds the page without any external packages. Run the following command from the repository root.

```sh
python3 build.py
```

Open `dist/index.html` in a browser. The build combines the template and assets in `site/` with the model and assumptions in `model/site/`. The calculator works offline. On the hosted site, shared links point to [americanretirement.us](https://americanretirement.us/).

## Reproduce the checks

Use Node.js 22 and Python 3.12. Set `CHROME` to the path of your Chrome or Chromium executable if it differs from `/usr/bin/google-chrome`.

```sh
npm ci --ignore-scripts
npm run build
bash tests/models.sh
npm test
```

The calculation checks compare `model/model.py` with `model/site/model.js`. The audit in `audit/finance.py` reconstructs the cash flows and writes `audit/finance.json`. The browser checks use the built HTML. The manual GitHub workflow runs the checks on main and publishes the built page with worker.mjs to Cloudflare Workers. It requires the CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_D1_DATABASE_ID variables and the CLOUDFLARE_API_TOKEN secret. Before the first deployment, run [traffic.sql](traffic.sql) in the D1 database to create the table for daily totals.

## Privacy and sharing

The calculator uses browser session storage. It sets no cookies and loads no tracking scripts. Shared links omit your personal wage, age and contribution. The national settings and dollar preference follow the # in new links and stay in the browser. Older links send the plan settings in the query string.

Choose a public plan name. The host receives it and includes it in the page title and social previews. Anyone with the link can read the plan. Sharing services may cache previews.

The Worker has request logging and tracing disabled. We count daily page requests, named links, preview requests and X referrals without saving visitor identifiers, IP addresses, plan names, settings, full links or referrers. Cloudflare may record IP addresses in [security events](https://developers.cloudflare.com/waf/analytics/security-events/).

## License

The original software, documentation and illustrations use the [MIT License](LICENSE). See the [asset notices](THIRD_PARTY.md) for fonts, illustrations and data.
