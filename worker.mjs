// The calculator and its assets are self-contained. Never forward a visitor's request.
import { countPage } from './traffic.mjs';

const original = 'The American Retirement Plan';

function planTitle(query) {
  const params = query.has('plan') ? new URLSearchParams(query.get('plan')) : query;
  const name = (params.get('name') || '').replace(/[<>&"\u0000-\u001f]/g,'').slice(0,45).trim();
  if (!name || name === 'My retirement plan') return original;
  return name + ' Plan to Save Social Security';
}

export function respond(request, page, db, ctx) {
  const url = new URL(request.url);
  const headers = {'Cache-Control':'no-store', 'Referrer-Policy':'no-referrer'};
  if (request.method !== 'GET' && request.method !== 'HEAD')
    return new Response(null, {status:405, headers:{...headers, Allow:'GET, HEAD'}});
  if (url.hostname === 'www.americanretirement.us' || url.protocol === 'http:')
    return new Response(null, {status:301, headers:{...headers, Location:'https://americanretirement.us' + url.pathname + url.search}});
  if (url.pathname !== '/' && url.pathname !== '/index.html')
    return new Response(null, {status:404, headers});
  const title = planTitle(url.searchParams);
  if (ctx && request.method === 'GET') {
    // Keep the page available if the aggregate count fails. Never log the request.
    ctx.waitUntil(countPage(request.headers, title !== original, db).catch(() => {}));
  }
  const body = request.method === 'HEAD' ? null : title === original ? page :
    page.replace(/(<title>|<meta (?:property="og:title"|name="twitter:title") content=")The American Retirement Plan/g,
      (_, prefix) => prefix + title);
  return new Response(body, {headers:{...headers, 'Content-Type':'text/html; charset=utf-8'}});
}
