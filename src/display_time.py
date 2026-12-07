"""NSW display conversion only; event payloads and database timestamps stay UTC."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

NSW = ZoneInfo('Australia/Sydney')


def nsw_time(value):
    """Accept UTC API strings (including naive SQL strings) or aware datetimes."""
    instant = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)
    return instant.astimezone(NSW)


def format_nsw(value):
    return nsw_time(value).strftime('%Y-%m-%d %H:%M:%S %Z') if value else 'No event received'
