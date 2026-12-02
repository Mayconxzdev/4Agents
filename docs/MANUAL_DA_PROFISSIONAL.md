# Manual da Profissional — Portal SGI v2.0.0

O **Portal SGI** foi projetado para trabalhar diretamente no seu computador Windows, sem exigir conhecimento técnico, instalação de Python, pacote Office ou conexão obrigatória com a internet. Os dados das empresas ficam guardados localmente, com separação rígida entre clientes e filiais.

---

## 1. Conceitos Principais (Sem Complicação)

- **Empresa e Estabelecimentos / Unidades:** Tudo começa escolhendo a empresa ativa no topo da tela. Se a empresa tiver matriz, filiais, obras ou centros de distribuição distintos, cadastre cada unidade no botão **Unidades** para que documentos, NRs e auditorias nunca se misturem entre endereços diferentes.
- **Modo Offline vs. IA Opcional:** Leitura de arquivos (PDF, Word, Excel, imagens/OCR), cálculos de qualidade/indicadores, investigação de NRs e geração de documentos padronizados funcionam **sem internet e sem IA paga**. Se quiser redação assistida mais rica, você pode ativar IA local gratuita (**Ollama**) ou uma chave em nuvem em **Configurações**.
- **Documentos `[local]` são protegidos:** Documentos marcados como confidenciais/locais **nunca** são enviados para provedores de IA em nuvem, mesmo que você conecte uma chave externa.
- **Revisão humana antes de publicar:** O sistema prepara minutas, planos, matrizes e cursos completos, mas **nada é incorporado ao acervo oficial da empresa sem a sua validação** na tela de **Revisão e acervo**.

---

## 2. Roteiro do Dia a Dia na Interface

### Passo 1 — Selecionar ou Cadastrar Empresa (`Empresas` ou `+ Empresa`)
- Informe Nome/Razão Social, CNPJ (validado automaticamente), CNAE principal, porte/efetivo e breve descrição real das operações.
- Quanto mais fiel o CNAE e a descrição operacional (máquinas, altura, inflamáveis, câmara fria, frota, laboratório etc.), mais preciso fica o enquadramento das NRs e processos.

### Passo 2 — Organizar o Acervo (`Revisão e acervo` ou arrastar arquivos)
- Importe POPs, manuais, planilhas de indicadores, registros de não conformidades ou fichas de equipamento individualmente ou usando **Importar em lote**.
- O sistema extrai texto, tabelas e aplica OCR automático quando encontra PDFs escaneados.
- Use **`Ctrl+K`** a qualquer momento para abrir a **Busca rápida** entre empresas, documentos, memória e trabalhos.

### Passo 3 — Solicitar um Trabalho (`Novo trabalho` ou `Ctrl+N`)
Descreva em português natural o que você precisa. O coordenador identifica automaticamente se o pedido envolve um único especialista ou vários ao mesmo tempo:

1. **Qualidade, ISO e Implementação (Agente 1):** Diagnóstico, contexto organizacional, requisitos ISO 9001/14001/45001, SIPOC, fluxogramas/BPMN, FMEA, cálculo SPC/Cpk, planos 5W2H, CAPA 8D e planejamento/execução assistida de auditorias.
2. **Segurança do Trabalho e NRs (Agente 2):** Investigação de NR-01 a NR-38 por estabelecimento, SESMT (NR-04), CIPA (NR-05), inventário de riscos/documentos obrigatórios e conferência de vigência/portarias do MTE.
3. **GED, Formulários, Dados e Indicadores (Agente 3):** Organização documental, comparação de versões, formulários operacionais com lógica condicional e fórmulas, tratamento de planilhas heterogêneas, relatórios e painéis executivos.
4. **Capacitação e Cursos (Agente 4):** Desenvolvimento de cursos novos a partir de uma norma, tema ou ementa, respeitando carga horária (`2h`, `4h`, `8h` etc.) com apostila do participante, apresentação em slides com notas do instrutor, exercícios e banco de questões com gabarito.

> **Quando faltam dados:** Se você pedir um cálculo ou análise sem ter anexado os números ou evidências necessários, o Portal SGI fará perguntas objetivas em vez de inventar resultados.

### Passo 4 — Revisar e Exportar
1. Acompanhe o andamento na própria tela (`Histórico de trabalhos` guarda tudo para reabrir depois).
2. Ao concluir (`aguardando revisão`), acesse **Revisão consolidada**: verifique fontes citadas, vínculos entre domínios (por exemplo, um desvio de indicador que gerou plano 5W2H e reciclagem) e aprove o que deseja incorporar ao acervo.
3. Exporte os entregáveis prontos:
   - **Relatório Executivo (PDF)** e **Apresentação (PPTX)** com identidade visual adaptada ao perfil da empresa;
   - **Apostila do Participante (PDF)** para treinamentos;
   - **Formulário Operacional (PDF)** para impressão ou campo;
   - **Painel de Indicadores (HTML interativo)** e **Diagrama de Fluxo (SVG)**;
   - **Planilhas (XLSX)** e **Documentos editáveis (DOCX)**.

---

## 3. Automação da Rotina (`Rotina e Automação`)

Para reduzir retrabalho em clientes recorrentes:
- **Pastas monitoradas autorizadas:** Aponte uma pasta local (ou sincronizada pelo OneDrive/SharePoint/rede) da cliente; ao clicar em **Sincronizar agora**, o Portal importa apenas arquivos novos ou alterados, evita duplicatas, detecta novas revisões e aponta quais processos/auditorias precisam ser revisados.
- **Radar de pendências e Agenda (`.ics`):** Centraliza ações vencidas, auditorias pendentes, documentos desatualizados, cursos aguardando validação e indicadores fora da meta. Exporte o arquivo `.ics` para importar lembretes no Outlook ou Google Agenda.
- **Rotinas recorrentes:** Cadastre rotinas mensais/trimestrais (ex.: conferência mensal de indicadores ou reciclagem anual) para gerar novos ciclos reaproveitando evidências anteriores.

---

## 4. Acessibilidade, Atalhos e Suporte Rápido

- **`Ctrl+K`**: Busca rápida no acervo da empresa.
- **`Ctrl+N`**: Abrir novo trabalho imediatamente.
- **`F1`** ou botão **Diagnóstico**: Verificar saúde do computador (disco, memória, banco de dados, leitura de PDF/OCR e detecção de IA local).
- **Conforto visual (`Configurações`):** Ative **Texto grande (115%)** e **Alto Contraste (WCAG AAA)** com um clique.
- **Configurações avançadas (`Discovery Lab`):** Mantido recolhido por padrão para não poluir a tela; use apenas se desejar consultar catálogos técnicos ou provedores alternativos.
