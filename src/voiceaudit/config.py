import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    db_path: str = "voiceaudit.db"
    workers: int = 1
    log_level: str = "INFO"
    host: str = "127.0.0.1"
    port: int = 8080
    max_body_bytes: int = 1_000_000


def load() -> Config:
    """Read configuration from VOICEAUDIT_* environment variables."""
    return Config(
        db_path=os.environ.get("VOICEAUDIT_DB", "voiceaudit.db"),
        workers=max(1, int(os.environ.get("VOICEAUDIT_WORKERS", os.cpu_count() or 1))),
        log_level=os.environ.get("VOICEAUDIT_LOG_LEVEL", "INFO").upper(),
        host=os.environ.get("VOICEAUDIT_HOST", "127.0.0.1"),
        port=int(os.environ.get("VOICEAUDIT_PORT", "8080")),
        max_body_bytes=int(os.environ.get("VOICEAUDIT_MAX_BODY", "1000000")),
    )
