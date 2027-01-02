import json
import time
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from api_common.auth import CognitoVerifier, DevVerifier, InvalidTokenError
from api_common.errors import ApiError

ISSUER = "https://cognito-idp.ap-south-1.amazonaws.com/ap-south-1_Test"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def sign(key: Any = KEY, kid: str = "k1", algorithm: str = "RS256", **changes: Any) -> str:
    claims = {
        "sub": "s1",
        "iss": ISSUER,
        "client_id": "web",
        "token_use": "access",
        "exp": time.time() + 60,
        **changes,
    }
    return jwt.encode(
        {k: v for k, v in claims.items() if v is not None}, key, algorithm=algorithm, headers={"kid": kid}
    )


class Jwks:
    def __init__(self) -> None:
        self.requests = 0
        self.status = 200
        public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key()))
        self.body = {"keys": [{**public, "kid": "k1", "alg": "RS256", "use": "sig"}]}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert str(request.url) == f"{ISSUER}/.well-known/jwks.json"
        self.requests += 1
        return httpx.Response(self.status, json=self.body)


@pytest.fixture
def jwks() -> Jwks:
    return Jwks()


@pytest.fixture
def verifier(jwks: Jwks) -> CognitoVerifier:
    return CognitoVerifier(ISSUER, "web", httpx.AsyncClient(transport=httpx.MockTransport(jwks)))


async def test_valid_token(verifier: CognitoVerifier, jwks: Jwks) -> None:
    user = await verifier.verify(sign())
    admin = await verifier.verify(sign(**{"cognito:groups": ["admins"]}))
    assert (user.sub, user.is_admin, admin.is_admin) == ("s1", False, True)
    assert jwks.requests == 1


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(sign(OTHER_KEY), id="forged signature"),
        pytest.param(sign(exp=time.time() - 1), id="expired"),
        pytest.param(sign(exp=None), id="never expires"),
        pytest.param(sign(iss="https://evil.test"), id="other issuer"),
        pytest.param(sign(client_id="other"), id="other app"),
        pytest.param(sign(token_use="id"), id="id token"),
        pytest.param(sign("x" * 32, algorithm="HS256"), id="other algorithm"),
        pytest.param(jwt.encode({"sub": "s1"}, None, algorithm="none"), id="unsigned"),
        pytest.param("garbage", id="garbage"),
    ],
)
async def test_rejected(verifier: CognitoVerifier, token: str) -> None:
    with pytest.raises(InvalidTokenError):
        await verifier.verify(token)


async def test_forged_key_ids_do_not_flood_cognito(verifier: CognitoVerifier, jwks: Jwks) -> None:
    for i in range(20):
        with pytest.raises(InvalidTokenError):
            await verifier.verify(sign(kid=f"new-{i}"))
    assert jwks.requests == 1


async def test_cognito_outage_is_not_a_bad_token(verifier: CognitoVerifier, jwks: Jwks) -> None:
    jwks.status = 500
    with pytest.raises(ApiError) as error:
        await verifier.verify(sign())
    assert error.value.status == 503
    jwks.status = 200
    assert (await verifier.verify(sign())).sub == "s1"


async def test_dev_verifier_rejects_cognito_tokens() -> None:
    with pytest.raises(InvalidTokenError):
        await DevVerifier().verify(sign())
