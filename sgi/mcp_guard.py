"""Restricted MCP 2026-07-28 JSON/HTTP adapter for explicitly pinned loopback tools.

No server is started, no credential or company record is read. This is not a
sandbox for untrusted executables. Remote/OAuth, SSE, and legacy servers are
deliberately unsupported until their own policy and transport are qualified.
"""
from dataclasses import dataclass
import json
import re
from urllib.parse import urlsplit

import httpx
from .ecosystem_metadata import digest

VERSION = "2026-07-28"
MAX_BYTES = 128_000
_NAME = re.compile(r"[a-zA-Z0-9_.-]{1,100}", re.ASCII)


class MCPPolicyError(ValueError):
    pass


def _bounded(value):
    try:
        raw = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
    except (TypeError, ValueError, RecursionError) as exc:
        raise MCPPolicyError("JSON invalido.") from exc
    if len(raw) > MAX_BYTES:
        raise MCPPolicyError("Mensagem MCP acima do limite.")
    return raw


def _schema(schema, depth=0):
    """Conservative JSON Schema subset; no refs, regex or schema execution."""
    if depth > 6 or not isinstance(schema, dict):
        raise MCPPolicyError("Schema invalido ou excessivamente profundo.")
    kind = schema.get("type")
    allowed = {"type", "description", "title"}
    if kind == "object":
        allowed |= {"properties", "required", "additionalProperties"}
        props = schema.get("properties", {})
        required = schema.get("required", [])
        if (not isinstance(props, dict) or len(props) > 30 or not isinstance(required, list)
                or any(not isinstance(x,str) or x not in props for x in required)
                or schema.get("additionalProperties") is not False):
            raise MCPPolicyError("Objetos exigem propriedades explicitas e additionalProperties=false.")
        for name, child in props.items():
            if not isinstance(name,str) or not _NAME.fullmatch(name):
                raise MCPPolicyError("Propriedade invalida.")
            _schema(child, depth+1)
    elif kind == "array":
        allowed |= {"items", "maxItems"}
        if type(schema.get("maxItems")) is not int or not 0 <= schema["maxItems"] <= 100:
            raise MCPPolicyError("Array sem limite seguro.")
        _schema(schema.get("items"), depth+1)
    elif kind == "string":
        allowed |= {"maxLength"}
        if type(schema.get("maxLength")) is not int or not 0 <= schema["maxLength"] <= 8000:
            raise MCPPolicyError("Texto sem limite seguro.")
    elif kind not in ("integer", "boolean", "number", "null"):
        raise MCPPolicyError("Tipo de schema nao suportado.")
    if set(schema) - allowed:
        raise MCPPolicyError("Palavra-chave de schema nao qualificada.")


def _validate(value, schema):
    kind = schema["type"]
    if kind == "object":
        props = schema.get("properties", {})
        if not isinstance(value, dict) or set(value)-props.keys() or set(schema.get("required",[]))-value.keys():
            raise MCPPolicyError("Objeto fora do contrato.")
        for key, item in value.items():
            _validate(item, props[key])
    elif kind == "array":
        if not isinstance(value,list) or len(value)>schema["maxItems"]:
            raise MCPPolicyError("Array fora do contrato.")
        for item in value:
            _validate(item,schema["items"])
    elif kind == "string":
        if not isinstance(value,str) or len(value)>schema["maxLength"]:
            raise MCPPolicyError("Texto fora do contrato.")
    elif not ((kind=="integer" and type(value) is int) or
              (kind=="number" and type(value) in (int,float)) or
              (kind=="boolean" and type(value) is bool) or
              (kind=="null" and value is None)):
        raise MCPPolicyError("Valor fora do contrato.")


def validate_tool(tool):
    _bounded(tool)
    if not isinstance(tool,dict) or not isinstance(tool.get("name"),str) or not _NAME.fullmatch(tool["name"]):
        raise MCPPolicyError("Nome MCP invalido.")
    for key in ("inputSchema","outputSchema"):
        _schema(tool.get(key))
        if tool[key]["type"] != "object":
            raise MCPPolicyError("O adaptador exige contratos de objeto.")
    return digest(tool)


def _endpoint(url):
    u = urlsplit(url)
    if (u.scheme != "http" or u.hostname != "127.0.0.1" or u.port is None
            or u.username or u.password or u.query or u.fragment or u.path != "/mcp"):
        raise MCPPolicyError("Apenas endpoint loopback explicito /mcp e permitido.")
    return url


