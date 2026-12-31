"""Verify signed tokens: issuer, audience, expiry, signature and scope.

Identity comes only from a verified token, never from a name someone types. Keys come from a
JWKS file or HTTPS address, so they can be rotated. `LocalIssuer` signs tokens for development
and tests; it proves that verification works, not who a person is.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

WORKFLOW_AUDIENCE = "turbine-workflow"
MCP_AUDIENCE = "turbine-mcp"
VISION_AUDIENCE = "turbine-vision"
ASK_SCOPE = "requests:ask"
READ_SCOPE = "requests:read"
CONFIRM_SCOPE = "task:confirm"
APPROVE_SCOPE = "work_order:approve"
VISION_SCOPE = "vision:inspect"
DEV_ISSUER = "urn:turbine:dev-issuer"
ALGORITHMS = ["RS256"]  # asymmetric only, so a service that verifies cannot also sign
LEEWAY_SECONDS = 30


class AuthError(Exception):
    """The message is one of a fixed set of reasons and never contains the token."""


@dataclass(frozen=True)
class Principal:
    subject: str
    scopes: frozenset[str]
    expires_at: int

    def require(self, scope: str) -> None:
        if scope not in self.scopes:
            raise AuthError(f"the token lacks the scope {scope}")


class TokenVerifier:
    def __init__(self, *, issuer: str, audience: str, jwks: dict | str | Path) -> None:
        if not issuer or not audience:
            raise ValueError("an issuer and an audience are required")
        self.issuer, self.audience = issuer, audience
        self._jwks = jwks
        remote = isinstance(jwks, str) and "://" in jwks
        if remote and not jwks.startswith("https://"):
            raise ValueError("a remote key set must use https")
        # Caches the keys and fetches again when a token names an unknown one.
        self._client = jwt.PyJWKClient(jwks) if remote else None

    def _key(self, token: str):
        if self._client:
            return self._client.get_signing_key_from_jwt(token).key
        keys = self._jwks
        if not isinstance(keys, dict):
            keys = json.loads(Path(keys).read_text(encoding="utf-8"))  # reread: rotation
        kid = jwt.get_unverified_header(token).get("kid")
        for entry in keys.get("keys", []):
            if kid and entry.get("kid") == kid:
                return jwt.PyJWK(entry, algorithm="RS256").key
        raise AuthError("unknown signing key")

    def verify(self, token: str | None) -> Principal:
        if not token:
            raise AuthError("no token was given")
        try:
            claims = jwt.decode(
                token,
                self._key(token),
                algorithms=ALGORITHMS,
                audience=self.audience,
                issuer=self.issuer,
                leeway=LEEWAY_SECONDS,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.ExpiredSignatureError:
            raise AuthError("the token has expired") from None
        except jwt.InvalidAudienceError:
            raise AuthError("the token is for another service") from None
        except jwt.InvalidIssuerError:
            raise AuthError("the token is from another issuer") from None
        except jwt.PyJWKClientConnectionError:
            raise AuthError("the key set is unavailable") from None
        except (jwt.PyJWTError, OSError, ValueError):
            raise AuthError("the token is not valid") from None
        subject, scope = claims["sub"], claims.get("scope", "")
        if not isinstance(subject, str) or not subject or not isinstance(scope, str):
            raise AuthError("the token is not valid")
        return Principal(subject, frozenset(scope.split()), int(claims["exp"]))


def from_env(audience: str) -> TokenVerifier | None:
    """From AUTH_ISSUER and AUTH_JWKS; None if neither is set, so callers can refuse."""
    issuer, jwks = os.environ.get("AUTH_ISSUER"), os.environ.get("AUTH_JWKS")
    if not issuer and not jwks:
        return None
    if not issuer or not jwks:
        raise ValueError("set both AUTH_ISSUER and AUTH_JWKS")
    return TokenVerifier(issuer=issuer, audience=audience, jwks=jwks)


# The token travels beside the workflow, not in its state, so a checkpoint never stores it.
_CREDENTIAL: ContextVar[str | None] = ContextVar("credential", default=None)


@contextmanager
def credential(token: str | None) -> Iterator[None]:
    """Present a token for the workflow calls made inside this block."""
    reset = _CREDENTIAL.set(token)
    try:
        yield
    finally:
        _CREDENTIAL.reset(reset)


Authorise = Callable[[str], Principal]


def authoriser(verifier: TokenVerifier | None) -> Authorise:
    """Check the presented token for a scope. Without a verifier, everything is refused."""

    def authorise(scope: str) -> Principal:
        if verifier is None:
            raise AuthError("authentication is not configured")
        principal = verifier.verify(_CREDENTIAL.get())
        principal.require(scope)
        return principal

    return authorise


class LocalIssuer:
    """A development signer. Whoever can read its key can be anyone."""

    def __init__(self, private_pem: bytes | None = None) -> None:
        if private_pem:
            self._key = serialization.load_pem_private_key(private_pem, password=None)
        else:
            self._key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public = self._key.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        self.kid = hashlib.sha256(public).hexdigest()[:16]

    def private_pem(self) -> bytes:
        return self._key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )

    def jwks(self) -> dict:
        entry = RSAAlgorithm.to_jwk(self._key.public_key(), as_dict=True)
        return {"keys": [entry | {"kid": self.kid, "use": "sig", "alg": "RS256"}]}

    def verifier(self, audience: str) -> TokenVerifier:
        return TokenVerifier(issuer=DEV_ISSUER, audience=audience, jwks=self.jwks())

    def token(
        self, subject: str, audience: str, scopes: list[str], *, ttl: int = 3600, **claims
    ) -> str:
        now = int(time.time())
        payload = {
            "iss": DEV_ISSUER,
            "sub": subject,
            "aud": audience,
            "scope": " ".join(scopes),
            "iat": now,
            "exp": now + ttl,
        } | claims
        return jwt.encode(payload, self._key, algorithm="RS256", headers={"kid": self.kid})
