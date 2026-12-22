"""Six RAG chunking strategies for local empirical benchmarking."""
import re
from dataclasses import dataclass
from typing import List
import numpy as np


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    doc_title: str
    section: str
    text: str
    strategy: str


def extract_doc_title(text: str, doc_id: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return doc_id


def chunk_fixed_char(doc_id: str, text: str, size: int = 256, overlap: int = 0, name: str = "fixed_char_256") -> List[Chunk]:
    title = extract_doc_title(text, doc_id)
    chunks: List[Chunk] = []
    step = max(1, size - overlap)
    idx = 0
    for start in range(0, len(text), step):
        seg = text[start : start + size].strip()
        if not seg:
            continue
        chunks.append(Chunk(f"{name}:{doc_id}:{idx}", doc_id, title, "", seg, name))
        idx += 1
        if start + size >= len(text):
            break
    return chunks


def _recursive_split(text: str, size: int, seps: List[str]) -> List[str]:
    if len(text) <= size or not seps:
        return [text] if text.strip() else []
    sep = seps[0]
    parts = text.split(sep)
    if len(parts) == 1:
        return _recursive_split(text, size, seps[1:])
    out: List[str] = []
    buf = ""
    for i, part in enumerate(parts):
        piece = (sep + part) if (i > 0 and sep.startswith("\n")) else (part + (sep if i < len(parts) - 1 and not sep.startswith("\n") else ""))
        if not piece.strip():
            continue
        if len(buf) + len(piece) <= size:
            buf = (buf + piece) if buf else piece
        else:
            if buf.strip():
                out.append(buf.strip())
            if len(piece) > size:
                out.extend(_recursive_split(piece, size, seps[1:]))
                buf = ""
            else:
                buf = piece
    if buf.strip():
        out.append(buf.strip())
    return out


def chunk_recursive(doc_id: str, text: str, size: int = 512, overlap: int = 64, name: str = "recursive_512_ov64") -> List[Chunk]:
    title = extract_doc_title(text, doc_id)
    raw_pieces = _recursive_split(text, size, ["\n## ", "\n\n", "\n", ". ", " "])
    chunks: List[Chunk] = []
    for idx, piece in enumerate(raw_pieces):
        if idx > 0 and overlap > 0:
            prev_tail = raw_pieces[idx - 1][-overlap:].strip()
            combined = f"{prev_tail} {piece}".strip()
        else:
            combined = piece.strip()
        chunks.append(Chunk(f"{name}:{doc_id}:{idx}", doc_id, title, "", combined, name))
    return chunks


def _parse_markdown_sections(text: str):
    """Parse Markdown into (section_heading, list_of_paragraphs) keeping tables intact."""
    sections = []
    current_heading = "Overview"
    current_lines: List[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            if current_lines:
                sections.append((current_heading, "\n".join(current_lines)))
            current_heading = line[3:].strip()
            current_lines = []
        elif line.startswith("# "):
            continue
        else:
            current_lines.append(line)
    if current_lines:
        sections.append((current_heading, "\n".join(current_lines)))
    parsed = []
    for heading, body in sections:
        paras = [p.strip() for p in re.split(r"\n\s*\n", body.strip()) if p.strip()]
        parsed.append((heading, paras))
    return parsed


def chunk_paragraph_group(doc_id: str, text: str, max_chars: int = 750, name: str = "paragraph_group") -> List[Chunk]:
    """Structure-aware paragraph-group chunking: respects Markdown sections, never splits paragraphs or tables."""
    title = extract_doc_title(text, doc_id)
    sections = _parse_markdown_sections(text)
    chunks: List[Chunk] = []
    idx = 0
    for heading, paras in sections:
        buf: List[str] = []
        buf_len = 0
        for p in paras:
            if buf and buf_len + len(p) + 2 > max_chars:
                body = "\n\n".join(buf)
                chunks.append(Chunk(f"{name}:{doc_id}:{idx}", doc_id, title, heading, f"## {heading}\n\n{body}", name))
                idx += 1
                buf = [p]
                buf_len = len(p)
            else:
                buf.append(p)
                buf_len += len(p) + 2
        if buf:
            body = "\n\n".join(buf)
            chunks.append(Chunk(f"{name}:{doc_id}:{idx}", doc_id, title, heading, f"## {heading}\n\n{body}", name))
            idx += 1
    return chunks


def chunk_contextual_paragraph_group(doc_id: str, text: str, max_chars: int = 750, name: str = "contextual_para_group") -> List[Chunk]:
    """Contextual Retrieval style: prepends document title, metadata line, and section header to every paragraph-group chunk."""
    title = extract_doc_title(text, doc_id)
    meta_line = ""
    for line in text.splitlines()[:8]:
        if line.startswith("Document ID:"):
            meta_line = line.strip()
            break
    base_chunks = chunk_paragraph_group(doc_id, text, max_chars=max_chars, name=name)
    out: List[Chunk] = []
    for c in base_chunks:
        ctx_header = f"[Context] Document: {title}"
        if meta_line:
            ctx_header += f" | {meta_line}"
        ctx_header += f" | Section: {c.section}\n\n"
        out.append(Chunk(c.chunk_id, c.doc_id, c.doc_title, c.section, ctx_header + c.text, name))
    return out


def chunk_semantic_cosine(doc_id: str, text: str, embed_fn, percentile: float = 25.0, max_chars: int = 750, name: str = "semantic_cosine") -> List[Chunk]:
    """Embedding-based semantic chunking: embeds each sentence and splits where adjacent cosine similarity dips below percentile."""
    title = extract_doc_title(text, doc_id)
    # Split into sentences while preserving table lines
    raw_lines = [l.strip() for l in text.splitlines() if l.strip()]
    sentences: List[str] = []
    for line in raw_lines:
        if line.startswith("|") or line.startswith("#"):
            sentences.append(line)
        else:
            sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", line) if s.strip()]
            sentences.extend(sents)
    if len(sentences) <= 2:
        return [Chunk(f"{name}:{doc_id}:0", doc_id, title, "", text.strip(), name)]

    embs = embed_fn(sentences)
    norms = np.linalg.norm(embs, axis=1, keepdims=True) + 1e-9
    embs = embs / norms
    sims = np.sum(embs[:-1] * embs[1:], axis=1)
    thresh = float(np.percentile(sims, percentile))

    chunks: List[Chunk] = []
    buf = [sentences[0]]
    idx = 0
    for i, sim in enumerate(sims):
        nxt = sentences[i + 1]
        cur_len = sum(len(x) + 1 for x in buf)
        if (sim < thresh and cur_len >= 180) or (cur_len + len(nxt) > max_chars):
            chunks.append(Chunk(f"{name}:{doc_id}:{idx}", doc_id, title, "", " ".join(buf), name))
            idx += 1
            buf = [nxt]
        else:
            buf.append(nxt)
    if buf:
        chunks.append(Chunk(f"{name}:{doc_id}:{idx}", doc_id, title, "", " ".join(buf), name))
    return chunks
