import unittest
from src.station_popup import popup_html,energy_curve,connector_card


class StationPopupTests(unittest.TestCase):
    def test_popup_contains_station_history_current_state_and_actual_meter_curve(self):
        station=dict(station_id='a',station_name='A <script>',station_address='1 & 2 Road',
            operator_name='Network',connector_types='CCS',max_rating_kw=50,sa4_name='Area',
            price_per_kwh=.7,occupied=4,number_of_plugs=8,station_completed_sessions=3,
            station_completed_energy_kwh=42,station_revenue_aud=29.4)
        active=[dict(station_id='a',session_id='s',connector_id=1,vehicle_model='Tesla Model Y <script>'),
            dict(station_id='a',session_id='s2',connector_id=2,vehicle_model='BYD Atto 3'),
            dict(station_id='a',session_id='s4',connector_id=4,vehicle_model='Hyundai Ioniq 5'),
            dict(station_id='a',session_id='s7',connector_id=7,vehicle_model='Polestar 2'),
            dict(station_id='other',session_id='excluded',connector_id=99,vehicle_model='Other station car')]
        points=[dict(measured_at='2026-09-15T00:05:00+00:00',power_kw=21,energy_kwh=1,soc_pct=42),
            dict(measured_at='2026-09-15T00:10:00+00:00',power_kw=25,energy_kwh=2,soc_pct=44)]
        markup=popup_html(station,active,{s['session_id']:points for s in active})
        for value in ['Current state','occupied connectors 4/8','3 completed sessions','42.00 kWh','AUD 29.40','<svg','2 received meter points','Energy delivered (kWh)','event time (NSW)',
            'Connector 2','Connector 4','Connector 7','Tesla Model Y &lt;script&gt;','BYD Atto 3','Hyundai Ioniq 5','Polestar 2','25.0 kW','2.00 kWh','44.0%']:
            self.assertIn(value,markup)
        self.assertNotIn('<script>',markup)
        self.assertIn('A &lt;script&gt;',markup)
        self.assertNotIn('Other station car',markup)
        self.assertNotIn('<svg',popup_html(station,[],{'s':points}))

    def test_empty_and_single_meter_are_displayable_without_invented_points(self):
        self.assertIn('Waiting for the first received meter',energy_curve([]))
        markup=energy_curve([dict(measured_at='2026-09-15T00:05:00+00:00',energy_kwh=0,soc_pct=40)])
        self.assertIn('1 received meter points',markup)
        self.assertNotIn('nan',markup.lower())
        self.assertNotIn('inf',markup.lower())
        waiting=connector_card({'connector_id':2,'vehicle_model':'Hyundai Ioniq 5'},[])
        self.assertIn('Hyundai Ioniq 5',waiting)
        self.assertIn('Waiting for the first received meter reading',waiting)
        self.assertNotIn('0.0%',waiting)
        self.assertNotIn('<svg',waiting)

class ConnectorAxesTests(unittest.TestCase):
    def test_connector_curve_has_both_axes_units_and_nsw_date(self):
        markup=connector_card({'connector_id':1,'vehicle_model':'Test'},[
            dict(measured_at='2026-09-14T14:01:00Z',power_kw=30,energy_kwh=.5,soc_pct=40),
            dict(measured_at='2026-09-14T14:02:00Z',power_kw=30,energy_kwh=1,soc_pct=41)])
        for label in ['Energy delivered (kWh)','event time (NSW)','15 Sep 2026','00:01','00:02']:
            self.assertIn(label,markup)
        self.assertIn('rotate(-90',markup)
        self.assertNotIn('UTC',markup)
