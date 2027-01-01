"""
Kenyan school calendar utilities.
Evaluates whether a given date is an active school day based on the school's
configured Term dates, weekends, and statutory Kenyan public holidays.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from app.modules.academics.models import Term

# Fixed statutory Kenyan national holidays (month, day) -> name
KENYA_PUBLIC_HOLIDAYS: dict[tuple[int, int], str] = {
    (1, 1): "New Year's Day",
    (5, 1): "Labour Day",
    (6, 1): "Madaraka Day",
    (10, 10): "Mazingira Day",
    (10, 20): "Mashujaa Day",
    (12, 12): "Jamhuri Day",
    (12, 25): "Christmas Day",
    (12, 26): "Boxing Day",
}


@dataclass(slots=True)
class SchoolCalendarStatus:
    target_date: date
    is_school_day: bool
    status_label: str
    in_term: Term | None
    next_term: Term | None


def get_kenya_holiday_name(d: date) -> str | None:
    return KENYA_PUBLIC_HOLIDAYS.get((d.month, d.day))


def evaluate_school_day(
    target_date: date,
    terms: list[Term],
    *,
    include_saturday: bool = False,
) -> SchoolCalendarStatus:
    """Determine if `target_date` falls on a valid school day within a configured term."""
    in_term = next(
        (t for t in terms if t.start_date <= target_date <= t.end_date),
        None,
    )
    upcoming = sorted(
        (t for t in terms if t.start_date > target_date),
        key=lambda t: t.start_date,
    )
    next_term = upcoming[0] if upcoming else None

    holiday = get_kenya_holiday_name(target_date)
    if holiday:
        return SchoolCalendarStatus(
            target_date=target_date,
            is_school_day=False,
            status_label=f"Public holiday ({holiday})",
            in_term=in_term,
            next_term=next_term,
        )

    if in_term is None:
        return SchoolCalendarStatus(
            target_date=target_date,
            is_school_day=False,
            status_label="School holiday",
            in_term=None,
            next_term=next_term,
        )

    weekday = target_date.isoweekday()  # 1=Mon .. 7=Sun
    if weekday == 7 or (weekday == 6 and not include_saturday):
        return SchoolCalendarStatus(
            target_date=target_date,
            is_school_day=False,
            status_label=f"Weekend · {in_term.name}",
            in_term=in_term,
            next_term=next_term,
        )

    return SchoolCalendarStatus(
        target_date=target_date,
        is_school_day=True,
        status_label=f"{in_term.name} · School day",
        in_term=in_term,
        next_term=next_term,
    )


def last_n_in_term_school_days(
    term: Term,
    *,
    anchor: date | None = None,
    count: int = 5,
) -> list[date]:
    """Return up to `count` recent valid school weekdays inside `term` (never holidays/weekends)."""
    cursor = min(anchor or date.today(), term.end_date)
    days: list[date] = []
    while cursor >= term.start_date and len(days) < count:
        if cursor.isoweekday() <= 5 and get_kenya_holiday_name(cursor) is None:
            days.append(cursor)
        cursor -= timedelta(days=1)
    return days
