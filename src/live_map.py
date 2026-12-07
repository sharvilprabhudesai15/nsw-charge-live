"""Keep the Leaflet viewport independent of live station updates."""
from __future__ import annotations

import hashlib
import json

import folium
from branca.element import MacroElement, Template


def marker_colour(occupied, capacity):
    if occupied <= 0: return '#047857'
    return '#b91c1c' if occupied >= capacity else '#facc15'


class PruneReplacedLayers(MacroElement):
    """Discard removed groups retained by streamlit-folium during long replays."""
    _template = Template("""{% macro script(this, kwargs) %}
    if (window.feature_group) {
        window.feature_group = window.feature_group.filter(function (layer) {
            return map_div.hasLayer(layer);
        });
    }
    {% endmacro %}""")


def stable_map_ids(element, path):
    """Unchanged layers must produce unchanged component JavaScript."""
    element._id = hashlib.sha256(path.encode()).hexdigest()[:20]
    for index, child in enumerate(getattr(element, '_children', {}).values()):
        stable_map_ids(child, f'{path}/{index}')
    if hasattr(element, '_children'):
        element._children = {child.get_name(): child for child in element._children.values()}
    for name in ('html', 'script', 'header'):
        child = getattr(element, name, None)
        if hasattr(child, '_children'):
            stable_map_ids(child, f'{path}/{name}')


class ResizeMap(MacroElement):
    """Recalculate tiles when the dashboard column changes size, without panning."""
    _template = Template("""{% macro script(this, kwargs) %}
    (function (map) {
        var frame;
        var observer = new ResizeObserver(function () {
            cancelAnimationFrame(frame);
            frame = requestAnimationFrame(function () {
                map.invalidateSize({pan: false, animate: false});
            });
        });
        observer.observe(map.getContainer());
        map.on('unload', function () {
            observer.disconnect(); cancelAnimationFrame(frame);
        });
    })({{this._parent.get_name()}});
    {% endmacro %}""")


def base_map(center):
    """Always use the same initial view; browser zoom/pan never enter this script.

    streamlit-folium hashes the initial script to identify its iframe. Including
    returned browser coordinates here would destroy that iframe on every move.
    Animations are disabled to avoid overlapping tile transitions during updates.
    """
    result = folium.Map(location=[center['lat'], center['lng']], zoom_start=5,
                        tiles='OpenStreetMap', zoom_animation=False,
                        fade_animation=False, marker_zoom_animation=False)
    ResizeMap().add_to(result)
    stable_map_ids(result, 'map')
    return result


class ViewCommand(MacroElement):
    """Apply a button's navigation request once, even across marker replacements."""
    _template = Template("""{% macro script(this, kwargs) %}
    if (window.group04ViewCommand !== {{this.command_json|safe}}) {
        window.group04ViewCommand = {{this.command_json|safe}};
        map_div.setView({{this.center_json|safe}}, {{this.zoom}}, {animate: false});
    }
    {% endmacro %}""")

    def __init__(self, sequence, center, zoom):
        super().__init__()
        self.command_json = json.dumps(sequence)
        self.center_json = json.dumps([center['lat'], center['lng']])
        self.zoom = int(zoom)


class TrackPopup(MacroElement):
    """Restore updated popup contents without moving the user's map."""
    _template = Template("""{% macro script(this, kwargs) %}
    {{this._parent.get_name()}}.on('popupopen', function (event) {
        window.sessionStorage.setItem({{this.storage_json|safe}}, {{this.station_json|safe}});
        var close = event.popup.getElement().querySelector('.leaflet-popup-close-button');
        if (close) close.addEventListener('click', function () {
            window.sessionStorage.removeItem({{this.storage_json|safe}});
        }, {once: true});
    });
    if (window.sessionStorage.getItem({{this.storage_json|safe}}) === {{this.station_json|safe}}) {
        setTimeout(function () {
            var marker = {{this._parent.get_name()}};
            if (!map_div.getBounds().contains(marker.getLatLng())) return;
            var popup = marker.getPopup();
            var autoPan = popup.options.autoPan;
            popup.options.autoPan = false;
            marker.openPopup();
            popup.options.autoPan = autoPan;
        }, 0);
    }
    {% endmacro %}""")

    def __init__(self, station_id, run_id):
        super().__init__()
        self.station_json = json.dumps(station_id)
        self.storage_json = json.dumps('group04-open-popup-' + run_id)
