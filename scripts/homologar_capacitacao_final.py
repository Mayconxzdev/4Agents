"""Trabalhos de capacitação inéditos no serviço real, sem IA e em base exclusiva."""
import argparse
import json
from pathlib import Path
import re
import sys
from time import monotonic, sleep
from zipfile import ZipFile

from docx import Document
from openpyxl import load_workbook
from pptx import Presentation
from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sgi.course_builder import guided_course_material
from sgi.goals import ExecutionProfile
from sgi.native_service import Service


def unit(title, minutes, body, case, practice, expected, questions):
    return {
        'title': title, 'minutes': minutes,
        'learning_objectives': [practice],
        'content': 'Cenário didático fictício. ' + body,
        'case_study': case,
        'practical_exercise': practice,
        'exercise_rubric': expected,
        'questions': [
            {'question': question, 'answer': answer, 'rationale': explanation}
            for question, answer, explanation in questions
        ],
    }


QUICK = [
    unit('Identificar a caixa de retorno', 12,
         'Na expedição fictícia, o comprovante vincula o código da caixa reutilizável à rota. A etiqueta de cor identifica apenas a família da caixa; duas caixas azuis podem ter códigos distintos. Se o código não estiver legível, o auxiliar registra a ocorrência e separa a caixa para conferência.',
         'Na rota R03, a caixa azul BX-18 foi recebida junto com outra caixa azul sem código legível.',
         'Compare as duas caixas com o comprovante R03 e explique qual identificação precisa ser recuperada.',
         'Indicar que a cor não confirma identidade e registrar a falta do código da segunda caixa.',
         [('Qual campo liga a caixa ao comprovante de rota?', 'O código da caixa.', 'A etiqueta colorida identifica a família e não a unidade individual.'),
          ('O que fazer com a identificação ilegível?', 'Registrar a ocorrência e separar a caixa.', 'A caixa deve permanecer disponível para conferência antes da decisão.')]),
    unit('Fechar somente a devolução conferida', 18,
         'No controle de retorno, o auxiliar confirma somente a caixa vinculada ao comprovante. A supervisora consulta o material segregado e decide se existe evidência para atualizar o retorno. Uma pendência no registro informa o horário, o motivo e quem fará a conferência adicional.',
         'Às 14h, o código BX-18 foi confirmado. A segunda caixa ainda aguarda identificação pela supervisora.',
         'Preencha o registro de BX-18 e a pendência da segunda caixa; troque com um colega para verificação.',
         'Registrar BX-18 como conferida e preservar a pendência da segunda caixa com horário e responsável.',
         [('Qual retorno pode ser fechado no caso?', 'O retorno da caixa BX-18.', 'O comprovante e o código da primeira caixa permitiram a conferência.'),
          ('Quem examina a caixa segregada?', 'A supervisora.', 'No fluxo de treino a supervisora consulta e decide sobre os itens segregados.')]),
]

