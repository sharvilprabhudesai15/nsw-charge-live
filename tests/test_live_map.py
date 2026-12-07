"""Exercise the actual streamlit-folium payload, including its iframe identity."""
import unittest
from unittest.mock import patch

import folium
from streamlit_folium import st_folium

from src.live_map import base_map, stable_map_ids, TrackPopup, ViewCommand


class LiveMapTests(unittest.TestCase):
    def payload(self, price=.7, command=None, run='a'):
        map_ = base_map({'lat': -32, 'lng': 149})
        group = folium.FeatureGroup()
        if command:
            ViewCommand(*command).add_to(group)
        marker = folium.Marker([-33, 151], popup=folium.Popup(f'Price {price}')).add_to(group)
        TrackPopup('station', run).add_to(marker)
        stable_map_ids(group, 'stations')
        with patch('streamlit_folium._component_func', return_value={}) as component:
            st_folium(map_, key='charger-map-'+run, feature_group_to_add=group,
                      returned_objects=['last_object_clicked'], use_container_width=True)
        return component.call_args.kwargs

    def test_live_prices_and_focus_commands_do_not_replace_map_iframe(self):
        initial = self.payload()
        for price, command in [(1.2, None), (1.2, (1, {'lat': -33, 'lng': 151}, 14)),
                               (.9, (2, {'lat': -32, 'lng': 149}, 5))]:
            updated = self.payload(price, command)
            self.assertEqual(initial['key'], updated['key'])
            self.assertEqual(initial['script'], updated['script'])
            self.assertNotEqual(initial['feature_group'], updated['feature_group'])
            self.assertIsNone(updated['center'])
            self.assertIsNone(updated['zoom'])
            self.assertEqual(updated['returned_objects'], ['last_object_clicked'])
        self.assertNotEqual(initial['key'], self.payload(run='b')['key'])

    def test_unchanged_refresh_is_identical_and_repeated_focus_is_a_new_command(self):
        command = (1, {'lat': -33, 'lng': 151}, 14)
        first = self.payload(command=command)
        self.assertEqual(first['feature_group'], self.payload(command=command)['feature_group'])
        repeated = self.payload(command=(2, command[1], command[2]))
        self.assertEqual(first['key'], repeated['key'])
        self.assertNotEqual(first['feature_group'], repeated['feature_group'])
        self.assertIn('window.group04ViewCommand !== 2', repeated['feature_group'])

    def test_popup_restore_does_not_auto_pan_and_column_resize_does_not_pan(self):
        payload = self.payload()
        self.assertIn('popup.options.autoPan = false', payload['feature_group'])
        self.assertIn('popup.options.autoPan = autoPan', payload['feature_group'])
        self.assertIn('getBounds().contains', payload['feature_group'])
        self.assertIn('invalidateSize({pan: false, animate: false})', payload['script'])
