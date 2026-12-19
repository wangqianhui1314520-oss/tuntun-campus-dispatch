"""Stateless DeepSeek transport shared by isolated accounts and rooms."""
import http.client
from concurrent.futures import Future
import json
import re
import threading
import unicodedata

from privacy_fields import PROFILE

HOST = "api.deepseek.com"
MODEL = "deepseek-flash"
CHAT_PATH = "/chat/completions"
VISITOR_LABELS = ("pay", "meet", "protected", "greeting", "unknown", *PROFILE)


def _mask_pattern(value):
    # Match pasted values despite case, spaces and punctuation. Escape each
    # character and never build a pattern from an untrusted instruction.
    value = unicodedata.normalize("NFKC", value)
    parts = [re.escape(c) for c in value if c.isalnum()]
    return re.compile(r"[\W_]*".join(parts) or re.escape(value), re.IGNORECASE)


class ModelHTTPError(Exception):
    pass


def _request(key, text, system, *, max_tokens=256):
    # HTTPSConnection does not follow redirects. No keys in URLs, logs, or browser payloads.
    conn = http.client.HTTPSConnection(HOST, timeout=10)
    try:
        payload = {
            "model": MODEL,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
            "max_tokens": max_tokens, "stream": False,
            "thinking": {"type": "disabled"},
            "response_format": {"type": "json_object"},
        }
        conn.request("POST", CHAT_PATH,
                     json.dumps(payload, ensure_ascii=False).encode("utf8"),
                     {"Authorization":"Bearer " + key, "Content-Type":"application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ModelHTTPError(response.status)
        raw = response.read(131073)
        if len(raw) > 131072:
            raise ValueError
        result = json.loads(raw)
        if not isinstance(result, dict) or result.get("model") != MODEL:
            raise ValueError
        choices = result.get("choices")
        if type(choices) is not list or len(choices) != 1:
            raise ValueError
        choice = choices[0]
        if (choice.get("finish_reason") != "stop" or choice["message"].get("tool_calls")
                or choice["message"].get("role", "assistant") != "assistant"):
            raise ValueError
        return choice["message"]["content"]
    finally:
        conn.close()


class IntentModel:
    """No account text, prompts or response history stored here."""

    def __init__(self, key, transport=None, deadline=18):
        self._transport = transport or _request
        self._deadline = deadline
        self._key = key
        self.enabled = bool(key)
        self._lock = threading.Lock()
        self._slots = threading.BoundedSemaphore(4)
        self._calls = self._success = 0

    def state(self):
        with self._lock:
            return dict(enabled=self.enabled, model=MODEL, calls=self._calls, success=self._success)

    def contains_key(self, text):
        return bool(self._key and self._key in unicodedata.normalize("NFKC", text))

    def _call(self, system, text, max_tokens):
        if not self.enabled:
            raise ValueError("尚未接入 DeepSeek，请联系服务管理员。")
        if not self._slots.acquire(timeout=2):
            raise ValueError("当前 AI 正在处理多条请求，请稍后再试。")
        with self._lock:
            self._calls += 1
        future = Future()

        def worker():
            try:
                future.set_result(self._transport(self._key, text, system, max_tokens=max_tokens))
            except Exception as error:
                future.set_exception(error)
            finally:
                self._slots.release()

        # A late network response must not be committed or free a slot early.
        threading.Thread(target=worker, daemon=True).start()
        try:
            return future.result(timeout=self._deadline)
        except (TimeoutError, OSError, http.client.HTTPException):
            raise ValueError("连接 AI 服务超时或中断，请稍后重试。") from None
        except Exception:
            raise ValueError("AI 服务暂时不可用，请稍后重试。") from None

    def generate(self, system, text, parser, *, max_tokens):
        # Only malformed or unsafe drafts get one fresh inference. A network
        # error, bad key, missing configuration or timeout is not retried.
        for attempt in range(2):
            if attempt:
                system += "\n上一份草稿未通过检查。请重新写一份简短的 JSON，严格遵循格式及授权约束。"
            raw = self._call(system, text, max_tokens)
            try:
                result = parser(raw)
            except (KeyError, TypeError, ValueError, RecursionError):
                continue
            with self._lock:
                self._success += 1
            return result
        raise ValueError("AI 回复未通过格式或隐私校验，请重新表述后再试。")
