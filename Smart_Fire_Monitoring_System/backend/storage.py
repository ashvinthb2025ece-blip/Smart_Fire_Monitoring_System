"""Encrypted local storage for credentials, plus the alert log."""
import json
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


class ConfigStore:
    def __init__(self, folder):
        self.dir = Path(folder)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.cfg_file = self.dir / "config.enc"
        self.alert_file = self.dir / "alerts.json"
        self._fernet = Fernet(self._key())

    def _key(self):
        env = os.getenv("SECRET_KEY", "").strip()
        if env:
            return env.encode()
        key_file = self.dir / ".secret"
        if not key_file.exists():
            key_file.write_bytes(Fernet.generate_key())
        return key_file.read_bytes().strip()

    def load(self):
        try:
            return json.loads(self._fernet.decrypt(self.cfg_file.read_bytes()))
        except (FileNotFoundError, InvalidToken, ValueError):
            return {}

    def save(self, cfg):
        self.cfg_file.write_bytes(self._fernet.encrypt(json.dumps(cfg).encode()))

    def load_alerts(self):
        try:
            return json.loads(self.alert_file.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return []

    def save_alerts(self, alerts):
        self.alert_file.write_text(json.dumps(alerts[:500]), encoding="utf-8")
