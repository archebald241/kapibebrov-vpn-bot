"""Background enforcement loop. It never starts a second Telegram bot."""

import logging
import threading
from datetime import datetime, timedelta, timezone

import sb_store
from api.runtime import push_accounts
from api.settings import Settings
from services.enforcement import collect_traffic, enforce_sessions
from services.policy import block_reason, format_ts
from singbox.clash import ClashClient, ClashError
from singbox.generator import ConfigRejected

log = logging.getLogger(__name__)


class EnforcementLoop:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._stop = threading.Event()
        self._clash = ClashClient(settings.clash_api_url, settings.clash_api_secret)

    def stop(self):
        self._stop.set()

    def run(self):
        next_traffic = 0.0
        next_reconcile = 0.0
        next_prune = 0.0
        while not self._stop.is_set():
            started = datetime.now(timezone.utc).timestamp()
            try:
                enforce_sessions(self._clash)
            except Exception:
                log.exception("Session enforcement step failed")
            if started >= next_traffic:
                self._traffic()
                next_traffic = started + 5
            if started >= next_reconcile:
                self._reconcile()
                next_reconcile = started + 30
            if started >= next_prune:
                cutoff = format_ts(datetime.now(timezone.utc) - timedelta(days=90))
                try:
                    sb_store.prune_history(cutoff)
                except Exception:
                    log.exception("History prune failed")
                next_prune = started + 3600
            self._stop.wait(2)

    def _traffic(self):
        before = {
            account["telegram_id"]: block_reason(account, datetime.now(timezone.utc))
            for account in sb_store.list_accounts()
        }
        try:
            collect_traffic(self._clash)
        except ClashError:
            log.warning("Clash API traffic poll failed")
            return
        except Exception:
            log.exception("Traffic poll failed")
            return
        now = datetime.now(timezone.utc)
        for account in sb_store.list_accounts():
            if before.get(account["telegram_id"]) is None and block_reason(account, now):
                self._reconcile()
                return

    def _reconcile(self):
        try:
            push_accounts(self.settings)
        except ConfigRejected as exc:
            log.warning("Reconcile skipped: %s", exc)
        except Exception:
            log.exception("Reconcile failed")
