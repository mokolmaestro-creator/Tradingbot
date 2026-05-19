from datetime import datetime, timezone, date

from config import config
from trading.mt5_connector import MT5Connector
from utils.logger import setup_logger
from utils.helpers import get_today_pnl

logger = setup_logger("risk_manager")


class RiskManager:
    def __init__(self):
        self.mt5 = MT5Connector()

    def can_open_trade(self, symbol: str) -> tuple:
        reason = self._check_basic_conditions(symbol)
        if reason:
            logger.warning(f"Trade blocked: {reason}")
            return False, reason
        return True, ""

    def _check_basic_conditions(self, symbol: str) -> str:
        if not self.mt5.connected:
            return "MT5 not connected"

        account = self.mt5.get_account_info()
        if account is None:
            return "Cannot get account info"

        balance = account["balance"]
        if balance <= 0:
            return "Zero or negative balance"

        today_pnl = get_today_pnl()
        daily_loss_limit = balance * (config.trading.max_daily_loss_percent / 100)
        if today_pnl < 0 and abs(today_pnl) >= daily_loss_limit:
            return (
                f"Daily loss limit reached: {today_pnl:.2f} / {daily_loss_limit:.2f}"
            )

        margin_level = account.get("margin_level", 100)
        if margin_level is not None and margin_level < 200:
            return f"Margin level too low: {margin_level:.1f}%"

        free_margin = account.get("margin_free", 0)
        if free_margin < balance * 0.05:
            return f"Free margin too low: {free_margin:.2f}"

        current_positions = self.mt5.get_open_positions_count(symbol)
        if current_positions >= config.trading.max_positions:
            return f"Max positions ({config.trading.max_positions}) reached"

        if not config.trading.allow_hedging:
            positions = self.mt5.get_positions(symbol)
            if positions:
                return f"Hedging disabled and position already open on {symbol}"

        _, _, spread = self.mt5.get_current_price(symbol)
        if spread is not None and spread > config.trading.max_spread * 0.00001:
            return f"Spread too high: {spread * 10000:.1f} pips"

        return ""

    def get_safe_volume(self, balance: float, price: float, sl_distance: float) -> float:
        risk_amount = balance * (config.trading.risk_percent / 100)
        if sl_distance <= 0:
            return config.trading.min_volume

        raw_volume = risk_amount / sl_distance
        step = config.trading.volume_step
        volume = round(raw_volume / step) * step
        return max(config.trading.min_volume, min(volume, config.trading.max_volume))
