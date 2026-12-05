"""Account, session and metadata-history routes. No submitted content is stored."""

import hashlib
import hmac
import json
import re
import secrets
from collections import OrderedDict
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from detector.protection import log

COOKIE = "__Host-signal_session"
BASE = "/api/v1/account"
POST_ROUTES = {
    BASE + path
    for path in ("/register", "/login", "/logout", "/delete", "/history/delete", "/history/clear")
}
GET_ROUTES = {BASE + "/session", BASE + "/history"}
AUTH_LIMIT_ROUTES = {BASE + "/register", BASE + "/login", BASE + "/delete"}
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
AUTH_ERROR = "Invalid username or password."


def audit(event):
    log.info(json.dumps({"event": event}))


def token_digest(token):
    return hashlib.sha256(token.encode("ascii")).digest()


def csrf_token(token):
    return hmac.digest(token.encode("ascii"), b"signal-check-csrf-v1", "sha256").hex()


def origin_config(value):
    parsed = urlsplit(value)
    if (
        not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.path
        or parsed.query
        or parsed.fragment
        or parsed.scheme not in {"http", "https"}
        or (parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"})
    ):
        raise ValueError("Accounts require an exact HTTPS origin or a loopback HTTP origin")
    return value


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Password(Input):
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class Credentials(Password):
    username: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{3,32}$")]


class HistoryItem(Input):
    id: Annotated[UUID, Field(strict=False)]


class Empty(Input):
    pass


class Accounts:
    def __init__(self, store, origin, clock):
        self.store = store
        self.origin = origin_config(origin)
        self.clock = clock
        self.login_windows = OrderedDict()

    def require_origin(self, request):
        if request.headers.getlist("origin") != [self.origin]:
            raise HTTPException(403, "Request origin is not allowed.")

    async def limit_username(self, username):
        key = token_digest(username)
        if self.store.private:
            if not await self.store.admit_login(key):
                raise HTTPException(429, "Too many login attempts.", headers={"Retry-After": "300"})
            return
        now = self.clock()
        while self.login_windows and next(iter(self.login_windows.values()))[0] <= now - 300:
            self.login_windows.popitem(last=False)
        start, count = self.login_windows.get(key, (now, 0))
        if count >= 10 or (key not in self.login_windows and len(self.login_windows) >= 4096):
            raise HTTPException(429, "Too many login attempts.", headers={"Retry-After": "300"})
        self.login_windows[key] = (start, count + 1)

    @staticmethod
    def cookie(request):
        token = request.cookies.get(COOKIE, "")
        return token if TOKEN.fullmatch(token) else None

    async def session(self, conn, request, *, write=False):
        if write:
            self.require_origin(request)
        token = self.cookie(request)
        if not token:
            raise HTTPException(401, "Sign in to continue.")
        if write:
            supplied = request.headers.getlist("x-csrf-token")
            if (
                len(supplied) != 1
                or not re.fullmatch(r"[a-f0-9]{64}", supplied[0])
                or not (hmac.compare_digest(supplied[0], csrf_token(token)))
            ):
                raise HTTPException(403, "Invalid request token.")
        row = await (
            await conn.execute(
                "SELECT a.id, a.username, a.password_hash FROM sessions s "
                "JOIN accounts a ON a.id = s.user_id WHERE s.token_hash = %s AND s.expires_at > now()",
                (token_digest(token),),
            )
        ).fetchone()
        if not row:
            raise HTTPException(401, "Sign in to continue.")
        return row

    async def lock_history(self, conn, user_id):
        await conn.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s::text, 782242))", (user_id,)
        )

    async def record_removed_history(self, removed):
        if self.store.private:
            await self.store.record_deletions(
                [("history", row["id"]) for row in await removed.fetchall()]
            )

    async def save(self, request, result, kind):
        async with self.store.connect() as conn:
            row = await self.session(conn, request, write=True)
            user_id = row["id"]
            await self.lock_history(conn, user_id)
            await conn.execute(
                "INSERT INTO assessment_history (id, user_id, kind, band, version) "
                "VALUES (%s, %s, %s, %s, %s)",
                (result.analysis_id, user_id, kind, result.risk_band, result.model_version),
            )
            removed = await conn.execute(
                "DELETE FROM assessment_history WHERE user_id = %s AND id IN "
                "(SELECT id FROM assessment_history WHERE user_id = %s "
                "ORDER BY created_at DESC, id DESC OFFSET 200) RETURNING id",
                (user_id, user_id),
            )
            await self.record_removed_history(removed)
        audit("history_saved")

    def router(self):
        router = APIRouter(prefix=BASE)

        @router.get("/session")
        async def get_session(request: Request):
            if not self.store:
                return {"available": False, "account": None}
            if self.cookie(request):
                async with self.store.connect() as conn:
                    try:
                        row = await self.session(conn, request)
                    except HTTPException as error:
                        if error.status_code != 401:
                            raise
                    else:
                        return {
                            "available": True,
                            "account": row["username"],
                            "csrf": csrf_token(self.cookie(request)),
                        }
            return {"available": True, "account": None}

        def require_store():
            if not self.store:
                raise HTTPException(503, "Accounts are unavailable in this installation.")

        @router.post("/register", status_code=201)
        async def register(body: Credentials, request: Request):
            self.require_origin(request)
            require_store()
            if len(body.password) < 12:
                raise HTTPException(422, "Use a password of at least 12 characters.")
            digest = await self.store.hash_password(body.password)
            async with self.store.connect() as conn:
                result = await conn.execute(
                    "INSERT INTO accounts (id, username, password_hash) VALUES (%s, %s, %s) "
                    "ON CONFLICT (username) DO NOTHING",
                    (uuid4(), body.username.lower(), digest),
                )
                if not result.rowcount:
                    raise HTTPException(409, "That username is unavailable.")
            audit("account_registered")
            return {"registered": True}

        @router.post("/login")
        async def login(body: Credentials, request: Request, response: Response):
            self.require_origin(request)
            require_store()
            username = body.username.lower()
            await self.limit_username(username)
            async with self.store.connect() as conn:
                user = await (
                    await conn.execute(
                        "SELECT id, password_hash FROM accounts WHERE username = %s", (username,)
                    )
                ).fetchone()
            if not await self.store.verify_password(body.password, user and user["password_hash"]):
                audit("login_rejected")
                raise HTTPException(401, AUTH_ERROR)
            token = secrets.token_urlsafe(32)
            async with self.store.connect() as conn:
                await conn.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s::text, 782242))",
                    (user["id"],),
                )
                old = self.cookie(request)
                if old:
                    await conn.execute(
                        "DELETE FROM sessions WHERE token_hash = %s", (token_digest(old),)
                    )
                await conn.execute(
                    "INSERT INTO sessions (token_hash, user_id, expires_at) "
                    "VALUES (%s, %s, now() + interval '12 hours')",
                    (token_digest(token), user["id"]),
                )
                await conn.execute(
                    "DELETE FROM sessions WHERE user_id = %s AND token_hash IN "
                    "(SELECT token_hash FROM sessions WHERE user_id = %s "
                    "ORDER BY created_at DESC, token_hash OFFSET 10)",
                    (user["id"], user["id"]),
                )
            response.set_cookie(
                COOKIE,
                token,
                max_age=43200,
                secure=True,
                httponly=True,
                samesite="strict",
                path="/",
            )
            audit("login_succeeded")
            return {"available": True, "account": username, "csrf": csrf_token(token)}

        @router.post("/logout", status_code=204)
        async def logout(_body: Empty, request: Request):
            require_store()
            async with self.store.connect() as conn:
                await self.session(conn, request, write=True)
                await conn.execute(
                    "DELETE FROM sessions WHERE token_hash = %s",
                    (token_digest(self.cookie(request)),),
                )
            audit("logout")
            return clear_cookie()

        @router.post("/delete", status_code=204)
        async def delete_account(body: Password, request: Request):
            require_store()
            async with self.store.connect() as conn:
                user = await self.session(conn, request, write=True)
            if not await self.store.verify_password(body.password, user["password_hash"]):
                audit("account_delete_rejected")
                raise HTTPException(401, AUTH_ERROR)
            async with self.store.connect() as conn:
                current = await self.session(conn, request, write=True)
                await self.lock_history(conn, current["id"])
                removed = await conn.execute("DELETE FROM accounts WHERE id = %s", (current["id"],))
                if not removed.rowcount:
                    raise HTTPException(401, AUTH_ERROR)
                await self.store.record_deletions([("account", current["id"])])
            audit("account_deleted")
            return clear_cookie()

        @router.get("/history")
        async def history(
            request: Request,
            kind: Literal["text", "url"] | None = None,
            band: Literal["low", "review", "high"] | None = None,
            q: Annotated[str, Query(max_length=32)] = "",
        ):
            require_store()
            async with self.store.connect() as conn:
                row = await self.session(conn, request)
                cursor = await conn.execute(
                    "SELECT id, kind, band, version, created_at FROM assessment_history "
                    "WHERE user_id = %s AND created_at > now() - interval '30 days' "
                    "AND (%s::text IS NULL OR kind = %s) AND (%s::text IS NULL OR band = %s) "
                    "AND strpos(lower(concat(kind,' ',band,' ',version)), lower(%s)) > 0 "
                    "ORDER BY created_at DESC, id DESC LIMIT 200",
                    (row["id"], kind, kind, band, band, q),
                )
                return await cursor.fetchall()

        @router.post("/history/delete", status_code=204)
        async def delete_history(body: HistoryItem, request: Request):
            require_store()
            async with self.store.connect() as conn:
                row = await self.session(conn, request, write=True)
                await self.lock_history(conn, row["id"])
                removed = await conn.execute(
                    "DELETE FROM assessment_history WHERE id = %s AND user_id = %s RETURNING id",
                    (body.id, row["id"]),
                )
                if not removed.rowcount:
                    raise HTTPException(404, "Assessment not found.")
                await self.record_removed_history(removed)
            audit("history_deleted")
            return Response(status_code=204)

        @router.post("/history/clear", status_code=204)
        async def clear_history(_body: Empty, request: Request):
            require_store()
            async with self.store.connect() as conn:
                row = await self.session(conn, request, write=True)
                await self.lock_history(conn, row["id"])
                removed = await conn.execute(
                    "DELETE FROM assessment_history WHERE user_id = %s RETURNING id", (row["id"],)
                )
                await self.record_removed_history(removed)
            audit("history_cleared")
            return Response(status_code=204)

        return router


def clear_cookie():
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")
    return response