@dataclass(frozen=True)
class ToolPin:
    endpoint: str
    name: str
    descriptor_sha256: str

    def __post_init__(self):
        _endpoint(self.endpoint)
        if not _NAME.fullmatch(self.name) or not re.fullmatch(r"[0-9a-f]{64}",self.descriptor_sha256):
            raise MCPPolicyError("Pin invalido.")


class GuardedMCP:
    def __init__(self, endpoint, *, client_factory=httpx.Client):
        self.endpoint = _endpoint(endpoint)
        self.client_factory = client_factory
        self.seq = 0

    def _request(self, method, params=None):
        self.seq += 1
        request_id = self.seq
        meta = {"io.modelcontextprotocol/protocolVersion":VERSION,
                "io.modelcontextprotocol/clientInfo":{"name":"portal-sgi","version":"1"},
                "io.modelcontextprotocol/clientCapabilities":{}}
        params = {**(params or {}), "_meta":meta}
        body = {"jsonrpc":"2.0","id":request_id,"method":method,"params":params}
        headers = {"MCP-Protocol-Version":VERSION,"Mcp-Method":method,
                   "Accept":"application/json, text/event-stream","Content-Type":"application/json"}
        if method=="tools/call":
            headers["Mcp-Name"] = params["name"]
        with self.client_factory(timeout=httpx.Timeout(5,connect=2),follow_redirects=False,trust_env=False) as client:
            with client.stream("POST",self.endpoint,content=_bounded(body),headers=headers) as response:
                response.raise_for_status()
                if response.headers.get("content-type","").split(";")[0].strip()!="application/json":
                    raise MCPPolicyError("Transporte de resposta nao qualificado.")
                data = bytearray()
                from time import monotonic
                deadline = monotonic()+5
                for part in response.iter_bytes(chunk_size=8192):
                    if monotonic()>deadline or len(data)+len(part)>MAX_BYTES:
                        raise MCPPolicyError("Resposta excedeu tempo ou tamanho.")
                    data.extend(part)
        try:
            row = json.loads(data)
        except (ValueError, RecursionError) as exc:
            raise MCPPolicyError("JSON-RPC invalido.") from exc
        if (not isinstance(row,dict) or row.get("jsonrpc")!="2.0" or type(row.get("id")) is not int
                or row["id"]!=request_id or "error" in row or not isinstance(row.get("result"),dict)):
            raise MCPPolicyError("Resposta JSON-RPC nao corresponde a requisicao.")
        result = row["result"]
        if result.get("resultType")!="complete":
            raise MCPPolicyError("Resultado incompleto ou solicitacao adicional bloqueada.")
        _bounded(result)
        return result

    def tools(self):
        found = {}
        cursor = None
        for _ in range(3):
            result = self._request("tools/list", {"cursor":cursor} if cursor else {})
            rows = result.get("tools")
            if not isinstance(rows,list) or len(rows)>50:
                raise MCPPolicyError("Catalogo de ferramentas invalido ou excessivo.")
            for tool in rows:
                if not isinstance(tool,dict) or not isinstance(tool.get("name"),str) or tool["name"] in found:
                    raise MCPPolicyError("Ferramenta invalida ou duplicada.")
                found[tool["name"]] = tool
            cursor = result.get("nextCursor")
            if not cursor:
                return found
            if not isinstance(cursor,str) or len(cursor)>256:
                raise MCPPolicyError("Cursor invalido.")
        raise MCPPolicyError("Limite de paginas MCP atingido.")

    def call(self, pin, arguments, *, authorized, classification):
        if (not isinstance(pin,ToolPin) or pin.endpoint!=self.endpoint
                or classification!="synthetic" or not callable(authorized) or not authorized()):
            raise MCPPolicyError("Somente teste sintetico explicitamente autorizado.")
        tool = self.tools().get(pin.name)
        if tool is None or validate_tool(tool)!=pin.descriptor_sha256:
            raise MCPPolicyError("Descricao/schema alterado ou ferramenta revogada; requalifique.")
        _bounded(arguments)
        _validate(arguments,tool["inputSchema"])
        if not authorized():
            raise MCPPolicyError("Autorizacao revogada antes do envio.")
        result = self._request("tools/call",{"name":pin.name,"arguments":arguments})
        if result.get("isError") is not False or not authorized():
            raise MCPPolicyError("Falha MCP ou autorizacao revogada.")
        output = result.get("structuredContent")
        _validate(output,tool["outputSchema"])
        # Textual content, instructions and annotations are never executed.
        return output
