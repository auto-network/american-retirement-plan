// Run the Worker with the D1 statements backed by a fresh local SQLite database.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import { respond } from '../worker.mjs';

const sql = new DatabaseSync(':memory:');
sql.exec(readFileSync('traffic.sql', 'utf8'));
const successfulWrites = [];
const db = {prepare: statement => ({
  bind: (...args) => ({run: () => {
    successfulWrites.push({statement,args});
    return sql.prepare(statement).run(...args);
  }})
})};
const page = '<title>The American Retirement Plan</title>';
const chrome = 'Mozilla/5.0 Chrome/150.0 Safari/537.36';
const iphone = 'Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/23A341';
const home = 'https://americanretirement.us/';
const day = new Date().toISOString().slice(0,10);

async function request(path, ua=chrome, ref='', extra={}, method='GET', storage=db) {
  const pending = [];
  const req = new Request(new URL(path, home), {method, headers:{'user-agent':ua, referer:ref, ...extra}});
  const res = respond(req, page, storage, {waitUntil: p => pending.push(p)});
  const plain = respond(req, page);
  assert.equal(res.status, plain.status);
  assert.deepEqual([...res.headers], [...plain.headers]);
  assert.equal(await res.text(), await plain.text());
  assert.equal(pending.length, method === 'GET' && res.status === 200 ? 1 : 0);
  await Promise.all(pending);
}

const rows = () => sql.prepare('SELECT * FROM daily').all().map(row => ({...row}));
await request('?name=Sample', iphone+' Twitter for iPhone/11.48', 'https://t.co/example');
await request('/', chrome, 'https://x.com.evil.example/');
await request('/', iphone, 'https://mobile.twitter.com/');
await request('/', 'Twitterbot/1.0', 'https://x.com/');
const initial = {day,browsers:3,named:1,from_x:2,x_previews:1,other_previews:0,automated:0,unknown:0};
assert.deepEqual(rows(),[initial]);

for (const path of ['http://americanretirement.us/','https://www.americanretirement.us/','/favicon.ico','/daily'])
  await request(path);
for (const method of ['HEAD','POST']) await request('/',chrome,'',{},method);
assert.deepEqual(rows(),[initial]);

await request('/index.html?plan=name%3DPrivateName%26wage%3D12345', chrome, 'https://x.com/post');
await request('/', iphone+' [FBAN/FBIOS]');
await request('/', 'Mozilla/5.0 (Linux; Android 13; CUBOT X50) Chrome/132 Safari/537.36');
await request('?name=My+retirement+plan', chrome, 'invalid');
await request('?ignored=private', chrome);
await request('/', 'Slackbot-LinkExpanding');
await request('/', 'Safari/601.2.4 facebookexternalhit/1.1 Facebot Twitterbot/1.0');
await request('/', 'Chrome/155 Googlebot/2.1');
await request('/', chrome,'',{'sec-purpose':'prefetch'});
await request('/', 'unknown');
await request('/', chrome,'',{'sec-fetch-dest':'iframe'});
assert.deepEqual(rows(),[
  {day,browsers:8,named:2,from_x:3,x_previews:1,other_previews:2,automated:2,unknown:2}
]);

// Check the captured storage calls outside the Worker's write-error handler.
assert.equal(successfulWrites.length,15);
for (const {statement,args} of successfulWrites) {
  assert.equal(statement,successfulWrites[0].statement);
  assert.equal(args.length,8);
  assert.equal(args[0],day);
  assert.ok(args.slice(1).every(value => value === 0 || value === 1));
}

// A failed write must leave the response unchanged and receive no personal data.
const writes = [];
const failed = {prepare:statement => ({bind:(...args) => ({run:async () => {
  writes.push({statement,args});
  throw Error('unavailable');
}})})};
await request('?other=IgnoredValue&name=PrivateName',chrome,'https://x.com/PrivatePost',
  {cookie:'PrivateCookie','cf-connecting-ip':'192.0.2.42'},'GET',failed);
assert.equal(writes.length,1);
assert.equal(writes[0].statement,successfulWrites[0].statement);
assert.deepEqual(writes[0].args,[day,1,1,1,0,0,0,0]);
assert.doesNotMatch(writes[0].statement,/Private|192\.0\.2|IgnoredValue|Chrome/);
sql.close();
console.log('Passed aggregate counts, X referrals, preview separation, one daily row and failed writes');