MEDIUM = [
    unit('Conferir a etiqueta da amostra', 35,
         'A recepção do laboratório fictício usa o identificador da solicitação, o código da amostra e o horário do recebimento. A coincidência do nome abreviado não confirma a correspondência entre solicitação e frasco. Antes de aceitar, compare individualmente os dois códigos e registre em qual balcão a conferência ocorreu. Se a etiqueta estiver ilegível, transcreva somente os campos legíveis e mantenha os demais como pendência.',
         'Dois frascos chegaram no balcão 2: A17 com solicitação S81 e A71 sem código de solicitação visível.',
         'Em dupla, monte uma ficha de conferência para cada frasco, indicando os campos observados e não observados.',
         'Não preencher a identificação ausente com S81; preservar A17 e A71 como amostras distintas.',
         [('Por que não usar o nome abreviado como prova?', 'O mesmo nome abreviado pode ocorrer em solicitações distintas.', 'A decisão exige comparar os identificadores verificáveis nos registros apresentados.'),
          ('O que registrar do rótulo parcialmente ilegível?', 'Os campos observados e a pendência dos demais.', 'O registro deve sustentar a distinção entre observação e informação ausente.')]),
    unit('Triar divergências na recepção', 40,
         'O formulário fictício diferencia divergência de identificação, avaria e ausência de solicitação. Registre separadamente o fato observado e a ação de segregação. Para uma caixa danificada sem evidência sobre o interior, descreva apenas o dano visível no transporte. Não classifique a amostra como contaminada por dedução. A pessoa da supervisão compara a ocorrência com as referências da unidade e documenta a decisão.',
         'A caixa 72 chegou com uma fissura de 3 cm no canto direito e o frasco ainda não foi inspecionado.',
         'Classifique a observação da caixa 72, descreva a evidência e indique a providência local para inspeção.',
         'Descrever a fissura da caixa sem atribuir contaminação ao frasco; encaminhar a decisão à supervisão.',
         [('O dano na caixa prova contaminação?', 'Não, prova apenas a condição externa observada.', 'O frasco não foi inspecionado e essa condição permanece desconhecida.'),
          ('Quem decide a continuidade do recebimento?', 'A supervisão fictícia.', 'O fluxo local distingue o registro do fato da decisão de continuidade.')]),
    unit('Reconstruir o histórico de uma amostra', 45,
         'O histórico fictício preserva os eventos de recebimento, segregação e decisão no mesmo código de amostra. Cada atualização contém responsável, horário e referência à evidência correspondente. Uma correção não apaga o texto anterior; ela informa qual campo foi revisto e por quê. Um histórico que não permite ao segundo revisor localizar a solicitação precisa de complemento antes do encerramento.',
         'A etiqueta de A71 foi recuperada às 14h, após a anotação original às 10h; a solicitação correta é S99.',
         'Organize os eventos de A71, entregue a sequência a outro grupo e peça que localize onde S99 foi confirmada.',
         'Manter o evento de 10h, inserir a correção de 14h e conservar o vínculo com a evidência nova.',
         [('O que fazer com a anotação das 10h?', 'Mantê-la, vinculada ao evento original.', 'A edição precisa preservar o histórico e explicar por que uma informação foi atualizada.'),
          ('Qual solicitação foi recuperada no caso?', 'S99.', 'O caso informa expressamente que a confirmação posterior identificou S99.')]),
]

