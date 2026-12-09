"""خطاهای اختصاصی کلاینت سماد."""
from __future__ import annotations

from typing import Any


class SamadError(Exception):
    """پایه‌ی همه‌ی خطاهای این کتابخانه."""


class ConfigError(SamadError):
    """تنظیمات ناقص است (مثلاً SAMAD_TOKEN تنظیم نشده)."""


class TokenExpiredError(SamadError):
    """سرور سماد 401 یا 403 برگرداند: توکن منقضی یا نامعتبر است."""

    def __init__(self, status_code: int, message: str = "توکن سماد منقضی شده یا نامعتبر است") -> None:
        super().__init__(f"{message} (HTTP {status_code})")
        self.status_code = status_code


class SamadHTTPError(SamadError):
    """پاسخ خطای HTTP که بدنه‌ی JSON قابل‌فهم نداشت."""

    def __init__(self, status_code: int, method: str, path: str, body: str = "") -> None:
        super().__init__(f"{method} {path} -> HTTP {status_code}: {body[:300]}")
        self.status_code = status_code
        self.method = method
        self.path = path
        self.body = body


class SamadNetworkError(SamadError):
    """قطع شبکه، timeout یا خطای TLS/DNS."""


class SamadResponseError(SamadError):
    """پاسخ سرور JSON معتبر نبود یا ساختار انتظاری را نداشت."""


class SamadLogicalError(SamadError):
    """سرور پاسخ داده ولی type برابر SUCCESS نیست (خطای منطقی).

    متن str(exc) همان messageFa سرور است (در نبود آن، message).
    """

    def __init__(
        self,
        message_fa: str | None,
        *,
        type_: str | None = None,
        code: int | None = None,
        message: str | None = None,
        status_code: int | None = None,
        raw: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message_fa or message or "خطای نامشخص از سرور سماد")
        self.message_fa = message_fa
        self.type = type_
        self.code = code
        self.message = message
        self.status_code = status_code
        self.raw = raw or {}

    @classmethod
    def from_response(cls, data: dict[str, Any], status_code: int | None = None) -> "SamadLogicalError":
        return cls(
            data.get("messageFa"),
            type_=data.get("type"),
            code=data.get("code"),
            message=data.get("message"),
            status_code=status_code,
            raw=data,
        )


# ---- خطاهای پیش‌بررسی (قبل از ارسال درخواست رزرو/لغو) ----
class ProgramNotFoundError(SamadError):
    def __init__(self, program_id: int, weeks: list[str]) -> None:
        super().__init__(f"برنامه‌ی {program_id} در هفته‌های {', '.join(weeks)} پیدا نشد")
        self.program_id = program_id


class ReserveNotFoundError(SamadError):
    def __init__(self, reserve_id: int, weeks: list[str]) -> None:
        super().__init__(f"رزرو {reserve_id} در هفته‌های {', '.join(weeks)} پیدا نشد")
        self.reserve_id = reserve_id


class ReserveRuleViolatedError(SamadError):
    """reserveRuleViolated برای این برنامه True است؛ رزرو ممکن نیست."""

    def __init__(self, program: Any) -> None:
        super().__init__(
            f"رزرو این غذا مجاز نیست (قانون رزرو نقض می‌شود): "
            f"{program.date} {program.meal_type_name} - {program.food_name}"
        )
        self.program = program


class CancelRuleViolatedError(SamadError):
    """cancelRuleViolated برای این برنامه True است؛ لغو ممکن نیست."""

    def __init__(self, reserve: Any, program: Any) -> None:
        super().__init__(
            f"لغو این رزرو مجاز نیست (قانون لغو نقض می‌شود): "
            f"{program.date} {program.meal_type_name} - {program.food_name}"
        )
        self.reserve = reserve
        self.program = program
