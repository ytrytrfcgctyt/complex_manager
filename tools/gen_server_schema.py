"""يولّد ملفات الخادم من مصدر الهيكل الوحيد (app/data/schema.py).

  python tools/gen_server_schema.py            ← يكتب إلى server/hosted/
  python tools/gen_server_schema.py OUT_DIR    ← يكتب إلى مجلد آخر
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app.core.security import permissions_matrix  # noqa: E402
from app.data import schema  # noqa: E402

SEP = ";\n--\n"


def generate(out_dir: str) -> list[str]:
    os.makedirs(out_dir, exist_ok=True)
    files = []

    def w(name, text):
        p = os.path.join(out_dir, name)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        files.append(p)

    w("schema.json", json.dumps(schema.export_json(), ensure_ascii=False, indent=1))
    w("permissions.json", json.dumps(permissions_matrix(), ensure_ascii=False, indent=1))
    w("schema.mysql.sql", SEP.join(schema.create_statements("mysql")) + ";\n")
    w("schema.sqlite.sql", SEP.join(schema.create_statements("sqlite")) + ";\n")
    return files


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "server", "hosted")
    for f in generate(target):
        print("wrote", f)
