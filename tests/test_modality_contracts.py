import pytest

from sgi.modality_contracts import ModalityAvailability, modality_availability, modality_matrix


def test_matrix_defines_nine_versioned_contracts_without_asserting_provider_support():
    matrix = modality_matrix()
    assert matrix['version'] == 1
    records = matrix['modalities']
    assert set(records) == {'text', 'json', 'vision', 'embeddings', 'rerank', 'ocr',
                            'audio_stt', 'audio_tts', 'image'}
    for modality, contract in records.items():
        assert contract['id'] == modality
        assert contract['input_kinds'] and contract['output_kinds']
        assert contract['context'] and contract['limit_units']
        assert contract['benchmark_locale'] == 'pt-BR'
        assert contract['streaming'] in ('optional', 'none')
        assert contract['cancellation'] and contract['license_requirements']
        assert 'eligible' not in contract and 'tested' not in contract
    assert records['json']['output_kinds'] == ['json_object']
    assert 'pages' in records['ocr']['limit_units']
    assert 'input_audio_seconds' in records['audio_stt']['limit_units']
    assert 'input_images' in records['vision']['limit_units']


def test_matrix_serializes_independent_copies():
    first = modality_matrix()
    first['modalities']['json']['limit_units'].clear()
    assert modality_matrix()['modalities']['json']['limit_units']


def test_announcement_setup_eligibility_inference_and_failure_are_distinct():
    availability = modality_availability(
        announced=['text', 'json', 'vision', 'ocr', 'rerank'],
        configured=['text', 'json', 'vision', 'ocr'],
        eligible=['text', 'json', 'ocr'],
        tested=['text', 'ocr'],
        unavailable=['ocr'],
        reasons={'ocr': 'Cota esgotada'},
    )
    assert availability['text']['state'] == 'tested'
    assert availability['json']['state'] == 'eligible'
    assert availability['vision']['state'] == 'configured'
    assert availability['rerank']['state'] == 'announced'
    assert availability['image']['state'] == 'unannounced'
    assert availability['ocr']['state'] == 'unavailable'
    assert availability['ocr']['tested'] and availability['ocr']['eligible']
    assert availability['ocr']['reason'] == 'Cota esgotada'


def test_historical_inference_does_not_imply_present_policy_clearance():
    state = ModalityAvailability(announced=True, configured=True, tested=True)
    assert state.state == 'configured'
    assert state.tested is True and state.eligible is False


def test_matrix_rejects_unknown_modality_identifiers():
    with pytest.raises(ValueError, match='transcription'):
        modality_availability(eligible=['transcription'])
