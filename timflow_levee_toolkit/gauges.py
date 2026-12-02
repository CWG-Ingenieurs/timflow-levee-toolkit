"""River gauges of Rijkswaterstaat (Matroos): the names to use in the metadata, and a map.

The column `loc_river` of the transects metadata is the name of a Matroos location, e.g.
`dordrecht` or `werkendam buiten`. Matroos does not distinguish upper and lower case, but the
name is also the name of the series in the pastastore, so write it the same everywhere.
"""

import numpy as np
import pandas as pd

EXTENT_COLUMNS = ("xmin_extent", "xmax_extent", "ymin_extent", "ymax_extent")
XSEC_COLUMNS = ("x1_xsec", "y1_xsec", "x2_xsec", "y2_xsec")


def matroos_locations(unit="waterlevel", source="observed"):
    """All Matroos locations with a parameter and source, e.g. the gauges with observed water levels.

    Uses `hydropandas.io.matroos.select_parameters` (needs internet, a few seconds).

    Parameters
    ----------
    unit : str, optional
        Matroos parameter. Default 'waterlevel'.
    source : str, optional
        Matroos source. Default 'observed' (measurements).

    Returns
    -------
    geopandas.GeoDataFrame
        Indexed by the location name (as to be written in `loc_river`), sorted
        alphabetically (ignoring case), with columns 'x' and 'y' and the point
        geometry, in RD New (EPSG:28992).
    """
    from hydropandas.io import matroos

    gdf = matroos.select_parameters(units=unit, sources=source, astype="geodataframe")
    gdf = gdf[["geometry"]].copy()
    gdf["x"] = gdf.geometry.x
    gdf["y"] = gdf.geometry.y
    gdf.index.name = "name"
    return gdf[["x", "y", "geometry"]].sort_index(key=lambda names: names.str.lower())


def _transect_points(metadata):
    """Per transect a point for distances: the middle of the cross-section line, else of the extent."""
    points = {}
    for _, row in metadata.iterrows():
        if all(c in row.index and pd.notna(row[c]) for c in XSEC_COLUMNS):
            x1, y1, x2, y2 = (float(row[c]) for c in XSEC_COLUMNS)
        elif all(c in row.index and pd.notna(row[c]) for c in EXTENT_COLUMNS):
            x1, x2, y1, y2 = (float(row[c]) for c in EXTENT_COLUMNS)
        else:
            continue
        points[row["transect"]] = ((x1 + x2) / 2, (y1 + y2) / 2)
    return points


def nearest_river_gauges(gauges, metadata, n=5):
    """The river gauges nearest to each transect, to choose `loc_river`.

    The distance is measured from the middle of the cross-section line or, without it, from the
    middle of the extent. Transects without either are left out.

    Parameters
    ----------
    gauges : geopandas.GeoDataFrame
        From `matroos_locations`.
    metadata : pandas.DataFrame
        Transects metadata, e.g. `Project.metadata()`.
    n : int, optional
        Number of gauges per transect. Default 5.

    Returns
    -------
    pandas.DataFrame
        One row per transect and gauge, with columns 'transect', 'name',
        'distance_km' and 'in_metadata' (True for the current `loc_river` of the
        transect, compared without case), sorted by transect and distance.
    """
    current = metadata.set_index("transect")["loc_river"].astype(str).str.lower()
    rows = []
    for transect, (x, y) in _transect_points(metadata).items():
        distance = np.hypot(gauges["x"] - x, gauges["y"] - y).sort_values()
        for name, d in distance.head(n).items():
            rows.append({"transect": transect, "name": name, "distance_km": round(d / 1000, 1),
                         "in_metadata": name.lower() == current.get(transect)})
    return pd.DataFrame(rows, columns=["transect", "name", "distance_km", "in_metadata"])


def check_river_gauges(gauges, metadata):
    """Names in `loc_river` that are not a Matroos location (compared without case).

    Parameters
    ----------
    gauges : geopandas.GeoDataFrame
        From `matroos_locations`.
    metadata : pandas.DataFrame
        Transects metadata, e.g. `Project.metadata()`.

    Returns
    -------
    pandas.DataFrame
        Columns 'transect' and 'loc_river' of the transects whose gauge is not
        found; empty if all are found.
    """
    known = set(gauges.index.str.lower())
    used = metadata[["transect", "loc_river"]].dropna()
    return used[~used["loc_river"].astype(str).str.lower().isin(known)].reset_index(drop=True)


