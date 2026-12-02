"""Optional SQLite FTS5 index: no embeddings, online service, or external data transfer."""
import re
from sqlalchemy import text


def initialize_fts(engine):
    """External-content FTS5 with triggers; older SQLite builds fall back to LIKE."""
    try:
        with engine.begin() as conn:
            exists=conn.exec_driver_sql("SELECT 1 FROM sqlite_master WHERE type='table' AND name='document_fts'").first()
            conn.exec_driver_sql("""CREATE VIRTUAL TABLE IF NOT EXISTS document_fts USING fts5(
              title, extracted_text, content='documents', content_rowid='id',
              tokenize='unicode61 remove_diacritics 2')""")
            conn.exec_driver_sql("""CREATE TRIGGER IF NOT EXISTS document_fts_ai AFTER INSERT ON documents BEGIN
              INSERT INTO document_fts(rowid,title,extracted_text) VALUES(new.id,new.title,new.extracted_text);
            END""")
            conn.exec_driver_sql("""CREATE TRIGGER IF NOT EXISTS document_fts_ad AFTER DELETE ON documents BEGIN
              INSERT INTO document_fts(document_fts,rowid,title,extracted_text) VALUES('delete',old.id,old.title,old.extracted_text);
            END""")
            conn.exec_driver_sql("""CREATE TRIGGER IF NOT EXISTS document_fts_au AFTER UPDATE OF title,extracted_text ON documents BEGIN
              INSERT INTO document_fts(document_fts,rowid,title,extracted_text) VALUES('delete',old.id,old.title,old.extracted_text);
              INSERT INTO document_fts(rowid,title,extracted_text) VALUES(new.id,new.title,new.extracted_text);
            END""")
            if not exists:
                conn.exec_driver_sql("INSERT INTO document_fts(document_fts) VALUES('rebuild')")
        return True
    except Exception:
        # FTS unavailable on some SQLite distributions. Non-FTS functions survive.
        return False


def document_match_ids(db, company_id: int, user_query: str, *, scope_id=None, limit: int = 120):
    # Quotes each lexical token so user-provided punctuation cannot become MATCH operators.
    tokens = re.findall(r"[^\W_]+", user_query, flags=re.UNICODE)[:8]
    if not tokens:
        return []
    query = ' AND '.join('"' + t.replace('"', '""') + '"*' for t in tokens if len(t) <= 60)
    if scope_id is None:
        sql = text("""SELECT d.id FROM document_fts JOIN documents d ON d.id=document_fts.rowid
          WHERE document_fts MATCH :query AND d.company_id=:company_id AND d.scope_id IS NULL AND d.is_current=1
          ORDER BY bm25(document_fts) LIMIT :lim""")
        params = {"query": query, "company_id": company_id, "lim": int(limit)}
    else:
        sql = text("""SELECT d.id FROM document_fts JOIN documents d ON d.id=document_fts.rowid
          WHERE document_fts MATCH :query AND d.company_id=:company_id AND d.scope_id=:scope_id AND d.is_current=1
          ORDER BY bm25(document_fts) LIMIT :lim""")
        params = {"query": query, "company_id": company_id, "scope_id": int(scope_id), "lim": int(limit)}
    return [row[0] for row in db.execute(sql, params).all()]
