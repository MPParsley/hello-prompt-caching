# hello-prompt-caching

A "Hello World" for [Claude prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching),
built with GitHub Actions and published on GitHub Pages.

`cacher.py` asks Claude (`claude-opus-5-5`) four questions that all share one large, frozen system
prompt carrying a `cache_control` breakpoint:

- request 1 **writes** the system prompt to the cache (`cache_creation_input_tokens`)
- requests 2–4 **read** it from the cache (`cache_read_input_tokens`) at a fraction of the price

The usage and cost of every call are rendered into `site/index.html`, which the workflow deploys to Pages.

## Setup

1. **Secret:** Settings → Secrets and variables → Actions → New repository secret
   `ANTHROPIC_API_KEY`. (Without it the page shows a placeholder.)
2. **Pages:** Settings → Pages → Build and deployment → Source: **GitHub Actions**.
3. Push to `main` or run the **Prompt cacher** workflow manually (Actions tab).
   It also runs every Monday.

## Run locally

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...
python cacher.py   # writes site/index.html and site/data.json
```

## Notes

- The cached prefix must stay byte-identical: no timestamps or random content in the system prompt.
- The minimum cacheable prefix on Claude Opus 5.5 is 512 tokens; the handbook prompt is ~2K tokens.
- Requests use server-side refusal fallbacks (`fallbacks: "default"`), so a safety-classifier
  decline is retried on a fallback model instead of failing.
