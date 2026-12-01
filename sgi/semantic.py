"""Bounded, optional, local-only semantic reranking of authorized evidence.
No automatic model download, no provider changes, no remote document transfer.
"""
from __future__ import annotations
import math
import httpx
from .adaptive_ai import ensure_local_ollama_tag, validate_local_model_id

def cosine(a,b):
    if len(a)!=len(b) or not a: raise ValueError("embedding dimension mismatch")
    if not all(math.isfinite(x) for x in a+b): raise ValueError("invalid embedding")
    norm=math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))
    return sum(x*y for x,y in zip(a,b))/norm if norm else 0.0

def rerank(query, candidates, model, *, client_factory=httpx.Client):
    """Return ranked sources, or original lexical order on unavailable model."""
    if not candidates or not model:
        return candidates,False
    pool=candidates[:60]
    try:
        validate_local_model_id(model)
        with client_factory(timeout=httpx.Timeout(25,connect=2),follow_redirects=False,trust_env=False) as client:
            ensure_local_ollama_tag(client, model)
            if "nomic" in model.lower():
                inputs = ["search_query: " + query[:1500]] + [
                    "search_document: " + x["text"][:1150] for x in pool
                ]
            else:
                inputs = [query[:1500]] + [x["text"][:1150] for x in pool]
            res=client.post("http://127.0.0.1:11434/api/embed",json={
                "model":model,"input":inputs,
                "truncate":True,"keep_alive":0})
            res.raise_for_status()
            vectors=res.json()["embeddings"]
        if len(vectors)!=len(pool)+1: raise ValueError("invalid embeddings count")
        ranked=sorted(enumerate(pool),key=lambda x:-(.98*cosine(vectors[0],vectors[x[0]+1])+.02/(1+x[0])))
        return [x[1] for x in ranked]+candidates[60:],True
    except (httpx.HTTPError,ValueError,TypeError,KeyError,OverflowError,IndexError):
        return candidates,False
