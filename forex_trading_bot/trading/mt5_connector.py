import time
from typing import Optional, Tuple, List
from datetime import datetime, timezone

import MetaTrader5 as mt5

from config import config
from utils.logger import setup_logger

logger = setup_logger("mt5_connector")


class MT5Connector:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def initialize(self) -> bool:
        if self._initialized:
            if mt5.terminal_info() is not None:
                return True
            self._initialized = False

        if not mt5.initialize(
            path=config.mt5.path if config.mt5.path else None,
            login=config.mt5.login if config.mt5.login else None,
            password=config.mt5.password if config.mt5.password else None,
            server=config.mt5.server if config.mt5.server else None,
            timeout=config.mt5.timeout,
        ):
            err = mt5.last_error()
            logger.error(f"MT5 initialize failed: {err}")
            return False

        self._initialized = True
        account_info = mt5.account_info()
        if account_info:
            logger.info(
                f"Connected to MT5 | Account: {account_info.login} | "
                f"Balance: {account_info.balance:.2f} {account_info.currency}"
            )
        return True

    def shutdown(self):
        if self._initialized:
            mt5.shutdown()
            self._initialized = False
            logger.info("MT5 disconnected")

    @property
    def connected(self) -> bool:
        return self._initialized and mt5.terminal_info() is not None

    def get_account_info(self) -> Optional[dict]:
        if not self.initialize():
            return None
        info = mt5.account_info()
        if info is None:
            logger.error(f"Failed to get account info: {mt5.last_error()}")
            return None
        return {
            "login": info.login,
            "balance": info.balance,
            "equity": info.equity,
            "margin": info.margin,
            "margin_free": info.margin_free,
            "margin_level": info.margin_level,
            "currency": info.currency,
            "leverage": info.leverage,
            "name": info.name,
            "server": info.server,
        }

    def get_symbol_info(self, symbol: str) -> Optional[dict]:
        if not self.initialize():
            return None
        info = mt5.symbol_info(symbol)
        if info is None:
            logger.error(f"Symbol {symbol} not found")
            return None
        return {
            "name": info.name,
            "digits": info.digits,
            "point": info.point,
            "spread": info.spread,
            "trade_mode": info.trade_mode,
            "volume_min": info.volume_min,
            "volume_max": info.volume_max,
            "volume_step": info.volume_step,
            "trade_tick_value": info.trade_tick_value,
            "trade_tick_size": info.trade_tick_size,
            "ask": info.ask,
            "bid": info.bid,
        }

    def get_rates(
        self, symbol: str, timeframe: int, count: int = 100
    ) -> Optional[list]:
        if not self.initialize():
            return None
        tf_map = {
            1: mt5.TIMEFRAME_M1,
            5: mt5.TIMEFRAME_M5,
            15: mt5.TIMEFRAME_M15,
            30: mt5.TIMEFRAME_M30,
            60: mt5.TIMEFRAME_H1,
            240: mt5.TIMEFRAME_H4,
            1440: mt5.TIMEFRAME_D1,
            10080: mt5.TIMEFRAME_W1,
            43200: mt5.TIMEFRAME_MN1,
        }
        mt5_tf = tf_map.get(timeframe, mt5.TIMEFRAME_M15)
        rates = mt5.copy_rates_from_pos(symbol, mt5_tf, 0, count)
        if rates is None:
            logger.error(f"Failed to get rates for {symbol}: {mt5.last_error()}")
            return None
        return [
            {
                "time": r.time,
                "open": r.open,
                "high": r.high,
                "low": r.low,
                "close": r.close,
                "volume": r.tick_volume,
                "spread": r.spread,
            }
            for r in rates
        ]

    def get_current_price(self, symbol: str) -> Optional[Tuple[float, float, float]]:
        if not self.initialize():
            return None
        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            logger.error(f"Failed to get tick for {symbol}: {mt5.last_error()}")
            return None
        return tick.bid, tick.ask, (tick.ask - tick.bid)

    def place_order(
        self,
        symbol: str,
        order_type: str,
        volume: float,
        sl: float = 0.0,
        tp: float = 0.0,
        comment: str = "ForexBot",
        magic: int = 0,
    ) -> Optional[dict]:
        if not self.initialize():
            return None

        if not mt5.symbol_select(symbol, True):
            logger.error(f"Failed to select symbol {symbol}")
            return None

        price, _, spread = self.get_current_price(symbol)
        if price is None:
            return None

        type_map = {
            "buy": mt5.ORDER_TYPE_BUY,
            "sell": mt5.ORDER_TYPE_SELL,
            "buy_limit": mt5.ORDER_TYPE_BUY_LIMIT,
            "sell_limit": mt5.ORDER_TYPE_SELL_LIMIT,
            "buy_stop": mt5.ORDER_TYPE_BUY_STOP,
            "sell_stop": mt5.ORDER_TYPE_SELL_STOP,
        }

        order = mt5.ORDER_TYPE_BUY
        if order_type.lower() in type_map:
            order = type_map[order_type.lower()]
        else:
            logger.error(f"Unknown order type: {order_type}")
            return None

        symbol_info = mt5.symbol_info(symbol)
        if symbol_info is None:
            return None

        digits = symbol_info.digits
        ask = symbol_info.ask
        bid = symbol_info.bid

        if order == mt5.ORDER_TYPE_BUY:
            price_calc = ask
        elif order == mt5.ORDER_TYPE_SELL:
            price_calc = bid
        else:
            price_calc = price

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": float(volume),
            "type": order,
            "price": price_calc,
            "sl": float(round(sl, digits)) if sl else 0.0,
            "tp": float(round(tp, digits)) if tp else 0.0,
            "deviation": 20,
            "magic": magic or config.trading.magic_number,
            "comment": comment,
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }

        result = mt5.order_send(request)
        if result is None:
            logger.error(f"Order send failed: {mt5.last_error()}")
            return None

        if result.retcode != mt5.TRADE_RETCODE_DONE:
            logger.error(
                f"Order rejected: retcode={result.retcode}, comment={result.comment}"
            )
            return None

        logger.info(
            f"Order placed: {order_type} {volume} {symbol} @ {price_calc} | "
            f"Ticket: {result.order} | SL: {sl} | TP: {tp}"
        )

        return {
            "ticket": result.order,
            "price": price_calc,
            "volume": volume,
            "type": order_type,
            "sl": sl,
            "tp": tp,
            "comment": comment,
            "retcode": result.retcode,
            "deal": result.deal,
        }

    def close_position(self, ticket: int) -> bool:
        if not self.initialize():
            return False

        position = mt5.positions_get(ticket=ticket)
        if position is None or len(position) == 0:
            logger.error(f"Position {ticket} not found")
            return False

        pos = position[0]
        symbol = pos.symbol
        volume = pos.volume

        order_type = mt5.ORDER_TYPE_SELL if pos.type == 0 else mt5.ORDER_TYPE_BUY
        price = mt5.symbol_info_tick(symbol).bid if pos.type == 0 else mt5.symbol_info_tick(symbol).ask

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": volume,
            "type": order_type,
            "position": ticket,
            "price": price,
            "deviation": 20,
            "magic": config.trading.magic_number,
            "comment": "Close by bot",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }

        result = mt5.order_send(request)
        if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
            logger.error(f"Failed to close position {ticket}: {mt5.last_error()}")
            return False

        logger.info(f"Position {ticket} closed")
        return True

    def close_all_positions(self, symbol: str = "") -> int:
        closed = 0
        positions = mt5.positions_get(symbol=symbol if symbol else None)
        if positions is None:
            return 0
        for pos in positions:
            if self.close_position(pos.ticket):
                closed += 1
        return closed

    def get_positions(self, symbol: str = "") -> List[dict]:
        if not self.initialize():
            return []
        positions = mt5.positions_get(symbol=symbol if symbol else None)
        if positions is None:
            return []
        return [
            {
                "ticket": p.ticket,
                "symbol": p.symbol,
                "type": "buy" if p.type == 0 else "sell",
                "volume": p.volume,
                "price_open": p.price_open,
                "sl": p.sl,
                "tp": p.tp,
                "profit": p.profit,
                "swap": p.swap,
                "comment": p.comment,
                "magic": p.magic,
                "open_time": datetime.fromtimestamp(p.time, tz=timezone.utc).isoformat(),
                "current_price": p.price_current,
            }
            for p in positions
        ]

    def get_open_positions_count(self, symbol: str = "") -> int:
        positions = mt5.positions_get(symbol=symbol if symbol else None)
        if positions is None:
            return 0
        return len(positions)

    def modify_position(
        self, ticket: int, sl: float = None, tp: float = None
    ) -> bool:
        if not self.initialize():
            return False

        position = mt5.positions_get(ticket=ticket)
        if position is None or len(position) == 0:
            return False

        pos = position[0]
        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "position": ticket,
            "symbol": pos.symbol,
            "sl": sl if sl is not None else pos.sl,
            "tp": tp if tp is not None else pos.tp,
        }

        result = mt5.order_send(request)
        if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
            logger.error(f"Failed to modify position {ticket}: {mt5.last_error()}")
            return False

        logger.info(f"Position {ticket} modified: SL={sl}, TP={tp}")
        return True
