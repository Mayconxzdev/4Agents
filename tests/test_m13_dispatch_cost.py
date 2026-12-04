"""End-to-end dispatch invariants; all HTTP responses here are synthetic."""
from types import SimpleNamespace
import json

import httpx
import pytest
from pydantic import BaseModel

from sgi.ai_router import route_call, TaskProfile, UnexpectedCloudCost, GenerationCancelled
from sgi.cloud_gate import CloudMeter, credential_scope

class Draft(BaseModel):
    title: str

def route(tmp, factory, *, cache=False, cancel=None, stream=False):
    provider = {'name':'fixture','base_url':'https://openrouter.ai/api/v1',
                'model':'openrouter/free','local':False,'key_env':'SGI_PRICE_TEST_KEY'}
    return route_call(Draft,'Documento público',[],
        {'_data_dir':tmp,'allow_external':True,'enable_cache':cache,'scope_id':5},
        SimpleNamespace(id=1,external_ai_allowed=True),[provider],
        profile=TaskProfile(kind='planning',stream=stream),client_factory=factory,
        is_cancelled=cancel,max_retries=0)

@pytest.mark.parametrize('cost',['0.01','1e-1000','true','null','"invalid"'])
def test_unexpected_cost_blocks_persistence_and_further_calls(tmp_path, monkeypatch, cost):
    monkeypatch.setenv('SGI_PRICE_TEST_KEY','fixture')
    calls=[]
    def handler(request):
        calls.append(request)
        return httpx.Response(200,content=('{"choices":[{"message":{"content":"{\\"title\\":\\"draft\\"}"}}],"usage":{"cost":'+cost+'}}').encode())
    factory=lambda **kw:httpx.Client(transport=httpx.MockTransport(handler),**kw)
    with pytest.raises(UnexpectedCloudCost):
        route(tmp_path,factory,cache=True)
    with CloudMeter(tmp_path) as meter:
        assert meter.diagnostics('openrouter')['paused']
        assert meter.diagnostics('openrouter',account_scope=credential_scope('openrouter','fixture'),model='openrouter/free')['rpd_used']==1
    with pytest.raises(ValueError):
        route(tmp_path,factory,cache=True)
    assert len(calls)==1

def test_missing_cost_is_refused_even_without_cache(tmp_path, monkeypatch):
    monkeypatch.setenv('SGI_PRICE_TEST_KEY','fixture')
    calls=[]
    def handler(request):
        calls.append(request)
        return httpx.Response(200,json={'choices':[{'message':{'content':'{"title":"draft"}'}}]})
    factory=lambda **kw:httpx.Client(transport=httpx.MockTransport(handler),**kw)
    with pytest.raises(UnexpectedCloudCost):
        route(tmp_path,factory)
    assert len(calls)==1

def test_cache_does_not_cross_credentials_with_proven_zero_cost(tmp_path, monkeypatch):
    monkeypatch.setenv('SGI_PRICE_TEST_KEY','first-fixture')
    calls=[]
    def handler(request):
        calls.append(request)
        return httpx.Response(200,json={'choices':[{'message':{'content':'{"title":"draft"}'}}],
                                        'usage':{'cost':0}})
    factory=lambda **kw:httpx.Client(transport=httpx.MockTransport(handler),**kw)
    assert route(tmp_path,factory,cache=True)[1]['cost_reported_usd'] == 0.0
    assert route(tmp_path,factory,cache=True)[1]['cached']
    monkeypatch.setenv('SGI_PRICE_TEST_KEY','second-fixture')
    assert not route(tmp_path,factory,cache=True)[1]['cached']
    with pytest.raises(GenerationCancelled):
        route(tmp_path,factory,cache=True,cancel=lambda:True)
    assert len(calls)==2

def _sse(body):
    return httpx.Response(200,content=body.encode(),
                          headers={'content-type':'text/event-stream'})

def test_streaming_requests_usage_and_accepts_reported_zero(tmp_path, monkeypatch):
    monkeypatch.setenv('SGI_PRICE_TEST_KEY','fixture')
    bodies=[]
    def handler(request):
        bodies.append(json.loads(request.content))
        return _sse(
            'data: {"choices":[{"delta":{"content":"{\\"title\\":"}}]}\n\n'
            'data: {"choices":[{"delta":{"content":"\\"draft\\"}"}}]}\n\n'
            'data: {"choices":[],"usage":{"cost":0,"total_tokens":9}}\n\n'
            'data: [DONE]\n\n')
    factory=lambda **kw:httpx.Client(transport=httpx.MockTransport(handler),**kw)
    text, meta = route(tmp_path,factory,stream=True)
    assert meta['cost_reported_usd'] == 0.0
    assert bodies and bodies[0]['stream_options'] == {'include_usage': True}

def test_streaming_without_reported_cost_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv('SGI_PRICE_TEST_KEY','fixture')
    def handler(request):
        return _sse(
            'data: {"choices":[{"delta":{"content":"{\\"title\\":\\"draft\\"}"}}]}\n\n'
            'data: [DONE]\n\n')
    factory=lambda **kw:httpx.Client(transport=httpx.MockTransport(handler),**kw)
    with pytest.raises(UnexpectedCloudCost):
        route(tmp_path,factory,stream=True)
