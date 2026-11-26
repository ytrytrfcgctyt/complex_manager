"""إعدادات الاتصال المحلية للجهاز (نمط الاتصال وعنوانه). لا تُخزَّن فيها كلمات مرور المستخدمين."""
import json
import os
import platform
import tempfile

APP_VERSION = "1.0.1"
LICENSE_URL = os.environ.get("CM_LICENSE_URL", "https://license.example.com/index.php")   # غيّره لخادمك
LICENSE_PUBLIC_KEY = os.environ.get("CM_LICENSE_PUBKEY", "")                            # من admin_cli.php keygen


def data_dir() -> str:
    base = os.environ.get("CM_DATA") or os.path.join(os.path.expanduser("~"), ".complex_manager")
    os.makedirs(base, exist_ok=True)
    return base


def _path() -> str:
    return os.path.join(data_dir(), "connection.json")


def load() -> dict:
    try:
        with open(_path(), encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, ValueError):
        return {"mode": "local", "lang": "ar", "theme": "system", "brand": "#1F6F5C"}


def save(cfg: dict):
    path = _path()
    fd, temp_path = tempfile.mkstemp(prefix="connection-", suffix=".tmp", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(cfg, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, path)
    except BaseException:
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


def platform_name() -> str:
    return platform.system().lower()
