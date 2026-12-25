"""Local bounded DeepSeek chat relay. Never writes request or response content."""
import argparse
import json
import ssl
import os
import threading
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("--key-file", type=Path, required=True)
p.add_argument("--ledger", type=Path, required=True)
p.add_argument("--port", type=int, default=8761)
p.add_argument("--max-requests", type=int, default=20)
p.add_argument("--max-input-bytes", type=int, default=600000)
p.add_argument("--max-output-tokens", type=int, default=32768)
args = p.parse_args()
secret = args.key_file.read_text().strip()
assert secret
context = ssl.create_default_context(cafile=os.environ.get("CODEX_PROXY_CERT"))
lock = threading.Lock()
calls = size = reserved = 0

def log(record):
    with args.ledger.open("a") as f:
        f.write(json.dumps(record) + "\n")

class Relay(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send_json(self, status, data):
        body=json.dumps(data).encode()
        self.send_response(status); self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/models", "/v1/models"):
            self.send_json(200, {"object":"list","data":[{"id":"deepseek-flash","object":"model"}]})
        else: self.send_json(404, {"error":{"message":"unsupported endpoint"}})

    def do_POST(self):
        global calls, size, reserved
        if self.path not in ("/chat/completions", "/v1/chat/completions"):
            self.send_json(404, {"error":{"message":"unsupported endpoint"}}); return
        length=int(self.headers.get("Content-Length",0))
        if length <= 0 or length > args.max_input_bytes:
            self.send_json(413, {"error":{"message":"request size limit"}}); return
        body=json.loads(self.rfile.read(length))
        with lock:
            cap=min(8192, int(body.get("max_tokens") or 8192), args.max_output_tokens-reserved)
            if calls >= args.max_requests or size+length > args.max_input_bytes or cap <= 0:
                self.send_json(429, {"error":{"message":"R01 fixed budget exhausted"}}); return
            calls+=1; size+=length; reserved+=cap; number=calls
            log({"event":"request","id":number,"request_bytes":length,"reserved_output_tokens":cap})
        body["model"]="deepseek-flash"; body["max_tokens"]=cap
        body.pop("max_completion_tokens",None)
        body["thinking"]={"type":"disabled"}
        if body.get("stream"): body["stream_options"]={"include_usage":True}
        req=urllib.request.Request("https://api.deepseek.com/chat/completions",
            data=json.dumps(body).encode(),headers={"Authorization":"Bearer "+secret,"Content-Type":"application/json"})
        try:
            with urllib.request.urlopen(req,context=context,timeout=100) as r:
                self.send_response(r.status); self.send_header("Content-Type",r.headers.get("Content-Type","application/json"))
                self.end_headers()
                usage=None
                if body.get("stream"):
                    for line in r:
                        self.wfile.write(line); self.wfile.flush()
                        if line.startswith(b"data: "):
                            try: usage=json.loads(line[6:]).get("usage") or usage
                            except (ValueError,AttributeError): pass
                else:
                    result=r.read(); usage=json.loads(result).get("usage")
                    self.wfile.write(result)
                with lock: log({"event":"response","id":number,"status":r.status,"usage":usage})
        except urllib.error.HTTPError as error:
            with lock: log({"event":"response","id":number,"status":error.code})
            self.send_json(error.code, {"error":{"message":"DeepSeek rejected request","status":error.code}})
        except (OSError,ValueError) as error:
            with lock: log({"event":"failure","id":number,"type":type(error).__name__})

ThreadingHTTPServer(("127.0.0.1",args.port),Relay).serve_forever()
