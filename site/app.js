import { Wllama } from './vendor/wllama/index.js';

const $ = (id) => document.getElementById(id);

// ---------------------------------------------------------------------------
// The shared, frozen prefix. It must be byte-identical between requests:
// no timestamps, no random order. That is what makes it cacheable.
// ---------------------------------------------------------------------------
function buildSystemPrompt() {
  const days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'];
  const audiences = ['colleagues', 'customers', 'robots', 'cats', 'managers', 'interns'];
  const traits = ['curiosity', 'patience', 'code', 'coffee', 'energy', 'kindness'];
  const rules = [];
  let n = 1;
  for (const day of days) {
    for (const who of audiences) {
      rules.push(
        `Rule ${n}: On ${day}, greet ${who} with "Hello, World!" followed by a compliment about their ` +
        `${traits[n % traits.length]}. If they do not respond within ${(n % 5) + 1} seconds, wave and say "Hello again, World!".`
      );
      n++;
    }
  }
  return [
    'You are HelloBot, the friendly assistant of Hello Corp.',
    'Answer in one short, cheerful sentence, based only on the Hello Corp Greeting Handbook below.',
    '',
    '# Hello Corp Greeting Handbook',
    '',
    ...rules,
    '',
    '## Philosophy',
    'Every program starts with "Hello, World!" and so does every good day. A greeting is a tiny cache of kindness:',
    'you write it once and everyone can read it many times, cheaply.',
  ].join('\n');
}

const SYSTEM_PROMPT = buildSystemPrompt();
const QUESTIONS = [
  'Say hello world in the style of the handbook.',
  'How should I greet a robot on Monday?',
  'What do I say to a cat on Friday?',
];

// Allow ?model=<url to a .gguf> to try any other model.
const params = new URLSearchParams(location.search);
if (params.get('model')) {
  const opt = new Option(`Custom: ${params.get('model')}`, params.get('model'));
  $('model').add(opt, 0);
  $('model').value = opt.value;
}

$('system-prompt').textContent = SYSTEM_PROMPT;
$('sys-chars').textContent = SYSTEM_PROMPT.length.toLocaleString('en');

const wllama = new Wllama({ default: './vendor/wllama/wasm/wllama.wasm' });
const results = [];
let busy = false;

function setStatus(text) { $('status').textContent = text; }

function setBusy(value) {
  busy = value;
  const loaded = wllama.isModelLoaded();
  $('run').disabled = value || !loaded;
  $('reset').disabled = value || !loaded;
  $('load').disabled = value;
  $('model').disabled = value;
  for (const el of $('ask').elements) el.disabled = value;
}

// ---------------------------------------------------------------------------
// Model loading
// ---------------------------------------------------------------------------
$('load').addEventListener('click', async () => {
  setBusy(true);
  $('progress').hidden = false;
  try {
    if (wllama.isModelLoaded()) await wllama.exit();
    setStatus('Downloading model…');
    await wllama.loadModelFromUrl($('model').value, {
      n_ctx: 4096,
      n_parallel: 1, // one slot, so every request lands on the same KV cache
      progressCallback: ({ loaded, total }) => {
        const pct = total ? Math.round((loaded / total) * 100) : 0;
        $('progress').value = pct;
        setStatus(`Downloading model… ${pct}%`);
      },
    });
    setStatus('Model loaded. Run the experiment!');
    $('ask-card').hidden = false;
  } catch (err) {
    console.error(err);
    setStatus(`Could not load the model: ${err.message ?? err}`);
  } finally {
    $('progress').hidden = true;
    setBusy(false);
  }
});

// ---------------------------------------------------------------------------
// One request
// ---------------------------------------------------------------------------
async function ask(question, cachePrompt) {
  const started = performance.now();
  const res = await wllama.createChatCompletion({
    messages: [
      { role: 'system', content: SYSTEM_PROMPT }, // stable prefix -> cacheable
      { role: 'user', content: question },         // volatile suffix
    ],
    cache_prompt: cachePrompt,
    max_tokens: 48,
    temperature: 0,
  });
  const wallMs = performance.now() - started;
  const timings = res.timings ?? {};
  const promptTokens = res.usage?.prompt_tokens ?? 0;
  const cachedTokens = res.usage?.prompt_tokens_details?.cached_tokens ?? timings.cache_n ?? 0;
  return {
    question,
    answer: (res.choices?.[0]?.message?.content ?? '').trim(),
    cachePrompt,
    promptTokens,
    cachedTokens,
    prefillMs: timings.prompt_ms ?? wallMs,
  };
}

