from pathlib import Path
from sqlalchemy import create_engine,select,event as sa_event, text
from sqlalchemy.orm import sessionmaker
from .models import Base, Requirement, Scoped
from .norms import SCREENING,OFFICIAL

SCHEMA_VERSION = 5

def next_document_id(db):
    """Reserve above live and deleted IDs inside the caller's write transaction."""
    return db.execute(text('''
        SELECT max(
            COALESCE((SELECT max(id) FROM documents), 0),
            COALESCE((SELECT max(entity_id) FROM events WHERE entity='documento' AND action='excluir'), 0)
        ) + 1
    ''')).scalar_one()

def initialize_storage(folder):
    folder=Path(folder).resolve()
    folder.mkdir(parents=True,exist_ok=True)
    (folder/'uploads').mkdir(exist_ok=True)
    dbpath = folder / "portal_sgi.sqlite3"
    engine = create_engine(f"sqlite:///{dbpath.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    @sa_event.listens_for(engine, "connect")
    def _sqlite_fk_on(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()
    with engine.connect() as conn:
        if conn.exec_driver_sql('PRAGMA user_version').scalar_one() > SCHEMA_VERSION:
            engine.dispose()
            raise ValueError('A base foi criada por uma versão mais recente do Portal.')
        conn.exec_driver_sql("PRAGMA journal_mode=WAL")
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")
        conn.commit()
    Base.metadata.create_all(engine)
    # Upgrade installations from 0.1 without discarding customer records. SQLite
    # ALTER TABLE is intentionally additive: earlier evidence links retain their IDs.
    with engine.begin() as conn:
        columns = {r[1] for r in conn.exec_driver_sql("PRAGMA table_info(documents)")}
        for column, definition in (
            ("series_id", "INTEGER"),
            ("revision_index", "INTEGER NOT NULL DEFAULT 1"),
            ("is_current", "BOOLEAN NOT NULL DEFAULT 1"),
        ):
            if column not in columns:
                conn.exec_driver_sql(f"ALTER TABLE documents ADD COLUMN {column} {definition}")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_documents_series_id ON documents(series_id)")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_documents_is_current ON documents(is_current)")
        conn.exec_driver_sql("UPDATE documents SET series_id=id WHERE series_id IS NULL")
        company_columns={r[1] for r in conn.exec_driver_sql('PRAGMA table_info(companies)')}
        for name,definition in [
            ('website',"VARCHAR(255) NOT NULL DEFAULT ''"),
            ('cnae_principal',"VARCHAR(120) NOT NULL DEFAULT ''"),
            ('cnaes_secundarios',"JSON NOT NULL DEFAULT '[]'"),
            ('uf',"VARCHAR(4) NOT NULL DEFAULT ''"),
        ]:
            if name not in company_columns:conn.exec_driver_sql(f'ALTER TABLE companies ADD COLUMN {name} {definition}')
        course_columns={r[1] for r in conn.exec_driver_sql('PRAGMA table_info(courses)')}
        if 'parent_course_id' not in course_columns:conn.exec_driver_sql('ALTER TABLE courses ADD COLUMN parent_course_id INTEGER REFERENCES courses(id)')
        job_columns={r[1] for r in conn.exec_driver_sql('PRAGMA table_info(consultation_jobs)')}
        for name,definition in [
            ('run_token','VARCHAR(40)'),
            ('last_error',"TEXT NOT NULL DEFAULT ''"),
            ('queued_by','INTEGER'),
            ('automatic','BOOLEAN NOT NULL DEFAULT 0'),
            ('progress',"JSON NOT NULL DEFAULT '{}'"),
        ]:
            if name not in job_columns:conn.exec_driver_sql(f'ALTER TABLE consultation_jobs ADD COLUMN {name} {definition}')
        for mapper in Base.registry.mappers:
            if not issubclass(mapper.class_, Scoped):
                continue
            table = mapper.local_table.name
            present = {r[1] for r in conn.exec_driver_sql(f'PRAGMA table_info({table})')}
            if 'company_id' not in present:
                # Very early unowned rows must retain their content without assigning a company.
                conn.exec_driver_sql(f'ALTER TABLE {table} ADD COLUMN company_id INTEGER REFERENCES companies(id)')
            if 'scope_id' not in present:
                conn.exec_driver_sql(f'ALTER TABLE {table} ADD COLUMN scope_id INTEGER REFERENCES enterprise_scopes(id)')
            conn.exec_driver_sql(f'CREATE INDEX IF NOT EXISTS ix_{table}_scope ON {table}(company_id,scope_id)')
            for operation in ('INSERT', 'UPDATE'):
                conn.exec_driver_sql(f'''
                    CREATE TRIGGER IF NOT EXISTS {table}_scope_{operation.lower()}
                    BEFORE {operation} ON {table}
                    WHEN NEW.scope_id IS NOT NULL AND NOT EXISTS (
                        SELECT 1 FROM enterprise_scopes WHERE id=NEW.scope_id AND company_id=NEW.company_id
                    ) BEGIN SELECT RAISE(ABORT, 'Escopo de outra empresa'); END
                ''')
        if 'replay_key' not in job_columns:
            conn.exec_driver_sql('ALTER TABLE consultation_jobs ADD COLUMN replay_key VARCHAR(64)')
        task_columns={r[1] for r in conn.exec_driver_sql('PRAGMA table_info(worker_tasks)')}
        for name,definition in [
            ('dpi','INTEGER NOT NULL DEFAULT 144'),
            ('max_pages','INTEGER NOT NULL DEFAULT 30'),
        ]:
            if task_columns and name not in task_columns:conn.exec_driver_sql(f'ALTER TABLE worker_tasks ADD COLUMN {name} {definition}')
        conn.exec_driver_sql('CREATE UNIQUE INDEX IF NOT EXISTS ix_job_replay ON consultation_jobs(replay_key)')
        for operation in ('UPDATE', 'DELETE'):
            conn.exec_driver_sql(f'''
                CREATE TRIGGER IF NOT EXISTS events_append_only_{operation.lower()}
                BEFORE {operation} ON events
                BEGIN SELECT RAISE(ABORT, 'O histórico de eventos aceita somente novos registros'); END
            ''')
        conn.exec_driver_sql(f'PRAGMA user_version={SCHEMA_VERSION}')
    from .search import initialize_fts
    fts_enabled = initialize_fts(engine)
    Factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with Factory() as db:
        for code, title, question in SCREENING:
            if not db.scalar(select(Requirement).where(Requirement.code == code)):
                db.add(Requirement(code=code, title=title, screening_question=question,
                                   source_url=OFFICIAL, reference_label="Verificar versão oficial vigente"))
        db.commit()

    return engine,Factory,fts_enabled
