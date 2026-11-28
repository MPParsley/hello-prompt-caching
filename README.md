# hello-prompt-caching

A "Hello World" for **prompt caching**, with an LLM that runs entirely in your browser.
No server, no API key: the page loads a small model (SmolLM2, GGUF) from Hugging Face and runs it with
[wllama](https://github.com/ngxson/wllama), llama.cpp compiled to WebAssembly.

## What it shows

Every question is sent with the same long system prompt (the "Hello Corp Greeting Handbook").

1. **Cache on:** the first request prefills the whole prompt and keeps its KV cache (*cache write*).
   The next requests share the system prompt prefix, so only the new question tokens are processed (*cache hit*).
2. **Cache off** (`cache_prompt: false`): the same questions, with a full prefill every time, as a baseline.

The page shows per request how many prompt tokens were reused from the cache and the prefill time,
plus the average speed-up. You can also ask your own questions.

This is the same principle as prompt caching in hosted APIs: put large, stable content first and the
changing part last; any change in the prefix invalidates the cache after it.

## Further reading

- Gim et al., [*Prompt Cache: Modular Attention Reuse for Low-Latency Inference*](https://arxiv.org/abs/2311.04934),
  MLSys 2024. The paper that named the technique.
- Kwon et al., [*Efficient Memory Management for Large Language Model Serving with PagedAttention*](https://arxiv.org/abs/2309.06180)
  (vLLM), SOSP 2023. Basis of vLLM's automatic prefix caching.
- Zheng et al., [*SGLang: Efficient Execution of Structured Language Model Programs*](https://arxiv.org/abs/2312.07104)
  (RadixAttention), 2023. Automatic reuse of the longest shared prefix.
- Gu et al., [*Auditing Prompt Caching in Language Model APIs*](https://arxiv.org/abs/2502.07776), 2025.
  Cache hits are measurably faster, which leaks information when a cache is shared between users.

## In code

The **In code** tab (`#code`) shows [`examples/openai_prompt_caching.py`](examples/openai_prompt_caching.py):
two OpenAI API calls that share a ~2,000-token system prompt. OpenAI caches prompts of 1,024+ tokens
automatically; the second call reports `cached_tokens` > 0.

## Deploy (GitHub Actions + Pages)

1. Settings → Pages → Build and deployment → Source: **GitHub Actions**.
2. Push to `main` (or run the **Deploy to GitHub Pages** workflow by hand).

The workflow runs `npm ci && npm run build`, which copies `site/` and the wllama runtime from npm into
`dist/`, and publishes `dist/` to Pages.

## Run locally

```bash
npm ci
npm run build
python3 -m http.server -d dist 8000   # open http://localhost:8000
```

Try another model with `?model=<url-to-a-.gguf>`, e.g. any small instruct model on Hugging Face.

## Files

- `site/index.html`, `site/style.css`: the page
- `site/app.js`: system prompt, model loading, the experiment and the results table
- `examples/openai_prompt_caching.py`: the code example shown in the second tab
- `scripts/build.mjs`: assembles `dist/` (with cache-busting hashes for `app.js` and `style.css`)
- `.github/workflows/pages.yml`: build and deploy
