"""Short-term Amazon Bedrock API keys, minted from the EC2 instance role.

No long-lived Bedrock secret sits on the server: each key is a presigned token that expires within hours, and a
fresh one is minted before the cached one gets close to expiry.
"""

import threading
import time
from collections.abc import Callable
from datetime import timedelta


def _mint(region: str, ttl_s: int) -> str:
    try:
        from aws_bedrock_token_generator import provide_token

        try:
            return provide_token(region=region, expiry=timedelta(seconds=ttl_s))
        except TypeError:
            return provide_token(region=region)
    except ImportError:  # older package layout
        import boto3
        from aws_bedrock_token_generator import BedrockTokenGenerator

        creds = boto3.Session().get_credentials()
        return BedrockTokenGenerator().get_token(creds, region)


def bedrock_token(region: str, ttl_s: int = 3600) -> Callable[[], str]:
    lock = threading.Lock()
    cache = {"token": "", "minted": 0.0}

    def get() -> str:
        with lock:
            if not cache["token"] or time.monotonic() - cache["minted"] > ttl_s - 300:
                cache["token"] = _mint(region, ttl_s)
                cache["minted"] = time.monotonic()
            return cache["token"]

    return get
