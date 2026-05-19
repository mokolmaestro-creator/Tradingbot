from typing import Optional
from enum import Enum

import pandas as pd
import numpy as np

from config import config
from utils.logger import setup_logger

logger = setup_logger("strategy")


class Signal(Enum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"


class StrategyEngine:
    def __init__(self):
        self.name = config.trading.strategy

    def calculate_indicators(self, rates: list) -> pd.DataFrame:
        df = pd.DataFrame(rates)
        df["ma_fast"] = df["close"].rolling(window=config.trading.fast_ma_period).mean()
        df["ma_slow"] = df["close"].rolling(window=config.trading.slow_ma_period).mean()

        delta = df["close"].diff()
        gain = delta.where(delta > 0, 0.0)
        loss = (-delta.where(delta < 0, 0.0))
        avg_gain = gain.rolling(window=config.trading.rsi_period).mean()
        avg_loss = loss.rolling(window=config.trading.rsi_period).mean()
        rs = avg_gain / avg_loss.replace(0, np.nan)
        df["rsi"] = 100 - (100 / (1 + rs))

        df["atr"] = self._calculate_atr(df, config.trading.atr_period)

        return df

    def _calculate_atr(self, df: pd.DataFrame, period: int) -> pd.Series:
        high, low, close = df["high"], df["low"], df["close"]
        prev_close = close.shift(1)
        tr = pd.concat(
            [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
        ).max(axis=1)
        return tr.rolling(window=period).mean()

    def generate_signal(self, rates: list) -> Signal:
        if self.name == "ma_rsi":
            return self._ma_rsi_strategy(rates)
        elif self.name == "ma_only":
            return self._ma_only_strategy(rates)
        elif self.name == "rsi_only":
            return self._rsi_only_strategy(rates)
        else:
            logger.warning(f"Unknown strategy: {self.name}, falling back to ma_rsi")
            return self._ma_rsi_strategy(rates)

    def _ma_rsi_strategy(self, rates: list) -> Signal:
        if len(rates) < max(config.trading.slow_ma_period + 1, config.trading.rsi_period + 2):
            return Signal.HOLD

        df = self.calculate_indicators(rates)
        latest = df.iloc[-1]
        prev = df.iloc[-2]

        if pd.isna(latest["ma_fast"]) or pd.isna(latest["ma_slow"]) or pd.isna(latest["rsi"]):
            return Signal.HOLD

        prev_fast_cross = prev["ma_fast"] <= prev["ma_slow"]
        curr_fast_cross = latest["ma_fast"] > latest["ma_slow"]

        if curr_fast_cross and not prev_fast_cross:
            if latest["rsi"] < config.trading.rsi_overbought:
                logger.info(
                    f"BUY signal: MA crossover + RSI {latest['rsi']:.1f}"
                )
                return Signal.BUY

        prev_slow_cross = prev["ma_fast"] >= prev["ma_slow"]
        curr_slow_cross = latest["ma_fast"] < latest["ma_slow"]

        if curr_slow_cross and not prev_slow_cross:
            if latest["rsi"] > config.trading.rsi_oversold:
                logger.info(
                    f"SELL signal: MA crossover + RSI {latest['rsi']:.1f}"
                )
                return Signal.SELL

        return Signal.HOLD

    def _ma_only_strategy(self, rates: list) -> Signal:
        if len(rates) < config.trading.slow_ma_period + 1:
            return Signal.HOLD

        df = self.calculate_indicators(rates)
        latest = df.iloc[-1]
        prev = df.iloc[-2]

        if pd.isna(latest["ma_fast"]) or pd.isna(latest["ma_slow"]):
            return Signal.HOLD

        if prev["ma_fast"] <= prev["ma_slow"] and latest["ma_fast"] > latest["ma_slow"]:
            return Signal.BUY
        if prev["ma_fast"] >= prev["ma_slow"] and latest["ma_fast"] < latest["ma_slow"]:
            return Signal.SELL

        return Signal.HOLD

    def _rsi_only_strategy(self, rates: list) -> Signal:
        if len(rates) < config.trading.rsi_period + 2:
            return Signal.HOLD

        df = self.calculate_indicators(rates)
        latest = df.iloc[-1]

        if pd.isna(latest["rsi"]):
            return Signal.HOLD

        if latest["rsi"] < config.trading.rsi_oversold:
            return Signal.BUY
        if latest["rsi"] > config.trading.rsi_overbought:
            return Signal.SELL

        return Signal.HOLD

    def calculate_sl_tp(
        self, signal: Signal, rates: list, price: float
    ) -> tuple:
        df = self.calculate_indicators(rates)
        latest = df.iloc[-1]
        atr = latest.get("atr", 0.0)

        if atr == 0 or pd.isna(atr):
            atr = price * 0.002

        if signal == Signal.BUY:
            sl = price - (atr * config.trading.atr_multiplier_sl)
            tp = price + (atr * config.trading.atr_multiplier_tp)
        else:
            sl = price + (atr * config.trading.atr_multiplier_sl)
            tp = price - (atr * config.trading.atr_multiplier_tp)

        return sl, tp

    def calculate_volume(self, account_balance: float, price: float, sl_distance: float) -> float:
        risk_amount = account_balance * (config.trading.risk_percent / 100)
        if sl_distance <= 0:
            return config.trading.min_volume
        raw_volume = risk_amount / (sl_distance * price)
        step = config.trading.volume_step
        volume = round(raw_volume / step) * step
        return max(config.trading.min_volume, min(volume, config.trading.max_volume))
