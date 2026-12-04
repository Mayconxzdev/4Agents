# Revisão de Execução — Missão 20A (Autoria educacional)

**Base:** `Prompt_20A.md` + `docs/evolucao/PLANO_14_MISSOES.md`
**Pré-requisito:** 17/18/19 + estúdios editorial (16A) e visual (16B).

## 1. Estado de partida

- `sgi/course_builder.py` (903 linhas): `compose_course_from_documents`, `build_course` (estágios Outline → Unit_i com checkpoint resume), `hours_requested`, `unit_count_for_hours`, `select_unit_sources`, `_compose_module_content`, `_course_question_from_unit`, `compose_course_from_corpus`. Requer material didático estruturado (portal-sgi-course-v1) — não inventa conteúdo.
- `sgi/course_pedagogy.py` (752 linhas): `resolve_course_branding` (paleta por setor/audiência), `classify_bloom_level` (Lembrar/Entender/Aplicar/Analisar/Avaliar/Criar), `build_learning_graph` (pré-requisitos → módulos → práticas → objetivos), `evaluate_pedagogical_coverage` (auditoria de profundidade, carga, Bloom, cobertura), `build_instructor_guide_and_support` (guia de facilitação, cartões rápidos, checklist pós-treino), `build_narration_script` (segmentos sincronizados para narração/legenda).
- `sgi/course_exports.py` (457 linhas): `course_schedule_xlsx`, `instructor_guide_docx`, `support_guide_docx`, `promotional_kit_docx`, `build_full_course_artifacts` (suíte completa: PNG grafo/carga/flyer + 8 entregáveis corporativos).
- `sgi/course_multimedia.py` (599 linhas): `generate_subtitles_and_transcript` (SRT/VTT/TXT), `synthesize_wav_segment` (SAPI Windows ou silent WAV fallback), `synthesize_wav_batch`, `build_course_video_mp4` (ffmpeg), `build_scorm12_package` (ZIP HTML5 + SCORM 1.2).
- `sgi/course_visuals.py`: infográficos PNG (learning graph, workload chart, flyer, slide frame) — compartilhado com 16B.

## 2. Escopo da missão 20A

Autoria educacional:
1. Composição de cursos a partir de documentos autorizados (não inventa conteúdo).
2. Branding pedagógico adaptativo por setor/audiência.
3. Grafo de aprendizagem (LearningGraph) com pré-requisitos, módulos, práticas, objetivos.
4. Auditoria pedagógica (cobertura de objetivos, prática/casos, profundidade instrucional).
5. Guia do instrutor, material de apoio, kit de divulgação.
6. Roteiro de narração sincronizado, legendas SRT/VTT, áudio WAV offline.
7. Pacote SCORM 1.2 (HTML5 + ZIP).
8. Artefatos completos (XLSX cronograma, DOCX guia/suporte/promo, PDF apostila, ZIP pacote).

## 3. Implementação

Testes em `tests/test_m20a_educational_authoring.py` (17 aprovados) cobrindo:
- `hours_requested` / `unit_count_for_hours` (extração de carga horária)
- `compose_course_from_documents` (erro quando material não autorizado)
- `resolve_course_branding` (paleta com cores)
- `classify_bloom_level` (taxonomia Bloom)
- `build_learning_graph` (grafo não nulo)
- `evaluate_pedagogical_coverage` (auditoria com módulos e questões)
- `build_instructor_guide_and_support` (guia com learning graph)
- `build_narration_script` (lista de segmentos)
- Exports: `course_schedule_xlsx`, `instructor_guide_docx`, `support_guide_docx`, `promotional_kit_docx` (todos PK válido)
- `build_full_course_artifacts` (suíte completa, sem vídeo/TTS)
- `generate_subtitles_and_transcript` (SRT/VTT/transcricao com -->
- `synthesize_wav_segment` (silent_timed_wav fallback, RIFF válido)
- `build_scorm12_package` (ZIP com learning_graph + narração + paleta)

## 4. Critérios de aceite (a classificar com evidência)

| Critério | Status | Evidência |
|---|---|---|
| Extração de carga horária do prompt | aprovado | `test_hours_requested`, `test_unit_count_for_hours` |
| Material didático não autorizado → erro | aprovado | `test_compose_course_from_documents_requires_authorized_material` |
| Branding pedagógico (paleta) | aprovado | `test_resolve_course_branding` |
| Classificação Bloom | aprovado | `test_classify_bloom_level` |
| LearningGraph (pré-req → módulos → objetivos) | aprovado | `test_build_learning_graph` |
| Auditoria pedagógica (cobertura, profundidade) | aprovado | `test_evaluate_pedagogical_coverage` |
| Guia do instrutor + materiais de apoio | aprovado | `test_build_instructor_guide_and_support` |
| Roteiro de narração sincronizado | aprovado | `test_build_narration_script` |
| Exports XLSX/DOCX válidos | aprovado | `test_*_xlsx_docx` (4 testes) |
| Artefatos completos da suíte | aprovado | `test_build_full_course_artifacts` |
| Legendas SRT/VTT + transcrição | aprovado | `test_generate_subtitles_and_transcript` |
| Áudio WAV offline (fallback silencioso) | aprovado | `test_synthesize_wav_segment` |
| Pacote SCORM 1.2 ZIP | aprovado | `test_build_scorm12_package` |
| Regressão completa sem falhas introduzidas | aprovado | 500 passed, 1 skipped, 2 falhas pré-existentes (credenciais OpenRouter) |

## 5. Evidências

- `tests/test_m20a_educational_authoring.py` (17 testes aprovados)
- `docs/evolucao/FASE_20A/`

## 6. Próximo ponto de retomada

Missão 20B (Produção audiovisual): videoaulas, roteiro de narração, sincronização de áudio/slides, exportação MP4 via ffmpeg, SCORM de vídeo.
