"""Readable labels for source names exported as null-like strings or NaN values."""

def station_label(row):
    for key in ('station_name', 'name', 'station_address', 'address', 'station_id'):
        value=row.get(key)
        if value is None:
            continue
        text=str(value).strip()
        if text and text.casefold() not in {'nan','none','null','nat','<na>'}:
            return text
    return 'Unknown station'
