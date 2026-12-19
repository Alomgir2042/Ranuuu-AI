"""FastAPI: HTTP-র ছোট আবরণ। আসল কাজ routes.py / service.py-তে।
চালান:  uvicorn main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*" """
import json, os
from fastapi import FastAPI, Request
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
import routes

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_BODY = 14 * 1024 * 1024

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    for k, v in routes.SECURITY_HEADERS.items():
        resp.headers.setdefault(k, v)
    p = request.url.path
    if p == "/" or p.endswith(".html") or p.endswith("sw.js"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp

@app.get("/healthz")
async def healthz():
    return {"ok": True}

@app.post("/api/chat/stream")
async def chat_stream(request: Request):
    raw = await request.body()
    if len(raw) > MAX_BODY:
        return Response(json.dumps({"detail": "অনুরোধ অনেক বড়"}), status_code=413, media_type="application/json")
    headers = {k.lower(): v for k, v in request.headers.items()}
    status, payload, agen = await routes.dispatch_stream("/api/chat/stream", headers, dict(request.cookies), raw,
                                                         request.client.host if request.client else "?")
    if agen is None:
        return Response(json.dumps(payload, ensure_ascii=False), status_code=status, media_type="application/json",
                        headers={"Cache-Control": "no-store"})
    async def lines():
        async for item in agen:
            yield (json.dumps(item, ensure_ascii=False) + "\n").encode()
    return StreamingResponse(lines(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

@app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def api(rest: str, request: Request):
    raw = await request.body()
    if len(raw) > MAX_BODY:
        return Response(json.dumps({"detail": "অনুরোধ অনেক বড়"}), status_code=413, media_type="application/json")
    headers = {k.lower(): v for k, v in request.headers.items()}
    status, payload, cookie = await routes.dispatch(
        request.method, "/api/" + rest, dict(request.query_params), headers, dict(request.cookies), raw,
        request.client.host if request.client else "?")
    resp = Response(json.dumps(payload, ensure_ascii=False), status_code=status, media_type="application/json")
    resp.headers["Cache-Control"] = "no-store"
    if cookie:
        name, value, age = cookie
        secure = headers.get("x-forwarded-proto", request.url.scheme) == "https"
        if value is None:
            resp.delete_cookie(name, path="/")
        else:
            resp.set_cookie(name, value, max_age=age, httponly=True, samesite="lax", secure=secure, path="/")
    return resp

app.mount("/", StaticFiles(directory=os.path.join(HERE, "static"), html=True), name="static")
