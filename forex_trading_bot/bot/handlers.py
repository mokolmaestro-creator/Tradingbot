import logging

from aiogram import Router, F
from aiogram.filters import Command, CommandObject
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from config import config
from trading.trade_manager import TradeManager
from trading.mt5_connector import MT5Connector
from bot.keyboards import main_keyboard, settings_keyboard

logger = logging.getLogger("handlers")

router = Router()
trade_manager = TradeManager()
mt5 = MT5Connector()


class SettingsStates(StatesGroup):
    waiting_symbol = State()
    waiting_timeframe = State()
    waiting_risk = State()
    waiting_maxpos = State()
    waiting_strategy = State()


def authorized(user_id: int) -> bool:
    if not config.telegram.allowed_users:
        return True
    return user_id in config.telegram.allowed_users


@router.message(Command("start"))
async def cmd_start(message: Message):
    if not authorized(message.from_user.id):
        await message.answer("Unauthorized")
        return
    await message.answer(
        "Forex Trading Bot\n\n"
        "Commands:\n"
        "/status - Account & positions\n"
        "/positions - Open positions\n"
        "/analyze - Run strategy analysis\n"
        "/trade - Execute a signal\n"
        "/closeall - Close all positions\n"
        "/autoon - Enable auto trading\n"
        "/autooff - Disable auto trading\n"
        "/setsymbol EURUSD - Change symbol\n"
        "/settf 15 - Change timeframe\n"
        "/setrisk 1.0 - Set risk %",
        reply_markup=main_keyboard(),
    )


@router.message(Command("status"))
@router.message(F.text == "Status")
async def cmd_status(message: Message):
    if not authorized(message.from_user.id):
        return
    status = trade_manager.get_status()
    await message.answer(f"<pre>{status}</pre>", parse_mode="HTML")


@router.message(Command("positions"))
async def cmd_positions(message: Message):
    if not authorized(message.from_user.id):
        return
    if not mt5.initialize():
        await message.answer("MT5 not connected")
        return
    positions = mt5.get_positions()
    if not positions:
        await message.answer("No open positions")
        return
    lines = []
    for p in positions:
        lines.append(
            f"#{p['ticket']} {p['type'].upper()}\n"
            f"  {p['symbol']} {p['volume']}\n"
            f"  Open: {p['price_open']:.5f}\n"
            f"  Current: {p['current_price']:.5f}\n"
            f"  PnL: ${p['profit']:.2f}\n"
        )
    await message.answer("\n".join(lines))


@router.message(Command("analyze"))
@router.message(F.text == "Analyze Now")
async def cmd_analyze(message: Message):
    if not authorized(message.from_user.id):
        return
    msg = await message.answer("Analyzing market...")
    result = trade_manager.analyze_and_trade()
    await msg.edit_text(result)


@router.message(Command("trade"))
async def cmd_trade(message: Message, command: CommandObject):
    if not authorized(message.from_user.id):
        return
    args = command.args
    if not args or args.lower() not in ("buy", "sell"):
        await message.answer("Usage: /trade buy or /trade sell")
        return

    if not mt5.initialize():
        await message.answer("MT5 not connected")
        return

    symbol = config.trading.symbol
    rates = mt5.get_rates(symbol, config.trading.timeframe)
    price_data = mt5.get_current_price(symbol)
    if not rates or not price_data:
        await message.answer("Failed to get market data")
        return

    from trading.strategy import StrategyEngine, Signal
    strat = StrategyEngine()
    entry_price = price_data[1] if args.lower() == "buy" else price_data[0]
    sl, tp = strat.calculate_sl_tp(
        Signal.BUY if args.lower() == "buy" else Signal.SELL,
        rates, entry_price,
    )

    account = mt5.get_account_info()
    sl_dist = abs(entry_price - sl)
    vol = strat.calculate_volume(account["balance"], entry_price, sl_dist)

    result = mt5.place_order(
        symbol=symbol,
        order_type=args.lower(),
        volume=vol,
        sl=sl,
        tp=tp,
        comment="Manual",
        magic=config.trading.magic_number,
    )

    if result:
        await message.answer(
            f"Manual {args.upper()}: {vol} {symbol} @ {result['price']:.5f}\n"
            f"SL: {sl:.5f} | TP: {tp:.5f}\nTicket: {result['ticket']}"
        )
    else:
        await message.answer("Order failed")


