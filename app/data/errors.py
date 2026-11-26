"""أخطاء طبقة البيانات والمنطق. الواجهة تلتقطها وتعرض رسالة مترجمة."""


class AppError(Exception):
    code = "error"

    def __init__(self, message: str = "", **info):
        super().__init__(message or self.code)
        self.info = info


class ValidationError(AppError):
    code = "validation"


class ConflictError(AppError):
    """عُدّل السجل من جهاز آخر (رقم النسخة تغيّر)."""
    code = "conflict"


class PermissionDenied(AppError):
    code = "permission"


class AuthError(AppError):
    code = "auth"


class AccountLocked(AuthError):
    code = "locked"


class OfflineError(AppError):
    """لا يوجد اتصال بالخادم. في النمط المستضاف يتوقف النظام."""
    code = "offline"


class PeriodClosed(AppError):
    code = "period_closed"


class LicenseError(AppError):
    code = "license"


class NotFound(AppError):
    code = "not_found"
