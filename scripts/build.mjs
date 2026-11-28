// Assemble the static site in dist/: our own files from site/ plus the wllama runtime from npm.
import { createHash } from 'node:crypto';
import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';

rmSync('dist', { recursive: true, force: true });
mkdirSync('dist/vendor/wllama/wasm', { recursive: true });
cpSync('site', 'dist', { recursive: true });
cpSync('examples', 'dist/examples', { recursive: true });
cpSync('node_modules/@wllama/wllama/esm/index.js', 'dist/vendor/wllama/index.js');
cpSync('node_modules/@wllama/wllama/esm/wasm/wllama.wasm', 'dist/vendor/wllama/wasm/wllama.wasm');
cpSync('node_modules/@wllama/wllama/LICENCE', 'dist/vendor/wllama/LICENCE');

// Cache busting: GitHub Pages lets browsers cache files for 10 minutes, so a fresh index.html
// could otherwise run with a stale app.js. Add a content hash to every local asset URL.
const hash = (file) => createHash('sha256').update(readFileSync(file)).digest('hex').slice(0, 10);
let html = readFileSync('dist/index.html', 'utf8');
for (const asset of ['app.js', 'style.css']) {
  html = html.replace(`"${asset}"`, `"${asset}?v=${hash(`dist/${asset}`)}"`);
}
writeFileSync('dist/index.html', html);
console.log('Built dist/');
