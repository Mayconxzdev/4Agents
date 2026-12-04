"""Bounded, metadata-free image preparation and reviewed visual evidence."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import warnings

from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field

from .cloud_gate import PublicVisionImage, VISION_MAX_BYTES
from .goals import InputRequired


class VisualDraft(BaseModel):
    model_config = ConfigDict(extra='forbid')
    description: str = Field(min_length=1, max_length=4000)
    visible_text: str = Field(max_length=15000)
    observations: list[str] = Field(max_length=30)
    uncertainties: list[str] = Field(max_length=30)


def prepare_vision_image(path, expected_hash):
    """Bind the revision before decoding; never preserve EXIF or textual metadata."""
    path = Path(path)
    with path.open('rb') as stream:
        raw = stream.read(15_000_001)
    if len(raw) > 15_000_000:
        raise ValueError('Imagem acima do limite de preparação.')
    if sha256(raw).hexdigest() != expected_hash:
        raise ValueError('A revisão da imagem diverge do objetivo.')
    with warnings.catch_warnings():
        warnings.simplefilter('error', Image.DecompressionBombWarning)
        with Image.open(BytesIO(raw), formats=['PNG','JPEG']) as original:
            if original.width * original.height > 20_000_000:
                raise ValueError('Imagem excede o limite de pixels.')
            if getattr(original, 'n_frames', 1) != 1:
                raise ValueError('Imagem animada não é aceita nesta rota.')
            source = ImageOps.exif_transpose(original)
            source.thumbnail((1280,1280))
            rgba = source.convert('RGBA')
            clean = Image.new('RGB', rgba.size, 'white')
            clean.paste(rgba, mask=rgba.getchannel('A'))
            output = BytesIO()
            clean.save(output, 'JPEG', quality=85)
            data = output.getvalue()
    if len(data) > VISION_MAX_BYTES:
        raise ValueError('Imagem preparada excede o limite de envio.')
    return PublicVisionImage(data, 'image/jpeg', sha256(data).hexdigest())


def supported(filename):
    return Path(filename).suffix.lower() in ('.png','.jpg','.jpeg')


def run_visual(invocation, *, remote=False):
    from . import consultation
    from .ai_router import TaskProfile
    from .cloud_ocr import _recognize_local

    db, company, job, folder, callbacks = invocation.native
    goal, docs = consultation.validate_job_goal(db, company, job, folder)
    if not docs or not all(supported(doc.filename) for doc in docs):
        raise InputRequired('Selecione imagens PNG/JPEG.')
    cancel = callbacks.get('is_cancelled') or (lambda: False)
    permission = consultation.public_job_authorization(db, company, job, docs) if remote else None
    if remote and (not goal.execution_profile.allows_external_ai or not permission()):
        raise InputRequired('Envio de imagem não autorizado.')
    pages = []
    for doc in docs:
        if cancel():
            raise InputRequired('Análise visual interrompida.')
        path = folder / 'uploads' / doc.storage_name
        try:
            image = prepare_vision_image(path, doc.sha256)
            if remote:
                # Do not send the natural-language request, file names, company identity or memory.
                opts = {**job.options, '_data_dir':folder, 'modality':'vision',
                        '_confirm_public':permission}
                data, _ = consultation.call_model(VisualDraft,
                    'Descreva somente elementos visíveis na imagem. Transcreva texto visível. Registre incertezas sem inferir fatos técnicos.',
                    [{'id':1,'confidentiality':'público'}], opts, company,
                    profile=TaskProfile(kind='analysis',stream=False,max_tokens=1800),
                    vision_image=image,is_cancelled=cancel)
                data = VisualDraft.model_validate(data).model_dump()
                if cancel() or not permission():
                    raise ValueError('Autorização revogada ou execução cancelada.')
                page = {**data,'sent_sha256':image.sha256}
            else:
                texts = _recognize_local(path,cancel)
                page = {'description':'Somente texto extraído por OCR local; interpretação visual não realizada.',
                        'visible_text':'\n'.join(texts),'observations':[],
                        'uncertainties':['Análise visual não realizada.']}
            pages.append({**page,'document_id':doc.id,'sha256':doc.sha256,'page':1,
                          'review_required':True,'verified':False})
        except (ValueError, OSError, TypeError, Image.DecompressionBombWarning) as exc:
            raise InputRequired(str(exc)) from exc
    if not pages:
        raise InputRequired('Sem imagens analisáveis.')
    return {'data':{'pages':pages,'engine':'Visão remota' if remote else 'Tesseract local'},
            'review_state':'aguardando revisão' if remote else 'extração parcial',
            'quality_warnings':[] if remote else ['OCR local não substitui interpretação visual.']}
