#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""拉取论文到 Heliades/papers/

用法:
  python fetch_paper.py --arxiv 2607.13549 [--arxiv 2501.01234 ...]
  python fetch_paper.py --search "LLM agent telescope" [--max 10] [--download 5]
  python fetch_paper.py --url https://example.org/x.pdf [--name short-name]

产物: 上级目录的 papers/<id>.pdf, papers/index.md 追加一行
"""
import argparse
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # Heliades
PAPERS = ROOT / "papers"                               # Heliades/papers
INDEX = PAPERS / "index.md"
ATOM = "http://export.arxiv.org/api/query"
NS = {
    "a": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
}
UA = "heliades-paper-fetcher/1.0"


def http_get(url: str, timeout: int = 90) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def normalize_id(raw: str) -> str:
    s = raw.strip()
    s = re.sub(r"^https?://arxiv\.org/(abs|pdf)/", "", s)
    s = re.sub(r"^arxiv:\s*", "", s, flags=re.I)
    s = re.sub(r"\.pdf$", "", s)
    return s


def text_of(el, path: str) -> str:
    n = el.find(path, NS)
    if n is None or n.text is None:
        return ""
    return " ".join(n.text.split())


def fetch_meta(arxiv_id: str) -> dict | None:
    url = f"{ATOM}?id_list={urllib.parse.quote(arxiv_id)}"
    try:
        root = ET.fromstring(http_get(url))
    except Exception as e:  # noqa: BLE001
        print(f"  ! metadata failed: {e}", file=sys.stderr)
        return None
    entry = root.find("a:entry", NS)
    if entry is None:
        return None
    return {
        "id": text_of(entry, "a:id").rsplit("/", 1)[-1] or arxiv_id,
        "title": text_of(entry, "a:title"),
        "authors": [
            a.find("a:name", NS).text.strip()
            for a in entry.findall("a:author", NS)
            if a.find("a:name", NS) is not None
        ],
        "published": text_of(entry, "a:published")[:10],
        "summary": text_of(entry, "a:summary"),
        "comment": text_of(entry, "arxiv:comment"),
        "journal_ref": text_of(entry, "arxiv:journal_ref"),
        "categories": [c.get("term") for c in entry.findall("a:category", NS)],
    }


def append_index(meta: dict) -> None:
    if not INDEX.exists():
        INDEX.write_text(
            "# 论文清单\n\n| id | 标题 | 年 | 引入日 | 轨道 |\n|---|---|---|---|---|\n",
            encoding="utf-8",
        )
    line = (
        f"| [{meta['id']}](https://arxiv.org/abs/{meta['id']}) "
        f"| {meta['title'].replace('|', '/')} "
        f"| {meta['published'][:4]} | {date.today().isoformat()} | |\n"
    )
    with INDEX.open("a", encoding="utf-8") as f:
        f.write(line)


def download(arxiv_id: str) -> bool:
    arxiv_id = normalize_id(arxiv_id)
    meta = fetch_meta(arxiv_id)
    if meta is None:
        print(f"  ! {arxiv_id}: 元数据为空（ID 可能不存在）")
        return False
    safe = meta["id"].replace("/", "_")
    pdf_path = PAPERS / f"{safe}.pdf"
    if not pdf_path.exists():
        print(f"  · 下载 PDF {meta['id']} ...")
        try:
            pdf_path.write_bytes(http_get(f"https://arxiv.org/pdf/{meta['id']}"))
        except Exception as e:  # noqa: BLE001
            print(f"  ! PDF 下载失败: {e}")
            return False
    else:
        print(f"  · PDF 已存在，跳过下载: {pdf_path.name}")
    append_index(meta)
    print(f"  ✓ {meta['title'][:80]}")
    print(f"    -> {pdf_path.name}")
    return True


def build_query(query: str) -> str:
    """用户输入 -> arXiv search_query。短语用引号包，多词默认 AND 组合。"""
    q = query.strip()
    if q.startswith('"') and q.endswith('"'):
        return f"all:{q}"
    terms = [t for t in re.split(r"\s+", q) if t]
    return " AND ".join(f"all:{t}" for t in terms)


def search(query: str, max_results: int, download_n: int) -> None:
    q = urllib.parse.quote(build_query(query))
    url = f"{ATOM}?search_query={q}&start=0&max_results={max_results}&sortBy=relevance"
    root = ET.fromstring(http_get(url))
    entries = root.findall("a:entry", NS)
    if not entries:
        print("没有结果。")
        return
    print(f"检索: {query}  ->  {len(entries)} 条\n")
    ids = []
    for i, e in enumerate(entries, 1):
        aid = text_of(e, "a:id").rsplit("/", 1)[-1]
        title = text_of(e, "a:title")
        pub = text_of(e, "a:published")[:10]
        print(f"{i:2d}. [{aid}] {pub}  {title[:95]}")
        ids.append(aid)
    if download_n:
        print(f"\n下载前 {download_n} 篇：")
        for aid in ids[:download_n]:
            download(aid)


def from_url(url: str, name: str | None) -> None:
    name = name or url.rstrip("/").rsplit("/", 1)[-1].replace(".pdf", "")
    name = re.sub(r"[^\w.\-]+", "_", name)
    out = PAPERS / f"{name}.pdf"
    print(f"  · 下载 {url} ...")
    out.write_bytes(http_get(url))
    print(f"  ✓ -> {out.name}（{out.stat().st_size/1e6:.1f} MB，无 arXiv 元数据）")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arxiv", nargs="+", default=[])
    ap.add_argument("--search", default=None)
    ap.add_argument("--max", type=int, default=10)
    ap.add_argument("--download", type=int, default=0)
    ap.add_argument("--url", default=None)
    ap.add_argument("--name", default=None)
    a = ap.parse_args()
    PAPERS.mkdir(parents=True, exist_ok=True)
    if a.arxiv:
        ok = sum(download(x) for x in a.arxiv)
        print(f"\n完成: {ok}/{len(a.arxiv)}")
    elif a.search:
        search(a.search, a.max, a.download)
    elif a.url:
        from_url(a.url, a.name)
    else:
        ap.print_help()
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
