"""النسخ الاحتياطي المشفّر (محلي وشبكي). غير مطلوب في المستضاف.

الصيغة: CMBK1 + ملح(16) + رمز Fernet لأرشيف zip فيه db.sqlite والمرفقات.
المفتاح مشتق من كلمة المرور بـ scrypt. الاستعادة تتحقق من سلامة القاعدة قبل الاستبدال.
"""
from __future__ import annotations

import base64
import hashlib
import io
import os
import re
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime

from cryptography.fernet import Fernet, InvalidToken

from ..data.errors import AppError, ValidationError

MAGIC = b"CMBK1"


def _key(password: str, salt: bytes) -> bytes:
    raw = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return base64.urlsafe_b64encode(raw)


def create_backup(repo, dest_dir: str, password: str, keep: int = 30, label: str = "auto") -> str:
    """نسخة متسقة أثناء العمل، مشفّرة، مع حذف الأقدم تلقائياً."""
    if repo.mode == "hosted":
        raise AppError("النسخ الاحتياطي غير مطلوب في النمط المستضاف")
    label = re.sub(r"[^A-Za-z0-9_-]+", "_", str(label)).strip("._-")[:40] or "backup"
    if not hasattr(repo, "path"):
        # الشبكي: BACKUP DATABASE على السيرفر (ملف .bak غير مشفّر داخل السيرفر)
        name = f"cm_{datetime.now():%Y%m%d_%H%M%S}_{label}.bak"
        repo.backup_to(os.path.join(dest_dir, name))
        return name
    os.makedirs(dest_dir, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        snap = os.path.join(tmp, "db.sqlite")
        repo.backup_to(snap)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(snap, "db.sqlite")
            files_dir = getattr(repo, "files_dir", None)
            if files_dir and os.path.isdir(files_dir):
                for root, _, files in os.walk(files_dir):
                    for f in files:
                        full = os.path.join(root, f)
                        z.write(full, os.path.join("attachments", os.path.relpath(full, files_dir)))
        salt = os.urandom(16)
        token = Fernet(_key(password, salt)).encrypt(buf.getvalue())
    out = os.path.join(dest_dir, f"backup_{datetime.now():%Y%m%d_%H%M%S}_{label}.cmbk")
    with open(out, "wb") as f:
        f.write(MAGIC + salt + token)
    _rotate(dest_dir, keep)
    return out


def _rotate(dest_dir: str, keep: int):
    files = sorted(f for f in os.listdir(dest_dir) if f.endswith(".cmbk"))
    for old in files[:-keep] if keep > 0 else []:
        os.remove(os.path.join(dest_dir, old))


def list_backups(dest_dir: str) -> list[dict]:
    if not os.path.isdir(dest_dir):
        return []
    out = []
    for f in sorted(os.listdir(dest_dir), reverse=True):
        if f.endswith((".cmbk", ".bak")):
            p = os.path.join(dest_dir, f)
            out.append({"file": f, "size": os.path.getsize(p),
                        "time": datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M")})
    return out


def restore_backup(backup_path: str, password: str, target_db_path: str, target_files_dir: str | None = None):
    """يستعيد النسخة. يحتفظ بنسخة أمان من الملف الحالي قبل الاستبدال."""
    with open(backup_path, "rb") as f:
        blob = f.read()
    if not blob.startswith(MAGIC) or len(blob) <= len(MAGIC) + 16:
        raise ValidationError("ملف نسخة احتياطية غير صالح")
    salt, token = blob[len(MAGIC):len(MAGIC) + 16], blob[len(MAGIC) + 16:]
    try:
        data = Fernet(_key(password, salt)).decrypt(token)
    except InvalidToken as e:
        raise ValidationError("كلمة مرور خاطئة أو ملف تالف") from e
    with tempfile.TemporaryDirectory() as tmp:
        try:
            archive = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as e:
            raise ValidationError("ملف النسخة الاحتياطية تالف") from e
        with archive as z:
            members = z.infolist()
            names = set()
            for member in members:
                name = member.filename.replace("\\", "/")
                parts = name.split("/")
                mode = member.external_attr >> 16
                if (not name or name.startswith("/") or re.match(r"^[A-Za-z]:", name)
                        or any(part in (".", "..") for part in parts)
                        or (mode & 0o170000) == 0o120000):
                    raise ValidationError("النسخة تحتوي على مسار غير آمن")
                if name in names:
                    raise ValidationError("النسخة تحتوي على ملفات مكررة")
                names.add(name)
            if "db.sqlite" not in names or any(n.endswith("/") for n in names):
                raise ValidationError("ملف النسخة الاحتياطية غير مكتمل")
            for member in members:
                name = member.filename.replace("\\", "/")
                destination = os.path.join(tmp, *name.split("/"))
                os.makedirs(os.path.dirname(destination), exist_ok=True)
                with z.open(member) as src, open(destination, "wb") as dst:
                    shutil.copyfileobj(src, dst)
        db = os.path.join(tmp, "db.sqlite")
        c = sqlite3.connect(db)
        try:
            ok = c.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            c.close()
        if ok != "ok":
            raise ValidationError("النسخة تالفة (فشل فحص السلامة)")
        target_dir = os.path.dirname(os.path.abspath(target_db_path))
        os.makedirs(target_dir, exist_ok=True)
        if os.path.exists(target_db_path):
            shutil.copy2(target_db_path, target_db_path + f".before_restore_{datetime.now():%Y%m%d_%H%M%S}")
        for ext in ("-wal", "-shm"):
            if os.path.exists(target_db_path + ext):
                os.remove(target_db_path + ext)
        fd, staged_db = tempfile.mkstemp(prefix="restore-", suffix=".sqlite", dir=target_dir)
        os.close(fd)
        try:
            shutil.copy2(db, staged_db)
            os.replace(staged_db, target_db_path)
        finally:
            if os.path.exists(staged_db):
                os.remove(staged_db)
        att = os.path.join(tmp, "attachments")
        if target_files_dir and os.path.isdir(att):
            files_parent = os.path.dirname(os.path.abspath(target_files_dir))
            os.makedirs(files_parent, exist_ok=True)
            staged_files = tempfile.mkdtemp(prefix="restore-files-", dir=files_parent)
            shutil.rmtree(staged_files)
            shutil.copytree(att, staged_files)
            old_files = None
            try:
                if os.path.exists(target_files_dir):
                    old_files = target_files_dir + f".before_restore_{datetime.now():%Y%m%d_%H%M%S}"
                    os.replace(target_files_dir, old_files)
                os.replace(staged_files, target_files_dir)
            except BaseException:
                if old_files and os.path.exists(old_files) and not os.path.exists(target_files_dir):
                    os.replace(old_files, target_files_dir)
                raise
