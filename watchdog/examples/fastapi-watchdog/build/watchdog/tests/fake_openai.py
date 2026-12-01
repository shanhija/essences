"""A scripted OpenAI-compatible /v1/chat/completions server, for driving the real vibe CLI offline.

SCRIPT (env, JSON file path): a list of steps; each step is either
  {"text": "..."}                                   -> a final assistant message
  {"tool": "<name>", "args": {...}}                 -> one tool call
Requests are appended to REQLOG (jsonl). After the script runs out, it repeats the last step.
"""
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SCRIPT = json.load(open(os.environ["SCRIPT"]))
REQLOG = os.environ.get("REQLOG", "/tmp/vibe-fake/requests.jsonl")
state = {"i": 0}


def step():
    s = SCRIPT[min(state["i"], len(SCRIPT) - 1)]
    state["i"] += 1
    return s


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        body = json.dumps({"object": "list", "data": [{"id": "mistral-large-4", "object": "model"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        req = json.loads(self.rfile.read(n) or b"{}")
        with open(REQLOG, "a") as f:
            f.write(json.dumps({"path": self.path, "auth": self.headers.get("Authorization", "")[:12], "req": req}) + "\n")
        s = step()
        if "tool" in s:
            msg = {"role": "assistant", "content": None, "tool_calls": [{
                "id": f"call_{state['i']}", "type": "function",
                "function": {"name": s["tool"], "arguments": json.dumps(s["args"])}}]}
            finish = "tool_calls"
        else:
            msg = {"role": "assistant", "content": s["text"]}
            finish = "stop"
        usage = {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}
        if req.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            delta = {"role": "assistant"}
            if "tool_calls" in msg:
                delta["tool_calls"] = [{**msg["tool_calls"][0], "index": 0}]
            else:
                delta["content"] = msg["content"]
            for chunk in ({"choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
                          {"choices": [{"index": 0, "delta": {}, "finish_reason": finish}], "usage": usage}):
                chunk.update({"id": "x", "object": "chat.completion.chunk", "created": int(time.time()),
                              "model": req.get("model")})
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
            return
        body = json.dumps({"id": "x", "object": "chat.completion", "created": int(time.time()), "model": req.get("model"),
                           "choices": [{"index": 0, "message": msg, "finish_reason": finish}], "usage": usage}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
