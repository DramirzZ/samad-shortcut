"""مدل‌های داده بر اساس ساختار واقعی پاسخ سماد."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator

from .errors import SamadResponseError


def flatten(node: Any) -> Iterator[dict]:
    """لیست‌های تو در تو را به دنباله‌ای از dictها تبدیل می‌کند."""
    if isinstance(node, dict):
        yield node
    elif isinstance(node, list):
        for child in node:
            yield from flatten(child)


def _req(d: dict, key: str) -> Any:
    try:
        return d[key]
    except KeyError:
        raise SamadResponseError(f"فیلد {key} در پاسخ سماد نبود (فیلدهای موجود: {sorted(d)})") from None


@dataclass(frozen=True)
class Program:
    """یک آیتم از payload.selfWeekPrograms."""

    program_id: int
    date: str
    self_id: int | None
    meal_type_id: int
    meal_type_name: str
    food_type_id: int
    food_type_title: str
    food_id: int | None
    food_name: str
    price: int | None
    reserve_rule_violated: bool
    cancel_rule_violated: bool
    hide_in_panel: bool
    raw: dict = field(repr=False, compare=False)

    @classmethod
    def from_api(cls, d: dict) -> "Program":
        return cls(
            program_id=int(_req(d, "programId")),
            date=str(_req(d, "date"))[:10],
            self_id=d.get("selfId"),
            meal_type_id=int(_req(d, "mealTypeId")),
            meal_type_name=str(d.get("mealTypeName") or ""),
            food_type_id=int(_req(d, "foodTypeId")),
            food_type_title=str(d.get("foodTypeTitle") or ""),
            food_id=d.get("foodId"),
            food_name=str(d.get("foodName") or ""),
            price=d.get("price"),
            # محافظه‌کارانه: اگر فیلد نبود، «نقض‌شده» فرض می‌شود تا رزرو/لغوِ ناخواسته رخ ندهد
            reserve_rule_violated=d.get("reserveRuleViolated") is not False,
            cancel_rule_violated=d.get("cancelRuleViolated") is not False,
            hide_in_panel=d.get("hideInPanel") is True,
            raw=d,
        )

    @property
    def reservable(self) -> bool:
        """شرط «رزرو باز است» (همان شرط ربات مانیتورینگ)."""
        return not self.reserve_rule_violated and not self.hide_in_panel


@dataclass(frozen=True)
class Reserve:
    """یک آیتم از payload.userWeekReserves؛ id همان reserve_id برای DELETE است."""

    reserve_id: int
    program_id: int
    program_date: str
    program_date_fa: str
    consumed: bool
    self_id: int | None
    meal_type_id: int | None
    food_type_id: int | None
    food_names: str
    selected_count: int
    selected: bool
    price: int | None
    raw: dict = field(repr=False, compare=False)

    @classmethod
    def from_api(cls, d: dict) -> "Reserve":
        return cls(
            reserve_id=int(_req(d, "id")),
            program_id=int(_req(d, "programId")),
            program_date=str(d.get("programDate") or "")[:10],
            program_date_fa=str(d.get("programDateStr") or ""),
            consumed=d.get("consumed") is True,
            self_id=d.get("selfId"),
            meal_type_id=d.get("mealTypeId"),
            food_type_id=d.get("foodTypeId"),
            food_names=str(d.get("foodNames") or ""),
            selected_count=int(d.get("selectedCount") or 0),
            selected=d.get("selected") is not False,
            price=d.get("price"),
            raw=d,
        )


@dataclass
class WeekOverview:
    """وضعیت یک هفته: برنامه‌ها + رزروهای کاربر."""

    week_start: str  # YYYY-MM-DD
    programs: list[Program]
    reserves: list[Reserve]

    @classmethod
    def from_response(cls, week_start: str, data: dict) -> "WeekOverview":
        payload = data.get("payload")
        if not isinstance(payload, dict) or "selfWeekPrograms" not in payload:
            raise SamadResponseError("کلید payload.selfWeekPrograms در پاسخ نبود؛ ساختار تغییر کرده؟")
        return cls(
            week_start=week_start,
            programs=[Program.from_api(i) for i in flatten(payload["selfWeekPrograms"])],
            reserves=[Reserve.from_api(i) for i in flatten(payload.get("userWeekReserves") or [])],
        )

    def program(self, program_id: int) -> Program | None:
        return next((p for p in self.programs if p.program_id == program_id), None)

    def reserve_by_id(self, reserve_id: int) -> Reserve | None:
        return next((r for r in self.reserves if r.reserve_id == reserve_id), None)

    def reserve_for_program(self, program_id: int) -> Reserve | None:
        return next((r for r in self.reserves if r.program_id == program_id and r.selected), None)

    def open_programs(self) -> list[Program]:
        return [p for p in self.programs if p.reservable]


@dataclass(frozen=True)
class ReserveResult:
    reserve_id: int  # payload.id جدید
    message_fa: str
    href: str | None
    raw: dict = field(repr=False, compare=False)


@dataclass(frozen=True)
class CancelResult:
    reserve_id: int
    message_fa: str
    raw: dict = field(repr=False, compare=False)
