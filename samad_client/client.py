"""کلاینت async برای REST API سامانه تغذیه سماد (قابل استفاده برای تمام دانشگاه‌ها) بر پایه‌ی httpx."""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import date, datetime
from typing import Any, Iterator, Sequence

import httpx

from .errors import (
    CancelRuleViolatedError,
    ConfigError,
    ProgramNotFoundError,
    ReserveNotFoundError,
    ReserveRuleViolatedError,
    SamadHTTPError,
    SamadLogicalError,
    SamadNetworkError,
    SamadResponseError,
    TokenExpiredError,
)
from .models import CancelResult, Program, Reserve, ReserveResult, WeekOverview, flatten
from .weeks import default_week_starts

log = logging.getLogger("samad_client")

DEFAULT_BASE_URL = "https://stu.iust.ac.ir"
DEFAULT_TIMEOUT = 20.0
DEFAULT_SELF_ID = 29


def format_week_start(value: date | datetime | str) -> str:
    """تاریخ شروع هفته را به قالب 'YYYY-MM-DD 00:00:00' درمی‌آورد.

    هنگام ارسال، فاصله به '+' تبدیل می‌شود (weekStartDate=2026-12-12+00:00:00).
    """
    if isinstance(value, (date, datetime)):
        return f"{value:%Y-%m-%d} 00:00:00"
    text = str(value).strip().replace("+", " ")
    return f"{text} 00:00:00" if len(text) == 10 else text


def iter_program_items(data: dict) -> Iterator[dict]:
    """همه‌ی آیتم‌های خام payload.selfWeekPrograms را یکی‌یکی می‌دهد."""
    programs = (data.get("payload") or {}).get("selfWeekPrograms")
    if programs is None:
        raise SamadResponseError("کلید payload.selfWeekPrograms در پاسخ نبود؛ ساختار تغییر کرده؟")
    yield from flatten(programs)


def find_open_items(data: dict) -> list[dict]:
    """آیتم‌های خامِ قابل رزرو (برای ربات مانیتورینگ)."""
    return [i for i in iter_program_items(data) if Program.from_api(i).reservable]