LONG = [
    *[dict(module, minutes=75) for module in MEDIUM],
    unit('Classificar a intensidade de uma pendência', 80,
         'A tabela fictícia separa três encaminhamentos internos. Uma divergência de identidade impede decisão sobre o material até comparação dos registros. Uma ausência de campo complementar exige recuperação da informação, sem alterar a identidade observada. Uma sigla ilegível em uma cópia redundante pode ser registrada, desde que a via de referência permita reconstruir a leitura. A equipe registra primeiro os fatos; a supervisão é quem confirma o encaminhamento. Na demonstração, a mesma palavra “ilegível” aparece em três situações, mas seus efeitos sobre a decisão variam conforme o campo.',
         'Fichas X11 e X21 divergem sobre a identificação. Em X31, falta o horário inicial, embora a identificação seja consistente. Em X42, a cópia de consulta tem sigla ilegível e o original está disponível.',
         'Em três blocos: compare as fichas e descreva o campo em discussão; produza a tabela com evidência e proposta; troque a tabela sem os rótulos de encaminhamento e reconstrua as decisões de outro grupo.',
         'Vincular X11/X21 à confirmação de identidade; X31 à recuperação de horário; X42 à consulta da referência. Separar observação, proposta e decisão.',
         [('Para qual ficha se precisa recuperar o horário?', 'X31', 'O caso informa que X31 tem identificação consistente, mas não informa o horário inicial.'),
          ('O que impede decidir sobre X11 e X21?', 'A divergência ainda não resolvida de identidade.', 'As fichas informam identificações diferentes e ainda não há confirmação independente.')]),
    unit('Investigar o ponto de passagem sem apagar fatos', 85,
         'A rastreabilidade do laboratório de treino contém quatro papéis distintos: recepção, transporte interno, bancada e supervisão. Um fato pode ser observado na bancada, embora a ausência tenha começado na recepção. A divergência de horários não identifica o responsável pelo desvio; verifique a referência de tempo e a associação entre ocorrência e atividade. Uma atualização técnica deve descrever a incerteza e alimentar a decisão seguinte sem criar uma aprovação informal. Em uma simulação longa, cada grupo recebe só uma parte do histórico, e o outro grupo faz perguntas por escrito, sem mostrar os artefatos até a devolutiva.',
         'Equipe A: a ficha de R17 mostra recepção às 8h25 e envio à bancada às 8h40. Equipe B: a lista de passagem registra R17 às 8h35 sem o tipo de evento. Não há fonte confiável sobre a sincronização dos relógios.',
         'Reconstrua duas explicações possíveis de R17. Faça um pedido de evidência à outra equipe. Atualize a linha do tempo depois da troca, mantendo fatos e hipóteses em colunas distintas.',
         'Preservar os três horários sem atribuir automaticamente origem à diferença; formular pergunta sobre tipo de evento e fonte dos relógios.',
         [('Qual registro não identifica o tipo de evento?', 'A lista de passagem das 8h35.', 'A outra ficha distingue nominalmente a recepção e o envio à bancada.'),
          ('Pode atribuir o desvio à recepção?', 'Não com as informações atuais.', 'Sem saber o tipo de evento e a referência de tempo não se sustenta a atribuição.')]),
    unit('Auditar uma decisão e devolver ao ponto de uso', 90,
         'Na simulação final, uma pessoa revisora recebe um registro fechado e identifica o documento de referência. A revisão verifica se a evidência sustentava a conclusão na data do evento, se uma correção posterior ficou explícita e se a ação realmente chegou ao ponto de uso. O término do exercício exige um relato de observação, a referência recuperável e uma pergunta remanescente. A devolutiva dá à outra equipe uma oportunidade de explicar o raciocínio, reexecutar a verificação e ajustar o relato. O registro anterior permanece íntegro mesmo quando a conclusão é reformulada.',
         'R75 foi encerrada às 15h com a cópia E1; a cópia E2 foi anexada às 16h. O histórico não informa a data em que E2 passou a valer; a etiqueta final foi impressa, mas ninguém conferiu se chegou à bancada.',
         'Refaça a leitura do registro R75, anote a evidência em que cada conclusão se apoia, proponha encaminhamento e simule a conferência na bancada. Entregue a revisão a outra equipe para contraditório.',
         'Distinguir anexo posterior de validade, pedir a data de validade de E2 e registrar separadamente a confirmação de entrega no ponto de uso.',
         [('O anexo às 16h prova que E2 já valia às 15h?', 'Não; a data de validade precisa ser recuperada.', 'A hora da entrada no histórico não determina a vigência do documento.'),
          ('Que verificação ainda falta após a impressão da etiqueta?', 'Conferir sua chegada à bancada de R75.', 'A impressão é uma evidência diferente da sua entrega ao ponto de uso.')]),
]


