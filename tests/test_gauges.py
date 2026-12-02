import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point

import timflow_levee_toolkit as tlt


@pytest.fixture
def gauges():
    # Like `matroos_locations`, without internet
    names = ["dordrecht", "Werkendam buiten", "far away"]
    xy = [(105000.0, 426000.0), (120000.0, 420000.0), (300000.0, 600000.0)]
    gdf = gpd.GeoDataFrame({"x": [p[0] for p in xy], "y": [p[1] for p in xy]},
                           geometry=[Point(p) for p in xy], index=pd.Index(names, name="name"), crs=28992)
    return gdf


@pytest.fixture
def metadata():
    return pd.DataFrame({
        "transect": ["A", "B", "C"],
        "loc_river": ["Dordrecht", "werkendam", None],
        "x1_xsec": [105600.0, None, None], "y1_xsec": [427400.0, None, None],
        "x2_xsec": [106000.0, None, None], "y2_xsec": [427200.0, None, None],
        "xmin_extent": [None, 119000.0, None], "xmax_extent": [None, 121000.0, None],
        "ymin_extent": [None, 419000.0, None], "ymax_extent": [None, 421000.0, None],
    })


def test_nearest_river_gauges(gauges, metadata):
    nearest = tlt.nearest_river_gauges(gauges, metadata, n=2)
    # C has no cross-section line and no extent: left out
    assert list(nearest["transect"]) == ["A", "A", "B", "B"]
    a = nearest[nearest["transect"] == "A"]
    assert list(a["name"]) == ["dordrecht", "Werkendam buiten"]
    assert a["in_metadata"].tolist() == [True, False]  # compared without case
    b = nearest[nearest["transect"] == "B"]
    assert b.iloc[0]["name"] == "Werkendam buiten" and b.iloc[0]["distance_km"] == 0.0
    assert not b["in_metadata"].any()  # 'werkendam' is not a Matroos name


def test_check_river_gauges(gauges, metadata):
    missing = tlt.check_river_gauges(gauges, metadata)
    assert missing.to_dict("records") == [{"transect": "B", "loc_river": "werkendam"}]


def test_explore_transects(gauges, metadata):
    folium = pytest.importorskip("folium")
    m = tlt.explore_transects(metadata, gauges)
    assert isinstance(m, folium.Map)
    html = m.get_root().render()
    assert "Werkendam buiten" in html and "A: cross-section" in html and "B: extent" in html
    with pytest.raises(ValueError):
        tlt.explore_transects(metadata.iloc[2:])
