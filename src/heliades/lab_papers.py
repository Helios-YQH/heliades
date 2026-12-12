"""Local, hash-pinned PDF retrieval. The model provides terms, never URLs."""

import argparse
import json
import re
import sqlite3
import subprocess
from pathlib import Path
from urllib.request import urlopen

from .data import sha256
from .survey import digest


def pages(folder, sources, download=False):
    folder.mkdir(exist_ok=True, parents=True)
    for paper, info in sources.items():
        if not re.fullmatch(r"\d{4}\.\d{5}v\d+", paper):
            raise ValueError("invalid identifier")
        path = folder / (paper + ".pdf")
        if not path.exists() and download:
            with urlopen("https://arxiv.org/pdf/" + paper, timeout=90) as stream:
                raw = stream.read(50_000_001)
            if len(raw) > 50_000_000 or not raw.startswith(b"%PDF"):
                raise ValueError("unexpected payload")
            path.write_bytes(raw)
        if sha256(path) != info["sha256"]:
            raise ValueError("paper hash changed")
        result = subprocess.run(
            ["pdftotext", str(path.resolve()), "-"], capture_output=True, timeout=45, check=True, env={}
        )
        texts = result.stdout.decode().rstrip().split("\f")
        if len(texts) != info["pages"]:
            raise ValueError("page count changed")
        for page, text in enumerate(texts, 1):
            yield paper, page, " ".join(text.replace("-\n", "").split())


def search(corpus, query):
    words = list(dict.fromkeys(re.findall("[a-zA-Z]{3,}", query.lower())))[:8]
    if not words:
        raise ValueError("empty literature query")
    with sqlite3.connect(":memory:") as db:
        db.execute(
            "CREATE VIRTUAL TABLE pdf USING fts5(doc UNINDEXED,page UNINDEXED,body,tokenize='porter')"
        )
        db.executemany("INSERT INTO pdf VALUES(?,?,?)", corpus)
        hits = db.execute(
            """SELECT doc,page,snippet(pdf,2,'','',' … ',65),body FROM pdf
            WHERE pdf MATCH ? ORDER BY bm25(pdf),doc,page""",
            (" OR ".join('"' + w + '"' for w in words),),
        )
        found = {}
        for doc, page, excerpt, body in hits:
            if doc not in found:
                found[doc] = {
                    "id": f"{doc}#p{page}",
                    "excerpt": excerpt[:630],
                    "page_digest": digest(body),
                }
            if len(found) >= 3:
                break
    return list(found.values())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--sources", type=Path, default=Path("configs/lab/sources.json"))
    p.add_argument("--query")
    a = p.parse_args()
    corpus = list(pages(a.folder, json.loads(a.sources.read_text()), True))
    print([r["id"] for r in search(corpus, a.query)] if a.query else len(corpus))