@router.message(Command("closeall"))
@router.message(F.text == "Close All")
async def cmd_closeall(message: Message):
    if not authorized(message.from_user.id):
        return
    result = trade_manager.close_all()
    await message.answer(result)


@router.message(Command("autoon"))
@router.message(F.text == "Auto Trade")
async def cmd_autoon(message: Message):
    if not authorized(message.from_user.id):
        return
    config.trading.auto_trade = not config.trading.auto_trade
    state = "enabled" if config.trading.auto_trade else "disabled"
    await message.answer(f"Auto trading {state}")


@router.message(Command("autooff"))
async def cmd_autooff(message: Message):
    if not authorized(message.from_user.id):
        return
    config.trading.auto_trade = False
    await message.answer("Auto trading disabled")


@router.message(Command("setsymbol"))
async def cmd_setsymbol(message: Message, command: CommandObject):
    if not authorized(message.from_user.id):
        return
    if not command.args:
        await message.answer("Usage: /setsymbol EURUSD")
        return
    config.trading.symbol = command.args.upper()
    await message.answer(f"Symbol set to {config.trading.symbol}")


@router.message(Command("settf"))
async def cmd_settf(message: Message, command: CommandObject):
    if not authorized(message.from_user.id):
        return
    if not command.args:
        await message.answer("Usage: /settf 15 (1,5,15,30,60,240,1440)")
        return
    try:
        tf = int(command.args)
        if tf not in (1, 5, 15, 30, 60, 240, 1440):
            raise ValueError
        config.trading.timeframe = tf
        await message.answer(f"Timeframe set to {tf} min")
    except ValueError:
        await message.answer("Invalid timeframe. Use: 1,5,15,30,60,240,1440")


@router.message(Command("setrisk"))
async def cmd_setrisk(message: Message, command: CommandObject):
    if not authorized(message.from_user.id):
        return
    if not command.args:
        await message.answer("Usage: /setrisk 1.0")
        return
    try:
        risk = float(command.args)
        if risk <= 0 or risk > 100:
            raise ValueError
        config.trading.risk_percent = risk
        await message.answer(f"Risk set to {risk}%")
    except ValueError:
        await message.answer("Invalid risk. Use 0.1-100")


@router.message(F.text == "Settings")
async def cmd_settings(message: Message):
    if not authorized(message.from_user.id):
        return
    text = (
        f"Symbol: {config.trading.symbol}\n"
        f"Timeframe: {config.trading.timeframe}m\n"
        f"Risk: {config.trading.risk_percent}%\n"
        f"Max Positions: {config.trading.max_positions}\n"
        f"Strategy: {config.trading.strategy}\n"
        f"Auto Trade: {'ON' if config.trading.auto_trade else 'OFF'}\n"
    )
    await message.answer(text, reply_markup=settings_keyboard())


@router.message(F.text == "Open Trades")
async def cmd_open_trades(message: Message):
    if not authorized(message.from_user.id):
        return
    await cmd_positions(message)


@router.callback_query(F.data == "toggle_auto")
async def cb_toggle_auto(callback: CallbackQuery):
    config.trading.auto_trade = not config.trading.auto_trade
    await callback.answer(f"Auto: {'ON' if config.trading.auto_trade else 'OFF'}")
    await cmd_settings(callback.message)


@router.callback_query(F.data == "back_main")
async def cb_back(callback: CallbackQuery):
    await callback.message.delete()
    await callback.message.answer("Main menu", reply_markup=main_keyboard())
