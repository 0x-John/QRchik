"""Explicit storage modes: installer binaries and user vaults live separately."""
import os
import sys
from pathlib import Path

def vault_path(base=None):
    if base is None:
        base=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[2]
    base=Path(base)
    if (base/'installed.marker').is_file():
        local=os.environ.get('LOCALAPPDATA')
        if not local:raise OSError('LOCALAPPDATA is unavailable')
        return Path(local)/'Keylock'/'data'/'vault.kvault'
    return base/'data'/'vault.kvault'