class SamadClient:
    """استفاده:

        async with SamadClient.from_env() as client:
            overview = await client.get_week_overview("2026-12-12")
            result = await client.reserve_food(2068676)
    """

    def __init__(
        self,
        token: str,
        *,
        self_id: int = DEFAULT_SELF_ID,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        read_retries: int = 2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        token = (token or "").strip()
        if not token:
            raise ConfigError("توکن سماد خالی است (متغیر SAMAD_TOKEN را تنظیم کنید)")
        self.self_id = self_id
        self._read_retries = read_retries
        self._http = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout,
            transport=transport,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
                "Origin": "https://samad.app",
                "Referer": "https://samad.app/",
            },
        )

    @classmethod
    def from_env(cls, env_var: str = "SAMAD_TOKEN", **kwargs: Any) -> "SamadClient":
        try:  # اگر python-dotenv نصب باشد، .env هم خوانده می‌شود
            from dotenv import load_dotenv

            load_dotenv()
        except ImportError:
            pass
        token = os.getenv(env_var, "")
        if not token.strip():
            raise ConfigError(f"متغیر محیطی {env_var} تنظیم نشده است")
        return cls(token, **kwargs)

    # -------------------------------------------------- context manager
    async def __aenter__(self) -> "SamadClient":
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    # ------------------------------------------------------- low level
    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        retries: int = 0,
    ) -> dict[str, Any]:
        """فقط درخواست‌های خواندنی (retries>0) دوباره تلاش می‌شوند؛
        PUT/DELETE هرگز خودکار تکرار نمی‌شوند تا رزرو/لغو دوباره‌کاری نشود."""
        attempt = 0
        while True:
            try:
                resp = await self._http.request(method, path, json=json)
            except httpx.HTTPError as exc:  # timeout، DNS، TLS، قطع اتصال
                if attempt < retries:
                    await self._backoff(method, path, attempt, repr(exc))
                    attempt += 1
                    continue
                log.error("%s %s خطای شبکه: %r", method, path, exc)
                raise SamadNetworkError(f"{method} {path}: {exc!r}") from exc

            log.info("%s %s -> %s", method, path.split("?")[0], resp.status_code)

            if resp.status_code in (401, 403):
                raise TokenExpiredError(resp.status_code)
            if resp.status_code >= 500 and attempt < retries:
                await self._backoff(method, path, attempt, f"HTTP {resp.status_code}")
                attempt += 1
                continue
            if resp.status_code >= 400:
                log.error("%s %s -> %s | %s", method, path, resp.status_code, resp.text[:300])
                data = self._try_json(resp)
                if isinstance(data, dict) and data.get("type") and (data.get("messageFa") or data.get("message")):
                    raise SamadLogicalError.from_response(data, resp.status_code)
                raise SamadHTTPError(resp.status_code, method, path, resp.text)
            return self._parse(resp, method, path)

    @staticmethod
    async def _backoff(method: str, path: str, attempt: int, reason: str) -> None:
        delay = 1.5 * (attempt + 1)
        log.warning("%s %s ناموفق (%s)؛ تلاش مجدد پس از %.1f ثانیه", method, path.split("?")[0], reason, delay)
        await asyncio.sleep(delay)

    @staticmethod
    def _try_json(resp: httpx.Response) -> Any:
        try:
            return resp.json()
        except ValueError:
            return None

    @staticmethod
    def _parse(resp: httpx.Response, method: str, path: str) -> dict[str, Any]:
        if not resp.content:
            return {}
        data = SamadClient._try_json(resp)
        if data is None:
            raise SamadResponseError(f"{method} {path.split('?')[0]}: پاسخ JSON معتبر نبود")
        return data if isinstance(data, dict) else {"payload": data}

    @staticmethod
    def _ensure_success(data: dict[str, Any]) -> None:
        if data.get("type") != "SUCCESS":
            raise SamadLogicalError.from_response(data)

    # --------------------------------------------------------- خواندن
    async def get_profile(self) -> dict[str, Any]:
        """GET /rest/users/nurture-profiles — اطلاعات پروفایل و اعتبار."""
        return await self._request("GET", "/rest/users/nurture-profiles", retries=self._read_retries)

    async def get_weekly_programs(
        self, self_id: int, week_start_date: date | datetime | str
    ) -> dict[str, Any]:
        """GET /rest/reservations/programs/v2 — پاسخ خام برنامه‌ی هفتگی."""
        # query دستی ساخته می‌شود تا دقیقاً مثل مرورگر ('+' و ':' بدون کدگذاری) ارسال شود.
        week = format_week_start(week_start_date).replace(" ", "+")
        return await self._request(
            "GET",
            f"/rest/reservations/programs/v2?selfId={int(self_id)}&weekStartDate={week}",
            retries=self._read_retries,
        )

    async def get_week_overview(
        self, week_start_date: date | datetime | str, *, self_id: int | None = None
    ) -> WeekOverview:
        """برنامه‌ها (selfWeekPrograms) و رزروهای کاربر (userWeekReserves) یک هفته."""
        data = await self.get_weekly_programs(self_id or self.self_id, week_start_date)
        return WeekOverview.from_response(format_week_start(week_start_date)[:10], data)

    async def get_overviews(
        self,
        week_starts: Sequence[date | datetime | str] | None = None,
        *,
        self_id: int | None = None,
    ) -> list[WeekOverview]:
        """پیش‌فرض: هفته‌ی جاری و هفته‌ی آینده (به وقت تهران)."""
        starts = list(week_starts) if week_starts else default_week_starts()
        return list(await asyncio.gather(*(self.get_week_overview(s, self_id=self_id) for s in starts)))

    async def find_program(
        self,
        program_id: int,
        *,
        self_id: int | None = None,
        week_start_date: date | datetime | str | None = None,
    ) -> tuple[WeekOverview, Program]:
        overviews = await self.get_overviews(
            [week_start_date] if week_start_date else None, self_id=self_id
        )
        for ov in overviews:
            program = ov.program(program_id)
            if program:
                return ov, program
        raise ProgramNotFoundError(program_id, [o.week_start for o in overviews])

    async def find_reserve(
        self,
        reserve_id: int,
        *,
        self_id: int | None = None,
        week_start_date: date | datetime | str | None = None,
    ) -> tuple[WeekOverview, Reserve]:
        overviews = await self.get_overviews(
            [week_start_date] if week_start_date else None, self_id=self_id
        )
        for ov in overviews:
            reserve = ov.reserve_by_id(reserve_id)
            if reserve:
                return ov, reserve
        raise ReserveNotFoundError(reserve_id, [o.week_start for o in overviews])

    # ------------------------------------------------- رزرو و لغو
    async def reserve_food(
        self,
        program_id: int,
        *,
        self_id: int | None = None,
        week_start_date: date | datetime | str | None = None,
        selected_count: int = 1,
        free_food_selected: bool = False,
        check_rules: bool = True,
    ) -> ReserveResult:
        """PUT /rest/reserves/{program_id}/reserve.

        foodTypeId و mealTypeId از خود برنامه (selfWeekPrograms) خوانده می‌شود.
        اگر week_start_date ندهید، هفته‌ی جاری و آینده جستجو می‌شود.
        """
        _, program = await self.find_program(
            program_id, self_id=self_id, week_start_date=week_start_date
        )
        if check_rules and program.reserve_rule_violated:
            raise ReserveRuleViolatedError(program)

        body = {
            "foodTypeId": program.food_type_id,
            "mealTypeId": program.meal_type_id,
            "selectedCount": selected_count,
            "freeFoodSelected": free_food_selected,
            "selected": True,
        }
        log.info("رزرو: program_id=%s body=%s", program_id, body)
        data = await self._request("PUT", f"/rest/reserves/{program_id}/reserve", json=body)
        self._ensure_success(data)

        payload = data.get("payload")
        new_id = payload.get("id") if isinstance(payload, dict) else None
        if new_id is None:
            raise SamadResponseError("رزرو موفق بود ولی payload.id در پاسخ نبود")
        return ReserveResult(
            reserve_id=int(new_id),
            message_fa=data.get("messageFa") or "",
            href=payload.get("href"),
            raw=data,
        )

    async def cancel_reserve(
        self,
        reserve_id: int,
        *,
        self_id: int | None = None,
        week_start_date: date | datetime | str | None = None,
        check_rules: bool = True,
    ) -> CancelResult:
        """DELETE /rest/reserves/{reserve_id}.

        reserve_id همان فیلد id در payload.userWeekReserves است.
        """
        overview, reserve = await self.find_reserve(
            reserve_id, self_id=self_id, week_start_date=week_start_date
        )
        if check_rules:
            program = overview.program(reserve.program_id)
            if program is None:
                log.warning("برنامه‌ی %s برای رزرو %s در هفته پیدا نشد؛ cancelRuleViolated بررسی نشد",
                            reserve.program_id, reserve_id)
            elif program.cancel_rule_violated:
                raise CancelRuleViolatedError(reserve, program)

        log.info("لغو رزرو: reserve_id=%s", reserve_id)
        data = await self._request("DELETE", f"/rest/reserves/{reserve_id}")
        self._ensure_success(data)
        return CancelResult(reserve_id=reserve_id, message_fa=data.get("messageFa") or "", raw=data)
