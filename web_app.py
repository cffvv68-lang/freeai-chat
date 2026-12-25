"""FreeAI Chat - Render-ready web server (Flask).

Serves the chat UI (index.html) and streams AI replies as NDJSON
from the FreeAI OpenAI-compatible API.

Environment variables:
  FREEAI_BASE_URL       default: https://www.freeai.com/api/v1
  FREEAI_API_KEY        required for chat
  FREEAI_MODEL          default: auto/coding:free
  FREEAI_SYSTEM_PROMPT  default: "You are a helpful assistant..."
  PORT                  default: 5000 (set automatically by Render)
"""

import json
import os

import requests
from flask import Flask, Response, jsonify, request, send_from_directory, stream_with_context

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_BASE_URL = "https://www.freeai.com/api/v1"
DEFAULT_MODEL = "auto/coding:free"
DEFAULT_SYSTEM_PROMPT = "You are a helpful assistant. Answer clearly and concisely."
MAX_CONTEXT_MESSAGES = 40
MAX_CONTENT_CHARS = 8000
UPSTREAM_TIMEOUT = (15, 120)  # (connect, read) seconds

app = Flask(__name__)


def get_settings():
    return {
        "base_url": (os.environ.get("FREEAI_BASE_URL") or DEFAULT_BASE_URL).strip().rstrip("/"),
        "api_key": (os.environ.get("FREEAI_API_KEY") or "").strip(),
        "model": (os.environ.get("FREEAI_MODEL") or DEFAULT_MODEL).strip(),
        "system_prompt": (os.environ.get("FREEAI_SYSTEM_PROMPT") or DEFAULT_SYSTEM_PROMPT).strip(),
    }


def friendly_error(status, detail=""):
    if status == 401:
        message = "Invalid API key on the server."
    elif status == 403:
        message = "Access denied by the AI server."
    elif status == 404:
        message = "AI model or endpoint not found."
    elif status == 429:
        message = "Rate limit reached. Please wait a moment and try again."
    elif status >= 500:
        message = "AI server error (%d). Please try again." % status
    else:
        message = "Request failed (HTTP %d)." % status
    if detail:
        message += " " + str(detail)[:200]
    return message


def clean_messages(raw):
    messages = []
    if not isinstance(raw, list):
        return messages
    for item in raw[-MAX_CONTEXT_MESSAGES:]:
        if not isinstance(item, dict) or item.get("role") not in ("user", "assistant"):
            continue
        content = item.get("content")
        if isinstance(content, str) and content.strip():
            messages.append({"role": item["role"], "content": content[:MAX_CONTENT_CHARS]})
    return messages


def ndjson(payload):
    return json.dumps(payload, ensure_ascii=False) + "\n"


@app.get("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")


@app.get("/healthz")
def healthz():
    return jsonify({"status": "ok"})


@app.get("/api/config")
def api_config():
    settings = get_settings()
    return jsonify({"model": settings["model"], "configured": bool(settings["api_key"])})


@app.post("/api/chat")
def api_chat():
    settings = get_settings()
    if not settings["api_key"]:
        return jsonify({"error": "Server is missing FREEAI_API_KEY. Set it in the environment."}), 500

    body = request.get_json(silent=True) or {}
    messages = clean_messages(body.get("messages"))
    if not messages:
        return jsonify({"error": "Message is empty."}), 400

    payload = []
    if settings["system_prompt"]:
        payload.append({"role": "system", "content": settings["system_prompt"]})
    payload.extend(messages)

    def generate():
        upstream = None
        try:
            upstream = requests.post(
                settings["base_url"] + "/chat/completions",
                headers={
                    "Authorization": "Bearer " + settings["api_key"],
                    "Content-Type": "application/json",
                    "Accept": "text/event-stream",
                    "User-Agent": "freeai-web-chat/1.0",
                },
                json={"model": settings["model"], "messages": payload, "stream": True},
                stream=True,
                timeout=UPSTREAM_TIMEOUT,
            )

            if upstream.status_code >= 400:
                detail = ""
                try:
                    err = upstream.json()
                    err = err.get("error", err) if isinstance(err, dict) else err
                    detail = err.get("message", "") if isinstance(err, dict) else str(err)
                except ValueError:
                    detail = upstream.text[:200]
                yield ndjson({"type": "error", "message": friendly_error(upstream.status_code, detail)})
                return

            used_model = settings["model"]
            produced = False
            for raw_line in upstream.iter_lines(decode_unicode=True):
                line = (raw_line or "").strip()
                if not line or line.startswith(":"):
                    continue
                if line.startswith("data:"):
                    line = line[5:].strip()
                if line == "[DONE]":
                    break
                try:
                    chunk = json.loads(line)
                except ValueError:
                    continue
                if chunk.get("model"):
                    used_model = chunk["model"]
                choice = (chunk.get("choices") or [{}])[0]
                delta = choice.get("delta") or choice.get("message") or {}
                text = delta.get("content") or ""
                if text:
                    produced = True
                    yield ndjson({"type": "delta", "text": text})

            if produced:
                yield ndjson({"type": "done", "model": used_model})
            else:
                yield ndjson({"type": "error", "message": "The model returned an empty response. Please try again."})
        except requests.exceptions.Timeout:
            yield ndjson({"type": "error", "message": "The AI server timed out. Please try again."})
        except requests.exceptions.RequestException:
            yield ndjson({"type": "error", "message": "Could not reach the AI server. Please try again."})
        except Exception:
            yield ndjson({"type": "error", "message": "Unexpected server error while streaming the reply."})
        finally:
            if upstream is not None:
                upstream.close()

    return Response(
        stream_with_context(generate()),
        mimetype="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
