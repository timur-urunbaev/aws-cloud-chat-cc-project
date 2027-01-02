"""The Valkey client."""

from redis.asyncio import Redis, RedisCluster

from api_common.config import ApiSettings

type Valkey = Redis | RedisCluster


def create_valkey(settings: ApiSettings) -> Valkey:
    """Does not connect yet. ElastiCache Serverless speaks only the cluster protocol."""
    client = RedisCluster if settings.valkey_cluster else Redis
    return client(
        host=settings.valkey_host,
        port=settings.valkey_port,
        ssl=settings.valkey_tls,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
