# Homologação Técnica — Agente 04 (Capacitação, Cursos e Treinamentos)

Data: 2026-12-02  
Escopo: Conclusão profissional e autônoma do **Agente 04** do Portal SGI, preservando execução determinística (sem IA generativa) e autoria assistida com checkpoints em qualquer PC Windows, sem exigir GPU ou Microsoft Office.

---

## 1. Estudo Comparativo de Ferramentas Open Source e Arquitetura Adotada

| Domínio | Alternativas Avaliadas | Decisão no Portal SGI | Justificativa Técnica |
|---|---|---|---|
| **Estruturação e Design Instrucional** | Planilhas/JSON manuais vs. `LearningGraph` explícito + Taxonomia de Bloom | Motor próprio determinístico (`sgi/course_pedagogy.py`) | Constrói grafo dirigido (pré-requisitos → módulos → atividades → questões A/B/C/D e dissertativas → objetivos Bloom → fontes) e mede profundidade real proporcional à carga horária. |
| **Apresentações e Diagramação** | Marp CLI, Reveal.js (requerem Node.js/browser headless para PPTX/PDF) vs. `python-pptx` + `Pillow` + `python-docx` + `ReportLab` | `python-pptx` + `Pillow` + `python-docx` + `ReportLab` | 100% Python nativo, zero dependência Node/Office, gera `.docx`, `.pdf` e `.pptx` editáveis com identidade visual adaptada ao setor/público e notas do instrutor em todos os slides. |
| **Interatividade e LMS** | H5P / Lumi Desktop (pesado, requer Electron/runtime extra) vs. **SCORM 1.2 + HTML5 Acessível** | Pacote ZIP **SCORM 1.2** (`imsmanifest.xml` + `scorm_api.js` + `index.html`) | Leve (~50 KB), compatível com Moodle/Canvas/LMS corporativos, acessível (WCAG: `lang="pt-BR"`, `skip-link`, teclado, `aria-live`, transcrição expansível) e quiz autocorrigível offline. |
| **Narração e Áudio Offline** | Piper TTS / Kokoro TTS (exigem download de modelos ONNX/PyTorch ~80–350 MB) vs. **Windows SAPI (`System.Speech`) em lote + fallback `wave`** | Windows SAPI em lote (`synthesize_wav_batch`) + fallback silencioso stdlib `wave` | Zero pacotes adicionais em máquinas Windows com voz instalada; fallback determinístico em ambientes headless/sem áudio, garantindo estabilidade em qualquer computador. |
| **Construção de Vídeo e Legendas** | MoviePy / ImageIO / `ffmpeg` | **`ffmpeg`** (quando presente no PATH) + `.srt`/`.vtt`/transcrição sempre gerados | Monta `video-resumo-curso.mp4` (1280×720 H.264/AAC) sincronizado com áudio e legendas; quando `ffmpeg` não está instalado na estação, degrada graciosamente com `video-status.txt` sem falhar o trabalho. |

---

## 2. Capacidades Implementadas no Agente 04

### 2.1 Motor Pedagógico, `LearningGraph`, Branding e Auditoria (`sgi/course_pedagogy.py`)
- **`resolve_course_branding`**: adapta paleta visual, foco de público e tom didático ao setor/perfil da organização (`industrial_seguranca`, `saude_laboratorio`, `logistica_operacional`, `agro_campo`, `corporativo_qualidade`).
- **`build_learning_graph`**: constrói grafo completo ligando pré-requisitos, módulos sequenciais, atividades práticas/estudos de caso, questões objetivas/dissertativas, níveis de Bloom e `traceability_matrix`.
- **`evaluate_pedagogical_coverage`**: calcula densidade (`words_per_hour`), distribuição de carga (teoria / prática / avaliação), cobertura de objetivos, cobertura prática/rubricas e presença de questões objetivas + dissertativas. Cursos longos (`>= 4h` com minutos planejados ou `>= 6h`) são reprovados quando superficiais (`words_per_hour < 90`, banco de questões insuficiente ou módulos sem prática).
- **`audit_cross_material_consistency`**: verifica consistência de título, carga horária, módulos, questões e paridade 1:1 com o gabarito entre apostila, slides, plano de aula, avaliação, gabarito e SCORM.
- **`build_instructor_guide_and_support` e `build_narration_script`**: gera roteiro detalhado do instrutor, guia rápido pós-treinamento com checklist de aplicação, kit de divulgação multicanal (e-mail, WhatsApp/Teams, intranet) e roteiro sincronizado de narração/descrição visual.

### 2.2 Autoria, Composição sem IA, Checkpoints e Quality Gate (`sgi/course_builder.py`, `sgi/quality_gate.py`, `sgi/consultation.py`)
- **`compose_course_from_corpus` (sem IA generativa)**: calibra o tempo didático realista (teoria + prática + estudo aplicado), gera questões objetivas A/B/C/D com distratores extraídos do próprio acervo + questões dissertativas cobrindo todas as unidades e enriquece o pacote sem chamar nenhuma LLM.
- **`build_course` (assistido por IA)**: orienta profundidade proporcional aos minutos da unidade (`>= 180` palavras em unidades `>= 45 min`), salva checkpoints após o `Outline` e após cada unidade concluída e retoma exatamente do ponto interrompido sem regerar unidades válidas.
- **`quality_gate.review_generated`**: bloqueia cursos de 6h–8h rasos (`words_per_hour < 90`), bancos insuficientes de questões ou módulos sem atividade prática.

