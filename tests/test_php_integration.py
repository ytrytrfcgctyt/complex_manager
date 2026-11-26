"""يشغّل api.php الحقيقي عبر php -S مع SQLite ويتحقق من التوقيع والجلسات والدفعات."""
import os, shutil, socket, subprocess, time, urllib.parse, urllib.request
import pytest
from app.data.hosted_backend import HostedRepository
from app.data.errors import AppError

HOSTED = os.path.join(os.path.dirname(__file__), "..", "server", "hosted")
pytestmark = pytest.mark.skipif(not shutil.which("php"), reason="php غير متوفر")


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    d = tmp_path_factory.mktemp("srv")
    for f in os.listdir(HOSTED):
        if f not in ("config.php",):
            shutil.copy(os.path.join(HOSTED, f), d / f)
    (d / "config.php").write_text(f"""<?php return [
 'db'=>['dsn'=>'sqlite:{d}/t.db','user'=>'','pass'=>''],
 'clients'=>['main'=>str_repeat('k',40)],
 'install_token'=>'tok123','files_dir'=>'{d}/up','require_https'=>false,'max_skew'=>300,
 'max_body'=>16777216,'max_file'=>10485760,'rate'=>['per_minute'=>600,'login_per_minute'=>10]];""")
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    p = subprocess.Popen(["php", "-S", f"127.0.0.1:{port}", "-t", str(d)], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    time.sleep(1)
    data = urllib.parse.urlencode({"username": "admin", "password": "Adm1n-Pass-123", "company": "x"}).encode()
    r = urllib.request.urlopen(f"http://127.0.0.1:{port}/install.php?token=tok123", data=data).read().decode()
    yield f"http://127.0.0.1:{port}/api.php", r
    p.terminate()


def repo(url):
    return HostedRepository(url, "main", "k" * 40, allow_http=True)


def test_login_and_crud(server):
    url, _ = server
    r = repo(url)
    r.login("admin", "Adm1n-Pass-123")
    i = r.insert("owners", {"name": "مالك"})
    assert r.get("owners", i)["name"] == "مالك"
    r.update("owners", i, {"name": "جديد"}, 1)
    with pytest.raises(AppError):
        r.update("owners", i, {"name": "قديم"}, 1)   # تعارض إصدار
    assert r.count("owners") == 1
    assert r.changes_since(0)


def test_bad_signature_and_login(server):
    url, _ = server
    bad = HostedRepository(url, "main", "z" * 40, allow_http=True)
    with pytest.raises(AppError):
        bad.login("admin", "Adm1n-Pass-123")
    with pytest.raises(AppError):
        repo(url).login("admin", "wrong")


def test_batch_atomic(server):
    url, _ = server
    r = repo(url); r.login("admin", "Adm1n-Pass-123")
    from app.data.ops import Batch
    b = Batch(); o = b.insert("owners", {"name": "A"}); b.insert("complexes", {"name": "C", "owner_id": o})
    res = r.batch(b)
    assert r.get("complexes", res[1])["owner_id"] == res[0]
    b = Batch(); b.insert("owners", {"name": "B"}); b.insert("complexes", {"nonexistent": 1})
    n = r.count("owners")
    with pytest.raises(AppError):
        r.batch(b)
    assert r.count("owners") == n
