"""Versioned input and output contracts for intelligence routes."""

from collections.abc import Iterable, Mapping
from typing import Literal

from pydantic import BaseModel, ConfigDict, computed_field


Modality = Literal['text', 'json', 'vision', 'embeddings', 'rerank', 'ocr', 'audio_stt', 'audio_tts', 'image']
ModalityState = Literal['unannounced', 'announced', 'configured', 'eligible', 'tested', 'unavailable']
DataKind = Literal[
    'text', 'texts', 'json_schema', 'json_object', 'image_file', 'pdf', 'audio_file',
    'voice_reference', 'vectors', 'ranked_candidates', 'page_text', 'transcript',
]
LimitUnit = Literal[
    'input_tokens', 'output_tokens', 'input_images', 'output_images', 'image_pixels',
    'input_bytes', 'output_bytes', 'documents', 'pages', 'items', 'vector_dimensions',
    'input_audio_seconds', 'output_audio_seconds', 'requests',
]
Cancellation = Literal['before_dispatch', 'during_stream', 'between_batches', 'before_persist']

MATRIX_VERSION = 1


class ModalityContract(BaseModel):
    """Minimum product contract. Active model, account and cost come from route policy."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    id: Modality
    label: str
    input_kinds: tuple[DataKind, ...]
    output_kinds: tuple[DataKind, ...]
    context: str
    limit_units: tuple[LimitUnit, ...]
    benchmark_locale: Literal['pt-BR'] = 'pt-BR'
    streaming: Literal['optional', 'none'] = 'none'
    cancellation: tuple[Cancellation, ...] = ('before_dispatch', 'between_batches', 'before_persist')
    validation: str
    license_requirements: str


class ModalityAvailability(BaseModel):
    """Independent observations about one route and capability."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    announced: bool = False
    configured: bool = False
    eligible: bool = False
    tested: bool = False
    unavailable: bool = False
    reason: str = ''

    @computed_field
    @property
    def state(self) -> ModalityState:
        if self.unavailable:
            return 'unavailable'
        if self.eligible:
            return 'tested' if self.tested else 'eligible'
        if self.configured:
            return 'configured'
        return 'announced' if self.announced else 'unannounced'


