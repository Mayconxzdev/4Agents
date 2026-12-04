"""Phase 1A tests: additive SQLite migration, hybrid AI router, streaming, cancellation, retry, repair and multi-cloud."""
from __future__ import annotations

import json
import sqlite3
from types import SimpleNamespace

import httpx
import pytest
from pydantic import BaseModel, Field

from sgi.adaptive_ai import configure_cloud, test_provider_connection
from sgi.ai_router import (
    DEFAULT_TIMEOUT,
    GenerationCancelled,
    TaskProfile,
    profile_for_schema,
    route_call,
)
from sgi.consultation import Plan, Procedure, call_model, configured_providers
from sgi.job_runner import next_step
from sgi.models import Company, ConsultationJob
from sgi.storage import initialize_storage


class SmallDraft(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    summary: str = Field(min_length=10, max_length=500)


def test_v07_sqlite_additive_migration_preserves_records(tmp_path):
    """Simulate a real v0.7 database without the new Company/ConsultationJob columns and migrate it."""
    db_path = tmp_path / "portal_sgi.sqlite3"
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE companies (
                id INTEGER PRIMARY KEY,
                name VARCHAR(180) NOT NULL,
                cnpj VARCHAR(18) DEFAULT '',
                sector VARCHAR(180) DEFAULT '',
                headcount INTEGER,
                description TEXT DEFAULT '',
                external_ai_allowed BOOLEAN DEFAULT 0,
                created_at DATETIME
            );
            CREATE TABLE consultation_jobs (
                id INTEGER PRIMARY KEY,
                company_id INTEGER NOT NULL,
                request_text TEXT NOT NULL,
                options JSON DEFAULT '{}',
                steps JSON DEFAULT '[]',
                results JSON DEFAULT '[]',
                cursor INTEGER DEFAULT 0,
                run_token VARCHAR(40),
                last_error TEXT DEFAULT '',
                queued_by INTEGER,
                automatic BOOLEAN DEFAULT 0,
                status VARCHAR(40) DEFAULT 'aguardando aprovação',
                created_at DATETIME
            );
            INSERT INTO companies (id, name, cnpj, sector, headcount, description, external_ai_allowed)
            VALUES (1, 'Vesper Industrial', '12.345.678/0001-90', 'Metalurgia', 120, 'Legado v0.7', 0);
            INSERT INTO consultation_jobs (id, company_id, request_text, options, steps, results, cursor, status)
            VALUES (1, 1, 'Diagnóstico legado', '{}', '["diagnostico"]', '[]', 0, 'aguardando aprovação');
            PRAGMA user_version = 4;
            """
        )
        conn.commit()
    finally:
        conn.close()

    engine, factory, _ = initialize_storage(tmp_path)
    try:
        with factory() as db:
            legacy = db.get(Company, 1)
            assert legacy is not None
            assert legacy.name == "Vesper Industrial"
            assert legacy.website == ""
            assert legacy.cnae_principal == ""
            assert legacy.cnaes_secundarios == []
            assert legacy.uf == ""

            legacy_job = db.get(ConsultationJob, 1)
            assert legacy_job is not None
            assert legacy_job.request_text == "Diagnóstico legado"
            assert legacy_job.progress == {}

            new_company = Company(
                name="Vent Rio",
                cnpj="98.765.432/0001-10",
                website="https://ventrio.example.com",
                cnae_principal="2823-2/00",
                cnaes_secundarios=["3314-7/07", "4322-3/02"],
                uf="RJ",
                sector="Climatização",
            )
            db.add(new_company)
            db.commit()

            reloaded = db.get(Company, new_company.id)
            assert reloaded.website == "https://ventrio.example.com"
            assert reloaded.cnae_principal == "2823-2/00"
            assert reloaded.cnaes_secundarios == ["3314-7/07", "4322-3/02"]
            assert reloaded.uf == "RJ"
    finally:
        engine.dispose()


def test_ollama_real_ndjson_streaming_timeout_and_progress():
    captured_timeouts = []
    captured_payloads = []
    progress_events = []

    class NDJSONStream(httpx.SyncByteStream):
        def __init__(self, lines):
            self._lines = lines

        def __iter__(self):
            for item in self._lines:
                yield (json.dumps(item, ensure_ascii=False) + "\n").encode("utf-8")

    def handler(req):
        if req.url.path == '/api/tags':
            return httpx.Response(200, json={'models': [{'name': provider['model']}]})
        captured_payloads.append(json.loads(req.content))
        assert req.url.path == "/api/chat"
        return httpx.Response(
            200,
            headers={"Content-Type": "application/x-ndjson"},
            stream=NDJSONStream(
                [
                    {"message": {"content": '{"title": "Controle de '}, "done": False},
                    {"message": {"content": 'Registros", "summary": "' + ("A" * 220)}, "done": False},
                    {"message": {"content": '"}'}, "done": True, "done_reason": "stop"},
                ]
            ),
        )

    def client_factory(**kw):
        captured_timeouts.append(kw["timeout"])
        return httpx.Client(transport=httpx.MockTransport(handler), **kw)

    provider = {
        "name": "ollama-local",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen3:4b",
        "key_env": "SGI_LOCAL_API_KEY",
        "local": True,
        "api_style": "ollama",
    }
    data, meta = route_call(
        SmallDraft,
        "Resuma o controle de registros.",
        [],
        {},
        SimpleNamespace(external_ai_allowed=False),
        [provider],
        client_factory=client_factory,
        on_progress=lambda stage, pct, prov: progress_events.append((stage, pct, prov)),
    )
    assert data["title"] == "Controle de Registros"
    assert captured_payloads[0]["stream"] is True
    assert captured_payloads[0]["think"] is False
    assert captured_timeouts[0] == DEFAULT_TIMEOUT
    assert DEFAULT_TIMEOUT.connect == 10.0 and DEFAULT_TIMEOUT.read == 45.0
    stages = [s for s, _, _ in progress_events]
    assert "preparando" in stages and "conectando" in stages and "gerando" in stages and "concluido" in stages
    assert len(meta["attempts"]) == 1 and meta["attempts"][0]["ok"] is True


def test_compatible_sse_streaming_response_format_and_400_fallback():
    requests_seen = []

    class SSEStream(httpx.SyncByteStream):
        def __init__(self, chunks):
            self._chunks = chunks

        def __iter__(self):
            for c in self._chunks:
                yield c.encode("utf-8")

    def handler(req):
        body = json.loads(req.content)
        requests_seen.append(body)
        if body.get("response_format", {}).get("type") == "json_schema":
            return httpx.Response(400, json={"error": {"message": "response_format json_schema unsupported"}})
        return httpx.Response(
            200,
            headers={"Content-Type": "text/event-stream"},
            stream=SSEStream(
                [
                    'data: {"choices":[{"delta":{"content":"{\\"title\\":\\"Plano "}}]}\n\n',
                    'data: {"choices":[{"delta":{"content":"SGI\\",\\"summary\\":\\"Resumo técnico válido para teste.\\"}"},"finish_reason":"stop"}],"usage":{"cost":0}}\n\n',
                    "data: [DONE]\n\n",
                ]
            ),
        )

    provider = {
        "name": "openrouter",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "example/gpt-mini:free",
        "key_env": "TEST_OPENAI_KEY",
        "local": False,
        "api_style": "compatible",
    }
    import os

    os.environ["TEST_OPENAI_KEY"] = "sk-test"
    try:
        data, meta = route_call(
            SmallDraft,
            "Crie um resumo.",
            [],
            {"allow_external": True},
            SimpleNamespace(external_ai_allowed=True),
            [provider],
            client_factory=lambda **kw: httpx.Client(transport=httpx.MockTransport(handler), **kw),
        )
    finally:
        os.environ.pop("TEST_OPENAI_KEY", None)

    assert data["title"] == "Plano SGI"
    assert requests_seen[0]["stream"] is True
    assert requests_seen[0]["response_format"]["type"] == "json_schema"
    assert requests_seen[1]["response_format"]["type"] == "json_object"
    assert len(meta["attempts"]) == 2
    assert meta["attempts"][0]["ok"] is False and "400" in meta["attempts"][0]["error"]
    assert meta["attempts"][1]["ok"] is True


def test_immediate_cancellation_aborts_streaming_mid_response():
    chunks_yielded = 0
    cancelled = {"flag": False}

    class SlowStream(httpx.SyncByteStream):
        def __iter__(self):
            nonlocal chunks_yielded
            for i in range(10):
                chunks_yielded += 1
                if i == 1:
                    cancelled["flag"] = True
                yield (json.dumps({"message": {"content": f"chunk-{i} "}, "done": False}) + "\n").encode("utf-8")

    provider = {
        "name": "ollama-local",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen3:4b",
        "key_env": "SGI_LOCAL_API_KEY",
        "local": True,
        "api_style": "ollama",
    }
    def handler(request):
        if request.url.path == '/api/tags':
            return httpx.Response(200, json={'models': [{'name': provider['model']}]})
        return httpx.Response(200, headers={'Content-Type': 'application/x-ndjson'}, stream=SlowStream())

    with pytest.raises(GenerationCancelled):
        route_call(
            SmallDraft,
            "Teste de cancelamento",
            [],
            {},
            SimpleNamespace(external_ai_allowed=False),
            [provider],
            client_factory=lambda **kw: httpx.Client(
                transport=httpx.MockTransport(handler),
                **kw,
            ),
            is_cancelled=lambda: cancelled["flag"],
        )
    assert chunks_yielded <= 3


def test_retry_with_exponential_backoff_and_jitter_on_transient_errors():
    calls = {"n": 0}
    sleeps = []

    def handler(req):
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ReadTimeout("idle timeout")
        if calls["n"] == 2:
            return httpx.Response(503, json={"error": "overloaded"})
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {"title": "Recuperado", "summary": "Resposta concluída após retry transitório."}
                            )
                        }
                    }
                ]
            },
        )

    provider = {
        "name": "local",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen3:4b",
        "key_env": "SGI_LOCAL_API_KEY",
        "local": True,
        "api_style": "compatible",
    }
    data, meta = route_call(
        SmallDraft,
        "Teste retry",
        [],
        {},
        SimpleNamespace(external_ai_allowed=False),
        [provider],
        client_factory=lambda **kw: httpx.Client(transport=httpx.MockTransport(handler), **kw),
        sleep_fn=lambda d: sleeps.append(d),
        base_delay=0.2,
        jitter=0.05,
    )
    assert data["title"] == "Recuperado"
    assert calls["n"] == 3
    assert len(sleeps) == 2 and sleeps[1] > sleeps[0]
    assert len(meta["attempts"]) == 3
    assert "ReadTimeout" in meta["attempts"][0]["error"]
    assert "503" in meta["attempts"][1]["error"]
    assert meta["attempts"][2]["ok"] is True


def test_single_json_repair_attempt_before_failing():
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        body = json.loads(req.content)
        if calls["n"] == 1:
            # Invalid schema: summary too short and missing closing formatting
            return httpx.Response(200, json={"choices": [{"message": {"content": '{"title": "Ok", "summary": "curto"}'}}]})
        # Repair prompt must include previous error context
        assert any("falhou na validação" in m["content"] for m in body["messages"] if m["role"] == "user")
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {"title": "Título Válido", "summary": "Resumo reparado com tamanho mínimo válido."}
                            )
                        }
                    }
                ]
            },
        )

    provider = {
        "name": "local",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen3:4b",
        "key_env": "SGI_LOCAL_API_KEY",
        "local": True,
        "api_style": "compatible",
    }
    data, meta = route_call(
        SmallDraft,
        "Teste reparo",
        [],
        {},
        SimpleNamespace(external_ai_allowed=False),
        [provider],
        client_factory=lambda **kw: httpx.Client(transport=httpx.MockTransport(handler), **kw),
    )
    assert calls["n"] == 2
    assert meta["repaired"] is True
    assert data["title"] == "Título Válido"
    assert meta["attempts"][0]["kind"] == "primary" and meta["attempts"][0]["ok"] is False
    assert "ValidationError" in meta["attempts"][0]["error"]
    assert meta["attempts"][1]["kind"] == "repair" and meta["attempts"][1]["ok"] is True


def test_configure_cloud_multiple_providers_and_test_connection(tmp_path, monkeypatch):
    for var in ("SGI_PROVIDERS_JSON", "SGI_AI_BASE_URL", "SGI_AI_MODEL"):
        monkeypatch.delenv(var, raising=False)

    stored = {}
    monkeypatch.setattr("sgi.adaptive_ai.store_secret", lambda folder, name, key: stored.__setitem__(name, key))

    p1 = configure_cloud(tmp_path, "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.5-flash", "k-gem")
    p2 = configure_cloud(tmp_path, "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile", "k-groq")
    p3 = configure_cloud(tmp_path, "https://openrouter.ai/api/v1", "openai/gpt-4o-mini", "k-or", name="openrouter-pro")

    assert p1["name"] == "gemini"
    assert p2["name"] == "groq"
    assert p3["name"] == "openrouter-pro"
    assert stored == {"gemini": "k-gem", "groq": "k-groq", "openrouter-pro": "k-or"}

    loaded = configured_providers(tmp_path)
    assert [p["name"] for p in loaded] == ["gemini", "groq", "openrouter-pro"]
    assert all("k-" not in json.dumps(p) for p in loaded)

    # Setup only uses authenticated metadata because a connectivity test must not generate charges.
    def account_catalog(request):
        assert request.method == 'GET'
        assert request.url.path == '/openai/v1/models'
        return httpx.Response(200, json={'data': [{'id': 'llama-3.3-70b-versatile'}]})

    ok_res = test_provider_connection(
        'https://api.groq.com/openai/v1', 'llama-3.3-70b-versatile', 'k-groq',
        client_factory=lambda **kw: httpx.Client(transport=httpx.MockTransport(account_catalog), **kw),
    )
    assert ok_res['ok'] and ok_res['mode'] == 'metadata' and not ok_res['eligible_zero_cost']

    # Test connection failure (401)
    with pytest.raises(ValueError, match="401"):
        test_provider_connection(
            "https://api.openai.com/v1",
            "gpt-4o-mini",
            "bad-key",
            client_factory=lambda **kw: httpx.Client(
                transport=httpx.MockTransport(lambda req: httpx.Response(401, json={"error": "invalid_api_key"})),
                **kw,
            ),
        )


def test_job_runner_persists_progress_and_respects_run_token_cancellation(tmp_path, monkeypatch):
    engine, factory, _ = initialize_storage(tmp_path)
    try:
        monkeypatch.setenv(
            "SGI_PROVIDERS_JSON",
            json.dumps(
                [
                    {
                        "name": "local",
                        "base_url": "http://127.0.0.1:11434/v1",
                        "model": "qwen3:4b",
                        "key_env": "SGI_LOCAL_API_KEY",
                        "local": True,
                        "api_style": "ollama",
                    }
                ]
            ),
        )
        with factory() as db:
            comp = Company(name="Empresa Teste", sector="Serviços")
            db.add(comp)
            db.flush()
            job = ConsultationJob(
                company_id=comp.id,
                request_text="Criar formulário de inspeção",
                options={"providers": ["local"]},
                steps=["formulario"],
                status="em andamento",
            )
            db.add(job)
            db.commit()
            cid, jid = comp.id, job.id

        # Simulate cancellation mid-execution via run_token cleared in DB
        def cancelling_handler(req):
            if req.url.path == '/api/tags':
                return httpx.Response(200, json={'models': [{'name': 'qwen3:4b'}]})
            with factory() as db:
                j = db.get(ConsultationJob, jid)
                assert j.progress["tool"] == "formulario"
                j.status = "cancelado"
                j.run_token = None
                db.commit()

            class Stream(httpx.SyncByteStream):
                def __iter__(self):
                    yield (json.dumps({"message": {"content": '{"title": "parcial"'}, "done": False}) + "\n").encode("utf-8")
                    yield (json.dumps({"message": {"content": "}"}}, ensure_ascii=False) + "\n").encode("utf-8")

            return httpx.Response(200, headers={"Content-Type": "application/x-ndjson"}, stream=Stream())

        import sgi.consultation as mod

        orig = mod.call_model
        monkeypatch.setattr(
            mod,
            "call_model",
            lambda *a, **kw: orig(
                *a,
                **kw,
                client_factory=lambda **opts: httpx.Client(transport=httpx.MockTransport(cancelling_handler), **opts),
            ),
        )
        msg = next_step(factory, tmp_path, cid, jid, 0, actor=1)
        assert "cancelada" in msg.lower()
        with factory() as db:
            j = db.get(ConsultationJob, jid)
            assert j.status == "cancelado"
            assert j.results == []
    finally:
        engine.dispose()


def test_task_profile_defaults():
    assert profile_for_schema(Plan).kind == "planning"
    assert profile_for_schema(Plan).stream is False
    assert profile_for_schema(Procedure).kind == "drafting"
    assert profile_for_schema(Procedure).stream is True
    custom = TaskProfile(kind="long_generation", local_only=True, max_tokens=2048, stream=True)
    assert profile_for_schema(Procedure, {"task_profile": custom}).local_only is True


def test_live_ollama_streaming_when_available():
    """Real end-to-end streaming call against local Ollama if running on 127.0.0.1:11434."""
    try:
        r = httpx.get("http://127.0.0.1:11434/api/tags", timeout=2.0, trust_env=False)
        r.raise_for_status()
        models = [m["name"] for m in r.json().get("models", [])]
    except Exception:
        pytest.skip("Ollama local indisponível em 127.0.0.1:11434")

    chosen = next((m for m in ("qwen3:1.7b", "qwen3:4b", "qwen3:8b", "qwen2.5:3b", "llama3.2:3b") if m in models), None)
    if not chosen:
        pytest.skip(f"Nenhum modelo compatível instalado no Ollama: {models}")

    progress = []
    provider = {
        "name": "ollama-local",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": chosen,
        "key_env": "SGI_LOCAL_API_KEY",
        "local": True,
        "api_style": "ollama",
    }
    data, meta = route_call(
        SmallDraft,
        "Escreva um título curto e um resumo técnico de 1 frase sobre controle de documentos em SGI.",
        [],
        {},
        SimpleNamespace(external_ai_allowed=False),
        [provider],
        profile=TaskProfile(kind="drafting", local_only=True, max_tokens=256, num_ctx=4096, temperature=0.1, stream=True),
        on_progress=lambda stage, pct, prov: progress.append((stage, pct, prov)),
    )
    assert len(data["title"]) >= 3 and len(data["summary"]) >= 10
    assert meta["provider"] == "ollama-local" and meta["model"] == chosen and meta["local"] is True
    assert len(meta["attempts"]) >= 1 and meta["attempts"][-1]["ok"] is True
    assert any(stage == "concluido" and pct == 100 for stage, pct, _ in progress)

    # Also verify test_provider_connection live against local Ollama
    ping = test_provider_connection("http://127.0.0.1:11434/v1", chosen, "local", api_style="ollama")
    assert ping["ok"] is True and ping["model"] == chosen


def test_ollama_think_400_fallback_and_thinking_progress():
    payloads = []
    progress_events = []

    class NDJSONStream(httpx.SyncByteStream):
        def __init__(self, lines):
            self._lines = lines

        def __iter__(self):
            for line in self._lines:
                yield (line + "\n").encode("utf-8")

    def handler(req):
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "custom-model:latest"}]})
        body = json.loads(req.content)
        payloads.append(body)
        if "think" in body:
            return httpx.Response(400, json={"error": "unknown field 'think' for this model"})
        return httpx.Response(
            200,
            headers={"Content-Type": "application/x-ndjson"},
            stream=NDJSONStream([
                json.dumps({"message": {"thinking": "Analisando..."}, "done": False}),
                json.dumps({"message": {"content": '{"title":"Controle","summary":"Resumo técnico válido para teste."}'}, "done": True, "done_reason": "stop"}),
            ]),
        )

    provider = {
        "name": "ollama-custom",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "custom-model:latest",
        "key_env": "SGI_LOCAL_API_KEY",
        "local": True,
        "api_style": "ollama",
    }
    data, meta = route_call(
        SmallDraft,
        "Resuma o controle.",
        [],
        {},
        SimpleNamespace(external_ai_allowed=False),
        [provider],
        client_factory=lambda **kw: httpx.Client(transport=httpx.MockTransport(handler), **kw),
        on_progress=lambda stage, pct, prov: progress_events.append((stage, pct, prov)),
    )
    assert data["title"] == "Controle"
    assert len(payloads) == 2
    assert payloads[0]["think"] is False
    assert "think" not in payloads[1]
    assert any(stage == "raciocinando" for stage, _, _ in progress_events)
    assert meta["attempts"][-1]["ok"] is True
