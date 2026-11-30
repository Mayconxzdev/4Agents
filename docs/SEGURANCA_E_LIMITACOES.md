# Regras de segurança e limites de responsabilidade

- Projeto **somente local**, ouvindo 127.0.0.1, sem configuração de TLS. Não publicar diretamente na internet ou rede local.
- Senha via Argon2; cookies assinados e SameSite Strict; formulários protegidos por CSRF; primeiro cadastro restrito a loopback (salvo execução de testes).
- Todos os dados das empresas ficam no mesmo banco de uma única conta consultora. A separação por empresa é lógica; **não há autenticação de funcionários diferentes**.
- Arquivos têm limite de 15 MB e extensão permitida; são baixados como anexo. **Não há antivírus, sandbox de PDF ou detecção automática de anexos maliciosos**.
- Logs operacionais registram alterações principais. Não constituem trilha imutável com assinaturas digitais.
- O backup ZIP inclui dados sensíveis. A proteção do arquivo fica a cargo de quem o armazena. O segredo de sessão é exclusivo do computador.
- O status de triagem das NRs é preenchido por humano, não calculado por IA; versão e fonte precisam de conferência.
- Evidências ausentes do acervo não provam a inexistência de uma atividade, procedimento ou requisito.
- Exportações são **minutas técnicas**. Conferência do consultor é obrigatória antes de uso externo.
- Consultar licença específica de conteúdo ISO antes de entrada em serviços de IA.
- IA, quando configurada, gera somente rascunhos e não possui ferramentas para agir no sistema. Não há RAG nem acesso autônomo a documentos.
- **Não executado aqui:** teste real em Windows, varredura de dependências com CVEs, avaliação de penetração, testes de concorrência e teste visual com browser automatizado.
