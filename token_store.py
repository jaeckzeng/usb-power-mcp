"""Persist a generated token for the current Windows user only."""
import secrets

import pywin32_bootstrap
import win32crypt


class TokenStore:
    def __init__(self, path):
        self.path = path

    def load(self):
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            return ""
        return win32crypt.CryptUnprotectData(data, None, None, None, 1)[1].decode("ascii")

    def generate(self):
        token = secrets.token_urlsafe(32)
        data = win32crypt.CryptProtectData(token.encode("ascii"), "USB Power MCP", None, None, None, 1)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(self.path)
        return token
