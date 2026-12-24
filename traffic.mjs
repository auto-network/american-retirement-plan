function client(headers) {
  const ua = headers.get('user-agent') || '';
  // Mixed preview signatures (including iMessage) can also contain Twitterbot.
  if (/facebookexternalhit|Facebot|LinkedInBot|Slackbot|Discordbot|TelegramBot|WhatsApp|SkypeUriPreview/i.test(ua))
    return 'otherPreview';
  if (/Twitterbot/i.test(ua)) return 'xPreview';
  if (/bot(?:\/|$)|\bbot\b|crawler|spider|headless|curl\/|wget\//i.test(ua) ||
      /prefetch|prerender/i.test([headers.get('purpose'),headers.get('sec-purpose')].join(' ')))
    return 'automated';
  const iosWebView = /\b(iPhone|iPad|iPod)\b.*AppleWebKit\/.*Mobile\//i.test(ua);
  if ((headers.get('sec-fetch-dest') || 'document') === 'document' &&
      (headers.get('sec-fetch-mode') || 'navigate') === 'navigate' &&
      (iosWebView || /Firefox\/|Chrome\/|Safari\/|CriOS\/|FxiOS\//i.test(ua))) return 'browser';
  return 'unknown';
}

function referredByX(value) {
  if (!value) return false;
  try {
    const url = new URL(value);
    return /^https?:$/.test(url.protocol) && /(^|\.)(x\.com|twitter\.com|t\.co)$/i.test(url.hostname);
  } catch { return false; }
}

const increment = `INSERT INTO daily
  (day, browsers, named, from_x, x_previews, other_previews, automated, unknown)
  VALUES (?, ?, ?, ?, ?, ?, ?, ?)
  ON CONFLICT(day) DO UPDATE SET
    browsers=browsers+excluded.browsers, named=named+excluded.named,
    from_x=from_x+excluded.from_x, x_previews=x_previews+excluded.x_previews,
    other_previews=other_previews+excluded.other_previews,
    automated=automated+excluded.automated, unknown=unknown+excluded.unknown`;

export async function countPage(headers, named, db) {
  const type = client(headers);
  const browser = type === 'browser';
  // Never pass the request, visitor details or arbitrary strings to storage.
  await db.prepare(increment).bind(
    new Date().toISOString().slice(0,10), +browser, +(browser && named),
    +(browser && referredByX(headers.get('referer'))),
    +(type === 'xPreview'), +(type === 'otherPreview'), +(type === 'automated'), +(type === 'unknown')
  ).run();
}
