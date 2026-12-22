// Exercise the built page in Chrome without contacting the public site.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const {pathToFileURL} = require('node:url');
const puppeteer = require('puppeteer-core');

const html = fs.readFileSync(path.resolve(__dirname, '../dist/index.html'), 'utf8');
const home = 'https://americanretirement.us/';
const errors = [];
const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'retirement-'));
const read = (page, selector) => page.$eval(selector, el => el.textContent.trim());
const set = (page, selector, value) => page.$eval(selector, (el, value) => {
  el.value = value;
  for (const type of ['input', 'change']) el.dispatchEvent(new Event(type, {bubbles:true}));
}, value);

async function open(browser, width, url, body = html) {
  const context = await browser.createBrowserContext();
  const page = await context.newPage();
  await page.setViewport({width, height: width < 500 ? 844 : 768});
  page.on('pageerror', e => errors.push(e.message));
  await page.setRequestInterception(true);
  page.on('request', req => {
    if (req.url().startsWith('data:') || req.url().startsWith('file:')) return req.continue();
    if (req.url() === home + 'favicon.ico') return req.respond({status:204});
    if (req.resourceType() === 'document' && req.url() === url.split('#')[0])
      return req.respond({contentType:'text/html', body});
    errors.push(req.url());
    return req.abort();
  });
  await page.goto(url);
  await page.evaluate(() => document.fonts.ready.then(() => true));
  return page;
}

// A drag can produce many inputs, but only its final value needs a projection.
async function checkSliders(browser, width) {
  const page = await open(browser, width, home + '#top');
  await page.evaluate(() => {
    const original = recalc;
    window.refreshes = 0;
    recalc = () => { window.refreshes++; original(); };
  });
  await page.click('#dollarLink');
  assert.equal(await page.evaluate(() => document.activeElement.id), 'dollarTitle');
  await page.keyboard.press('Tab');
  assert.equal(await page.evaluate(() => document.activeElement.id), 'dollarInfl');
  for (let i=0; i<3; i++) await page.keyboard.down('ArrowRight');
  assert.equal(await page.evaluate(() => window.refreshes), 0);
  await page.keyboard.up('ArrowRight');
  assert.equal(await page.evaluate(() => window.refreshes), 1);
  await page.click('#dollarDialog button');
  const inputs = await page.evaluate(() => {
    const misses = [];
    for (const el of document.querySelectorAll('input[type=range]')) {
      const output = document.getElementById(el.id === 'year' ? 'chosen' : 'v-' + el.id);
      const initial = el.value, label = output.textContent;
      if (initial === el.max) el.stepDown(); else el.stepUp();
      el.dispatchEvent(new Event('input', {bubbles:true}));
      if (output.textContent === label) misses.push(el.id);
      el.value = initial;
      el.dispatchEvent(new Event('input', {bubbles:true}));
      el.dispatchEvent(new Event('change', {bubbles:true}));
    }
    return [misses, window.refreshes];
  });
  assert.deepEqual(inputs, [[], 1]);
  await page.$eval('#game-infl', el => {
    el.value = '0.03';
    el.dispatchEvent(new Event('input', {bubbles:true}));
  });
  for (const id of ['infl','game-infl','rail-infl','dollarInfl'])
    assert.equal(await read(page, '#v-' + id), '3%');
  assert.equal(await page.evaluate(() => window.refreshes), 1);
  await page.$eval('#game-infl', el => el.dispatchEvent(new Event('change', {bubbles:true})));
  assert.equal(await page.evaluate(() => window.refreshes), 2);
  assert.equal(await read(page, '#childBalance'), '$615,202');
  await page.browserContext().close();
  console.log(width + 'px passed live slider labels and release-only projections');
}

