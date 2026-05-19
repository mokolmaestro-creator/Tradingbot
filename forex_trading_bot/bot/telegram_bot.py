import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties

from config import config
from bot.handlers import router

logger = logging.getLogger("telegram_bot")


class TelegramBot:
    def __init__(self):
        self.bot = None
        self.dp = None
        self._task = None

    async def start(self):
        if not config.telegram.token:
            logger.warning("TELEGRAM_TOKEN not set, bot disabled")
            return

        self.bot = Bot(
            token=config.telegram.token,
            default=DefaultBotProperties(parse_mode="HTML"),
        )
        self.dp = Dispatcher()
        self.dp.include_router(router)

        webhook_info = await self.bot.get_webhook_info()
        if webhook_info.url:
            await self.bot.delete_webhook()

        logger.info("Telegram bot starting polling...")
        self._task = asyncio.create_task(
            self.dp.start_polling(self.bot, skip_updates=True)
        )

    async def stop(self):
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        if self.bot:
            await self.bot.session.close()
            logger.info("Telegram bot stopped")

    async def send_message(self, chat_id: int, text: str):
        if self.bot:
            try:
                await self.bot.send_message(chat_id, text)
            except Exception as e:
                logger.error(f"Failed to send message: {e}")
