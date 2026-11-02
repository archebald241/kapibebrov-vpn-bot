import logging
import threading

from bot import run_bot
from config import BOT_TOKEN
from database import init
from monitor import monitor_loop

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


def main():
    init()
    monitor_thread = threading.Thread(
        target=monitor_loop,
        name="endpoint-monitor",
        daemon=True,
    )
    monitor_thread.start()
    run_bot(BOT_TOKEN)


if __name__ == "__main__":
    main()
