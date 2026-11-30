# Portal SGI Desktop — evolução 0.6

- Interface nativa Qt Widgets / PySide6, com layout próprio, sem navegador e sem listener HTTP.
- Banco SQLite e fila persistente compartilhados com o núcleo anterior. A migração de armazenamento foi centralizada em sgi/storage.py.
- Entrada direta no perfil Windows, sem senha; arquivos privados não são enviados à nuvem.
- Busca de empresas por nome e CNPJ: Fichário, BrasilAPI e Data Stone como alternativa. Validação de dígitos para CNPJ numérico e alfanumérico; fonte e data de consulta registradas no contexto. Busca por nome testada com resposta real, consulta de CNPJ real confirmada. Não é certidão oficial.
- Importação múltipla com deduplicação e OCR local; planilha com perfil de colunas, triagem de NRs com fatos informados, contexto da empresa na geração local.
- Exportações adicionais: checklist de auditoria XLSX, matriz NR XLSX, indicador XLSX com gráfico, formulário DOCX.
- 73 testes anteriores passaram depois da separação do armazenamento; 3 novos testes de serviço desktop passaram separadamente.
- Primeira aceitação nativa: os quatro objetivos completados, incluindo curso com Qwen3 4B real. A rodada final verifica novamente os fluxos com a nova interface e exportações.
- Capturas feitas com o plugin normal do Windows para evitar a ausência de fontes no renderizador offscreen.
- Limites: motor normativo e pesquisa web não são universais; não há inferência cloud automática, instalador Ollama incluso nem validação de todo o escopo original por especialista. Os módulos avançados legados de edição não foram todos migrados para a UI Qt. A IA de 4B não garante material técnico correto ou cursos extensos completos.
- O executável é Windows x64 e não tem assinatura digital. A versão anterior continua preservada para recuperação.

Fontes de implementação: https://doc.qt.io/qtforpython-6/ ; https://fichario.app/api ; https://brasilapi.com.br/docs ; https://www.datastone.com.br/consulta/api-publica ; https://www.gov.br/receitafederal/pt-br/acesso-a-informacao/acoes-e-programas/programas-e-atividades/cnpj-alfanumerico
