"""Small DeepSeek JSON client for an explicitly invoked, capped pilot."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

MODEL = os.environ.get("HELIADES_MODEL", "deepseek-flash")
MAX_TURNS = 8
MAX_OUTPUT_TOKENS = 512
MAX_REQUEST_BYTES = 12_000
# Peak USD per million tokens, conservatively counting cache hits as misses.
INPUT_RATE = 0.30
OUTPUT_RATE = 1.20


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def complete(key, messages):
    payload = json.dumps({
        "model": MODEL,
        "messages": messages,
        "thinking": {"type": "disabled"},
        "response_format": {"type": "json_object"},
        "max_tokens": MAX_OUTPUT_TOKENS,
        "temperature": 0,
    }, ensure_ascii=False).encode("utf-8")
    if len(payload) > MAX_REQUEST_BYTES:
        raise ValueError("model context exceeded the request size limit")
    req = Request("https://api.deepseek.com/chat/completions", data=payload,
                  headers={"Content-Type": "application/json"})
    req.add_unredirected_header("Authorization", f"Bearer {key}")
    try:
        with build_opener(_NoRedirect()).open(req, timeout=45) as response:
            body = json.loads(response.read(128_000))
    except HTTPError as exc:
        exc.close()
        raise ValueError(f"DeepSeek returned HTTP {exc.code}") from None
    except (URLError, TimeoutError):
        raise ValueError("DeepSeek connection failed or timed out") from None
    try:
        choice = body["choices"][0]
        usage = {key: int(body["usage"][key]) for key in ("prompt_tokens", "completion_tokens")}
        return choice["message"]["content"], usage
    except (KeyError, IndexError, TypeError, ValueError):
        raise ValueError("DeepSeek response is missing content or usage") from None


def estimate_usd(usage):
    return (usage["prompt_tokens"] * INPUT_RATE + usage["completion_tokens"] * OUTPUT_RATE) / 1_000_000
