from country_resolver import coord_to_float


def test_coord_to_float_accepts_decimal_comma():
    assert coord_to_float("35,25") == 35.25


def test_coord_to_float_accepts_decimal_dot():
    assert coord_to_float("35.25") == 35.25


def test_coord_to_float_rejects_bad_values():
    assert coord_to_float(None) is None
    assert coord_to_float("") is None
    assert coord_to_float("bad") is None

import pytest
from shapely.geometry import box
from country_resolver import CountryResolver
from country_resolver.settings import ResolverSettings


def synthetic_resolver(tolerance=1000):
    resolver = CountryResolver(ResolverSettings(
        country_boundary_files=(), country_lookup_tolerance_m=tolerance))
    resolver._country_shapes = [
        {"geom": box(10, 40, 11, 41), "iso2": "IT",
         "name": "Italy", "dataset": "test"}
    ]
    resolver._resolve_reverse_geocoder = lambda lat, lon: "IT"
    return resolver


def test_exact_and_near_and_far():
    resolver = synthetic_resolver()
    exact = resolver.resolve(40.5, 10.5)
    assert exact.boundary_status == "inside_polygon"
    assert exact.distance_to_country_m == 0
    near = resolver.resolve(40.5, 11.005)
    assert near.boundary_status == "within_tolerance"
    assert 400 < near.distance_to_country_m < 450
    far = resolver.resolve(40.5, 12)
    assert far.country_code == "IT"
    assert far.country_source == "reverse_geocoder"
    assert far.boundary_status == "outside_tolerance"
    assert far.distance_to_country_m > 80000
    assert far.nearest_polygon_country_code == "IT"


def test_invalid_and_no_reverse():
    resolver = synthetic_resolver()
    assert resolver.resolve(100, 0).boundary_status == "invalid_coordinates"
    resolver._resolve_reverse_geocoder = lambda lat, lon: ""
    far = resolver.resolve(40.5, 12)
    assert far.boundary_status == "outside_tolerance"
    assert far.country_code == ""


def test_metric_threshold_configurable():
    assert synthetic_resolver(100).resolve(40.5, 11.005).boundary_status == "outside_tolerance"
    assert synthetic_resolver(1000).resolve(40.5, 11.005).boundary_status == "within_tolerance"


def test_no_boundary_data():
    resolver = CountryResolver(ResolverSettings(country_boundary_files=()))
    with pytest.raises(ValueError, match="No usable"):
        resolver.load()


def test_high_latitude_uses_metres_not_degrees():
    resolver = synthetic_resolver(1000)
    resolver._country_shapes[0]["geom"] = box(10, 70, 11, 71)
    near = resolver.resolve(70.5, 11.02)
    assert near.boundary_status == "within_tolerance"
    assert 700 < near.distance_to_country_m < 800
    assert resolver.resolve(70.5, 11.04).boundary_status == "outside_tolerance"


def test_antimeridian_nearest_polygon():
    resolver = synthetic_resolver(1000)
    resolver._country_shapes[0]["geom"] = box(179.5, 40, 179.999, 41)
    near = resolver.resolve(40.5, -179.999)
    assert near.boundary_status == "within_tolerance"
    assert 100 < near.distance_to_country_m < 200


def test_single_and_batch_return_same_boundary_fields(monkeypatch):
    from service import app as api

    monkeypatch.setattr(api, "resolver", synthetic_resolver())
    single = api.resolve("40.5", "12")
    batch = api.resolve_batch(api.ResolveBatchRequest(points=[
        api.CoordinatePoint(id="test", lat=40.5, lon=12)
    ]))
    assert batch["results"][0] == {**single, "id": "test"}
    assert single["boundary_status"] == "outside_tolerance"


def test_reverse_suggestion_can_differ_from_nearest_polygon():
    resolver = synthetic_resolver()
    resolver._resolve_reverse_geocoder = lambda lat, lon: "LY"
    result = resolver.resolve(40.5, 12)
    assert result.country_code == "LY"
    assert result.nearest_polygon_country_code == "IT"
    assert result.boundary_status == "outside_tolerance"
