"""Однократная локальная настройка. Существующие пароли не меняются."""
from pathlib import Path
from secrets import token_hex

if not Path(".env").exists():
    with open(".env", "x", encoding="ascii") as f:
        for name in ("POSTGRES_PASSWORD", "API_PASSWORD"):
            print(f"{name}={token_hex(18)}", file=f)
