"""Reading a request's JSON where a route takes it raw.

Ten routes called `request.json()` and then `.get()` on whatever came back, so an
empty body, a broken one or `null` was an HTTP 500 that told the person to restart
Primnox."""
from __future__ import annotations

from fastapi import HTTPException, Request


async def json_object(request: Request) -> dict:
    """The JSON object a request carries; {} when it carries nothing."""
    if not await request.body():
        return {}
    try:
        body = await request.json()
    except (ValueError, RecursionError):          # RecursionError: thousands of nested brackets
        raise HTTPException(status_code=400, detail="That request isn’t valid JSON.") from None
    if body is None:
        return {}
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="That request should be a JSON object.")
    return body
