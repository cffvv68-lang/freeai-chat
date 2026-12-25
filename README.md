# FreeAI Chat

A simple AI chat app powered by the free [FreeAI](https://www.freeai.com) API
(OpenAI-compatible, streaming).

Two frontends share the same idea:

| Frontend | Files | Runs on |
|----------|-------|---------|
| **Web app** | `web_app.py`, `index.html`, `requirements.txt` | Any Python host (Render, localhost) |
| **Desktop app** | `chat_app.py`, `api_client.py` | Windows desktop (Tkinter, stdlib only) |

![Web UI](preview_web.png)

## Web app (Render-ready)

### Run locally

```powershell
$env:FREEAI_API_KEY="your_freeai_key"
$env:FREEAI_MODEL="auto/coding:free"      # optional
$env:FREEAI_BASE_URL="https://www.freeai.com/api/v1"   # optional
E:\Python\Python312\python.exe web_app.py
```

Open http://127.0.0.1:5000

### Environment variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `FREEAI_API_KEY` | *(required)* | FreeAI API key (set in Render dashboard, never commit it) |
| `FREEAI_BASE_URL` | `https://www.freeai.com/api/v1` | API base URL |
| `FREEAI_MODEL` | `auto/coding:free` | Model id (see `GET /models` on the API) |
| `FREEAI_SYSTEM_PROMPT` | helpful assistant prompt | System instruction |
| `PORT` | `5000` | Server port (Render sets this automatically) |

### Endpoints

- `GET /` - chat web UI
- `GET /healthz` - health check
- `GET /api/config` - current model + whether the API key is configured
- `POST /api/chat` - `{ "messages": [{"role": "user", "content": "..."}] }`
  streams NDJSON lines: `{"type":"delta","text":"..."}`, `{"type":"done","model":"..."}`,
  or `{"type":"error","message":"..."}`

### Deploy on Render (Web Service)

- Runtime: Python
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn web_app:app --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 120`
- Health check path: `/healthz`
- Env vars: `FREEAI_API_KEY` (required), `FREEAI_MODEL`, `FREEAI_SYSTEM_PROMPT` (optional)
- Plan: free (spins down after 15 min inactivity, cold start on next visit)

## Desktop app (local only)

```powershell
E:\Python\Python312\python.exe chat_app.py
```

- Dark Tkinter UI, no third-party packages.
- Settings dialog (base URL, API key, model with live refresh, system prompt, show reasoning).
- Streaming replies, Stop button, New Chat, 40-message context.
- API key is stored locally in `api_client.py` / `config.json` - do not publish those.

## Security note

Never commit API keys. The web app reads `FREEAI_API_KEY` from the environment.
