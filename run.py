"""Run both the Telegram bot (polling) and the FastAPI server in one process.

Works on Render as-is: uvicorn binds 0.0.0.0:$PORT, and the bot keeps polling
with automatic retry so a temporary network/token hiccup doesn't kill the web service.
"""
import asyncio
import logging

import uvicorn

import config
import runtime
from bot import bot, dp
from server import app

logging.basicConfig(level=logging.INFO, format="%(asctime)s [run] %(levelname)s %(message)s")
log = logging.getLogger("camphantom.run")


async def _poll_forever():
    while True:
        try:
            await dp.start_polling(bot, handle_signals=False)
            log.info("polling stopped cleanly")
            return
        except Exception as e:  # bad token, network down, 409 conflict, etc.
            log.error("polling error: %s — retrying in 5s", e)
            await asyncio.sleep(5)


async def main():
    runtime.bot = bot
    log.info("CamPhantom starting — public URL: %s, listening on %s:%s",
             config.PUBLIC_URL, config.HOST, config.PORT)
    uv_conf = uvicorn.Config(app, host=config.HOST, port=config.PORT,
                             log_level="info", loop="asyncio")
    uv = uvicorn.Server(uv_conf)
    await asyncio.gather(
        uv.serve(),
        _poll_forever(),
    )


if __name__ == "__main__":
    asyncio.run(main())
