"""ينشئ المستودع والخدمات حسب نمط الاتصال المختار."""
from .. import config
from ..core.finance import FinanceService
from ..core.contracts import ContractService
from ..core.reports import ReportService


def make_repo(cfg: dict):
    mode = cfg.get("mode", "local")
    if mode == "local":
        from ..data.sqlite_backend import SqliteRepository
        import os
        r = SqliteRepository(os.path.join(config.data_dir(), "complex.db"))
    elif mode == "network":
        from ..data.mssql_backend import MssqlRepository
        r = MssqlRepository(**cfg["network"])
    else:
        from ..data.hosted_backend import HostedRepository, normalize_hosted_url
        h = cfg["hosted"]
        url = h.get("url") or normalize_hosted_url(h.get("server", ""))[0]
        r = HostedRepository(url, timeout=float(h.get("timeout", 8)),
                             pin_sha256=h.get("pin"),
                             allow_http=bool(h.get("allow_http", url.startswith("http://"))))
    return r


class Services:
    def __init__(self, repo):
        self.repo = repo
        self.finance = FinanceService(repo)
        self.contracts = ContractService(repo, self.finance)
        self.reports = ReportService(repo, self.finance)
