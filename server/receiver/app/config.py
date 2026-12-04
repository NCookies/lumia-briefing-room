import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    api_tokens: tuple[str, ...]
    max_body_bytes: int
    retention_days: int = 90
    purge_interval_sec: int = 24 * 3600
    rate_limit_window_sec: int = 600
    rate_limit_requests: int = 60
    rate_limit_failures: int = 15
    block_sec: int = 3600
    discord_webhook_url: str = ""
    admin_token: str = ""
    share_bucket: str = ""
    share_namespace: str = ""
    share_region: str = ""
    share_public_url: str = ""
    share_max_bytes: int = 200 * 1024 * 1024
    share_max_duration_sec: int = 180
    share_thumb_max_bytes: int = 2 * 1024 * 1024
    share_install_max_active: int = 20
    share_install_max_bytes: int = 1536 * 1024 * 1024
    share_install_daily: int = 10
    share_total_max_bytes: int = 15 * 1024 * 1024 * 1024
    share_video_kbps: int = 6000
    share_max_height: int = 1080
    share_upload_ttl_sec: int = 1800

    @property
    def share_enabled(self) -> bool:
        return all((self.share_bucket, self.share_namespace, self.share_region, self.share_public_url))


def _tokens(*raw: str) -> tuple[str, ...]:
    found: list[str] = []
    for value in raw:
        for token in value.split(","):
            token = token.strip()
            if token and token not in found:
                found.append(token)
    return tuple(found)


def load_settings() -> Settings:
    return Settings(
        data_dir=Path(os.environ.get("DATA_DIR", "/data")),
        api_tokens=_tokens(os.environ.get("API_TOKENS", ""), os.environ.get("API_TOKEN", "")),
        max_body_bytes=int(os.environ.get("MAX_BODY_BYTES", 20 * 1024 * 1024)),
        retention_days=int(os.environ.get("RETENTION_DAYS", 90)),
        rate_limit_window_sec=int(os.environ.get("RATE_LIMIT_WINDOW_SEC", 600)),
        rate_limit_requests=int(os.environ.get("RATE_LIMIT_REQUESTS", 60)),
        rate_limit_failures=int(os.environ.get("RATE_LIMIT_FAILURES", 15)),
        block_sec=int(os.environ.get("BLOCK_SEC", 3600)),
        discord_webhook_url=os.environ.get("DISCORD_WEBHOOK_URL", "").strip(),
        admin_token=os.environ.get("ADMIN_TOKEN", "").strip(),
        share_bucket=os.environ.get("SHARE_BUCKET", "").strip(),
        share_namespace=os.environ.get("SHARE_NAMESPACE", "").strip(),
        share_region=os.environ.get("SHARE_REGION", "").strip(),
        share_public_url=os.environ.get("SHARE_PUBLIC_URL", "").strip().rstrip("/"),
        share_max_bytes=int(os.environ.get("SHARE_MAX_BYTES", 200 * 1024 * 1024)),
        share_max_duration_sec=int(os.environ.get("SHARE_MAX_DURATION_SEC", 180)),
        share_install_max_active=int(os.environ.get("SHARE_INSTALL_MAX_ACTIVE", 20)),
        share_install_max_bytes=int(os.environ.get("SHARE_INSTALL_MAX_BYTES", 1536 * 1024 * 1024)),
        share_install_daily=int(os.environ.get("SHARE_INSTALL_DAILY", 10)),
        share_total_max_bytes=int(os.environ.get("SHARE_TOTAL_MAX_BYTES", 15 * 1024 * 1024 * 1024)),
        share_video_kbps=int(os.environ.get("SHARE_VIDEO_KBPS", 6000)),
        share_max_height=int(os.environ.get("SHARE_MAX_HEIGHT", 1080)),
    )
