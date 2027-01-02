import pytest
from api_common.errors import ApiError
from api_common.models import uuid7
from api_common.valkey import create_valkey
from redis.asyncio import Redis

from app.config import get_settings
from app.limits.ratelimit import RateLimiter


async def test_limit_is_per_user(servers: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.limits.ratelimit.time.time", lambda: 1_000_010.0)
    valkey = create_valkey(get_settings())
    limiter = RateLimiter(valkey, per_minute=3)
    user = uuid7()
    for _ in range(3):
        await limiter.check(user, "en")
    with pytest.raises(ApiError) as error:
        await limiter.check(user, "en")
    assert error.value.status == 429
    assert error.value.headers == {"Retry-After": "10"}
    await limiter.check(uuid7(), "en")
    monkeypatch.setattr("app.limits.ratelimit.time.time", lambda: 1_000_025.0)
    await limiter.check(user, "en")
    keys = [key async for key in valkey.scan_iter(f"rl:user:{user}:*")]
    assert all([0 < await valkey.ttl(key) <= 120 for key in keys])
    await valkey.aclose()


async def test_valkey_outage_does_not_stop_the_chat() -> None:
    limiter = RateLimiter(Redis(host="127.0.0.1", port=1), per_minute=1)
    await limiter.check(uuid7(), "en")
    await limiter.check(uuid7(), "en")
