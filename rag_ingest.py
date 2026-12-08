"""Ingestion + chunking + hybrid (BM25 + dense) RRF retrieval with re-ranking."""
from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import zlib
from collections import Counter
from typing import Dict, List

MAX_FILE_BYTES = 5 * 1024 * 1024
MIN_FILES = 3
SUPPORTED = {".txt", ".md", ".json", ".csv", ".pdf"}


# --------------------------------------------------------------------------- #
# 1. Document loading
# --------------------------------------------------------------------------- #
def _read_text(path: str) -> str:
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _flatten_json(obj, prefix: str = "") -> List[str]:
    """Turn JSON into 'path: value' lines so keys stay searchable next to their values."""
    lines: List[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            lines += _flatten_json(v, f"{prefix}.{k}" if prefix else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            lines += _flatten_json(v, f"{prefix}[{i}]")
    else:
        lines.append(f"{prefix}: {obj}")
    return lines


def _parse_json(path: str) -> str:
    return "\n".join(_flatten_json(json.loads(_read_text(path))))


def _parse_csv(path: str) -> str:
    rows = csv.DictReader(io.StringIO(_read_text(path)))
    return "\n".join("; ".join(f"{k}: {v}" for k, v in row.items() if v not in (None, "")) for row in rows)


def _parse_pdf(path: str) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as e:
        raise ValueError("PDF support requires `pip install pypdf`.") from e
    return "\n".join((p.extract_text() or "") for p in PdfReader(path).pages)


_PARSERS = {".txt": _read_text, ".md": _read_text, ".json": _parse_json, ".csv": _parse_csv, ".pdf": _parse_pdf}


def load_documents(file_paths: List[str]) -> List[Dict]:
    """Validate and parse files -> [{'doc_id','filename','size_bytes','text'}]."""
    if not isinstance(file_paths, (list, tuple)) or len(file_paths) < MIN_FILES:
        raise ValueError(f"At least {MIN_FILES} files are required; got "
                         f"{len(file_paths) if isinstance(file_paths, (list, tuple)) else 0}.")
    docs = []
    for i, path in enumerate(file_paths, 1):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"File not found: {path}")
        ext = os.path.splitext(path)[1].lower()
        if ext not in SUPPORTED:
            raise ValueError(f"Unsupported file type '{ext}' for {path}. Supported: {sorted(SUPPORTED)}")
        size = os.path.getsize(path)
        if not size < MAX_FILE_BYTES:
            raise ValueError(f"{os.path.basename(path)} is {size} bytes; limit is < {MAX_FILE_BYTES} (5MB).")
        try:
            text = _PARSERS[ext](path)
        except (json.JSONDecodeError, csv.Error) as e:
            raise ValueError(f"Could not parse {os.path.basename(path)}: {e}") from e
        docs.append({"doc_id": f"doc_{i}", "filename": os.path.basename(path),
                     "size_bytes": size, "text": text})
    return docs


# --------------------------------------------------------------------------- #
# 2. Overlapping chunking (sizes are in characters, snapped to word boundaries)
# --------------------------------------------------------------------------- #
def chunk_documents(docs: List[Dict], chunk_size: int = 400, overlap: int = 80) -> List[Dict]:
    if chunk_size <= 0 or not 0 <= overlap < chunk_size:
        raise ValueError("Require chunk_size > 0 and 0 <= overlap < chunk_size.")
    chunks: List[Dict] = []
    for doc in docs:
        text = re.sub(r"[ \t]+", " ", doc["text"]).strip()
        n, start, idx = len(text), 0, 0
        while start < n:
            end = min(start + chunk_size, n)
            if end < n:  # snap back to whitespace, but keep at least half a chunk
                ws = text.rfind(" ", start + chunk_size // 2, end)
                ws = max(ws, text.rfind("\n", start + chunk_size // 2, end))
                end = ws if ws > start else end
            piece = text[start:end].strip()
            if piece:
                cid = f"{doc['doc_id']}_chunk_{idx}"
                chunks.append({"chunk_id": cid, "id": cid, "doc_id": doc["doc_id"],
                               "filename": doc["filename"], "text": piece})
                idx += 1
            if end >= n:
                break
            nxt = end - overlap
            nxt = text.find(" ", nxt) + 1 if nxt > start and text.find(" ", nxt) != -1 else nxt
            start = nxt if nxt > start else end  # always make progress
    return chunks


# --------------------------------------------------------------------------- #
# 3. Hybrid retrieval: BM25 + dense cosine, fused with RRF, then re-ranked
# --------------------------------------------------------------------------- #
_STOP = set("a an the of to in on for and or is are was were be by with as at from that this it its what how why "
            "when who which do does can i you we my your about".split())
RRF_K = 60
DENSE_DIM = 2048


def _tok(text: str) -> List[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOP]


def _bm25_scores(q: List[str], docs: List[List[str]]) -> List[float]:
    n = len(docs)
    avgdl = sum(len(d) for d in docs) / n or 1.0
    df = Counter(t for d in docs for t in set(d))
    out = []
    for d in docs:
        tf, dl, s = Counter(d), len(d), 0.0
        for t in set(q):
            if t in tf:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                s += idf * tf[t] * 2.2 / (tf[t] + 1.2 * (0.25 + 0.75 * dl / avgdl))
        out.append(s)
    return out


def _dense_vec(text: str) -> Dict[int, float]:
    """Hashed word + char-trigram vector (offline stand-in for an embedding model)."""
    feats = _tok(text)
    for w in feats[:]:
        padded = f"#{w}#"
        feats += [padded[i:i + 3] for i in range(len(padded) - 2)]
    vec: Dict[int, float] = {}
    for f, c in Counter(feats).items():
        h = zlib.crc32(f.encode()) % DENSE_DIM
        vec[h] = vec.get(h, 0.0) + (1 + math.log(c))
    norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
    return {k: v / norm for k, v in vec.items()}


def _dense_scores(query: str, chunks: List[Dict]) -> List[float]:
    try:  # use real embeddings when available
        from sentence_transformers import SentenceTransformer
        m = SentenceTransformer("all-MiniLM-L6-v2")
        embs = m.encode([c["text"] for c in chunks] + [query], normalize_embeddings=True)
        return [float(embs[-1] @ e) for e in embs[:-1]]
    except Exception:
        qv = _dense_vec(query)
        return [sum(v * dv.get(k, 0.0) for k, v in qv.items()) for dv in (_dense_vec(c["text"]) for c in chunks)]


def _ranks(scores: List[float]) -> List[int]:
    order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    r = [0] * len(scores)
    for pos, i in enumerate(order, 1):
        r[i] = pos
    return r


def hybrid_retrieve_and_rerank(query: str, chunks: List[Dict], top_k: int = 3) -> List[Dict]:
    """
    Returns top_k chunks with:
      rrf_score    - sum of 1/(60+rank) over BM25 and dense rankings
      rerank_score - rrf_score + exact/multi-term boosts
      score        - absolute confidence in [0,1] (what the router thresholds on)
    """
    q = _tok(query)
    if not q or not chunks:
        return []
    docs = [_tok(c["text"]) for c in chunks]
    bm25, dense = _bm25_scores(q, docs), _dense_scores(query, chunks)
    r_bm, r_de = _ranks(bm25), _ranks(dense)

    qset = set(q)
    qbi = set(zip(q, q[1:]))
    q_phrase = " ".join(q)
    results = []
    for i, c in enumerate(chunks):
        if bm25[i] <= 0 and dense[i] < 0.2:      # no lexical hit and weak semantic hit -> irrelevant
            continue
        rrf = 1 / (RRF_K + r_bm[i]) + 1 / (RRF_K + r_de[i])
        d = set(docs[i])
        coverage = len(qset & d) / len(qset)                              # fraction of query terms present
        phrase = len(qbi & set(zip(docs[i], docs[i][1:]))) / len(qbi) if qbi else 0.0
        exact = 1.0 if q_phrase and q_phrase in " ".join(docs[i]) else 0.0  # full query appears verbatim
        boost = 0.010 * coverage + 0.006 * phrase + 0.008 * exact
        if len(qset & d) >= 2:                                            # multi-term match bonus
            boost += 0.004
        rerank = rrf + boost
        conf = min(1.0, 0.55 * coverage + 0.20 * phrase + 0.10 * exact + 0.15 * max(dense[i], 0.0))
        results.append({**c, "rrf_score": round(rrf, 5), "rerank_score": round(rerank, 5), "score": round(conf, 4)})
    results.sort(key=lambda x: (x["rerank_score"], x["score"]), reverse=True)
    return results[:top_k]


def hybrid_retrieve(query: str, chunks: List[Dict], k: int = 3) -> List[Dict]:
    """Drop-in name used by run_secure_rag_pipeline."""
    return hybrid_retrieve_and_rerank(query, chunks, top_k=k)


# --------------------------------------------------------------------------- #
# Tests
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    import tempfile
    d = tempfile.mkdtemp()
    def w(name, content, mode="w"):
        p = os.path.join(d, name); open(p, mode).write(content); return p
    p1 = w("a.txt", "The Monthly Master File Suite has a LOC of 12500 lines. " * 30)
    p2 = w("b.md", "# Refunds\nReturns are accepted within 30 days of purchase. " * 20)
    p3 = w("c.json", json.dumps({"service": {"name": "Billing", "owner": "Finance", "sla": "99.9% uptime"}}))
    p4 = w("d.csv", "product,price\nWidget,10\nGadget,25\n")

    docs = load_documents([p1, p2, p3, p4])
    assert [x["doc_id"] for x in docs] == ["doc_1", "doc_2", "doc_3", "doc_4"]
    assert "service.owner: Finance" in docs[2]["text"] and "product: Widget; price: 10" in docs[3]["text"]

    for bad in ([p1, p2], ):
        try: load_documents(bad); raise SystemExit("should fail")
        except ValueError as e: print("OK min files:", e)
    big = w("big.txt", "x" * (5 * 1024 * 1024))
    try: load_documents([p1, p2, big]); raise SystemExit("should fail")
    except ValueError as e: print("OK size limit:", e)
    try: load_documents([p1, p2, w("e.exe", "x")]); raise SystemExit("should fail")
    except ValueError as e: print("OK type:", e)

    chunks = chunk_documents(docs, 400, 80)
    assert all(set(c) >= {"chunk_id", "doc_id", "filename", "text"} for c in chunks)
    assert all(len(c["text"]) <= 400 for c in chunks), max(len(c["text"]) for c in chunks)
    same = [c for c in chunks if c["doc_id"] == "doc_1"]
    assert len(same) > 1 and set(same[0]["text"].split()[-5:]) & set(same[1]["text"].split()[:15]), "no overlap"
    assert len({c["chunk_id"] for c in chunks}) == len(chunks)
    print(f"{len(docs)} docs -> {len(chunks)} chunks")

    for q in ("What is the LOC in Monthly Master File Suite?", "refund within 30 days", "Billing owner"):
        top = hybrid_retrieve_and_rerank(q, chunks, 3)
        print(q, "->", [(c["chunk_id"], c["rrf_score"], c["score"]) for c in top])
    assert hybrid_retrieve_and_rerank("What is the LOC in Monthly Master File Suite?", chunks)[0]["doc_id"] == "doc_1"
    assert hybrid_retrieve_and_rerank("refund within 30 days", chunks)[0]["doc_id"] == "doc_2"
    assert hybrid_retrieve_and_rerank("Billing owner", chunks)[0]["doc_id"] == "doc_3"
    assert hybrid_retrieve_and_rerank("quantum chromodynamics", chunks) == []
    print("All tests passed.")
