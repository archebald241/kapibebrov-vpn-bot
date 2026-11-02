"""One-shot reconcile. Prints only status flags, never credentials."""

import json
import logging

import database
from api.runtime import push_accounts
from api.settings import load_settings
from singbox.legacy import import_legacy_account

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


def main():
    settings = load_settings()
    database.init()
    legacy = "skipped"
    if settings.import_legacy and settings.admin_ids:
        legacy = import_legacy_account(settings.config_path, min(settings.admin_ids))
    result = push_accounts(settings)
    print(json.dumps({"legacy": legacy, **result}, sort_keys=True))


if __name__ == "__main__":
    main()
