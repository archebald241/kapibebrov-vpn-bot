import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from deploy import bootstrap


class BootstrapTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(__file__).resolve().parents[1]
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        Path("deploy").symlink_to(root / "deploy")
        self.config = Path(tmp.name) / "config.json"
        Path(".env.example").write_text((root / ".env.example").read_text().replace(
            str(bootstrap.CONFIG), str(self.config)))
        config = patch.object(bootstrap, "CONFIG", self.config)
        config.start()
        self.addCleanup(config.stop)
        env = patch.dict(os.environ, BOT_TOKEN="123:" + "a" * 35,
                         ADMIN_TELEGRAM_ID="123", DOMEN="VPN.example.org")
        env.start()
        self.addCleanup(env.stop)

    def test_repeat(self):
        bootstrap.bootstrap()
        files = [Path(".env"), self.config]
        saved = [p.read_bytes() for p in files]
        for p in files:
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)
        values = dict(line.split("=", 1) for line in files[0].read_text().splitlines())
        self.assertEqual(values["MINIAPP_URL"], "https://vpn.example.org")
        self.assertNotEqual(values["SESSION_SECRET"], values["CLASH_API_SECRET"])
        cfg = json.loads(self.config.read_text())
        self.assertEqual(cfg["inbounds"][0]["users"], [])
        self.assertEqual(cfg["experimental"]["clash_api"]["secret"], values["CLASH_API_SECRET"])
        with patch.dict(os.environ, clear=True):
            bootstrap.bootstrap()
        self.assertEqual(saved, [p.read_bytes() for p in files])

    def test_bad_input(self):
        for key, value in (("DOMEN", "bad;x.com"), ("ADMIN_TELEGRAM_ID", "-1"), ("BOT_TOKEN", "x")):
            with patch.dict(os.environ, {key: value}), self.assertRaises(SystemExit):
                bootstrap.bootstrap()
            self.assertFalse(Path(".env").exists())
            self.assertFalse(self.config.exists())

    def test_existing_database(self):
        Path("vpn.db").touch()
        with self.assertRaises(SystemExit):
            bootstrap.bootstrap()
        self.assertFalse(Path(".env").exists())
