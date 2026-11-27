// Assemble the static site in dist/: our own files from site/ plus the wllama runtime from npm.
import { cpSync, mkdirSync, rmSync } from 'node:fs';

rmSync('dist', { recursive: true, force: true });
mkdirSync('dist/vendor/wllama/wasm', { recursive: true });
cpSync('site', 'dist', { recursive: true });
cpSync('node_modules/@wllama/wllama/esm/index.js', 'dist/vendor/wllama/index.js');
cpSync('node_modules/@wllama/wllama/esm/wasm/wllama.wasm', 'dist/vendor/wllama/wasm/wllama.wasm');
cpSync('node_modules/@wllama/wllama/LICENCE', 'dist/vendor/wllama/LICENCE');
console.log('Built dist/');
