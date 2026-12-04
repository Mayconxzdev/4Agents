from hashlib import sha256
from io import BytesIO
import json
from types import SimpleNamespace

import httpx
from PIL import Image
from pydantic import BaseModel
import pytest

from sgi.ai_router import TaskProfile, route_call
from sgi.cloud_hybrid import refresh_cloud_catalog


class Draft(BaseModel):
    description: str


MODEL = 'example/vision:free'
PROVIDER = {'name':'router','base_url':'https://openrouter.ai/api/v1',
            'model':'openrouter/free','local':False,'key_env':'SGI_TEST_VISION_TOKEN'}


def publish(folder, *, image_price='0', zdr=True):
    def handler(request):
        if request.url.path.endswith('/endpoints/zdr'):
            return httpx.Response(200,json={'data':[{'model_id':MODEL,'tag':'example/free','safety_retention':False,
                'pricing':{'prompt':'0','completion':'0','request':'0','image':'0'}}] if zdr else []})
        pricing = {'prompt':'0','completion':'0','request':'0'}
        if image_price is not None:
            pricing['image'] = image_price
        return httpx.Response(200,json={'data':[{'id':MODEL,'pricing':pricing,
            'architecture':{'input_modalities':['text','image'],'output_modalities':['text']},
            'supported_parameters':['response_format','structured_outputs'],'context_length':16000}]})
    return refresh_cloud_catalog(folder,probe_configured=False,client_factory=lambda **kw:
                                 httpx.Client(transport=httpx.MockTransport(handler),**kw))


@pytest.mark.parametrize('image_price,zdr',[(None,True),('0.001',True),('0',False)])
def test_vision_requires_explicit_zero_image_price_and_zdr_metadata(tmp_path, image_price, zdr):
    from sgi.cloud_hybrid import vision_route_qualified

    publish(tmp_path,image_price=image_price,zdr=zdr)
    assert not vision_route_qualified(tmp_path,MODEL)


def test_vision_sends_only_inline_image_under_caps_and_rechecks_cached_permission(tmp_path, monkeypatch):
    from sgi.cloud_gate import PublicVisionImage

    publish(tmp_path)
    monkeypatch.setenv('SGI_TEST_VISION_TOKEN','controlled-fixture')
    output = BytesIO()
    Image.new('RGB',(24,16),'white').save(output,'PNG')
    pixels = output.getvalue()
    image = PublicVisionImage(pixels,'image/png',sha256(pixels).hexdigest())
    transmissions = []

    def handler(request):
        body = json.loads(request.content)
        transmissions.append(body)
        assert body['model']==MODEL
        assert body['provider']['max_price']=={'prompt':0,'completion':0,'request':0,'image':0}
        assert body['provider']['zdr'] and body['provider']['data_collection']=='deny'
        assert body['messages'][1]['content'][1]['image_url']['url'].startswith('data:image/png;base64,')
        return httpx.Response(200,json={'choices':[{'message':{'content':'{"description":"Área clara visível."}'}}],
                                         'usage':{'total_tokens':78,'cost':0}})

    allowed = True
    factory = lambda **kw:httpx.Client(transport=httpx.MockTransport(handler),**kw)
    opts = {'modality':'vision','allow_external':True,'enable_cache':True,'_data_dir':tmp_path,
            '_confirm_public':lambda:allowed,'scope_id':9}
    owner = SimpleNamespace(id=7,external_ai_allowed=True)
    source = {'id':1,'confidentiality':'público'}

    def run(s=source):
        return route_call(Draft,'Identificar forma',[s],opts,owner,[PROVIDER],vision_image=image,
                          profile=TaskProfile(kind='analysis',stream=False),client_factory=factory)

    assert run()[1]['cost_reported_usd']==0
    assert run()[1]['cached']
    allowed = False
    with pytest.raises(ValueError):
        run()
    with pytest.raises(ValueError):
        run({**source,'confidentiality':'local'})
    assert len(transmissions)==1


def test_scoped_quota_reserves_atomic_aggregate_and_model_together(tmp_path):
    from sgi.cloud_gate import CloudMeter, CloudPolicyError

    with CloudMeter(tmp_path) as meter:
        meter.reserve('gateway',4,{'rpm':1},account_scope='account-key-hash',model='variant')
        with pytest.raises(CloudPolicyError,match='RPM'):
            meter.reserve('gateway',6,{'rpm':1},account_scope='different-account',model='variant')
        scope = meter.diagnostics('gateway',account_scope='account-key-hash',model='variant')
        assert scope['rpd_used']==1 and scope['tpd_used']==4
