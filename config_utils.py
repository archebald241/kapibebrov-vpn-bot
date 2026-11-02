import re
import subprocess
import tempfile
from pathlib import Path


def normalize_config(raw: str) -> str:
    """Fix common issues that break AmneziaWG mobile import."""
    text = raw.strip()
    if not text.startswith("[Interface]") and "[Interface]" in text:
        text = text[text.index("[Interface]") :]

    text = re.sub(
        r"^PersistentKeepalive\s*=\s*0\s*$",
        "PersistentKeepalive = 25",
        text,
        flags=re.MULTILINE,
    )
    text = re.sub(
        r"^Address\s*=\s*([0-9.]+)\s*$",
        r"Address = \1/32",
        text,
        flags=re.MULTILINE,
    )
    return text.rstrip() + "\n"


def config_to_qr_png(config_text: str) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        out_path = Path(tmp) / "qr.png"
        subprocess.run(
            [
                "qrencode",
                "-o",
                str(out_path),
                "-t",
                "PNG",
                "-s",
                "6",
                "-l",
                "M",
                config_text,
            ],
            check=True,
            capture_output=True,
        )
        return out_path.read_bytes()
