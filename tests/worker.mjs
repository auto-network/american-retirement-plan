import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { respond } from '../worker.mjs';
const html = readFileSync('dist/index.html','utf8');
const home = 'https://americanretirement.us/';
const site = 'The American Retirement Plan';
const legacy = name => '?'+new URLSearchParams({plan:new URLSearchParams({ret:'.09',name})});
const cases = [
  ['',site], ['?name=',site], [legacy('My retirement plan'),site],
  [legacy('Test'),'Test Plan to Save Social Security'],
  ['?name=Jeremy','Jeremy Plan to Save Social Security'],
  ['?name=Family+%2B+friends','Family + friends Plan to Save Social Security'],
  ['?name=Jeremy%27s',"Jeremy's Plan to Save Social Security"],
  ['?name=Sarah%E2%80%99s','Sarah’s Plan to Save Social Security'],
  ['?name=Jos%C3%A9+%2B+%24%24','José + $$ Plan to Save Social Security'],
  ['?name='+'A'.repeat(80),'A'.repeat(45)+' Plan to Save Social Security'],
  ['?name=%22%3E%3Cscript%3E%0a','script Plan to Save Social Security']
];
for (const [path,title] of cases) {
  const res = respond(new Request(home+path),html);
  assert.equal(res.status,200);
  assert.equal(res.headers.get('cache-control'),'no-store');
  assert.equal(res.headers.get('referrer-policy'),'no-referrer');
  assert.equal(res.headers.has('set-cookie'),false);
  const body = await res.text();
  assert.ok(body.includes('<title>'+title+'</title>'));
  for (const tag of ['property="og:title"', 'name="twitter:title"'])
    assert.ok(body.includes('<meta '+tag+' content="'+title+'">'));
  assert.ok(title === site ? body === html : body.replaceAll(title,site) === html);
}
const www = respond(new Request('https://www.americanretirement.us/?name=Test'),html);
assert.equal(www.headers.get('location'),home+'?name=Test');
assert.equal(respond(new Request(home+'missing'),html).status,404);
assert.equal(await respond(new Request(home,{method:'HEAD'}),html).text(),'');
console.log('Passed '+cases.length+' metadata cases, redirect, missing path and HEAD');
