const fs = require('fs');
const base = 'c:/Users/Furb-X/Desktop/TMLScore Sturtup/app/static/';
const js = fs.readFileSync(base + 'js/app.js', 'utf8');
const html = fs.readFileSync(base + 'index.html', 'utf8');
const ids = [...new Set([...js.matchAll(/\$\('#([a-zA-Z0-9-]+)'\)/g)].map(m => m[1]))];
const missing = ids.filter(id => !html.includes('id="' + id + '"'));
console.log('IDs used in JS:', ids.length);
console.log('MISSING in HTML:', missing.length ? JSON.stringify(missing) : 'NONE');
// check classes used by renderers exist in css
const css = fs.readFileSync(base + 'css/style.css', 'utf8');
const classNames = [];
for (const m of js.matchAll(/className\s*=\s*['"]([^'"]+)/g)) {
  classNames.push(...m[1].split(/\s+/));
}
const missingCss = classNames.filter(c => c && !css.includes('.' + c));
console.log('CSS classes checked:', new Set(classNames).size);
console.log('CSS classes missing:', missingCss.length ? JSON.stringify([...new Set(missingCss)]) : 'NONE');
