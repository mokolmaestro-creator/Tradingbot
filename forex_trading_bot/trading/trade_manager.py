import time
from datetime import datetime, timezone

from config import config
from trading.mt5_connector import MT5Connector
from trading.strategy import StrategyEngine, Signal
from trading.risk_manager import RiskManager
from utils.logger import setup_logger
from utils.helpers import log_trade

logger = setup_logger("trade_manager")


class TradeManager:
    def __init__(self):
        self.mt5 = MT5Connector()
        self.strategy = StrategyEngine()
        self.risk = RiskManager()
        self._running = False

    @property
    def running(self) -> bool:
        return self._running

    def start(self):
        self._running = True
        logger.info("Trade manager started")

    def stop(self):
        self._running = False
        logger.info("Trade manager stopped")

    def analyze_and_trade(self) -> str:
        if not self.mt5.initialize():
            return "MT5 not connected"

        symbol = config.trading.symbol
        timeframe = config.trading.timeframe

        rates = self.mt5.get_rates(symbol, timeframe, count=100)
        if rates is None:
            return f"Failed to get rates for {symbol}"

        signal = self.strategy.generate_signal(rates)
        if signal == Signal.HOLD:
            return f"No signal for {symbol} on TF {timeframe}"

        can_trade, reason = self.risk.can_open_trade(symbol)
        if not can_trade:
            return f"Signal {signal.value} but blocked: {reason}"

        price_data = self.mt5.get_current_price(symbol)
        if price_data is None:
            return "Failed to get current price"

        bid, ask, spread = price_data
        entry_price = ask if signal == Signal.BUY else bid

        sl, tp = self.strategy.calculate_sl_tp(signal, rates, entry_price)

        account = self.mt5.get_account_info()
        if account is None:
            return "Failed to get account info"

        sl_distance = abs(entry_price - sl)
        volume = self.risk.get_safe_volume(account["balance"], entry_price, sl_distance)

        result = self.mt5.place_order(
            symbol=symbol,
            order_type=signal.value,
            volume=volume,
            sl=sl,
            tp=tp,
            comment=f"Bot_{self.strategy.name}",
            magic=config.trading.magic_number,
        )

        if result is None:
            return f"Order failed for {signal.value} signal"

        log_trade({
            "ticket": result["ticket"],
            "symbol": symbol,
            "type": signal.value,
            "volume": volume,
            "price_open": result["price"],
            "sl": sl,
            "tp": tp,
            "profit": 0.0,
            "comment": f"Bot_{self.strategy.name}",
            "open_time": datetime.now(timezone.utc).isoformat(),
            "close_time": None,
            "strategy": self.strategy.name,
            "magic": config.trading.magic_number,
        })

        msg = (
            f"Trade Opened: {signal.value.upper()} {volume} {symbol}\n"
            f"Entry: {result['price']:.5f}\n"
            f"SL: {sl:.5f} | TP: {tp:.5f}\n"
            f"Ticket: {result['ticket']}"
        )
        logger.info(msg)
        return msg

    def close_trade(self, ticket: int) -> str:
        if self.mt5.close_position(ticket):
            return f"Position {ticket} closed successfully"
        return f"Failed to close position {ticket}"

    def close_all(self, symbol: str = "") -> str:
        count = self.mt5.close_all_positions(symbol)
        return f"Closed {count} position(s)"

    def get_status(self) -> str:
        if not self.mt5.initialize():
            return "MT5 not connected"

        account = self.mt5.get_account_info()
        positions = self.mt5.get_positions()

        lines = ["───── Account ─────"]
        if account:
            lines.append(f"Balance: ${account['balance']:.2f}")
            lines.append(f"Equity: ${account['equity']:.2f}")
            lines.append(f"Free Margin: ${account['margin_free']:.2f}")
            margin_lvl = account.get("margin_level")
            if margin_lvl:
                lines.append(f"Margin Level: {margin_lvl:.1f}%")

        lines.append("")
        lines.append(f"───── Positions ({len(positions)}) ─────")
        if not positions:
            lines.append("No open positions")
        else:
            for p in positions:
                lines.append(
                    f"#{p['ticket']} {p['type'].upper()} {p['volume']} {p['symbol']} "
                    f"@{p['price_open']:.5f} PnL: ${p['profit']:.2f}"
                )

        lines.append("")
        info = f"Strategy: {self.strategy.name} | Auto: {config.trading.auto_trade}"
        lines.append(info)

        return "\n".join(lines)

    def run_auto_cycle(self) -> str:
        if not config.trading.auto_trade:
            return "Auto-trading is disabled"

        if not self._running:
            return "Trade manager not started"

        return self.analyze_and_trade()
