"""Portable configuration; dotenv values never override explicit environment variables."""
from __future__ import annotations
import os
from dataclasses import dataclass, field
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def load_env_file(path: Path = ROOT / '.env') -> None:
    if path.exists():
        for raw in path.read_text().splitlines():
            if raw.strip() and not raw.lstrip().startswith('#') and '=' in raw:
                key, value = raw.split('=', 1)
                os.environ.setdefault(key.strip(), value.strip().strip('\"\''))

@dataclass(frozen=True)
class Settings:
    broker_host: str = field(default_factory=lambda: os.getenv('MQTT_HOST', '127.0.0.1'))
    broker_port: int = field(default_factory=lambda: int(os.getenv('MQTT_PORT', '1883')))
    topic_prefix: str = field(default_factory=lambda: os.getenv('MQTT_TOPIC_PREFIX', 'comp5339/group04/v2'))
    username: str | None = field(default_factory=lambda: os.getenv('MQTT_USERNAME') or None)
    password: str | None = field(default_factory=lambda: os.getenv('MQTT_PASSWORD') or None)
    tls: bool = field(default_factory=lambda: os.getenv('MQTT_TLS', 'false').lower() == 'true')
    publish_delay: float = field(default_factory=lambda: float(os.getenv('PUBLISH_DELAY_SECONDS', '.1')))
    database_path: Path = field(default_factory=lambda: Path(os.getenv('DATABASE_PATH', str(ROOT/'database/ev_streaming.duckdb'))))
    generated_dir: Path = field(default_factory=lambda: Path(os.getenv('GENERATED_DIR', str(ROOT/'data/generated'))))
    api_port: int = field(default_factory=lambda: int(os.getenv('API_PORT', '8765')))
    api_url: str = field(default_factory=lambda: os.getenv('API_URL', 'http://127.0.0.1:8765'))
    @property
    def mqtt_bind_address(self) -> str:
        """Use an explicit loopback source for local brokers on macOS/VPN setups."""
        configured = os.getenv('MQTT_BIND_ADDRESS')
        if configured is not None:
            return configured
        if self.broker_host in {'localhost', '127.0.0.1'}:
            return '127.0.0.1'
        if self.broker_host == '::1':
            return '::1'
        return ''
    @property
    def source_database(self) -> Path:
        configured = os.getenv('A1_DATABASE')
        if configured: return Path(configured)
        bundled = ROOT/'data/source/ev_chargers.duckdb'
        if bundled.exists(): return bundled
        return ROOT.parent/'TUT01-AssignmentGroup-04_Code(ASSIGNMENT 1)'/'database/ev_chargers.duckdb'
