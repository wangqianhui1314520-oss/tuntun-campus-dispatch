"""Start one account service, local by default. No token or key goes in URLs."""
from __future__ import annotations
import argparse
from contextlib import asynccontextmanager
import hmac
import json
import logging
import os
from pathlib import Path
import socket
import threading
import webbrowser
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool
import uvicorn

from accounts import Core, Changed, NeedLogin, Throttled, TTL
from editions import EDITION, default_port, validate
from user_model import UserModel
from suite import Suite, EditionDenied
from pilot import Pilot
import enterprise


ROOT = Path(__file__).resolve().parent
ASSETS = {"": "plus.html", "companion": "index.html", "enterprise": "plus.html"}
ASSETS.update({name:name for name in (
    "app.js","app.css","tuntun.svg","diary-pet.svg","one.js","one.css","message.schema.json","plus.js","plus.css","campus.svg",
    "icons.js","escrow.js","credit.js","diary.js","escrow.css","credit.css","diary.css",
    "market.css","market.js","pilot.css","pilot.js","enterprise.js","enterprise.css",
    "lucide-license.txt","theme.js","theme.css")})
# Each source edition contains just its entry pages, art and module bundles.
for key in ("menu.png", "rider.png", "rice.png"):
    ASSETS[key] = key
ASSETS = {name:path for name,path in ASSETS.items()
          if (ROOT/path).is_file() and not (ROOT/path).is_symlink()}
MIME = {".json":"application/json",".js":"text/javascript", ".css":"text/css", ".html":"text/html", ".svg":"image/svg+xml",
        ".png":"image/png", ".webp":"image/webp", ".txt":"text/plain"}
MAX_BYTES = 16384


def data_file(demo=False, edition=EDITION):
    folder = Path(os.environ.get("TUNTUN_ONE_DATA") or
                  Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "TuntunONE")
    folder = folder.expanduser().resolve() / validate(edition)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return folder / ("demo.sqlite3" if demo else "plus.sqlite3")


def failure(text, status=400):
    return JSONResponse({"error": text}, status_code=status)


def identity(edition, demo):
    return {"product": "TuntunONE", "edition": edition, "demo": demo}


