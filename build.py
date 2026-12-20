"""Build the self-contained site from its template, calculator, data and assets."""
import base64
from pathlib import Path

root = Path(__file__).resolve().parent
site = root / 'site'
model = root / 'model' / 'site'
page = (site / 'index.html').read_text()
for file in [root / 'LICENSE', model / 'inputs.json', model / 'model.js', *sorted((site / 'assets').iterdir())]:
    key = '{{' + file.name + '}}'
    if key not in page:
        continue
    if file.suffix in {'.woff2', '.webp'}:
        data = base64.b64encode(file.read_bytes()).decode('ascii')
    else:
        data = file.read_text()
    page = page.replace(key, data)
if '{{' in page:
    raise ValueError('Missing calculator source or site asset')
out = root / 'dist'
out.mkdir(exist_ok=True)
(out / 'index.html').write_text(page)
