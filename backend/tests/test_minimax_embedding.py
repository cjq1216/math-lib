"""不使用真实密钥的原生向量协议与兼容网关回归。"""
import json

import httpx
import pytest

from app.core.config import settings
from app.services.llm_client import LLMConfigurationError, LLMError, MiniMaxClient


@pytest.fixture
def native(monkeypatch):
    monkeypatch.setattr(settings, "embedding_protocol", "minimax_native")
    monkeypatch.setattr(settings, "embedding_model", "embo-01")
    monkeypatch.setattr(settings, "minimax_group_id", "test-group")
    return MiniMaxClient(api_key="test-only", base_url="https://gateway.invalid/v1")


def upstream(monkeypatch, handler):
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client)


@pytest.mark.asyncio
async def test_native_batch(native, monkeypatch):
    vectors = [[1.0] * 1536, [0.5] * 1536]

    def handle(req):
        assert str(req.url) == "https://api.minimax.chat/v1/embeddings?GroupId=test-group"
        assert req.headers['Authorization'] == 'Bearer test-only'
        assert json.loads(req.content) == {"model": "embo-01", "texts": ["代数", "几何"], "type": "db"}
        return httpx.Response(200, json={"vectors": vectors, "base_resp": {"status_code": 0}})

    upstream(monkeypatch, handle)
    assert await native.embed(["代数", "几何"]) == vectors


@pytest.mark.asyncio
@pytest.mark.parametrize('code,vectors', [(1004, []), (0, []), (0, [[1]]), (0, [[None] * 1536])])
async def test_reject_invalid_native_result(native, monkeypatch, code, vectors):
    upstream(monkeypatch, lambda _: httpx.Response(200, json={'base_resp': {'status_code': code}, 'vectors': vectors}))
    with pytest.raises(LLMError, match='1004' if code else '无效'):
        await native.embed(['1+1'])


@pytest.mark.asyncio
async def test_missing_group(native, monkeypatch):
    monkeypatch.setattr(settings, 'minimax_group_id', '')
    with pytest.raises(LLMConfigurationError, match='GROUP_ID'):
        await native.embed(['1+1'])


@pytest.mark.asyncio
async def test_gateway_keeps_openai_format(native, monkeypatch):
    monkeypatch.setattr(settings, 'embedding_protocol', 'openai')

    def handle(req):
        assert str(req.url) == 'https://gateway.invalid/v1/embeddings'
        assert json.loads(req.content)['input'] == ['x', 'y']
        return httpx.Response(200, json={'data': [{'index': 1, 'embedding': [2]}, {'index': 0, 'embedding': [1]}]})

    upstream(monkeypatch, handle)
    assert await native.embed(['x', 'y']) == [[1], [2]]
