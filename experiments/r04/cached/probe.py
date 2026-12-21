import urllib.request,json
def probe(ids):
    return json.load(urllib.request.urlopen('http://127.0.0.1:8800/',data=json.dumps(ids).encode(),timeout=5))
