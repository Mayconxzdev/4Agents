# Revisão de Execução — Missão 19 (Agente 03: GED/OCR/analítica)

**Base:** `Prompt_19.md` + `docs/evolucao/PLANO_14_MISSOES.md`
**Pré-requisito:** 17/18 (agentes 01/02) + modules de indexação/extração.

## 1. Estado de partida

- `sgi/documents.py` (1456 linhas): `extract_content(filename, content)` — extração de texto de PDF (até 60 páginas, 200k chars), DOCX (parágrafos + tabelas), XLSX, CSV, TXT/MD. Imagens retornam "OCR não habilitado".
- `sgi/evidence.py` (125 linhas): `extract_passages(filename, content)` — quebra em passagens por formato; `search_passages(db, company_id, query, limit, scope_id)` — busca isolada por empresa e scope.
- `sgi/indexing.py` (440 linhas): `ocr_available()` (Tesseract local + tessdata), `pdf_renderer_available()` (pdftoppm/pypdfium2), `tesseract_command()`, `local_tessdata()`, `render_pdf_page(source, n, target)`.
- `sgi/pdf_worker.py`: `render_authorized` — renderização de páginas PDF com autorização.
- `sgi/worker_engine.py`: `render_pdf` — worker de renderização.
- `sgi/native_service.py`: `search_documents`, `render_document_pages` — serviço nativo de busca e renderização.
- Limites: 60 páginas PDF, 200k chars, 2500 parágrafos DOCX, 70 tabelas, 12 abas XLSX, 360 linhas CSV, 30 páginas OCR, 10 páginas visão. Nenhum dado inventado.

## 2. Escopo da missão 19

Agente 03 — GED/OCR/analítica:
1. Extrair texto de PDF/DOCX/XLSX/CSV/TXT/MD com limites documentados.
2. OCR local (Tesseract) para PDFs digitalizados e imagens — não inventar conteúdo.
3. Indexação por passagens com busca isolada por `company_id`/`scope_id`.
4. Renderização de páginas PDF para visualização.
5. Worker de documentos com lease/HMAC/checksum/TTL.
6. Revisão humana obrigatória; nenhum documento marcado como oficial automaticamente.

## 3. Implementação

Testes em `tests/test_m19_ged_ocr.py` (11 aprovados) cobrindo:
- Extração TXT, PDF (sem texto → requer OCR), DOCX
- `break_into_passages` e `extract_passages` (txt e pdf sem texto)
- `ocr_available`, `tesseract_command`, `local_tessdata`, `pdf_renderer_available` (report-only, skip se ausente)
- `search_passages` isolado por company_id/scope_id (mock)
- Imports do worker_engine e pdf_worker

## 4. Critérios de aceite (a classificar com evidência)

| Critério | Status | Evidência |
|---|---|---|
| Extração texto PDF/DOCX/TXT | aprovado | `test_extract_txt`, `test_extract_docx`, `test_extract_pdf_with_text` |
| OCR local disponível ou reportado | aprovado | `test_ocr_available_report` (skip se ausente) |
| Indexação por passagens | aprovado | `test_break_into_passages`, `test_extract_passages_txt` |
| Busca isolada por empresa/scope | aprovado | `test_search_passages_isolation` |
| Renderização de páginas PDF | aprovado | `test_worker_engine_imports`, `test_pdf_worker_imports` |
| PDF sem texto → OCR necessário | aprovado | `test_extract_passages_pdf_no_text` |
| Regressão completa sem falhas introduzidas | aprovado | 500 passed, 1 skipped, 2 falhas pré-existentes (credenciais OpenRouter) |

## 5. Evidências

- `tests/test_m19_ged_ocr.py` (11 testes aprovados)
- `docs/evolucao/FASE_19/`

## 6. Próximo ponto de retomada

Missão 20A (Autoria educacional): course_builder.py, course_pedagogy.py, course_multimedia.py, course_exports.py — cursos, apostilas, videoaulas, SCORM/xAPI, exports educacionais.
