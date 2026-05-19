import os
from dataclasses import dataclass, field
from typing import List


@dataclass
class MT5Config:
    server: str = "Exness-MT5Trial"
    login: int = 0
    password: str = ""
    path: str = ""
    timeout: int = 60000


@dataclass
class TelegramConfig:
    token: str = ""
    allowed_users: List[int] = field(default_factory=list)


@dataclass
class TradingConfig:
    symbol: str = "EURUSD"
    timeframe: int = 15
    risk_percent: float = 1.0
    max_positions: int = 3
    max_daily_loss_percent: float = 5.0
    magic_number: int = 202505

    fast_ma_period: int = 10
    slow_ma_period: int = 30
    rsi_period: int = 14
    rsi_overbought: float = 70.0
    rsi_oversold: float = 30.0
    atr_period: int = 14
    atr_multiplier_sl: float = 1.5
    atr_multiplier_tp: float = 3.0
    strategy: str = "ma_rsi"
    auto_trade: bool = False

    allow_hedging: bool = False
    max_spread: float = 30.0
    min_volume: float = 0.01
    max_volume: float = 10.0
    volume_step: float = 0.01


@dataclass
class LoggingConfig:
    level: str = "INFO"
    file: str = "logs/trading_bot.log"
    max_bytes: int = 10_485_760
    backup_count: int = 5


@dataclass
class AppConfig:
    mt5: MT5Config = field(default_factory=MT5Config)
    telegram: TelegramConfig = field(default_factory=TelegramConfig)
    trading: TradingConfig = field(default_factory=TradingConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)


config = AppConfig(
    mt5=MT5Config(
        server=os.getenv("MT5_SERVER", "Exness-MT5Trial"),
        login=int(os.getenv("MT5_LOGIN", "0")),
        password=os.getenv("MT5_PASSWORD", ""),
        path=os.getenv("MT5_PATH", ""),
    ),
    telegram=TelegramConfig(
        token=os.getenv("TELEGRAM_TOKEN", ""),
        allowed_users=[
            int(x) for x in os.getenv("TELEGRAM_ALLOWED_USERS", "").split(",") if x
        ],
    ),
    trading=TradingConfig(
        symbol=os.getenv("TRADING_SYMBOL", "EURUSD"),
        timeframe=int(os.getenv("TRADING_TIMEFRAME", "15")),
        risk_percent=float(os.getenv("RISK_PERCENT", "1.0")),
        max_positions=int(os.getenv("MAX_POSITIONS", "3")),
        max_daily_loss_percent=float(os.getenv("MAX_DAILY_LOSS_PCT", "5.0")),
        auto_trade=os.getenv("AUTO_TRADE", "false").lower() == "true",
        max_spread=float(os.getenv("MAX_SPREAD", "30.0")),
    ),
)
