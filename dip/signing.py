"""Worker-to-gateway request authentication. HMAC-SHA256, no I/O.

worker/src/sign.ts builds the same canonical text. Both sides replay
worker/test/vectors.json, so a change here needs a new VERSION and new vectors.
"""

import base64
import hashlib
import hmac
import re
from collections import deque
from dataclasses import dataclass, field

VERSION = "DIP-HMAC-SHA256-V1"
PAST = 30  # Seconds a signature stays valid.
AHEAD = 5  # Tolerated lead of the Worker clock.


@dataclass(frozen=True)
class Key:
    name: str
    secret: bytes = field(repr=False)


def key(value: str) -> Key:
    """Parse <name>.<32 random bytes as unpadded base64url>."""
    match = re.fullmatch(r"([a-z0-9-]{1,16})\.([A-Za-z0-9_-]{43})", value)
    if not match:
        raise ValueError("Expected an ingress key as name.secret")
    return Key(match[1], base64.urlsafe_b64decode(match[2] + "="))


def keyring(values: list[str]) -> dict[str, bytes]:
    """One active key, or two during a rotation."""
    keys = [key(value) for value in values]
    if (
        not 1 <= len(keys) <= 2
        or len({k.name for k in keys}) != len(keys)
        or len({k.secret for k in keys}) != len(keys)
    ):
        raise ValueError("Expected one or two distinct ingress keys")
    return {k.name: k.secret for k in keys}


@dataclass(frozen=True)
class Claim:
    """Everything the signature covers. Header values cannot contain newlines."""

    key: str
    timestamp: str
    nonce: str
    host: str
    method: str
    path: str
    client: str
    body: str  # SHA-256 of the body.
    authorization: str = field(repr=False)

    def canonical(self) -> bytes:
        token = hashlib.sha256(self.authorization.encode()).hexdigest()
        fields = (
            VERSION,
            self.key,
            self.timestamp,
            self.nonce,
            self.host,
            self.method,
            self.path,
            self.client,
            self.body,
            token,
        )
        return "\n".join(fields).encode()

    def sign(self, secret: bytes) -> str:
        return hmac.new(secret, self.canonical(), hashlib.sha256).hexdigest()

    def verify(self, keys: dict[str, bytes], signature: str) -> bool:
        secret = keys.get(self.key)
        return secret is not None and hmac.compare_digest(self.sign(secret), signature)


class Nonces:
    """Single-use identifiers in one process, bounded by count and age."""

    def __init__(self, limit: int = 4096):
        self.limit = limit
        self.seen: set[str] = set()
        self.order: deque[tuple[float, str]] = deque()

    def __contains__(self, nonce: str) -> bool:
        return nonce in self.seen

    def add(self, nonce: str, now: float) -> bool:
        """False when full. Never evict a nonce that could still be replayed."""
        while self.order and self.order[0][0] <= now:
            self.seen.discard(self.order.popleft()[1])
        if len(self.order) >= self.limit:
            return False
        self.seen.add(nonce)
        self.order.append((now + PAST + AHEAD + 1, nonce))
        return True
