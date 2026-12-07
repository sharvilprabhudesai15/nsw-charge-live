"""Date rollover and daylight saving must change display, never event instants."""
import unittest
from src.display_time import nsw_time, format_nsw
from src.station_popup import energy_curve


class DisplayTimeTests(unittest.TestCase):
    def test_selected_day_starts_at_midnight_nsw(self):
        self.assertEqual(format_nsw('2026-09-14T14:00:00Z'), '2026-09-15 00:00:00 AEST')

    def test_summer_uses_eleven_hours_and_keeps_instant(self):
        value='2026-12-14T13:00:00Z'
        result=nsw_time(value)
        self.assertEqual(format_nsw(value), '2026-12-15 00:00:00 AEDT')
        self.assertEqual(result.timestamp(), 1797253200)

    def test_naive_database_strings_are_utc(self):
        self.assertEqual(format_nsw('2026-09-14 14:00:00'), '2026-09-15 00:00:00 AEST')

    def test_popup_labels_use_local_day_and_time(self):
        markup=energy_curve([dict(measured_at='2026-09-14T14:05:00Z',energy_kwh=2,soc_pct=45)])
        self.assertIn('15 Sep 2026',markup)
        self.assertIn('00:05',markup)
        self.assertIn('event time (NSW)',markup)
