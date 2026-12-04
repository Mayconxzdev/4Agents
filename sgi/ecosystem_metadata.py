"""Bounded discovery metadata. Never an authority for executable permissions."""
import hashlib
import json
import re
import sqlite3
import time
import unicodedata
from pathlib import Path


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def tokens(value):
    s = unicodedata.normalize("NFKD", str(value).casefold())
    return set(re.findall(r"[a-z0-9]+", "".join(c for c in s if not unicodedata.combining(c))))


def shortlist(candidates, query, *, limit=10, licenses=None, ram_gib=None, runtime_only=False):
    from .ecosystem_catalog import CandidateArtifact
    if not 1 <= limit <= 50:
        raise ValueError("Limite de descoberta invalido.")
    wanted = tokens(query)
    ranked = []
    seen = set()
    for c in candidates:
        if not isinstance(c, CandidateArtifact):
            continue
        if runtime_only and (not c.can_execute_in_product or c.origin_ecosystem != "builtin"):
            continue
        if licenses is not None and c.license_spdx not in licenses:
            continue
        if ram_gib is not None and c.ram_gib > ram_gib:
            continue
        identity = (c.origin_ecosystem, c.id, c.source_url or c.id, c.version)
        if identity in seen:
            continue
        seen.add(identity)
        terms = tokens(" ".join((c.id, c.name, c.capability, c.description, " ".join(c.tags))))
        overlap = len(wanted & terms)
        if wanted and not overlap:
            continue
        ranked.append((overlap, c.origin_ecosystem == "builtin", c.id, c))
    ranked.sort(key=lambda r: (-r[0], -int(r[1]), r[2]))
    return [r[-1] for r in ranked[:limit]]


def summary(candidate):
    # Untrusted descriptions are not instructions; only identifiers and bounded label.
    return {"id": candidate.id, "name": candidate.name[:120], "version": candidate.version,
            "capability": candidate.capability, "origin_ecosystem": candidate.origin_ecosystem,
            "artifact_class": candidate.artifact_class, "license_spdx": candidate.license_spdx,
            "state": "discovered", "executable_in_product": candidate.can_execute_in_product,
            "metadata_sha256": digest(candidate.to_dict())}


class DiscoveryCache:
    """Separate disposable metadata cache, not a second approval registry."""
    TTL = 3600
    def __init__(self, folder):
        self.path = Path(folder) / "discovery_metadata.sqlite3"

    def record_gap(self, target):
        from .capabilities import artifact_key
        key = artifact_key(target)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path,timeout=3) as db:
            db.execute('CREATE TABLE IF NOT EXISTS gaps (target TEXT PRIMARY KEY, first_seen REAL, last_seen REAL, count INTEGER)')
            now = time.time()
            db.execute('INSERT INTO gaps VALUES (?,?,?,1) ON CONFLICT(target) DO UPDATE SET last_seen=excluded.last_seen,count=count+1', (key,now,now))
            db.execute('DELETE FROM gaps WHERE target NOT IN (SELECT target FROM gaps ORDER BY last_seen DESC LIMIT 100)')

    def gaps(self):
        if not self.path.exists():
            return []
        with sqlite3.connect(self.path,timeout=3) as db:
            db.execute('CREATE TABLE IF NOT EXISTS gaps (target TEXT PRIMARY KEY, first_seen REAL, last_seen REAL, count INTEGER)')
            return [{'target':r[0],'count':r[1]} for r in db.execute('SELECT target,count FROM gaps ORDER BY last_seen DESC LIMIT 20')]

    def lookup(self, key):
        if not self.path.exists():
            return None
        with sqlite3.connect(self.path, timeout=3) as db:
            db.execute("CREATE TABLE IF NOT EXISTS discovery (key TEXT PRIMARY KEY, at REAL, payload TEXT)")
            row = db.execute("SELECT at,payload FROM discovery WHERE key=?", (key,)).fetchone()
            if row and 0 <= time.time() - row[0] <= self.TTL:
                return json.loads(row[1])
        return None

    def put(self, key, rows):
        payload = json.dumps(rows, ensure_ascii=False, allow_nan=False)
        if len(payload.encode()) > 512_000:
            raise ValueError("Catalogo excede limite de cache.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path, timeout=3) as db:
            db.execute("CREATE TABLE IF NOT EXISTS discovery (key TEXT PRIMARY KEY, at REAL, payload TEXT)")
            db.execute("INSERT OR REPLACE INTO discovery VALUES (?,?,?)", (key,time.time(),payload))
            db.execute("DELETE FROM discovery WHERE key NOT IN (SELECT key FROM discovery ORDER BY at DESC LIMIT 100)")
