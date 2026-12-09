<div align="center">

# 🍽️ Samad Shortcut — Telegram Bot & Async Python Client

**ربات تلگرام و کلاینت ناهمگام (Async) پایتون برای مدیریت رزرو غذای سامانه سماد (قابل استفاده برای تمام دانشگاه‌ها)**

[![Python](https://img.shields.io/badge/Python-3.10+-0D0D10?style=for-the-badge&logo=python&logoColor=F43F5E)](https://python.org)
[![httpx](https://img.shields.io/badge/httpx-Async_Client-0D0D10?style=for-the-badge&logo=fastapi&logoColor=E11D48)](https://www.python-httpx.org/)
[![Telegram Bot](https://img.shields.io/badge/python--telegram--bot-v21+-0D0D10?style=for-the-badge&logo=telegram&logoColor=F43F5E)](https://python-telegram-bot.org/)

</div>

---

## ✨ ویژگی‌ها (Features)

- **سازگار با تمام دانشگاه‌های تحت سامانه سماد:** قابلیت تنظیم آدرس سرور دانشگاه (`base_url`) و شناسه سلف (`self_id`) برای استفاده در هر دانشگاهی که از سماد استفاده می‌کند.
- **کلاینت کاملاً Async بر پایه `httpx`:** ارتباط سریع، غیرمسدودکننده و دارای مکانیزم تلاش مجدد خودکار (`read_retries`) برای درخواست‌های خواندنی.
- **تایپینگ کامل و مدل‌های داده تمیز (`dataclasses`):** نگاشت دقیق پاسخ‌های REST API سماد به مدل‌های `Program`، `Reserve`، `WeekOverview`، `ReserveResult` و `CancelResult`.
- **بررسی قوانین پیش از ارسال درخواست:** جلوگیری محافظه‌کارانه از رزرو یا لغو غیرمجاز (`reserveRuleViolated`، `cancelRuleViolated`، `hideInPanel`).
- **تأیید دو مرحله‌ای در تلگرام:** تمام عملیات‌های رزرو (`/reserve`) و لغو (`/cancel`) قبل از اجرا با دکمه‌های شیشه‌ای **✅ بله / ❌ خیر** تأیید می‌شوند.
- **امنیت و محدودسازی دسترسی:** فقط چتِ تعریف‌شده در `TELEGRAM_CHAT_ID` مجاز به استفاده از ربات است (`owner_only` decorator).
- **مدیریت دقیق خطاها:** سلسله‌مراتب اختصاصی خطاها (`TokenExpiredError`، `SamadLogicalError`، `ReserveRuleViolatedError`، `CancelRuleViolatedError`، `SamadNetworkError` و...).
- **تقسیم خودکار پیام‌های طولانی:** جلوگیری از خطای محدودیت کاراکتر تلگرام در نمایش برنامه کامل هفته‌ها.

---

## 🤖 دستورهای ربات (Bot Commands)

| دستور | توضیح |
| :--- | :--- |
| `/profile` | نمایش اطلاعات پروفایل دانشجویی و میزان اعتبار حساب سماد |
| `/week` | نمایش برنامه غذایی و وضعیت رزروهای هفته جاری و آینده (قابل رزرو، رزرو شده، قفل‌شده یا غیرقابل رزرو) |
| `/reserve <program_id>` | نمایش جزئیات غذا و قیمت، و رزرو پس از تأیید «بله / خیر» |
| `/cancel <reserve_id>` | لغو رزرو موجود پس از تأیید «بله / خیر» |

---

## 📁 ساختار پروژه (Project Structure)

```text
samad-shortcut/
├── samad_client/
│   ├── __init__.py     # خروجی‌های عمومی پکیج
│   ├── client.py       # کلاینت Async سماد (SamadClient) و متدهای API
│   ├── models.py       # مدل‌های داده (Program, Reserve, WeekOverview, ...)
│   ├── errors.py       # خطاهای اختصاصی (TokenExpiredError, SamadLogicalError, ...)
│   └── weeks.py        # محاسبه تاریخ شروع هفته جاری و هفته‌های پیش‌فرض
├── bot.py              # نقطه ورود ربات تلگرام (python-telegram-bot v21+)
├── requirements.txt    # وابستگی‌های پروژه
├── .env.example        # نمونه فایل متغیرهای محیطی
└── .gitignore
```

---

## 🚀 نصب و راه‌اندازی (Installation & Setup)

### ۱. کلون کردن مخزن و ساخت محیط مجازی

```bash
git clone https://github.com/DramirzZ/samad-shortcut.git
cd samad-shortcut

python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

### ۲. تنظیم متغیرهای محیطی

یک کپی از فایل `.env.example` با نام `.env` بسازید و مقادیر خودتان را وارد کنید:

```env
SAMAD_TOKEN=put_your_samad_bearer_token_here
TELEGRAM_BOT_TOKEN=123456:ABC-your-bot-token
TELEGRAM_CHAT_ID=123456789
```

- **`SAMAD_TOKEN`:** توکن Bearer حساب سماد شما (از هدر `Authorization` در DevTools مرورگر هنگام ورود به سماد قابل استخراج است).
- **`TELEGRAM_BOT_TOKEN`:** توکن ربات دریافتی از [@BotFather](https://t.me/BotFather).
- **`TELEGRAM_CHAT_ID`:** شناسه عددی چت تلگرام شما (فقط این آیدی اجازه کار با ربات را خواهد داشت).

### ۳. اجرای ربات

```bash
python bot.py
```

---

## 🧩 استفاده مستقل از `samad_client` در کد پایتون

پکیج `samad_client` به صورت مستقل از تلگرام طراحی شده و می‌توانید آن را در اسکریپت‌ها، سرویس‌های مانیتورینگ یا وب‌اپلیکیشن‌های خود استفاده کنید:

```python
import asyncio
from samad_client import SamadClient

async def main():
    async with SamadClient.from_env() as client:
        overview = await client.get_week_overview("2026-12-12")
        for program in overview.programs:
            if program.reservable:
                print(program.date, program.meal_type_name, program.food_name, program.program_id)

asyncio.run(main())
```

---

## ⚠️ نکات امنیتی (Security Notes)

- هرگز فایل `.env` یا `SAMAD_TOKEN` خود را در مخزن عمومی کامیت نکنید (در `.gitignore` مسدود شده است).
- توکن سماد دارای تاریخ انقضا است؛ در صورت انقضا، ربات خطای `TokenExpiredError` را تشخیص داده و به شما اطلاع می‌دهد تا توکن را به‌روزرسانی کنید.
