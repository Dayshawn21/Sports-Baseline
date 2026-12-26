import re
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.ask_cost import AskPrices, max_question_cost_usd

# Resolves to the .env file next to this file (api/app/.env)
_ENV_FILE = Path(__file__).parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(_ENV_FILE), extra="ignore")

    database_url: str
    api_title: str = "Lineform"
    api_env: str = "dev"
    # Error tracking stays off unless a DSN is set (74).
    sentry_dsn: str = ""
    # Set by Render on every deploy; tags Sentry events with the running commit.
    render_git_commit: str = ""
    odds_api_key: str = ""
    the_odds_api_key: str = ""
    # Odds-API.io's free plan allows two books; Bet365 went paid-only on 2026-10-26.
    live_odds_bookmakers: str = "DraftKings,FanDuel"
    api_sports_nfl_key: str = ""
    livetennis_api_key: str = ""
    # Trial key, 100 requests a day shared by soccer odds and the tennis probe.
    pinnodds_api_key: str = ""
    livetennis_tier: str = "free"  # free | basic | pro | ultra
    # Future PrizePicks live-prop ingest safety floor. The provider is rate-limited,
    # so callers must retain cached snapshots between polls.
    prizepicks_poll_interval_minutes: int = 120
    # Shared secret for mutating / quota-spending routes. Empty leaves them open,
    # which is the local default — see app/security.py.
    admin_api_key: str = ""
    # JSON list in .env, e.g. CORS_ORIGINS=["https://app.example.com"].
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:3001"]
    # Per client IP, in the `limits` notation; heavy routes are in app/core/rate_limits.py.
    rate_limit_default: str = "120/minute"
    rate_limit_heavy: str = "10/minute"
    # Ask Lineform. Passed to the client explicitly: pydantic-settings reads the
    # .env file without exporting it, so the SDK cannot find the key on its own.
    anthropic_api_key: str = ""
    # Off by default; production also refuses it without ANTHROPIC_API_KEY.
    ask_enabled: bool = False
    # pinnodds' terms forbid passing on its feed: production hides soccer prices
    # until the owner has its written OK (23a, 23d). Never commit it as true.
    soccer_prices_public: bool = False
    ask_model: str = "claude-haiku-5-5"
    # Bounded so a typo in the environment cannot make one question expensive.
    ask_max_tokens: int = Field(2048, ge=256, le=4096)
    ask_max_tool_iterations: int = Field(5, ge=1, le=8)
    ask_effort: Literal["low", "medium", "high", "xhigh", "max"] = "low"
    # USD per million tokens for ask_model (claude-haiku-5-5, checked 2026-10-28);
    # cache writes are the 5-minute rate, the only TTL the loop uses.
    ask_price_input_per_mtok: float = 0.10
    ask_price_output_per_mtok: float = 0.50
    ask_price_cache_read_per_mtok: float = 0.01
    ask_price_cache_write_per_mtok: float = 0.125
    # In memory, so a restart resets both; see app/services/ask/guardrails.py.
    ask_daily_questions_per_ip: int = Field(20, ge=1, le=200)
    ask_daily_spend_cap_usd: float = Field(1.0, gt=0, le=20)
    # Ask Lineform retrieval (71): Voyage embeddings. The key is a Voyage AI
    # dashboard key (`pa-`), which only api.voyageai.com accepts; an Atlas model
    # API key needs VOYAGE_BASE_URL=https://ai.mongodb.com/v1 (same request shape).
    voyage_api_key: str = ""
    voyage_base_url: str = "https://api.voyageai.com/v1"
    voyage_model: str = "voyage-4"
    # Pinned by the doc_chunks.embedding vector(1024) column.
    voyage_dimensions: Literal[1024] = 1024
    # USD per million tokens for voyage-4 (Voyage and MongoDB pricing pages, checked 2026-11-29).
    voyage_price_per_mtok: float = Field(0.06, ge=0)

    @property
    def ask_prices(self) -> AskPrices:
        return AskPrices(
            input=self.ask_price_input_per_mtok,
            output=self.ask_price_output_per_mtok,
            cache_read=self.ask_price_cache_read_per_mtok,
            cache_write=self.ask_price_cache_write_per_mtok,
            embedding=self.voyage_price_per_mtok,
        )

    @property
    def ask_question_reserve_usd(self) -> float:
        # One request per tool round plus the final answer.
        return max_question_cost_usd(self.ask_prices, self.ask_max_tool_iterations + 1, self.ask_max_tokens)

    @model_validator(mode="after")
    def _ask_cap_fits_one_question(self) -> Self:
        # Below one hold, every question is refused as over the limit with nothing spent.
        reserve = self.ask_question_reserve_usd
        if self.ask_enabled and self.ask_daily_spend_cap_usd < reserve:
            raise ValueError(
                f"ask_daily_spend_cap_usd ({self.ask_daily_spend_cap_usd}) is below one question's "
                f"worst-case hold (${reserve:.4f}), so every question would be refused"
            )
        return self

    @property
    def async_database_url(self) -> str:
        url = self.database_url
        # Strip unsupported params
        url = re.sub(r"\?.*", "", url)
        # Ensure psycopg3 async driver
        url = re.sub(r"^postgresql(\+\w+)?://", "postgresql+psycopg://", url)
        return url


settings = Settings()
