"""Choose useful received activity until the viewer explicitly chooses a station."""
def preferred_station(stations,active,recent,current=None,manual=False):
    ids={s['station_id'] for s in stations}
    if manual and current in ids:return current
    for records in [active,recent]:
        activity=[s['station_id'] for s in records if s['station_id'] in ids]
        if activity:return current if current in activity else activity[0]
    received=[s['station_id'] for s in stations if s.get('received_event')]
    if current in received:return current
    return next(iter(received),stations[0]['station_id'] if stations else None)
