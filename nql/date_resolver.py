import calendar
import datetime
import re
from typing import Optional, Tuple

_MONTHS = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}


def _quarter_bounds(year: int, quarter: int) -> Tuple[datetime.date, datetime.date]:
    start_month = (quarter - 1) * 3 + 1
    end_month = start_month + 2
    last_day = calendar.monthrange(year, end_month)[1]
    return datetime.date(year, start_month, 1), datetime.date(year, end_month, last_day)


def _subtract_months(d: datetime.date, months: int) -> datetime.date:
    total_months = d.year * 12 + (d.month - 1) - months
    year, month_zero = divmod(total_months, 12)
    month = month_zero + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return datetime.date(year, month, day)


class DateResolver:
    @staticmethod
    def resolve(question: str, today: Optional[datetime.date] = None) -> Optional[Tuple[str, str, str]]:
        """Extract date references and return (start_date, end_date, original_phrase).

        Dates are returned as YYYY-MM-DD strings (inclusive endpoints).
        """
        today = today or datetime.date.today()
        q = question.lower()

        # Exact date match: YYYY-MM-DD
        match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", q)
        if match:
            return match.group(1), match.group(1), match.group(1)

        # Explicit quarter + year: Q1 2025 .. Q4 2025
        qtr_match = re.search(r"\b(q([1-4])\s+((?:19|20)\d{2}))\b", q)
        if qtr_match:
            phrase, q_num, yr = qtr_match.group(1), int(qtr_match.group(2)), int(qtr_match.group(3))
            start, end = _quarter_bounds(yr, q_num)
            return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"), phrase

        # Explicit month + year: e.g. "January 2025" or "Jan 2025"
        month_names = "|".join(sorted(_MONTHS.keys(), key=len, reverse=True))
        mon_match = re.search(rf"\b(({month_names})\s+((?:19|20)\d{{2}}))\b", q)
        if mon_match:
            phrase, mon_str, yr = mon_match.group(1), mon_match.group(2), int(mon_match.group(3))
            month = _MONTHS[mon_str]
            last_day = calendar.monthrange(yr, month)[1]
            start = datetime.date(yr, month, 1)
            end = datetime.date(yr, month, last_day)
            return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"), phrase

        # Rolling windows: "last 7 days", "past 30 days", "last 3 months"
        days_match = re.search(r"\b((?:last|past)\s+(\d{1,4})\s+days?)\b", q)
        if days_match:
            n = int(days_match.group(2))
            if n >= 1:
                start = today - datetime.timedelta(days=n - 1)
                return start.strftime("%Y-%m-%d"), today.strftime("%Y-%m-%d"), days_match.group(1)

        months_match = re.search(r"\b((?:last|past)\s+(\d{1,3})\s+months?)\b", q)
        if months_match:
            n = int(months_match.group(2))
            if n >= 1:
                start = _subtract_months(today, n)
                return start.strftime("%Y-%m-%d"), today.strftime("%Y-%m-%d"), months_match.group(1)

        current_q = (today.month - 1) // 3 + 1
        this_q_start, this_q_end = _quarter_bounds(today.year, current_q)
        if current_q == 1:
            last_q_start, last_q_end = _quarter_bounds(today.year - 1, 4)
        else:
            last_q_start, last_q_end = _quarter_bounds(today.year, current_q - 1)

        this_month_end = datetime.date(today.year, today.month, calendar.monthrange(today.year, today.month)[1])
        last_month_end = today.replace(day=1) - datetime.timedelta(days=1)
        last_month_start = last_month_end.replace(day=1)

        ranges = {
            "today": (today, today),
            "yesterday": (today - datetime.timedelta(days=1), today - datetime.timedelta(days=1)),
            "this week": (
                today - datetime.timedelta(days=today.weekday()),
                today + datetime.timedelta(days=6 - today.weekday()),
            ),
            "last week": (
                today - datetime.timedelta(days=today.weekday() + 7),
                today - datetime.timedelta(days=today.weekday() + 1),
            ),
            "this month": (today.replace(day=1), this_month_end),
            "last month": (last_month_start, last_month_end),
            "this quarter": (this_q_start, this_q_end),
            "last quarter": (last_q_start, last_q_end),
            "this year": (today.replace(month=1, day=1), today.replace(month=12, day=31)),
            "last year": (
                today.replace(year=today.year - 1, month=1, day=1),
                today.replace(year=today.year - 1, month=12, day=31),
            ),
        }

        for phrase, (start, end) in ranges.items():
            if re.search(r"\b" + re.escape(phrase) + r"\b", q):
                return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"), phrase

        return None