### 2.3 Visuais, Multimídia, SCORM 1.2 e Entregáveis Corporativos (`sgi/course_visuals.py`, `sgi/course_multimedia.py`, `sgi/course_exports.py`, `sgi/documents.py`, `sgi/native_exports.py`)
Cada curso completo do Agente 04 gera, a partir de uma única especificação verificada:
- `apostila.docx` e `apostila.pdf` (com `grafo-aprendizagem.png` e `distribuicao-carga-horaria.png` embutidos)
- `slides.pptx` (paleta adaptada à empresa/público, slides dos diagramas e notas do instrutor preenchidas em todos os slides; mantendo contagem compatível em cadastros manuais simples)
- `plano-de-aula.docx` (cronograma minuto a minuto, rubrica e matriz de rastreabilidade do `LearningGraph`) e `cronograma-plano-de-aula.xlsx` (3 abas: Cronograma, Grafo de Aprendizagem e Auditoria Pedagógica)
- `caderno-exercicios.docx`, `avaliacao.docx` e `gabarito.docx` (paridade 1:1)
- `roteiro-do-instrutor.docx`, `material-de-apoio-guia-rapido.docx`, `kit-divulgacao-multicanal.docx`
- `divulgacao.pdf`, `divulgacao-curso.png`, `grafo-aprendizagem.png`, `distribuicao-carga-horaria.png`
- `legendas-acessiveis.srt`, `legendas-acessiveis.vtt`, `transcricao-acessivel.txt`
- `pacote-interativo-scorm12.zip` (XML `imsmanifest.xml` válido ADL SCORM 1.2 + `scorm_api.js` + `index.html` acessível)
- `video-resumo-curso.mp4` (montado localmente via `ffmpeg` + Windows SAPI quando `ffmpeg` está disponível no PATH)
- `auditoria-pedagogica-e-consistencia.json`

### 2.4 Revisão Pedagógica e Exportação na UI Windows (`sgi/native_review.py`, `native_review_ui.py`)
- Card **"Cursos e capacitações incorporados"** na tela **Revisão e acervo**, exibindo carga horária, cobertura, profundidade e status da validação pedagógica, com botões para **Exportar kit completo (ZIP)** e **Registrar revisão pedagógica**.

---

## 3. Evidências de Verificação Executadas

1. **Suíte dedicada do Agente 04 (`tests/test_agent04_courses_suite.py`) — 5/5 aprovados:**
   - **Curso inédito de 2h sem IA generativa** (*Higienização e Controle de Alergênicos em Indústria de Alimentos*, HTTP bloqueado): validou `LearningGraph`, cobertura de 100% dos objetivos, questões A/B/C/D + dissertativa e branding adaptado.
   - **Curso inédito de 8h (sem IA e com IA controlada)** (*Segurança em Movimentação de Cargas e Pontes Rolantes*): 8 módulos, 480 min, profundidade aprovada e consistência entre materiais.
   - **Guarda de profundidade para 8h**: curso artificial com 8 módulos rasos somando 480 min foi explicitamente reprovado tanto por `evaluate_pedagogical_coverage` quanto por `quality_gate.review_generated`.
   - **Simulação de interrupção e falha na unidade 4 de 8h**: retomou a partir do checkpoint preservando as 3 unidades já concluídas (`resumed_units == 3`), sem regerar `Outline` nem unidades 1–3.
   - **Validação independente de artefatos e UI Windows**: `python-docx`, `python-pptx` (notas do instrutor em todos os slides), `pypdf` + `pypdfium2`, `openpyxl`, `Pillow`, `xml.etree.ElementTree` no `imsmanifest.xml`, `.srt`/`.vtt`, vídeo `.mp4` gerado via `ffmpeg` (> 30 KB com cabeçalho `ftyp`), e fluxo offscreen PySide6 (`review.incorporate`, `review.courses`, `review.record_course_review`, `review.export_course_kit`).
2. **Inspeção visual direta das imagens geradas:** renderizadas em PNG via `pypdfium2` e abertas diretamente (`apostila_p1.png`, `apostila_p2.png`, `grafo-aprendizagem.png`, `distribuicao-carga-horaria.png`, `divulgacao-curso.png`), confirmando contraste, hierarquia tipográfica e ausência de sobreposição.
3. **Bateria completa do repositório após o último ajuste:**
   - `.\.venv\Scripts\python.exe -m pytest -q` → **243 passed, 2 warnings** (zero regressões nos 238 testes anteriores + 5 testes novos do Agente 04).
   - `.\.venv\Scripts\python.exe native_main.py --smoke` → **exit code 0** com renderização da janela desktop verificada.

---

## 4. Limitações Conhecidas e Declaração de Revisão Pedagógica

- **Ausência de validação pedagógica externa por instrutor humano nesta homologação:** embora o sistema realize auditorias automatizadas de cobertura de objetivos, densidade horária, consistência cruzada e paridade entre avaliação e gabarito, **nenhum instrutor ou especialista humano externo revisou ou homologou pedagogicamente os cursos gerados durante esta execução**.
- Por design de governança, todo curso gerado ou incorporado mantém explicitamente `external_validation_performed = False` e o estado `pendente de validação externa por instrutor habilitado`, devendo ser conferido e validado por profissional responsável antes de aplicação ou emissão de certificados internos.