def explore_transects(metadata, gauges=None, crs=28992, n_nearest=10):
    """Interactive map of the transects (extent and cross-section line) and the river gauges.

    A web map (folium, with OpenStreetMap) in which you can zoom and pan; hover over a gauge to
    see its name. The river gauges in the metadata (`loc_river`) are red, the others grey. The map
    opens on the transects and their `n_nearest` nearest gauges.

    Parameters
    ----------
    metadata : pandas.DataFrame
        Transects metadata, e.g. `Project.metadata()`, with the optional columns of the extent
        and the cross-section line (transects without them are not drawn).
    gauges : geopandas.GeoDataFrame, optional
        From `matroos_locations`. Default: no gauges.
    crs : str or int, optional
        Coordinate reference system of the metadata. Default 28992 (RD New).
    n_nearest : int, optional
        The map opens on the transects and this number of gauges nearest to each. Default 10.

    Returns
    -------
    folium.Map
    """
    import folium
    import geopandas as gpd
    from shapely.geometry import LineString, box

    shapes = []
    for _, row in metadata.iterrows():
        if all(c in row.index and pd.notna(row[c]) for c in EXTENT_COLUMNS):
            xmin, xmax, ymin, ymax = (float(row[c]) for c in EXTENT_COLUMNS)
            shapes.append({"transect": row["transect"], "kind": "extent", "geometry": box(xmin, ymin, xmax, ymax)})
        if all(c in row.index and pd.notna(row[c]) for c in XSEC_COLUMNS):
            x1, y1, x2, y2 = (float(row[c]) for c in XSEC_COLUMNS)
            shapes.append({"transect": row["transect"], "kind": "cross-section",
                           "geometry": LineString([(x1, y1), (x2, y2)])})
    shapes = gpd.GeoDataFrame(shapes, columns=["transect", "kind", "geometry"], crs=crs).to_crs(4326)
    if gauges is not None and len(gauges) > 0:
        g = gpd.GeoDataFrame(gauges.reset_index()[["name", "geometry"]], crs=gauges.crs or crs).to_crs(4326)
    else:
        g = gpd.GeoDataFrame({"name": []}, geometry=[], crs=4326)
    if shapes.empty and g.empty:
        raise ValueError("Nothing to show: no extents, no cross-section lines and no gauges")

    m = folium.Map(tiles="OpenStreetMap", control_scale=True)
    transects = folium.FeatureGroup(name="transects (extent, cross-section)").add_to(m)
    for _, row in shapes.iterrows():
        folium.GeoJson(row.geometry.__geo_interface__, tooltip=f"{row['transect']}: {row['kind']}",
                       style_function=lambda _: {"color": "blue", "weight": 2, "fillOpacity": 0.1}).add_to(transects)

    used = set(metadata["loc_river"].dropna().astype(str).str.lower())
    is_used = g["name"].str.lower().isin(used)
    groups = {
        False: folium.FeatureGroup(name="river gauges (Matroos)").add_to(m),
        True: folium.FeatureGroup(name="river gauges in the metadata (loc_river)").add_to(m),
    }
    for (_, row), in_metadata in zip(g.iterrows(), is_used):
        color = "red" if in_metadata else "grey"
        folium.CircleMarker([row.geometry.y, row.geometry.x], radius=7 if in_metadata else 5, color=color,
                            fill=True, fill_opacity=0.8, tooltip=row["name"]).add_to(groups[bool(in_metadata)])

    # Open on the transects, the gauges in the metadata and the gauges nearest to the transects
    view = list(shapes.geometry) + list(g.geometry[is_used])
    if not g.empty and not shapes.empty:
        nearest = nearest_river_gauges(gauges, metadata, n=n_nearest)
        view += list(g.geometry[g["name"].isin(nearest["name"])])
    xmin, ymin, xmax, ymax = gpd.GeoSeries(view or list(g.geometry), crs=4326).total_bounds
    m.fit_bounds([[ymin, xmin], [ymax, xmax]])
    folium.LayerControl(collapsed=False).add_to(m)
    return m