def create_app(database=None, model=None, *, origin="http://127.0.0.1:8130", invite="", demo=False, edition=EDITION):
    validate(edition)
    url = urlsplit(origin)
    secure = url.scheme == "https"
    if (url.scheme not in ("http", "https") or url.path or url.query or url.fragment
        or url.username or not url.hostname or (not secure and url.hostname not in ("localhost","127.0.0.1"))):
        raise ValueError("服务地址应为本机地址或完整 HTTPS 域名，不含路径。")
    if secure and demo:
        raise ValueError("演示版只允许在本机运行。")
    cookie = "__Host-tuntun" if secure else ("tuntun_demo_" if demo else "tuntun_plus_") + edition + "_" + str(url.port or 80)

    def session_cookie(req):
        # Separate login slots on one origin. The header selects a session, never a role.
        return cookie + "_ops" if req.headers.get("x-tuntun-surface") == "enterprise" else cookie

    @asynccontextmanager
    async def lifespan(app):
        core = Core(database if database is not None else data_file(demo, edition), model if model is not None else UserModel())
        app.state.core = core
        try:
            suite = app.state.suite = Suite(core, demo, edition)
            try:
                app.state.pilot = Pilot(suite)
                yield
            finally:
                suite.close()
        finally:
            core.close()

    app = FastAPI(title="豚豚", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def constraints(req: Request, call_next):
        if req.headers.get("host","").lower() != url.netloc.lower():
            return failure("请使用服务指定的网址。",403)
        if req.headers.get("origin", origin) != origin:
            return failure("来源与本站不一致。",403)
        if req.headers.get("sec-fetch-site") == "cross-site" and req.url.path.startswith("/api/"):
            return failure("请从本站操作。",403)
        response = await call_next(req)
        response.headers.update({
            "Cache-Control":"no-store",
            "Content-Security-Policy":("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                      "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"),
            "X-Content-Type-Options":"nosniff", "Referrer-Policy":"no-referrer",
            "Permissions-Policy":"camera=(), microphone=(), geolocation=()",
        })
        return response

    @app.get("/api/state")
    def state(req: Request):
        info = req.app.state.core.state(req.cookies.get(session_cookie(req)))
        info["inviteRequired"] = bool(invite)
        info["demo"] = demo
        info["edition"] = edition
        return info

    @app.get("/api/plus")
    def suite_state(req: Request):
        return req.app.state.pilot.view(req.cookies.get(session_cookie(req)), bool(invite))

    @app.get("/api/instance")
    def instance():
        return identity(edition, demo)

    def perform(req, action, body):
        core = req.app.state.core
        token = req.cookies.get(session_cookie(req))
        expected = req.headers.get("x-tuntun-user","")
        ip = req.client.host if req.client else "local"
        newtoken = None
        result = {}
        if demo and action in ("register","login","password"):
            raise ValueError("体验库仅支持虚构身份切换。请使用账号版管理账号。")
        if action=="demo":
            core.allow(ip,"demo",100,60)
            newtoken = req.app.state.suite.switch_demo(token,body)
        elif action.startswith("enterprise/"):
            result = enterprise.command(req.app.state.suite, token, expected, action[11:], body)
        elif action.startswith("pilot/"):
            result = req.app.state.pilot.command(token, expected, action[6:], body)
        elif action.startswith(("dispatch/","guard/","escrow/","credit/","diary/","insight/")):
            result = req.app.state.suite.command(token,expected,action,body)
        elif action in ("register","login"):
            if action=="register" and invite:
                core.allow(ip,"invite",20,300)
                value = body.get("invite")
                if type(value) is not str or not hmac.compare_digest(value.encode(),invite.encode()):
                    raise ValueError("邀请码不正确，请联系邀请人。")
            newtoken = core.authenticate(action,body,ip,token)
        elif action == "password":
            with core.lock:
                uid = core.auth(token)
                if not uid or (expected and uid!=expected):
                    raise NeedLogin
            newtoken = core.password(uid,token,body)
        else:
            result = core.command(token,action,body,expected)
        if newtoken or action == "logout":
            req.app.state.pilot.forget(token)
        response = JSONResponse(dict(result,ok=True))
        if newtoken:
            response.set_cookie(session_cookie(req),newtoken,max_age=TTL,httponly=True,secure=secure,samesite="strict",path="/")
        elif action == "logout":
            response.delete_cookie(session_cookie(req),httponly=True,secure=secure,samesite="strict",path="/")
        return response

    @app.post("/api/{action:path}")
    async def update(req: Request, action: str):
        if req.headers.get("content-type","").split(";")[0].lower().strip() != "application/json":
            return failure("请使用 JSON 请求。",415)
        try:
            blob = bytearray()
            async for chunk in req.stream():
                if len(blob)+len(chunk)>MAX_BYTES:
                    return failure("输入过长。",413)
                blob.extend(chunk)
            body = json.loads(blob.decode("utf-8"))
            if type(body) is not dict:
                return failure("参数格式错误。")
            json.dumps(body, ensure_ascii=False,allow_nan=False).encode("utf-8")
            return await run_in_threadpool(perform,req,action,body)
        except EditionDenied as exc:
            return failure(str(exc),403)
        except NeedLogin:
            return failure("请重新登录。",401)
        except Changed as exc:
            return failure(str(exc),409)
        except Throttled as exc:
            return failure(str(exc),429)
        except (UnicodeError, TypeError, KeyError, RecursionError, json.JSONDecodeError):
            return failure("输入格式不正确，请检查后重试。")
        except ValueError as exc:
            return failure(str(exc))
        except Exception as exc:
            logging.error("Action failed: %s",type(exc).__name__)
            return failure("服务暂时繁忙，未完成此操作，请刷新后重试。",503)

    @app.get("/{asset:path}")
    def static(asset: str):
        if asset not in ASSETS or not (ROOT/ASSETS[asset]).is_file():
            return failure("页面不存在。",404)
        path = ROOT / ASSETS[asset]
        return FileResponse(path,media_type=MIME[path.suffix])
    return app


def main():
    cli = argparse.ArgumentParser(description="豚豚 · 校园互助")
    cli.add_argument("--port", type=int)
    cli.add_argument("--demo", action="store_true", help="本机体验库，使用虚构角色")
    cli.add_argument("--page", choices=["home","escrow","escrow/new","credit","diary","guard","lab","judge","ops"],default="home")
    cli.add_argument("--no-browser", action="store_true")
    cli.add_argument("--behind-proxy", action="store_true", help="仅在隔离的 HTTPS 反向代理网络内使用")
    args = cli.parse_args()
    if args.port is None:
        # The optional isolated Caddy container always targets port 8170.
        args.port = 8170 if args.behind_proxy else default_port(args.demo)
    if not 1 <= args.port <= 65535:
        cli.error("请指定有效的本地端口。")
    if args.demo and args.behind_proxy:
        cli.error("演示版只能在本机使用。")
    host = "0.0.0.0" if args.behind_proxy else "127.0.0.1"
    origin = (os.environ.get("TUNTUN_ORIGIN","") if args.behind_proxy else f"http://127.0.0.1:{args.port}")
    invite = os.environ.get("TUNTUN_INVITE","")
    if args.behind_proxy and (not origin.startswith("https://") or len(invite)<12):
        cli.error("部署需配置 TUNTUN_ORIGIN（HTTPS）以及至少12字符的 TUNTUN_INVITE。")
    start_url = origin + ("/enterprise#ops" if args.page == "ops" else "/#" + args.page)
    app = create_app(origin=origin,invite=invite,demo=args.demo)
    # Bind before opening the browser so a conflicting service never receives a login.
    with socket.socket() as sock:
        try:
            if hasattr(socket,"SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            sock.bind((host,args.port))
        except OSError:
            if not args.no_browser and not args.behind_proxy:
                from http.client import HTTPConnection
                check = HTTPConnection(host, args.port, timeout=2)
                try:
                    check.request("GET","/api/instance")
                    if json.loads(check.getresponse().read(512)) == identity(EDITION, args.demo):
                        webbrowser.open(start_url)
                        return
                except Exception:
                    pass
                finally:
                    check.close()
            cli.error("端口已占用。若已启动，请使用原窗口；否则用 --port 指定新端口。")
        cfg = uvicorn.Config(app,host=host,port=args.port,access_log=False,proxy_headers=False,
                             ws="none",server_header=False,timeout_graceful_shutdown=8)
        server = uvicorn.Server(cfg)
        print("豚豚 ·", "完整版" if EDITION == "all" else "题号 " + EDITION,
              "本机体验版" if args.demo else "多用户版", origin,flush=True)
        if not args.no_browser and not args.behind_proxy:
            def launch():
                for _ in range(100):
                    if server.started:
                        webbrowser.open(start_url)
                        return
                    threading.Event().wait(.1)
            threading.Thread(target=launch,daemon=True).start()
        server.run(sockets=[sock])


if __name__ == "__main__":
    main()






