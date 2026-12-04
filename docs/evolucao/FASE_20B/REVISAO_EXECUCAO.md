# Revisão de Execução — Missão 20B (Produção audiovisual)

**Base:** `Prompt_20B.md` + `docs/evolucao/PLANO_14_MISSOES.md`
**Pré-requisito:** 20A (Autoria educacional) + `course_multimedia.py` + `course_pedagogy.py`.

## 1. Estado de partida

- `sgi/course_multimedia.py` (599 linhas):
  - `generate_subtitles_and_transcript(narration_segments, course_title)` — SRT/VTT/TXT acessíveis.
  - `synthesize_wav_segment(text, out_path, min_duration_sec, *, allow_tts)` — WAV via SAPI Windows ou silent WAV fallback.
  - `synthesize_wav_batch(segments, allow_tts)` — lote de áudios.
  - `build_course_video_mp4(course_data, narration_segments, company_name, palette, *, max_slides, allow_tts)` — MP4 HD via ffmpeg (slide frames + áudio + legendas). Retorna `{'available': bool, 'reason', 'mp4_bytes', 'engine'}`; sem ffmpeg → `available=False`, não falha.
  - `build_scorm12_package(course_data, learning_graph, narration_segments, company_name, palette, *, diagrams)` — ZIP HTML5 + SCORM 1.2.
- `sgi/course_pedagogy.py`: `build_narration_script`, `build_learning_graph`, `resolve_course_branding`.
- `sgi/course_visuals.py`: `render_slide_frame_png` (frames de slide para vídeo).
- Nenhum conteúdo de áudio/vídeo é inventado sem fonte; ffmpeg opcional (offline-first).

## 2. Escopo da missão 20B

Produção audiovisual:
1. Roteiro de narração sincronizado (segmentos com start/end/duração/texto/visual).
2. Legendas SRT/VTT + transcrição acessível.
3. Áudio WAV offline (SAPI Windows ou silent WAV fallback quando TTS indisponível).
4. Vídeo MP4 do curso (ffmpeg opcional; sem ffmpeg → relata indisponibilidade, não regressão).
5. Pacote SCORM 1.2 com vídeo/legendas/learning graph.
6. Sincronização áudio-slides para videoaulas.

## 3. Implementação

Testes em `tests/test_m20b_av_production.py` (5 aprovados) cobrindo:
- `build_narration_script` — segmentos sincronizados com start/end/duração/texto
- `generate_subtitles_and_transcript` — SRT/VTT/transcrição com --> e conteúdo
- `synthesize_wav_batch` — lote offline (silent_timed_wav, RIFF válido, duração > 0)
- `build_course_video_mp4` — sem ffmpeg → available=False, reason menciona ffmpeg, mp4_bytes=None (não regressão)
- `build_scorm12_package` — ZIP válido (PK) com learning_graph + narração + paleta + diagramas

## 4. Critérios de aceite (a classificar com evidência)

| Critério | Status | Evidência |
|---|---|---|
| Roteiro de narração sincronizado | aprovado | `test_build_narration_script_for_video` |
| Legendas SRT/VTT + transcrição | aprovado | `test_generate_subtitles_for_video` |
| Áudio WAV offline (fallback silencioso) | aprovado | `test_synthesize_wav_batch_offline` |
| Vídeo MP4 sem ffmpeg → não regressão | aprovado | `test_build_course_video_mp4_no_ffmpeg` |
| Pacote SCORM 1.2 ZIP | aprovado | `test_build_scorm12_package_video` |
| Regressão completa sem falhas introduzidas | aprovado | 500 passed, 1 skipped, 2 falhas pré-existentes (credenciais OpenRouter) |

## 5. Evidências

- `tests/test_m20b_av_production.py` (5 testes aprovados)
- `docs/evolucao/FASE_20B/`

## 6. Próximo ponto de retomada

Missão 21 — verificar os módulos disponíveis (possivelmente trabalhador/coordenador, Evidence Graph, ou outro agente do plano de 14 missões).
