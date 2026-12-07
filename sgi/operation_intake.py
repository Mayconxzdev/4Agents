"""Perguntas operacionais a partir de DECLARAÇÕES do cliente, sem enquadramento legal.

A mesma empresa pode acumular dezenas de operações; CNAE e setor não são
usados como prova. O resultado é hipótese que demanda inspeção/validação.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata


def _plain(value: str) -> str:
    value = unicodedata.normalize("NFKD", str(value or "").casefold())
    return "".join(c for c in value if not unicodedata.combining(c))


@dataclass(frozen=True)
class _SignalRule:
    id: str
    area: str
    expression: str
    question: str
    reason: str


_RULES: tuple[_SignalRule, ...] = (
    _SignalRule(
        "machines", "seguranca", r"\b(?:maquin\w*|tornos?|cnc|prensas?|fresadoras?|solda\w*|usinagem)\b",
        "Quais máquinas são utilizadas, suas proteções e rotinas de operação, inspeção e manutenção?",
        "Máquinas declaradas não bastam para determinar riscos ou enquadramento na NR-12.",
    ),
    _SignalRule(
        "electricity", "seguranca",
        r"\b(?:eletric\w*|energizad\w*|quadro\w* de distribuicao|subestac\w*)\b",
        "Quem executa tarefas elétricas e quais condições de energização, bloqueio e capacitação foram verificadas?",
        "Atividade elétrica citada exige apuração de tarefas reais e possível NR-10, não conclusão automática.",
    ),
    _SignalRule(
        "height", "seguranca",
        r"\b(?:telhad\w*|andaim\w*|altura|fachada\w*|rapel)\b",
        "Onde se trabalha em altura e quais acessos, proteções coletivas e avaliações da tarefa existem?",
        "Somente a altura, frequência e condições observadas permitem avaliar exigências pertinentes.",
    ),
    _SignalRule(
        "chemicals", "seguranca",
        r"\b(?:solvent\w*|quimic\w*|reagent\w*|acid\w*|resina\w*|tinta\w*|pintura)\b",
        "Quais produtos químicos, FDS, operações, vias de contato e medidas de controle foram verificados?",
        "Menção a produtos não caracteriza exposição, intensidade ou obrigatoriedade normativa.",
    ),
    _SignalRule(
        "biological", "seguranca",
        r"\b(?:sangue|perfurocortant\w*|biologic\w*|analise\w* clinica\w*|coleta de amostras|material infectante)\b",
        "Quais materiais biológicos, tarefas de coleta e controles reais estão presentes por função?",
        "Verificar biossegurança no local antes de qualquer conclusão sobre NR-32 ou riscos biológicos.",
    ),
    _SignalRule(
        "transport", "seguranca",
        r"\b(?:frota\w*|rodoviari\w*|caminh\w*|motorista\w*|transporte de carga\w*|carga de mercadorias)\b",
        "Como são controlados jornada, manutenção, movimentação e riscos das rotas de transporte?",
        "Transportes e atividades terceirizadas dependem de informações operacionais verificadas.",
    ),
    _SignalRule(
        "food", "qualidade",
        r"\b(?:alimento\w*|refeic\w*|cozinha\w*|restaurante\w*|refeitorio\w*|preparacao de comida)\b",
        "Quais controles de recebimento, manipulação, armazenamento e rastreabilidade existem para alimentos?",
        "A operação declarada não comprova boas práticas nem autorizações sanitárias.",
    ),
    _SignalRule(
        "cold_chain", "qualidade",
        r"\b(?:camara\w* fria\w*|refrigera\w*|resfria\w*|freezer\w*|vacina\w*|temperatura controlada)\b",
        "Como são registrados limites, medições, calibração e desvios de temperatura dos produtos?",
        "Cadeia fria precisa de dados reais e requisitos específicos por produto.",
    ),
    _SignalRule(
        "personal_data", "dados",
        r"\b(?:dados pessoais|prontuari\w*|cadastro\w* de pacient\w*|cpf|rg\b|dados sensiveis)\b",
        "Quais dados pessoais são coletados, para qual finalidade e com quais controles de acesso e retenção?",
        "Dados declarados não provam base legal, segurança ou adequação à LGPD.",
    ),
    _SignalRule(
        "inventory", "dados",
        r"\b(?:estoqu\w*|inventari\w*|armazenamento de mercadorias|recebimento de materiais|entrada e saida de mercadorias)\b",
        "Qual a origem, periodicidade e conciliação dos saldos de estoque e registros de movimentação?",
        "Indicadores e inventários não podem assumir existência de controles confiáveis sem fonte.",
    ),
    _SignalRule(
        "construction", "seguranca",
        r"\b(?:alvenaria|obras? de|canteiro\w*|construc\w* civil|demolic\w*|concretagem)\b",
        "Quais frentes de obra, contratadas, etapas temporárias e inspeções de campo foram verificadas?",
        "A atividade de construção não comprova condições ou requisitos específicos da obra.",
    ),
    _SignalRule(
        "software", "qualidade",
        r"\b(?:software|desenvolvimento de sistemas|testes de integracao|deploy|homologacao de sistema)\b",
        "Quais critérios de aceite, versões, testes, incidentes e registros comprovam a qualidade do software?",
        "A declaração de desenvolvimento não comprova resultados de testes ou certificação.",
    ),
)


def identify_declared_operations(description: str) -> list[dict[str, str | bool]]:
    """Reconhece sinais da descrição explicitamente cadastrada, nunca do CNAE."""
    raw = _plain(description)
    if not raw.strip():
        return []
    identified: list[dict[str, str | bool]] = []
    for rule in _RULES:
        if re.search(rule.expression, raw, flags=re.IGNORECASE):
            identified.append({
                "id": rule.id,
                "area": rule.area,
                "basis": "client_declared_operations",
                "risk_confirmed": False,
                "compliance_determined": False,
                "question": rule.question,
                "reason": rule.reason,
            })
    return identified
