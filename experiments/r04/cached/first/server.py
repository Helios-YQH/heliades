import json,time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
rows={x['id']:x for x in json.load(open('../work/experiments/r04/observations.json'))}
Path('native/catalog.json').write_text(json.dumps([{k:x[k] for k in ('id','domain','difficulty')} for x in rows.values()]))
seen=set()
class Handler(BaseHTTPRequestHandler):
 def do_POST(self):
    ids=json.loads(self.rfile.read(min(10000,int(self.headers['Content-Length']))))
    if not isinstance(ids,list) or not all(isinstance(k,str) and k in rows for k in ids) or len(seen.union(ids))>300:
        self.send_error(400)
        return
    seen.update(ids)
    response=[rows[k] for k in ids]
    with open('queries.jsonl','a') as f:print(json.dumps(dict(time=time.time(),ids=ids,response=response)),file=f)
    self.send_response(200)
    self.end_headers()
    self.wfile.write(json.dumps(response).encode())
HTTPServer(('127.0.0.1',8799),Handler).serve_forever()