// ---------------------------------------------------------------------------
// Rendering
// ---------------------------------------------------------------------------
function badge(r) {
  if (!r.cachePrompt) return '<span class="badge off">cache off</span>';
  if (r.cachedTokens > 0) return '<span class="badge hit">cache hit</span>';
  return '<span class="badge write">cache write</span>';
}

const esc = (s) => s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const fmtMs = (ms) => (ms >= 1000 ? `${(ms / 1000).toFixed(2)} s` : `${Math.round(ms)} ms`);
const avg = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;

function render() {
  $('table-wrap').hidden = results.length === 0;
  $('rows').innerHTML = results.map((r, i) => `
    <tr>
      <td>${i + 1}</td>
      <td>${badge(r)}</td>
      <td><strong>${esc(r.question)}</strong><br><span class="answer">${esc(r.answer)}</span></td>
      <td class="num">${r.promptTokens.toLocaleString('en')}</td>
      <td class="num">${r.cachedTokens.toLocaleString('en')}</td>
      <td class="num">${fmtMs(r.prefillMs)}</td>
    </tr>`).join('');

  const off = results.filter((r) => !r.cachePrompt).map((r) => r.prefillMs);
  const hit = results.filter((r) => r.cachePrompt && r.cachedTokens > 0).map((r) => r.prefillMs);
  $('stats').hidden = !(off.length || hit.length);
  $('avg-off').textContent = off.length ? fmtMs(avg(off)) : '–';
  $('avg-hit').textContent = hit.length ? fmtMs(avg(hit)) : '–';
  $('speedup').textContent = off.length && hit.length ? `${(avg(off) / avg(hit)).toFixed(1)}×` : '–';
}

async function runAndShow(question, cachePrompt) {
  setStatus(`${cachePrompt ? 'Cache on' : 'Cache off'}: "${question}"…`);
  results.push(await ask(question, cachePrompt));
  render();
}

$('run').addEventListener('click', async () => {
  setBusy(true);
  try {
    for (const q of QUESTIONS) await runAndShow(q, true);  // 1st writes the prefix, the rest hit
    for (const q of QUESTIONS) await runAndShow(q, false); // baseline: full prefill every time
    setStatus('Done. Compare the prefill times of the cache hits and the cache-off rows.');
  } catch (err) {
    console.error(err);
    setStatus(`Error: ${err.message ?? err}`);
  } finally {
    setBusy(false);
  }
});

$('reset').addEventListener('click', () => { results.length = 0; render(); });

// "Ask (cache on)" is the submit button, so the Enter key also asks with the cache on.
$('ask').addEventListener('submit', (e) => { e.preventDefault(); askOwn(true); });
$('ask-off').addEventListener('click', () => askOwn(false));

async function askOwn(cachePrompt) {
  if (busy || !wllama.isModelLoaded()) return;
  if (!$('ask').reportValidity()) return;
  setBusy(true);
  try {
    await runAndShow($('question').value, cachePrompt);
    setStatus('Done.');
  } catch (err) {
    console.error(err);
    setStatus(`Error: ${err.message ?? err}`);
  } finally {
    setBusy(false);
  }
}

// ---------------------------------------------------------------------------
// Tabs (#code in the URL opens the code tab) and the code example
// ---------------------------------------------------------------------------
const TABS = ['browser', 'code'];
function showTab(name) {
  for (const t of TABS) {
    $(`tab-${t}`).hidden = t !== name;
    $(`tab-btn-${t}`).setAttribute('aria-selected', String(t === name));
  }
}
for (const t of TABS) {
  $(`tab-btn-${t}`).addEventListener('click', () => {
    showTab(t);
    history.replaceState(null, '', t === 'browser' ? location.pathname + location.search : '#code');
  });
}
showTab(location.hash === '#code' ? 'code' : 'browser');

fetch('examples/openai_prompt_caching.py')
  .then((r) => (r.ok ? r.text() : Promise.reject(new Error(r.statusText))))
  .then((code) => { $('code-openai').textContent = code; })
  .catch(() => { $('code-openai').textContent = 'Could not load the example. Use the Download link.'; });

$('copy-code').addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText($('code-openai').textContent);
    $('copy-code').textContent = 'Copied';
  } catch {
    $('copy-code').textContent = 'Copy failed';
  }
  setTimeout(() => { $('copy-code').textContent = 'Copy'; }, 1500);
});

// Expose for automated smoke tests.
window.__hello = { wllama, results, SYSTEM_PROMPT };
