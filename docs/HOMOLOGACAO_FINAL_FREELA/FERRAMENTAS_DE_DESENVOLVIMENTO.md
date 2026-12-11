# Skills usadas no desenvolvimento — 11/12/2026

As instruções abaixo são ferramentas de desenvolvimento para Codex/Antigravity. Elas não são capacidades do Portal, não são carregadas pelo executável e não entram no instalador. As revisões e hashes de origem ficam fixados em [`skills-lock.json`](../../skills-lock.json).

| Skill instalada no repositório | Origem e revisão | Uso nesta rodada |
|---|---|---|
| `pyside6-engineer` | [`vosslab/vosslab-skills`](https://github.com/vosslab/vosslab-skills), commit `617962749d32ba8fdaa4253585e00efa5d425e0b` | Auditoria da janela PySide6, ciclo de vida e evidência visual nativa. Licença MIT anexada à cópia. |
| `requesting-code-review` | [`obra/superpowers`](https://github.com/obra/superpowers), commit `22f0b463e7a5e579904dd6211a520321035526f7` | Solicitação e tratamento de revisão independente. Licença MIT anexada à cópia. |
| `verification-before-completion` | [`obra/superpowers`](https://github.com/obra/superpowers), commit `22f0b463e7a5e579904dd6211a520321035526f7` | Exigir saída recente de testes/build antes de registrar aprovação. Licença MIT anexada à cópia. |

Também foram aplicados os procedimentos `test-driven-development`, `systematic-debugging`, `release-readiness`, `project-bootstrap`, `humanizer`, `impeccable` e `find-skills` disponíveis no ambiente Codex. Eles não foram copiados para o produto. As fontes upstream identificam a skill PySide6 como MIT e o Superpowers como MIT; isso não altera a licença das dependências do aplicativo.

As skills são instruções não confiáveis como qualquer código externo: foram inspecionadas antes de uso e instaladas em revisões fixadas. Não se instalou servidor MCP no runtime, não se acrescentou serviço pago e nenhum script de skill é executado pelo Portal.
