import os
import re
from pathlib import Path

from django.conf import settings

_KEY_FORMAT = re.compile(r"[A-Za-z0-9_-]{43,128}")

def local_key_path():
    local=os.getenv("LOCALAPPDATA")
    if not local or not Path(local).is_absolute():
        return None
    return Path(local)/"LegendaryzNetwork"/"minecraft-link.key"

def bridge_key():
    found=os.getenv("MINECRAFT_LINK_KEY","").strip()
    if not found and settings.DEBUG:
        path=local_key_path()
        try:
            if path and path.stat().st_size<=256:
                found=path.read_text(encoding="utf-8").strip()
        except (OSError,UnicodeError):
            return ""
    return found if _KEY_FORMAT.fullmatch(found) else ""
