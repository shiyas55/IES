"""AWS Lambda entrypoint supporting Lambda Function URLs & API Gateway HTTP API (v2)."""

from __future__ import annotations

import base64
from typing import Any

from api import dispatch_request
from db_adapter import StorageAdapter

_DB = StorageAdapter()


def handler(event: dict[str, Any], _context: Any = None) -> dict[str, Any]:
    req_ctx = event.get("requestContext") or {}
    http_info = req_ctx.get("http") or {}
    method = http_info.get("method") or event.get("httpMethod") or "GET"
    raw_path = event.get("rawPath") or event.get("path") or "/api/health"
    raw_query = event.get("rawQueryString") or ""
    if not raw_query and event.get("queryStringParameters"):
        from urllib.parse import urlencode

        raw_query = urlencode(event["queryStringParameters"])

    headers = event.get("headers") or {}
    body_str = event.get("body") or ""
    if event.get("isBase64Encoded") and body_str:
        body_bytes = base64.b64decode(body_str)
    else:
        body_bytes = body_str.encode("utf-8") if isinstance(body_str, str) else b""

    status_code, resp_headers, payload = dispatch_request(
        method=method,
        path=raw_path,
        query_string=raw_query,
        headers=headers,
        body_bytes=body_bytes,
        db=_DB,
    )
    return {
        "statusCode": status_code,
        "headers": resp_headers,
        "body": payload,
    }
