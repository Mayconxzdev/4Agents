# Homologacao Windows - Portal SGI 0.5.0

- Ambiente SERVIDOR: Windows x64; 73 testes passaram (1 aviso de depreciacao Starlette/httpx), 139,76s.
- Quatro fluxos reais em navegador contra executavel congelado: qualidade, NR, dados/documentos, curso, utilizando qwen3:4b no Ollama local.
- OCR em portugues no executavel: aprovado.
- Instalacao Python dispensada no pacote final; Ollama/modelo opcional e externo ao pacote.
- Catalogo oficial MTE consultado ao vivo; INCRA e NR-1 indexados; Anvisa parcial (3 paginas sem texto mesmo apos OCR).
- Correcao inicializador, ciclo de vida FastAPI, SQLite backup/restauracao, PDFium/OCR, detalhes recolhidos, busca semantica experimental com fallback textual.
- Nao inclui motor completo ISO/NR, pesquisa web irrestrita, BI avancado ou garantia de qualidade pedagogica de cursos longos. Pareceres dependem de revisao de profissional habilitado.
- Teste em maquina limpa do destinatario, aceite baseado nos audios originais e assinatura digital continuam pendentes.
- Distribuicao separada: ENTREGA/Portal_SGI_Windows_x64.zip.
- Evidencias preservadas nesta pasta; arquivos temporarios de build e OCR duplicado removidos somente apos validacao.
