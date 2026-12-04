"""Password hashing and short-lived signed sessions."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from anyio import CapacityLimiter, to_thread
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from ideacommon.errors import ServiceError
from ideacommon.gateway import Credentials, TokenResponse
from ideacommon.internal_http import InternalHTTP
from ideacommon.store import GatewayUser, User
from jwt.exceptions import InvalidTokenError
from pydantic import SecretStr, TypeAdapter


def unauthorized() -> ServiceError:
    return ServiceError(401, "unauthorized", "Valid credentials are required",
                        headers={"WWW-Authenticate": "Bearer"})


class Sessions:
    def __init__(self, secret: SecretStr | None, store: InternalHTTP) -> None:
        self.secret = secret
        self.store = store
        self.hasher = PasswordHasher(time_cost=2, memory_cost=19_456, parallelism=1)
        self.dummy_hash = self.hasher.hash("randomized-placeholder")
        self.workers = CapacityLimiter(2)

    def key(self) -> str:
        if self.secret is None:
            raise ServiceError(503, "auth_unavailable", "Authentication is unavailable")
        return self.secret.get_secret_value()

    def issue(self, user_id: UUID) -> TokenResponse:
        now = datetime.now(UTC)
        return TokenResponse(access_token=jwt.encode(
            {"sub": str(user_id), "iat": now, "exp": now + timedelta(hours=1)},
            self.key(), algorithm="HS256",
        ))

    def verify(self, bearer: str | None) -> UUID:
        if bearer is None or len(bearer) > 2048:
            raise unauthorized()
        try:
            claims = jwt.decode(
                bearer, self.key(), algorithms=["HS256"], options={"require": ["sub", "iat", "exp"]},
            )
            return UUID(claims["sub"])
        except (InvalidTokenError, ValueError):
            raise unauthorized() from None

    async def register(self, payload: Credentials) -> User:
        encoded = await to_thread.run_sync(
            self.hasher.hash, payload.password.get_secret_value(), limiter=self.workers,
        )
        response = await self.store.request(
            "POST", "/users", json={"email": payload.email, "hash": encoded},
        )
        return self.store.parse(response, TypeAdapter(User))

    async def login(self, payload: Credentials) -> TokenResponse:
        try:
            response = await self.store.request("GET", "/users/by-email", params={"email": payload.email})
            user = self.store.parse(response, TypeAdapter(GatewayUser))
        except ServiceError as exc:
            if exc.status_code != 404:
                raise
            user = None
        try:
            await to_thread.run_sync(
                self.hasher.verify, user.hash if user else self.dummy_hash,
                payload.password.get_secret_value(), limiter=self.workers,
            )
        except VerificationError:
            raise unauthorized() from None
        if user is None:
            raise unauthorized()
        return self.issue(user.id)
