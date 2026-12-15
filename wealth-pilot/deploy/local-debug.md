# Local DeepSeek debugging

Configure `app.env` with `DEEPSEEK_API_KEY`, `DEEPSEEK_BASE_URL` (OpenAI-compatible
base URL ending in `/v1`), `MODEL_NAME=ext-deepseek-v4-flash` and `REASONING_EFFORT=none`.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt 'cryptography<47'
.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

Open http://127.0.0.1:8000/. Business data lives in MySQL; read caches live in Redis
(configured in `app.env`, with in-process memory fallback when Redis is unavailable).
Financial data and web-search features require their own credentials configured
through the variables listed in `app.env.example`.

Existing SenseNova-named configuration symbols are compatibility aliases; with
`DEEPSEEK_API_KEY` configured, both report and chat traffic use DeepSeek.
