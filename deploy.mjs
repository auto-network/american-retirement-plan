// Publish only the verified calculator and handler. Domain bindings are managed separately.
import { readFile } from 'node:fs/promises';
const { CLOUDFLARE_ACCOUNT_ID: account, CLOUDFLARE_API_TOKEN: token } = process.env;
if (!account || !token) throw new Error('Missing deployment credentials');
const data = new FormData();
data.set('metadata', JSON.stringify({
  main_module: 'main.mjs',
  compatibility_date: '2026-01-01',
  observability: {
    enabled:false, logs:{enabled:false, invocation_logs:false}, traces:{enabled:false},
    redact_query_string:true
  }
}));
const main = "import page from './index.html';\nimport { respond } from './worker.mjs';\n" +
  "export default { fetch(request) { return respond(request, page); } };\n";
for (const [file, content, type] of [
  ['main.mjs', main, 'application/javascript+module'],
  ['worker.mjs', await readFile('worker.mjs'), 'application/javascript+module'],
  ['index.html', await readFile('dist/index.html'), 'text/plain']
]) data.set(file, new Blob([content], {type}), file);
const response = await fetch('https://api.cloudflare.com/client/v4/accounts/' +
  account + '/workers/scripts/american-retirement-plan', {
    method:'PUT', headers:{Authorization:'Bearer ' + token}, body:data
  });
const result = await response.json();
if (!response.ok || !result.success)
  throw new Error('Worker upload failed (HTTP ' + response.status + '): ' +
    result.errors.map(e => e.code).join(', '));
console.log('Worker published', result.result.deployment_id);
