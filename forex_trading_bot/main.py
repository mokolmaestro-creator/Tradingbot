#!/usr/bin/env python3
import asyncio
import signal
import sys

from config import config
from trading.mt5_connector import MT5Connector
from trading.trade_manager import TradeManager
from bot.telegram_bot import TelegramBot
from utils.logger import setup_logger
from utils.helpers import init_db

logger = setup_logger("main")


class App:
    def __init__(self):
        self.mt5 = MT5Connector()
        self.trade_manager = TradeManager()
        self.telegram = TelegramBot()
        self._running = True

    async def trading_loop(self):
        interval = 60
        while self._running:
            try:
                if config.trading.auto_trade and self.trade_manager.running:
                    result = self.trade_manager.run_auto_cycle()
                    if "No signal" not in result:
                        logger.info(f"Auto trade: {result}")
                        if config.telegram.allowed_users:
                            for uid in config.telegram.allowed_users:
                                await self.telegram.send_message(uid, result)

                await asyncio.sleep(interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Trading loop error: {e}", exc_info=True)
                await asyncio.sleep(30)

    async def monitor_loop(self):
        while self._running:
            try:
                if not self.mt5.connected:
                    logger.warning("MT5 disconnected, reconnecting...")
                    self.mt5.initialize()

                await asyncio.sleep(30)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Monitor loop error: {e}")
                await asyncio.sleep(30)

    async def startup(self):
        init_db()
        logger.info("Database initialized")

        mt5_ok = self.mt5.initialize()
        if mt5_ok:
            account = self.mt5.get_account_info()
            if account:
                logger.info(
                    f"Account: {account['login']} | "
                    f"Balance: ${account['balance']:.2f} | "
                    f"Leverage: 1:{account['leverage']}"
                )

        await self.telegram.start()

        self.trade_manager.start()

        if config.telegram.allowed_users:
            for uid in config.telegram.allowed_users:
                await self.telegram.send_message(
                    uid,
                    "Bot started\n"
                    f"MT5: {'Connected' if mt5_ok else 'Disconnected'}\n"
                    f"Auto Trade: {'ON' if config.trading.auto_trade else 'OFF'}\n"
                    f"Symbol: {config.trading.symbol} ({config.trading.timeframe}m)",
                )

        await asyncio.gather(
            self.trading_loop(),
            self.monitor_loop(),
        )

    async def shutdown(self, sig=None):
        if sig:
            logger.info(f"Received {sig.name}, shutting down...")
        self._running = False
        self.trade_manager.stop()
        await self.telegram.stop()
        self.mt5.shutdown()
        logger.info("Shutdown complete")


def main():
    app = App()

    def signal_handler(sig, frame):
        asyncio.create_task(app.shutdown(signal.Signals(sig)))

    if sys.platform != "win32":
        signal.signal(signal.SIGTERM, signal_handler)
        signal.signal(signal.SIGINT, signal_handler)

    try:
        asyncio.run(app.startup())
    except KeyboardInterrupt:
        asyncio.run(app.shutdown())


if __name__ == "__main__":
    main()