def inspect_export(path, draft, expected_minutes):
    with ZipFile(path) as bundle:
        if bundle.testzip() is not None:
            raise AssertionError('ZIP corrompido')
        target = path.with_suffix('')
        target.mkdir()
        for name in bundle.namelist():
            if name.startswith('01-curso/') and Path(name).suffix in {'.docx', '.xlsx', '.pdf', '.pptx'}:
                (target / Path(name).name).write_bytes(bundle.read(name))
    audit = draft['pedagogical_audit']
    schedule = load_workbook(target / 'cronograma-plano-de-aula.xlsx', data_only=True)
    amounts = [
        int(row[2].split()[0]) for row in schedule.worksheets[0].iter_rows(min_row=2, values_only=True)
        if row[2]
    ]
    slides = Presentation(target / 'slides.pptx')
    answers = Document(target / 'gabarito.docx')
    exam = Document(target / 'avaliacao.docx')

    def paragraphs(doc):
        return '\n'.join(p.text for p in doc.paragraphs) + '\n' + '\n'.join(
            c.text for table in doc.tables for row in table.rows for c in row.cells
        )

    candidate, key = paragraphs(exam), paragraphs(answers)
    guide = paragraphs(Document(target / 'roteiro-do-instrutor.docx'))
    workbook = paragraphs(Document(target / 'caderno-exercicios.docx'))
    module_timing = [
        sum(int(re.search(r'\((\d+) min\)', step)[1]) for step in entry['facilitation_steps'])
        for entry in draft['instructor_guide']['unit_guides']
    ]
    assert sum(amounts) == sum(module_timing) == expected_minutes
    assert all(q['question'] in candidate and q['answer'] in key for q in draft['questions'])
    assert all(m['title'] in guide for m in draft['modules'])
    for entry in draft['instructor_guide']['unit_guides']:
        answer_notes = entry['practice_answer_notes']
        assert answer_notes in guide and answer_notes not in workbook
    assert sum(len(slide.shapes) for slide in slides.slides) > len(slides.slides)
    return {
        'pdf_pages': len(PdfReader(target / 'apostila.pdf').pages), 'slides': len(slides.slides),
        'questions': len(draft['questions']), 'minutes': sum(amounts), 'guide_minutes': module_timing,
        'audit': audit['depth_status'], 'audit_issues': audit['issues'],
        'substantive_words': audit['total_substantive_words'], 'office_artifacts': len(list(target.iterdir())),
    }


def run_case(service, out, name, sector, minutes, modules, *, suffix=''):
    cid = service.add_company(name, sector=sector, description='Organização de laboratório. Nenhum fato comercial real declarado.')
    profile = ExecutionProfile.SYMBOLIC.value
    material = guided_course_material(
        title=f'Oficina de {sector.lower()} — {name}', audience='Equipe operacional',
        objectives='Praticar conferência, encaminhamento e registro segundo os materiais fictícios da oficina.',
        minutes=minutes, modules=modules, prerequisites='Saber ler os códigos das fichas de exercício.',
    )
    source = out / f'{minutes}{suffix}-plano-autorizado.txt'
    source.write_text(json.dumps(material, ensure_ascii=False, indent=2), encoding='utf-8')
    did = service.import_file(cid, source, execution_profile=profile)
    start = monotonic()
    jid = service.create_job(
        cid, 'treinamento',
        f'Prepare um treinamento de {minutes} minutos para a equipe operacional com a fonte selecionada.',
        [did], execution_profile=profile,
    )
    deadline = monotonic() + 90
    while monotonic() < deadline:
        job = next(item for item in service.jobs(cid) if item['id'] == jid)
        if job['status'] in ['aguardando revisão', 'pausado', 'cancelado']:
            break
        sleep(0.1)
    assert job['status'] == 'aguardando revisão', job
    result = next(item for item in job['results'] if item['tool'] == 'curso')
    acceptance = service.delivery_acceptance(cid, jid)
    assert not acceptance['commercially_approved']
    path = out / f'{minutes}{suffix}-entrega.zip'
    service.export(cid, jid, path)
    details = inspect_export(path, result['data'], minutes)
    return dict(company=name, sector=sector, job=jid, acceptance=acceptance['state'],
                seconds=round(monotonic() - start, 2), **details)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True, help='Nova pasta exclusiva de QA.')
    out = parser.parse_args().out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    service = Service(out / 'base')
    try:
        results = [
            run_case(service, out, 'Rota Clara Fictícia', 'Logística reversa', 30, QUICK),
            run_case(service, out, 'Bancada Lume Fictícia', 'Recepção laboratorial', 120, MEDIUM),
            run_case(service, out, 'Oficina Planalto Fictícia', 'Rastreabilidade de amostras', 480, LONG),
            # Ensaio adverso: simula só aumentar a carga de conteúdo de duas horas.
            run_case(service, out, 'Amostra Serra Fictícia', 'Controle documental', 480,
                     [dict(module, minutes=160) for module in MEDIUM], suffix='-adverso'),
        ]
    finally:
        service.close()
    (out / 'resultado.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
