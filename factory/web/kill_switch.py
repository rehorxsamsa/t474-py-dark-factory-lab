"""Kill switch state in Redis, shared by the web process and every worker."""

import redis


class RedisStopSwitch:
    def __init__(self, client: redis.Redis, key: str) -> None:
        self._client = client
        self._key = key

    def is_stopped(self) -> bool:
        return bool(self._client.exists(self._key))

    def stop(self) -> None:
        self._client.set(self._key, "1")

    def release(self) -> None:
        self._client.delete(self._key)
