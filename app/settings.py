import os
from dataclasses import dataclass, field


def _positive(name: str, default: int) -> int:
    value = int(os.environ.get(name, default))
    if value <= 0:
        raise ValueError(f'{name} must be positive')
    return value


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.environ.get('DATABASE_URL', ''), repr=False)
    app_env: str = field(default_factory=lambda: os.environ.get('APP_ENV', 'production'))
    gemini_api_key: str = field(default_factory=lambda: os.environ.get('GEMINI_API_KEY', ''), repr=False)
    groq_api_key: str = field(default_factory=lambda: os.environ.get('GROQ_API_KEY', ''), repr=False)
    gemini_model: str = field(default_factory=lambda: os.environ.get('GEMINI_MODEL', 'gemini-3.5-flash-lite'))
    groq_model: str = field(default_factory=lambda: os.environ.get('GROQ_MODEL', 'openai/gpt-oss-120b'))
    request_deadline_ms: int = field(default_factory=lambda: _positive('REQUEST_DEADLINE_MS', 7300))
    compiler_total_budget_ms: int = field(default_factory=lambda: _positive('COMPILER_TOTAL_BUDGET_MS', 5200))
    gemini_timeout_ms: int = field(default_factory=lambda: _positive('GEMINI_TIMEOUT_MS', 2500))
    groq_timeout_ms: int = field(default_factory=lambda: _positive('GROQ_TIMEOUT_MS', 2500))
    db_pool_min_size: int = field(default_factory=lambda: _positive('DB_POOL_MIN_SIZE', 1))
    db_pool_max_size: int = field(default_factory=lambda: _positive('DB_POOL_MAX_SIZE', 5))

    def validate(self, require_providers=False):
        if require_providers and (not self.gemini_api_key or not self.groq_api_key):
            raise ValueError('Production service requires both GEMINI_API_KEY and GROQ_API_KEY')
        if not self.database_url:
            raise ValueError('DATABASE_URL must be configured securely')
        if os.environ.get('ENABLE_REDIS', 'false').lower() != 'false':
            raise ValueError('Redis has not met the benchmark gate; ENABLE_REDIS must be false')
        if self.db_pool_min_size > self.db_pool_max_size:
            raise ValueError('Database pool minimum exceeds maximum')
        if self.request_deadline_ms > 7300:
            raise ValueError('Request deadline must preserve the external eight-second limit')
