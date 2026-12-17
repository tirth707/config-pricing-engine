from datetime import datetime, date
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def round_money(amount: Decimal) -> Decimal:
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def format_inr(amount: Decimal) -> str:
    val = round_money(Decimal(amount))
    sign = "-" if val < 0 else ""
    val = abs(val)
    int_part, dec_part = f"{val:.2f}".split(".")
    if len(int_part) <= 3:
        grouped = int_part
    else:
        last_three = int_part[-3:]
        rest = int_part[:-3]
        chunks = []
        while len(rest) > 2:
            chunks.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            chunks.append(rest)
        grouped = ",".join(reversed(chunks)) + "," + last_three
    return f"{sign}₹{grouped}.{dec_part}"


def parse_indian_date(date_str: str) -> date:
    return datetime.strptime(date_str, "%d/%m/%Y").date()


def format_indian_date(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def today_ist() -> date:
    return datetime.now(IST).date()