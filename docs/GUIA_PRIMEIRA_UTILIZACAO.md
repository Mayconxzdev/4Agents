# Guia de primeira utilização — Portal SGI 2.3.2 (candidato de testes)

O Portal é um aplicativo Windows para quatro atividades: **qualidade/ISO, segurança e NRs, documentos/indicadores e cursos**. Não exige Python nem Microsoft Office no computador da profissional.

## 1. Instalar

- **Instalador:** `Portal_SGI_Setup_2.3.2_Windows_x64.exe`. Os arquivos são distribuídos com manifesto SHA-256 e o instalador pode apresentar avisos porque ainda não possui assinatura digital comercial. Não desative proteções do Windows para instalá-lo.
- **Alternativa portátil:** extrair `Portal_SGI_2.3.2_Portatil_Windows_x64.zip` e abrir `PortalSGI-Portable/PortalSGI.exe` apenas em computador autorizado. **Ela também pode ser bloqueada pelo Windows se não estiver assinada**; não contorne as proteções. O candidato passou em Windows independente do GitHub Actions, mas não no PC definitivo da cliente e permanece sem assinatura de código. Não desative proteções de segurança.
- Ambas as modalidades usam uma base local no perfil Windows; faça backup pela interface antes de substituir qualquer instalação antiga. Nunca apague a pasta de dados manualmente.

## 2. Abrir e diagnosticar

1. Abra **Portal SGI Professional** pelo Menu Iniciar ou pelo executável portátil.
2. Siga o **Assistente inicial**. Depois é possível reabri-lo em **Configurações**.
3. Pressione **F1** para verificar banco local, espaço em disco, leitura de documentos e disponibilidade de OCR. **O pacote atual inclui um mecanismo de OCR local com idiomas português e inglês**, testado em modo offline. Use o diagnóstico para verificar se funciona no seu computador; uma instalação adicional do Tesseract só é necessária como alternativa quando a biblioteca embarcada não estiver disponível.
4. Em Configurações você pode ajustar tamanho do texto, contraste, backup e restauração. O Discovery Lab e a síntese de voz permanecem escondidos nas opções avançadas.

## 3. Criar empresa e trabalhar

1. Clique em **+ Empresa**, informe nome, CNPJ e CNAE quando conhecidos, descreva operações e cadastre os estabelecimentos/filiais necessários.
2. Abra **Acervo** e importe um POP, uma planilha ou um documento de teste que você tenha autorização para usar.
3. Use **Ctrl+N → Novo trabalho** e descreva em linguagem natural. Exemplo: *“Analise os riscos do processo descrito no POP e crie um plano 5W2H e uma matriz de NRs candidatas, com justificativas.”*
4. Verifique as fontes, dados e números antes de aprovar. Quando faltarem evidências, mantenha os pontos como pendentes — não transforme hipóteses em obrigações confirmadas.
5. Se o pedido for de **curso sem IA**, use o botão **Preparar plano didático guiado (sem IA)**, preencha conteúdo real, práticas, critérios de correção e ao menos uma questão com alternativas A) B) C) D). O programa importa o plano como fonte local e o utiliza nas apostilas, slides e avaliações.
6. Em **Trabalhos**, use **Conferir entrega** antes de encaminhar ao cliente. **Exportar ZIP** entrega um resumo de revisão e os principais arquivos profissionais; os registros técnicos são preservados separadamente. Nunca envie uma entrega com bloqueios.

## 4. Internet e IA gratuitas

O Portal permite operações locais sem serviço pago obrigatório. Provedores de IA em nuvem são **opcionais**, sujeitos a limites, indisponibilidade, autorização e política de custo. Nunca envie dados confidenciais, pessoais ou documentos internos para uma API gratuita sem autorização e classificação adequadas. A ausência de API não deve impedir criar e consultar empresas ou executar funções determinísticas.

O Tesseract é um mecanismo de OCR gratuito opcional. Quando necessário e autorizado, pode ser instalado separadamente, com modelos português/inglês. Consulte diagnóstico para verificar se o mecanismo está disponível.

**Vídeos narrados não fazem parte do freela**. Cursos com planos, apostilas, apresentações e avaliações integram o escopo; recursos avançados de áudio são complementos opcionais.

## 5. Revisão, backup e suporte

- **Revisão profissional:** a ferramenta não substitui inspeções, medições, responsável técnico, licença de uso de normas ISO nem a decisão da especialista.
- **Backup:** Configurações → Criar backup. Para restaurar, escolha **nova pasta**, confira o conteúdo e só então passe a utilizá-la.
- **Dados:** por padrão permanecem em `%USERPROFILE%\.portal_sgi`; a desinstalação não deve apagá-los.
- **Ajuda e diagnóstico:** F1. **Busca:** Ctrl+K. **Novo trabalho:** Ctrl+N.

Consulte [Manual da Profissional](MANUAL_DA_PROFISSIONAL.md), [Aceite do Freela](ACEITE_FREELA.md) e [Limitações de Segurança](SEGURANCA_E_LIMITACOES.md).


## Pacote de teste 2.3.2 (10/12/2026)

**SHA-256 do instalador:** `3CB3EEE5656872277BC5AB01F464B1EEE0720BCC008F1262AE7A46FB478D059C`. **SHA-256 do ZIP portátil:** `D3E8AA2F7700EBFE5C4FF2BD8769165033C558343F5C2AB7CFEACF05F9348843`. Código da distribuição congelado na tag `v2.3.2` (commit `856d266`).

O build no runner Windows passou, incluindo instalação e desinstalação com dados preservados. [Baixar o candidato de teste e seus manifestos](https://github.com/Mayconxzdev/4Agents/actions/runs/48556737678/artifacts/16411490379). Não execute em uma estação cujo Windows recuse o instalador; solicite a assinatura confiável ao publicador e confira o SHA-256 antes de qualquer distribuição comercial. A aprovação final depende de testar os trabalhos da consultora em ambiente autorizado.
