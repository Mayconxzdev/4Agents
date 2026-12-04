"""Regression probes for fail-closed catalogue price parsing (no real credentials)."""
from decimal import Decimal

import httpx
import pytest

from sgi.cloud_price_policy import explicit_zero, advertised_chat_is_free
from sgi.cloud_hybrid import refresh_cloud_catalog


@pytest.mark.parametrize("value", ["0", "0.000", "0e-900", 0, 0.0, Decimal("-0")])
def test_exact_zero_is_accepted(value):
    assert explicit_zero(value)


@pytest.mark.parametrize("value", [
    True, False, None, "", "NaN", "Infinity", "-Infinity", "0_0", " 0 ",
    "1e-1000", "-1e-1000", Decimal("1e-1000"), 1, -1, "0.00000001",
    {}, [],
])
def test_ambiguous_or_nonzero_price_is_rejected(value):
    assert not explicit_zero(value)
    assert not advertised_chat_is_free({"prompt": "0", "completion": "0", "extra": value})


def test_missing_fee_information_is_not_a_free_chat():
    assert not advertised_chat_is_free({"prompt": "0"})
    assert not advertised_chat_is_free({"completion": "0"})
    assert not advertised_chat_is_free(None)


def test_public_catalog_preserves_numeric_precision_and_rejects_unknown_fees(tmp_path):
    response = b'''{"data":[
      {"id":"valid/free:free","pricing":{"prompt":"0","completion":"0","request":"0"}},
      {"id":"tiny/fee:free","pricing":{"prompt":1e-1000,"completion":"0"}},
      {"id":"bool/fee:free","pricing":{"prompt":"0","completion":false}},
      {"id":"unknown/fee:free","pricing":{"prompt":"0","completion":"0","audio":null}},
      {"id":"string/fee:free","pricing":{"prompt":"0","completion":"0","request":"1e-1000"}}
    ]}'''
    requests = []
    def handler(request):
        requests.append(request)
        return httpx.Response(200, content=response)
    factory = lambda **kw: httpx.Client(transport=httpx.MockTransport(handler), **kw)
    catalog = refresh_cloud_catalog(tmp_path, probe_configured=False, client_factory=factory)
    provider = next(p for p in catalog.providers if p.id == "openrouter")
    assert provider.source_feed == "openrouter_official"
    assert [m.id for m in provider.models] == ["valid/free:free"]
    assert len(requests) == 1 and "authorization" not in requests[0].headers
