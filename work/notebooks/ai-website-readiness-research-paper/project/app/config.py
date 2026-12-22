"""Central configuration loader and invariant validator."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "settings.json"


@dataclass(frozen=True)
class DatabaseConfig:
    sqlite_path: Path
    enable_foreign_keys: bool


@dataclass(frozen=True)
class CrawlerConfig:
    max_depth: int
    max_pages: int
    request_delay_seconds: float
    timeout_seconds: int
    max_retries: int
    respect_robots_txt: bool
    user_agent: str


@dataclass(frozen=True)
class ScoringWeights:
    technical_accessibility: float
    structured_data_quality: float
    content_extractability: float
    information_citation_quality: float
    ai_crawler_policy: float

    @property
    def total(self) -> float:
        return (
            self.technical_accessibility
            + self.structured_data_quality
            + self.content_extractability
            + self.information_citation_quality
            + self.ai_crawler_policy
        )

    def as_dict(self) -> Dict[str, float]:
        return {
            "technical_accessibility": self.technical_accessibility,
            "structured_data_quality": self.structured_data_quality,
            "content_extractability": self.content_extractability,
            "information_citation_quality": self.information_citation_quality,
            "ai_crawler_policy": self.ai_crawler_policy,
        }


@dataclass(frozen=True)
class AppSettings:
    project_name: str
    version: str
    database: DatabaseConfig
    crawler: CrawlerConfig
    ai_crawler_agents: List[str]
    scoring_weights: ScoringWeights
    log_level: str
    log_dir: Path


class ConfigurationError(ValueError):
    """Raised when configuration values violate system invariants."""


def load_settings(config_path: Path | None = None) -> AppSettings:
    """Load and validate system configuration from JSON."""
    target_path = config_path or DEFAULT_CONFIG_PATH
    if not target_path.exists():
        raise ConfigurationError(f"Configuration file not found: {target_path}")

    raw = json.loads(target_path.read_text(encoding="utf-8"))

    db_raw = raw["database"]
    sqlite_path = Path(db_raw["sqlite_path"])
    if not sqlite_path.is_absolute():
        sqlite_path = PROJECT_ROOT / sqlite_path

    crawler_raw = raw["crawler"]
    if crawler_raw["max_depth"] < 0 or crawler_raw["max_pages"] < 1:
        raise ConfigurationError("Crawler depth must be >= 0 and max_pages >= 1.")
    if crawler_raw["request_delay_seconds"] < 0:
        raise ConfigurationError("Crawler request_delay_seconds must be >= 0.")

    weights_raw = raw["scoring_weights"]
    weights = ScoringWeights(
        technical_accessibility=float(weights_raw["technical_accessibility"]),
        structured_data_quality=float(weights_raw["structured_data_quality"]),
        content_extractability=float(weights_raw["content_extractability"]),
        information_citation_quality=float(weights_raw["information_citation_quality"]),
        ai_crawler_policy=float(weights_raw["ai_crawler_policy"]),
    )

    for name, val in weights.as_dict().items():
        if val <= 0:
            raise ConfigurationError(f"Scoring weight '{name}' must be positive, got {val}.")

    if abs(weights.total - 100.0) > 1e-6:
        raise ConfigurationError(
            f"Scoring weights must sum to exactly 100.0, got {weights.total}."
        )

    agents = list(raw["ai_crawler_agents"])
    required_agents = {
        "GPTBot",
        "OAI-SearchBot",
        "ChatGPT-User",
        "ClaudeBot",
        "PerplexityBot",
        "Google-Extended",
    }
    missing_agents = required_agents - set(agents)
    if missing_agents:
        raise ConfigurationError(
            f"Missing required AI crawler agents in config: {sorted(missing_agents)}"
        )

    log_raw = raw["logging"]
    log_dir = Path(log_raw["log_dir"])
    if not log_dir.is_absolute():
        log_dir = PROJECT_ROOT / log_dir

    return AppSettings(
        project_name=str(raw["project_name"]),
        version=str(raw["version"]),
        database=DatabaseConfig(
            sqlite_path=sqlite_path,
            enable_foreign_keys=bool(db_raw.get("enable_foreign_keys", True)),
        ),
        crawler=CrawlerConfig(
            max_depth=int(crawler_raw["max_depth"]),
            max_pages=int(crawler_raw["max_pages"]),
            request_delay_seconds=float(crawler_raw["request_delay_seconds"]),
            timeout_seconds=int(crawler_raw["timeout_seconds"]),
            max_retries=int(crawler_raw["max_retries"]),
            respect_robots_txt=bool(crawler_raw["respect_robots_txt"]),
            user_agent=str(crawler_raw["user_agent"]),
        ),
        ai_crawler_agents=agents,
        scoring_weights=weights,
        log_level=str(log_raw.get("level", "INFO")).upper(),
        log_dir=log_dir,
    )