_CONTRACTS = (
    ModalityContract(
        id='text',
        label='Texto',
        input_kinds=('text',),
        output_kinds=('text',),
        context='Pedido e trechos autorizados, com janela de contexto por modelo.',
        limit_units=('input_tokens', 'output_tokens', 'requests'),
        streaming='optional',
        cancellation=('before_dispatch', 'during_stream', 'between_batches', 'before_persist'),
        validation='Rascunho com fontes rastreáveis quando o pedido exige fundamentação.',
        license_requirements='Verificar termos do serviço, do modelo e dos trechos utilizados.',
    ),
    ModalityContract(
        id='json',
        label='JSON estruturado',
        input_kinds=('text', 'json_schema'),
        output_kinds=('json_object',),
        context='Pedido, esquema de saída e trechos autorizados, dentro da janela do modelo.',
        limit_units=('input_tokens', 'output_tokens', 'requests'),
        streaming='optional',
        cancellation=('before_dispatch', 'during_stream', 'between_batches', 'before_persist'),
        validation='Validar o objeto completo pelo esquema e conferir as referências disponíveis.',
        license_requirements='Verificar termos do serviço, do modelo e dos trechos utilizados.',
    ),
    ModalityContract(
        id='vision',
        label='Análise de imagem',
        input_kinds=('image_file', 'text'),
        output_kinds=('json_object',),
        context='Imagens autorizadas e instrução curta. Janela e orçamento incluem as imagens.',
        limit_units=('input_images', 'image_pixels', 'input_bytes', 'input_tokens', 'output_tokens', 'requests'),
        validation='Registrar observações visíveis e identificar a imagem de origem para revisão.',
        license_requirements='Verificar direitos das imagens, licença do modelo e termos do serviço.',
    ),
    ModalityContract(
        id='embeddings',
        label='Vetores semânticos',
        input_kinds=('texts',),
        output_kinds=('vectors',),
        context='Lote de trechos com preservação de ordem e identificação do espaço vetorial.',
        limit_units=('input_tokens', 'items', 'vector_dimensions', 'requests'),
        validation='Conferir cardinalidade, ordem, dimensão e valores numéricos finitos.',
        license_requirements='Verificar uso comercial do modelo, serviço e textos indexados.',
    ),
    ModalityContract(
        id='rerank',
        label='Reordenação de resultados',
        input_kinds=('text', 'texts'),
        output_kinds=('ranked_candidates',),
        context='Consulta e conjunto limitado de candidatos do mesmo escopo documental.',
        limit_units=('input_tokens', 'items', 'requests'),
        validation='Conferir que as posições referenciam candidatos existentes e não se repetem.',
        license_requirements='Verificar termos do serviço e licenças do modelo e dos trechos consultados.',
    ),
    ModalityContract(
        id='ocr',
        label='OCR documental',
        input_kinds=('pdf', 'image_file'),
        output_kinds=('page_text',),
        context='Arquivo autorizado com texto extraído por página.',
        limit_units=('documents', 'pages', 'image_pixels', 'input_bytes', 'output_bytes', 'requests'),
        validation='Conferir cobertura das páginas e vincular à revisão do arquivo para análise.',
        license_requirements='Verificar licença do motor, dados de idioma e autorização do arquivo.',
    ),
    ModalityContract(
        id='audio_stt',
        label='Transcrição de áudio',
        input_kinds=('audio_file',),
        output_kinds=('transcript',),
        context='Áudio autorizado, com duração e segmentação controladas pelo adaptador.',
        limit_units=('input_audio_seconds', 'input_bytes', 'output_bytes', 'requests'),
        validation='Conferir cobertura do áudio e consistência dos tempos quando informados.',
        license_requirements='Verificar direitos da gravação, licença do modelo e termos do serviço.',
    ),
    ModalityContract(
        id='audio_tts',
        label='Síntese de voz',
        input_kinds=('text', 'voice_reference'),
        output_kinds=('audio_file',),
        context='Texto autorizado e referência de voz com direitos de uso.',
        limit_units=('input_tokens', 'output_audio_seconds', 'output_bytes', 'requests'),
        validation='Conferir formato, duração e inteligibilidade da pronúncia em português.',
        license_requirements='Verificar direitos da voz, do texto, do modelo e do áudio produzido.',
    ),
    ModalityContract(
        id='image',
        label='Geração de imagens',
        input_kinds=('text',),
        output_kinds=('image_file',),
        context='Descrição autorizada com limites de quantidade e resolução.',
        limit_units=('input_tokens', 'output_images', 'image_pixels', 'output_bytes', 'requests'),
        validation='Validar o arquivo e identificá-lo como imagem gerada para fins ilustrativos.',
        license_requirements='Verificar uso comercial dos pesos, recursos incorporados e imagens produzidas.',
    ),
)


def modality_matrix() -> dict:
    """Return the versioned catalog section ready for JSON serialization."""
    return {
        'version': MATRIX_VERSION,
        'modalities': {contract.id: contract.model_dump(mode='json') for contract in _CONTRACTS},
    }


def modality_availability(
    *,
    announced: Iterable[Modality] = (),
    configured: Iterable[Modality] = (),
    eligible: Iterable[Modality] = (),
    tested: Iterable[Modality] = (),
    unavailable: Iterable[Modality] = (),
    reasons: Mapping[Modality, str] | None = None,
) -> dict[Modality, dict]:
    """Serialize the observations for every modality independently."""
    flags = {
        'announced': set(announced),
        'configured': set(configured),
        'eligible': set(eligible),
        'tested': set(tested),
        'unavailable': set(unavailable),
    }
    explanations = reasons or {}
    known = {contract.id for contract in _CONTRACTS}
    unknown = set(explanations).union(*flags.values()) - known
    if unknown:
        raise ValueError('Modalidade desconhecida: ' + ', '.join(sorted(map(str, unknown))))
    return {
        contract.id: ModalityAvailability(
            **{name: contract.id in modalities for name, modalities in flags.items()},
            reason=explanations.get(contract.id, ''),
        ).model_dump(mode='json')
        for contract in _CONTRACTS
    }