async function check(browser, width) {
  const page = await open(browser, width, home + '?age=42&wage=110000&junk=unrelated#retirement');
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
  assert.equal(await page.$$eval('#story #returnTest', a => a.length), 1);
  assert.equal(await page.$$eval('#retirement input', a => a.length), 0);
  assert.equal(await page.$eval('#real', el => el.checked), true);
  assert.equal(await page.$eval('#returnTest', el => el.value), '0.105');
  assert.ok(await page.$('a[href="https://github.com/auto-network/american-retirement-plan"]'));
  assert.deepEqual(await page.$$eval('#horizons strong', rows => rows.map(r => r.textContent)),
    ['$5,300', '$7,717', '$11,237', '$23,826', '$50,516']);
  for (const [selector, expected] of Object.entries({
    '#childBalance':'$839,988', '#planMonthly':'$21,617', '#ssMonthly':'$3,680',
    '#monthlyDelta':'+$17,937/mo', '#annualTax':'$5,300'
  })) assert.equal(await read(page, selector), expected, selector);

  // Typical annual wage of $50,000 before economy-wide wage growth.
  assert.deepEqual(await page.evaluate(() => [18,20,30,40,50,60,62].map(a =>
    Math.round(careerWage(50000,a)))), [7881,31978,53174,60606,60504,56243,53042]);
  assert.equal(await read(page, '#headlineLabel'), 'Total savings at 65');
  assert.equal(await read(page, '#matched'), '$3,450,898');
  assert.equal(await read(page, '#floorBalance'), '$839,988');
  assert.equal(await read(page, '#moreAmount'), '+$2,610,910');
  await set(page, '#level', 0);
  assert.equal(await read(page, '#headlineLabel'), 'Projected balance at 65');
  assert.equal(await read(page, '#matched'), '$839,988');
  assert.ok(await page.$eval('#balances', el => el.hidden));
  await set(page, '#level', 106);
  assert.equal(await page.evaluate(() => employerDeposit(200,200)), 520);
  const checkDelay = async () => {
    const figures = selector => page.$$eval(selector, nodes =>
      nodes.map(el => [el.textContent, el.classList.contains('bad')]));
    const closing = await figures('#bottom .pair .figure');
    assert.equal(closing.length, 2);
    assert.deepEqual(await figures('#delayResult .figure'), closing);
  };
  // A crossover below the first plotted wage must not appear as a win.
  for (const real of [true, false]) {
    if (!real) await page.$eval('#real', el => el.click());
    for (let tick=70; tick<=120; tick+=5) {
      await set(page, '#returnTest', tick/1000);
      await checkDelay();
      const sentence = await read(page, '#bottomLine');
      const chart = await page.$eval('#wagePlot', el => el.getAttribute('aria-label'));
      if (tick <= 90) {
        assert.match(sentence, /pays less than Social Security at every wage shown/);
        assert.doesNotMatch(sentence, /beats|payroll taxes/);
        assert.match(chart, /Lower at every wage shown/);
      } else if (tick >= 115) {
        assert.match(sentence, /and beyond/);
        assert.match(chart, /Higher at every wage shown/);
      } else {
        const wage = await read(page, '#cutoff');
        assert.ok(chart.includes('Equal at about ' + wage + ' a year'));
        assert.ok(sentence.includes('up to ' + wage));
      }
    }
  }
  await page.$eval('#real', el => el.click());
  await set(page, '#returnTest', .105);
  assert.equal(await read(page, '#cutoff'), '$84,471');
  assert.equal(await read(page, '#bottomPayments'), '$8.1 trillion less');
  assert.equal(await read(page, '#bottomDelay'), '$44.1 trillion less');
  assert.equal(await read(page, '#assetCost'), '$9.2 trillion');
  assert.equal(await page.$$eval('#heat button', cells => cells.length), 60);
  await page.$eval('#heat [data-cell="45"]', el => el.click());
  assert.match(await read(page, '#cellDetail'), /\$6,667/);
  await set(page, '#wealth_per_dollar', 30);
  assert.match(await read(page, '#cellDetail'), /\$13,333/);
  assert.match(await read(page, '#bottomYears'), /25 years/);
  await set(page, '#wealth_per_dollar', 15);
  await set(page, '#choose', .021);
  assert.equal(await page.$eval('#game-takeup', el => el.value), '0.021');
  assert.ok(Math.abs(await page.evaluate(() => settings.takeup) - 21/53) < 1e-12);
  await set(page, '#game-takeup', .053);
  assert.equal(await page.$eval('#choose', el => el.value), '0.053');

  const star = async () => Boolean(await page.$('#gameTotals .generation svg'));
  assert.ok(await star());
  for (const [rate, duration] of [[.028, '1 year'], [.026, '2 years']]) {
    await set(page, '#game-rate_below', rate);
    for (const section of ['#outcome', '#gameTotals'])
      assert.equal(await read(page, section + ' .generation'),
        'A child born in 2027 would pay the transition tax for ' + duration + '.');
  }
  for (const rate of [.01, .032, .01]) {
    await set(page, '#game-rate_below', rate);
    assert.equal(await star(), rate === .032);
  }
  await set(page, '#age', 55);
  assert.equal(await read(page, '#monthlyDelta'), '−$1,286/mo');
  await set(page, '#wage', 110000);
  await set(page, '#name', 'Family + friends');
  await page.$eval('#real', el => el.click());
  await page.$eval('#share', el => el.click());
  const link = new URL(await page.$eval('#sharelink', el => el.value));
  assert.equal(link.origin + link.pathname, home);
  assert.ok(link.hash.startsWith('#game?'));
  assert.deepEqual([...link.searchParams], [['name','Family + friends']]);
  const plan = new URLSearchParams(link.hash.slice(6));
  assert.deepEqual([...plan.keys()].sort(),
    'budget cap growth infl rate rate_below ret seed_launch spending takeup wealth_per_dollar year'.split(' '));
  const legacy = new URL(home);
  plan.set('name',link.searchParams.get('name'));
  legacy.searchParams.set('plan',plan);
  legacy.hash='game';
  const results = await read(page, '#gameTotals');
  const client = await page.createCDPSession();
  await client.send('Page.setDownloadBehavior', {behavior:'allow', downloadPath:temp});
  await page.$eval('#save', el => el.click());
  const saved = path.join(temp, 'American-Retirement-Plan.html');
  for (let i=0; i<100 && !fs.existsSync(saved); i++) await new Promise(r => setTimeout(r, 50));
  assert.ok(fs.existsSync(saved));
  assert.deepEqual(await page.cookies(), []);
  await page.browserContext().close();

  for (const url of [link.href, legacy.href, pathToFileURL(saved).href]) {
    const recipient = await open(browser, width, url);
    assert.equal(await read(recipient, '#gameTotals'), results);
    assert.deepEqual(await recipient.evaluate(() => ['age','wage','name','game-rate_below','real']
      .map(id => {const n=document.getElementById(id); return n.type==='checkbox'?n.checked:n.value})),
      ['0','50000','Family + friends','0.01',false]);
    await recipient.browserContext().close();
  }
  fs.unlinkSync(saved);

  const alternate = html.replace(/"retirement_age":\s*65/, '"retirement_age":67');
  const later = await open(browser, width, home, alternate);
  assert.match(await read(later, '#story'), /Projected balance at age 67/);
  assert.equal(await later.$eval('#age', el => el.max), '66');
  assert.equal(await read(later, '#childBalance'), '$976,450');
  await later.browserContext().close();
  assert.deepEqual(errors, []);
  console.log(width + 'px passed defaults, transition goal, share, offline file and retirement age');
}

(async () => {
  const browser = await puppeteer.launch({executablePath:process.env.CHROME || '/usr/bin/google-chrome',
    args:process.env.CHROME_NO_SANDBOX === '1' ? ['--no-sandbox'] : []});
  try {
    for (const width of [390,1366]) {
      await checkSliders(browser,width);
      await check(browser,width);
    }
  } finally {
    await browser.close();
    fs.rmSync(temp, {recursive:true, force:true});
  }
})().catch(e => {console.error(e); process.exitCode=1});
