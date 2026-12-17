"""Response factors and flow resistance.

The `calculate_rf_*` functions work on (time series of) heads, so the same
function is used for modeled and observed heads.
"""

import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import curve_fit
from scipy.signal import find_peaks

from ._units import _label
from .model import calculate_head_t


def calculate_flow_resistance(model_steady, inhom_name: str, layer: int = -1) -> float:
    """Calculate the flow resistance (W) for an inhomogeneity, see Technisch Rapport Waterspanningen bij Dijken (TRWD) page b4-5.

    Parameters
    ----------
    model_steady : timflow.steady Model
        The solved steady timflow model. Must be the steady model: the
        leakage factor (`aq.lab[0]`) is only a meaningful scalar per
        layer/eigenmode there, not on a transient model - see
        https://github.com/timflow-org/timflow/issues/187.
    inhom_name : str
        Name of the inhomogeneity (key in model_steady.aq.inhomdict).
    layer : int, optional
        Layer index for the transmissivity `kD`. Default is `-1` (deepest
        layer).

    Returns
    -------
    float
        The flow resistance (dutch: stromingsweerstand) W [T/L].
    """
    inhom = model_steady.aq.inhomdict[inhom_name]
    kD = inhom.T[layer]

    # This length may not be finite, but that is no problem for the tanh
    L = inhom.x2 - inhom.x1

    leakagefactor = inhom.lab[0]
    return (leakagefactor / kD) * np.tanh(L / leakagefactor)


def response_profile_trwd(x, leakage_length_riverside, leakage_length_landside):
    """Response factor along x of the exponential model of the TRWD.

    `r(x) = 1 / (1 + λ1 / λ3) · exp(-x / λ3)` in the hinterland (x >= 0), with
    λ1 the leakage length riverside and λ3 the leakage length landside. x = 0
    is the boundary between foreland and hinterland of the model (usually the
    crest of the levee); in the TRWD it is the inner toe. Model 4A of the
    *Technisch Rapport Waterspanningen bij Dijken* (TRWD, TAW 2004, appendix 4,
    p. b4-5 and b4-6) with W = λ/kD (long zones, equal kD) and a levee without
    width (L2 = 0): each half of the levee is part of the zone next to it.

    Parameters
    ----------
    x : array_like
        Distance from the boundary between foreland and hinterland (x = 0 of
        the model) [m].
    leakage_length_riverside, leakage_length_landside : float
        λ1 and λ3 [m].

    Returns
    -------
    numpy.ndarray
        Response factor [-].
    """
    x = np.asarray(x, dtype=float)
    return np.exp(-x / leakage_length_landside) / (1 + leakage_length_riverside / leakage_length_landside)


def _fit_points(df_rf, column, layer=None):
    """The piezometers used by `fit_leakage_lengths`: x >= 0 in `layer` (default the deepest)."""
    if layer is None:
        layer = int(df_rf["modellayer"].max())
    selected = df_rf[(df_rf["modellayer"] == layer) & (df_rf["x_crosssection"] >= 0)]
    return selected.dropna(subset=[column]).sort_values("x_crosssection"), layer


def fit_leakage_lengths(df_rf, column, layer=None, p0=(300.0, 1000.0)):
    """Fit the exponential model of the TRWD to the response factors at the piezometers.

    Gives the leakage lengths of an equivalent single-aquifer model with the
    same response at the piezometers in the hinterland, see
    `response_profile_trwd`. λ3 (landside) follows from how fast the response
    decreases from piezometer to piezometer; λ1 (riverside) only from the
    level of the response at x = 0 (`1 / (1 + λ1 / λ3)`), so it also
    contains the effect of the river bed and the foreland: it is not the
    leakage factor of the river zone. For the design hydrograph (MHW) the
    leakage lengths are *equivalent* ones that include the damping by storage.

    Parameters
    ----------
    df_rf : pandas.DataFrame
        Response factors per piezometer with columns 'x_crosssection',
        'modellayer' and `column`, e.g. from `calculate_rf_steady`,
        `calculate_rf_mhw` or `combine_rf`.
    column : str
        Column to fit, e.g. 'rf_steady_mod' or 'rf_mhw_mod'.
    layer : int, optional
        Model layer of the piezometers to use. Default is the deepest layer
        in `df_rf` (as for the flow resistances W1 and W3). Only piezometers
        at x >= 0 (the boundary between foreland and hinterland, and the
        hinterland) are used.
    p0 : tuple of float, optional
        Initial guess (λ1, λ3) [m]. Both are bounded to positive values.

    Returns
    -------
    pandas.Series
        'leakage_length_riverside_m', 'leakage_length_landside_m', 'r_squared'
        [-], 'n_points', 'layer' and 'column'.
    """
    points, layer = _fit_points(df_rf, column, layer)
    if len(points) < 2:
        raise ValueError(f"{len(points)} piezometers at x >= 0 in layer {layer}: at least two are needed for the fit")
    x = points["x_crosssection"].to_numpy(dtype=float)
    r = points[column].to_numpy(dtype=float)
    (lab1, lab3), _ = curve_fit(response_profile_trwd, x, r, p0=p0, bounds=(0, np.inf))
    residual = r - response_profile_trwd(x, lab1, lab3)
    total = np.sum((r - r.mean()) ** 2)
    r_squared = 1 - np.sum(residual**2) / total if total > 0 else np.nan
    return pd.Series({
        "leakage_length_riverside_m": lab1,
        "leakage_length_landside_m": lab3,
        "r_squared": r_squared,
        "n_points": len(x),
        "layer": layer,
        "column": column,
    })


def plot_leakage_lengths(df_rf, fits, profiles=None, xmax=None, figsize=(10, 4), units=None):
    """Plot the fits of `fit_leakage_lengths`: piezometers, fitted curve and (optionally) the model profile.

    Per fitted column one color: the response factors at the piezometers used
    in the fit (filled markers), the fitted exponential curve of the TRWD
    (dashed, from x = 0) with λ1 and λ3 in the legend, and the modeled
    response factor along x of the same layer (thin line), if given.

    Parameters
    ----------
    df_rf : pandas.DataFrame
        The response factors that were fitted (see `fit_leakage_lengths`).
    fits : dict
        Per label (e.g. "steady", "MHW") the result of `fit_leakage_lengths`.
    profiles : dict, optional
        Per label a profile along x from the `calculate_rf_*_x` functions.
    xmax : float, optional
        End of the fitted curve [m]. Default: the largest x of the profiles,
        or 1.5 times the farthest piezometer.
    figsize : tuple of float, optional
        Figure size. Default is (10, 4).
    units : dict, optional
        Units for the axis labels, see `DEFAULT_UNITS` (key 'x').

    Returns
    -------
    fig : matplotlib.figure.Figure
    ax : matplotlib.axes.Axes
    """
    fig, ax = plt.subplots(figsize=figsize, layout="constrained")
    for i, (label, fit) in enumerate(fits.items()):
        color = f"C{i}"
        points, layer = _fit_points(df_rf, fit["column"], int(fit["layer"]))
        profile = (profiles or {}).get(label)
        if profile is not None and layer in profile.columns:
            ax.plot(profile.index, profile[layer], color=color, lw=1, alpha=0.6, label=f"{label}: model (layer {layer})")
        end = xmax
        if end is None:
            end = profile.index.max() if profile is not None else 1.5 * points["x_crosssection"].max()
        x = np.linspace(0, end, 200)
        lab1, lab3 = fit["leakage_length_riverside_m"], fit["leakage_length_landside_m"]
        ax.plot(x, response_profile_trwd(x, lab1, lab3), "--", color=color,
                label=f"{label}: fit TRWD, λ1 = {lab1:.0f} m, λ3 = {lab3:.0f} m")
        ax.plot(points["x_crosssection"], points[fit["column"]], "o", color=color,
                label=f"{label}: piezometers in the fit ({len(points)})")
    ax.axvline(0, color="0.5", lw=0.8)
    ax.set_xlabel(_label("x", units, "x"))
    ax.set_ylabel("response factor [-]")
    ax.legend(loc=(0, 1), frameon=False, ncol=2, fontsize="x-small")
    ax.grid(True)
    return fig, ax


# -----------------------------------------------------------------------------
# Response factors
# -----------------------------------------------------------------------------
# The calculation of response factors is split from the model: the
# `calculate_rf_*` functions work on (time series of) heads, so the same
# function is used for modeled and observed heads. They all return a
# DataFrame indexed by observation location with columns 'x_crosssection'
# and 'modellayer' plus response factor columns named
# `rf_<method>_<mod|obs>` (e.g. 'rf_steady_mod', 'rf_tidal_obs'). Tables of
# different methods can be combined with `combine_rf` and plotted with
# `plot_rf_x`.


def _steady_farfield(model_steady, h_farfield):
    """Far-field reference head per layer of the steady model.

    Returns `h_farfield` for every layer. If `h_farfield` is None, the
    modeled head at x=1e6 is returned instead, with a warning: that equals the
    `hstar` of the hinterland only if the hinterland is on the positive x side,
    extends to infinity with a semi-confined top, and its leakage factors are
    much smaller than 1e6 m.
    """
    naq = model_steady.aq.naq
    if h_farfield is not None:
        return np.full(naq, float(h_farfield))
    warnings.warn(
        "No `h_farfield` given: the modeled head at x=1e6 is used as far-field reference. "
        "Pass the hstar of the hinterland (e.g. `h_farfield=hstar_polder`) instead.",
        UserWarning,
        stacklevel=3,
    )
    return np.atleast_1d(np.squeeze(model_steady.head(1e6, 0))).astype(float)


def calculate_rf_steady(model_steady, obslocs, h_river, h_obs=None, h_farfield=None):
    """Calculate steady-state response factors for all observation locations.

    The response factor is the modeled head relative to the far-field
    reference `h_farfield`, divided by the average river head relative to the
    far-field reference.

    Parameters
    ----------
    model_steady : timflow.steady.ModelXsection
        The solved steady timflow model.
    obslocs : pandas.DataFrame
        Observation locations; must have columns 'x_crosssection' and
        'modellayer'.
    h_river : float
        Average observed river head relative to the far field reference.
    h_obs : pandas.Series, optional
        Average observed heads relative to the far field reference, indexed
        by observation location (e.g. `obs_avg_farfieldref`). If given, an
        observed response factor `h_obs / h_river` is added as column
        'rf_steady_obs' (NaN for locations missing in `h_obs`).
    h_farfield : float, optional
        Far-field reference head of the steady model [m], i.e. the `hstar` of
        the hinterland (`hstar_polder` in notebook 52). Pass it explicitly; if
        not given, the modeled head at x=1e6 is used, with a warning (see
        `_steady_farfield`).

    Returns
    -------
    pandas.DataFrame
        Indexed by observation location with columns 'x_crosssection',
        'modellayer', 'rf_steady_mod' and, if `h_obs` is given,
        'rf_steady_obs'.
    """
    h_far = _steady_farfield(model_steady, h_farfield)
    records = []
    for obsloc, row in obslocs.iterrows():
        x = row["x_crosssection"]
        layer = int(row["modellayer"])
        h = model_steady.head(x, 0, layers=layer) - h_far[layer]
        record = {
            "obsloc": obsloc,
            "x_crosssection": x,
            "modellayer": layer,
            "rf_steady_mod": float(np.squeeze(h)) / h_river,
        }
        if h_obs is not None:
            record["rf_steady_obs"] = h_obs.get(obsloc, np.nan) / h_river
        records.append(record)
    return pd.DataFrame(records).set_index("obsloc")


def _find_peaks_in_series(series, min_peak_period):
    """Return times and values of the peaks in a series (NaN values dropped)."""
    s = series.dropna()
    if len(s) < 2:
        return np.array([]), np.array([])
    t = s.index.to_numpy()
    h = s.to_numpy()
    dt = np.median(np.diff(t))
    peaks, _ = find_peaks(h, distance=max(1, int(min_peak_period / dt)))
    return t[peaks], h[peaks]


def calculate_rf_peaks(h_t, h_river, min_peak_period=11 / 24, window=(-1 / 24, 6 / 24), low_peak=0.25):
    """Calculate a response factor and time lag for every tidal peak.

    The peaks of the river are detected with `scipy.signal.find_peaks`, with
    a minimum time between two peaks of `min_peak_period`. For each river
    peak, the peak of the piezometer is the maximum of its head within
    `window` around the river peak, which gives per tidal peak:

    - response factor: h_peak_piezo / h_peak_river
    - time lag: t_peak_piezo - t_peak_river

    Taking the maximum within a window (instead of the nearest peak found in
    the head series) gives every tide its own value. With an irregular tide
    (alternating high and low high waters), a damped head in a deeper aquifer
    may lose some of the peaks, and matching each river peak to the nearest
    remaining peak makes the result jump along x.

    Works the same for modeled and observed heads; use `summarize_rf_tidal`
    to get one value per location.

    Parameters
    ----------
    h_t : pandas.DataFrame
        Heads relative to their own average, with time [days] as index and
        one column per observation location (e.g. `obs_dh[...]`). For
        MultiIndex columns (e.g. `(layer, obsloc)` from `select_obslocs`)
        the last level is used as location name.
    h_river : pandas.Series
        River head relative to its average, with time [days] as index.
    min_peak_period : float, optional
        Minimum time between two river peaks [days]. Default is 11/24 (11 hours).
    window : (float, float), optional
        Time window [days] relative to each river peak in which the peak of the
        piezometer is searched. Default is from one hour before to six hours
        after the river peak (about half a tidal period: the head lags behind
        the river, but does not reach the next tide).
    low_peak : float, optional
        A warning is given if river peaks are lower than `low_peak` times the
        median river peak (both relative to the average river level). Such
        peaks occur with a trend in the period, and their response factors
        are meaningless (division by a value near zero, or a negative one).
        Default is 0.25.

    Returns
    -------
    pandas.DataFrame
        One row per location and river peak, with columns 'obsloc',
        't_peak_river', 't_peak_piezo', 'h_peak_river', 'h_peak_piezo',
        't_offset' [days] and 'response_factor' [-].
    """
    columns = ["obsloc", "t_peak_river", "t_peak_piezo", "h_peak_river",
               "h_peak_piezo", "t_offset", "response_factor"]
    t_river, h_peak_river = _find_peaks_in_series(h_river, min_peak_period)
    if len(h_peak_river) > 0:
        low = h_peak_river < low_peak * np.median(h_peak_river)
        if low.any():
            warnings.warn(
                f"{low.sum()} of {len(h_peak_river)} river peaks are lower than {low_peak} times the median "
                "river peak (relative to the average river level), probably by a trend in the period. "
                "Their response factors are unreliable; check the period with `check_trend`.",
                stacklevel=2,
            )

    records = []
    for col, series in h_t.items():
        obsloc = col[-1] if isinstance(col, tuple) else col
        s = series.dropna()
        if s.empty:
            continue
        t = s.index.to_numpy()
        h = s.to_numpy()
        for t_riv, h_riv in zip(t_river, h_peak_river):
            in_window = (t >= t_riv + window[0]) & (t <= t_riv + window[1])
            if not in_window.any():
                continue
            i = np.flatnonzero(in_window)[np.argmax(h[in_window])]
            records.append({
                "obsloc": obsloc,
                "t_peak_river": t_riv,
                "t_peak_piezo": t[i],
                "h_peak_river": h_riv,
                "h_peak_piezo": h[i],
                "t_offset": t[i] - t_riv,
                "response_factor": h[i] / h_riv if h_riv != 0 else np.nan,
            })
    return pd.DataFrame(records, columns=columns)


def summarize_rf_tidal(peaks, obslocs):
    """Summarize the tidal response per location as the median over all peaks.

    Parameters
    ----------
    peaks : dict
        Per kind (e.g. "mod", "obs") a table from `calculate_rf_peaks`.
    obslocs : pandas.DataFrame
        Observation locations; must have columns 'x_crosssection' and
        'modellayer'.

    Returns
    -------
    pandas.DataFrame
        Indexed by observation location with columns 'x_crosssection',
        'modellayer' and per kind `<kind>`: 'rf_tidal_<kind>' (median
        response factor [-]), 'lag_tidal_<kind>_hours' (median time lag
        [hours]) and 'n_peaks_<kind>' (number of river peaks). Locations
        without peaks get NaN.
    """
    df = obslocs[["x_crosssection", "modellayer"]].copy()
    df["modellayer"] = df["modellayer"].astype(int)
    for kind, table in peaks.items():
        grouped = table.groupby("obsloc")
        df[f"rf_tidal_{kind}"] = grouped["response_factor"].median()
        df[f"lag_tidal_{kind}_hours"] = grouped["t_offset"].median() * 24
        df[f"n_peaks_{kind}"] = grouped.size()
    df.index.name = "obsloc"
    return df


def calculate_rf_mhw(h_t, h_river, obslocs, kind="mod"):
    """Calculate response factors for the design hydrograph (MHW) of a storm event.

    MHW stands for the design situation: the design hydrograph (*waterstandsverloop*)
    with the design high water level (*maatgevende hoogwaterstand*) as its peak.
    Per location, the response factor is the peak of the head divided by the
    peak of the river level, both relative to the average river level:
    `max(h(t)) / max(h_river(t))`. The peak of the head comes later than the
    peak of the river level; the time of the peak of the head is returned too.

    Parameters
    ----------
    h_t : pandas.DataFrame
        Heads relative to the average river level (the transient part of the
        model), with time [days] as index and MultiIndex columns
        `(layer, obsloc)`, e.g. from `select_obslocs`.
    h_river : pandas.Series
        River head relative to the average river level, with time [days] as
        index.
    obslocs : pandas.DataFrame
        Observation locations; must have columns 'x_crosssection' and
        'modellayer'.
    kind : str, optional
        Suffix of the result columns: "mod" (default) for modeled or "obs"
        for observed response factors.

    Returns
    -------
    pandas.DataFrame
        Indexed by observation location with columns 'x_crosssection',
        'modellayer', 'rf_mhw_<kind>' and 't_mhw_<kind>' (time of the peak of
        the head [days]).
    """
    h_river_max = h_river.max()

    records = []
    for (layer, obsloc), h in h_t.items():
        t_max = h.idxmax()
        records.append({
            "obsloc": obsloc,
            "x_crosssection": obslocs.loc[obsloc, "x_crosssection"],
            "modellayer": layer,
            f"rf_mhw_{kind}": h[t_max] / h_river_max,
            f"t_mhw_{kind}": t_max,
        })
    return pd.DataFrame(records).set_index("obsloc")


def _rf_profile(values, x):
    """Response factor profile as DataFrame: index x, one column per layer."""
    df = pd.DataFrame(np.asarray(values).T, index=pd.Index(x, name="x [m]"))
    df.columns.name = "layer"
    return df


def calculate_rf_steady_x(model_steady, x, h_river, h_farfield=None):
    """Calculate the modeled steady-state response factor along x, for all layers.

    Same definition as `calculate_rf_steady`, but continuous along x.

    Parameters
    ----------
    model_steady : timflow.steady.ModelXsection
        The solved steady timflow model.
    x : array_like
        x-coordinates [m].
    h_river : float
        Average observed river head relative to the far field reference.
    h_farfield : float, optional
        Far-field reference head of the steady model [m], i.e. the `hstar` of
        the hinterland (`hstar_polder` in notebook 52). Pass it explicitly; if
        not given, the modeled head at x=1e6 is used, with a warning.

    Returns
    -------
    pandas.DataFrame
        Index x [m], one column per layer.
    """
    x = np.asarray(x, dtype=float)
    h_far = _steady_farfield(model_steady, h_farfield)
    h = model_steady.headalongline(x, np.zeros_like(x)) - h_far[:, np.newaxis]
    return _rf_profile(h / h_river, x)


def calculate_rf_tidal_x(model_transient, x, t, h_river, min_peak_period=11 / 24):
    """Calculate the modeled tidal response factor along x, for all layers.

    Same definition as `calculate_rf_peaks` + `summarize_rf_tidal` (median
    over all tidal peaks), but continuous along x. The transient model must
    be forced with the tidal boundary condition.

    Parameters
    ----------
    model_transient : timflow.transient.ModelXsection
        Solved transient model (transient part only).
    x : array_like
        x-coordinates [m].
    t : array_like
        Times [days], the same as the index of `h_river`.
    h_river : pandas.Series
        River head relative to its average, with time [days] as index.
    min_peak_period : float, optional
        Minimum time between two peaks [days]. Default is 11/24 (11 hours).

    Returns
    -------
    pandas.DataFrame
        Index x [m], one column per layer.
    """
    x = np.asarray(x, dtype=float)
    h_t = calculate_head_t(model_transient, x, t)
    columns = {}
    for layer in sorted(h_t.columns.get_level_values("layer").unique()):
        peaks = calculate_rf_peaks(h_t[layer], h_river, min_peak_period)
        columns[layer] = peaks.groupby("obsloc")["response_factor"].median()
    df = pd.DataFrame(columns).reindex(x)
    df.index.name = "x [m]"
    df.columns.name = "layer"
    return df


def calculate_rf_mhw_x(model_transient, x, h_river):
    """Calculate the modeled response factor for the design hydrograph (MHW) along x, for all layers.

    Same definition as `calculate_rf_mhw` (peak of the head divided by the
    peak of the river level), but continuous along x. The transient model must
    be forced with the storm boundary condition.

    Parameters
    ----------
    model_transient : timflow.transient.ModelXsection
        Solved transient model (transient part only).
    x : array_like
        x-coordinates [m].
    h_river : pandas.Series
        River head relative to the average river level, with time [days] as
        index.

    Returns
    -------
    pandas.DataFrame
        Index x [m], one column per layer.
    """
    x = np.asarray(x, dtype=float)
    h_t = calculate_head_t(model_transient, x, h_river.index.to_numpy())
    df = (h_t.max() / h_river.max()).unstack("layer").reindex(x)
    df.index.name = "x [m]"
    return df


def combine_rf_profiles(profiles):
    """Combine response factor profiles along x of several methods into one table.

    Parameters
    ----------
    profiles : dict
        Per column name (e.g. 'rf_steady_mod') a profile from `calculate_rf_steady_x`,
        `calculate_rf_tidal_x` or `calculate_rf_mhw_x` (index x, one column per layer).

    Returns
    -------
    pandas.DataFrame
        Columns 'layer', 'x [m]' and one column per method, in the order of `profiles`;
        one row per layer and x, sorted by layer and x.
    """
    df = pd.concat({name: profile.stack() for name, profile in profiles.items()}, axis=1)
    df.index = df.index.set_names(["x [m]", "layer"])
    df = df.reorder_levels(["layer", "x [m]"]).sort_index()
    return df.reset_index()


def combine_rf(obslocs, *tables):
    """Combine response factor tables of several methods into one table.

    Parameters
    ----------
    obslocs : pandas.DataFrame
        Observation locations; must have columns 'x_crosssection' and
        'modellayer'. Defines the rows of the result.
    *tables : pandas.DataFrame
        Tables from the `calculate_rf_*` / `summarize_rf_tidal` functions.

    Returns
    -------
    pandas.DataFrame
        Indexed by observation location, sorted by 'x_crosssection' and
        'modellayer', with all columns of `tables` except the repeated
        location columns.
    """
    base = obslocs[["x_crosssection", "modellayer"]].copy()
    base["modellayer"] = base["modellayer"].astype(int)
    rest = [t.drop(columns=["x_crosssection", "modellayer"], errors="ignore") for t in tables]
    df = pd.concat([base, *rest], axis=1)
    df.index.name = "obsloc"
    return df.sort_values(["x_crosssection", "modellayer"])


def _split_rf_column(colname):
    """Split 'rf_<method>_<kind>' into (method, kind); kind defaults to 'mod'."""
    name = colname.removeprefix("rf_")
    method, _, kind = name.rpartition("_")
    if kind not in ("mod", "obs"):
        return name, "mod"
    return method, kind


def plot_rf_x(df_rf, columns=None, profiles=None, figsize=None, units=None):
    """Plot response factors against x, with one subplot per model layer.

    Each method gets its own color. Modeled values are drawn as a
    continuous line if a profile is given (with markers at the observation
    locations), otherwise as filled markers connected by a line. Observed
    values are drawn as open markers.

    Parameters
    ----------
    df_rf : pandas.DataFrame
        Response factors with columns 'x_crosssection', 'modellayer' and
        `rf_<method>_<mod|obs>` columns, e.g. from `combine_rf`.
    columns : list of str, optional
        Response factor columns to plot. Default: all columns starting
        with 'rf_'.
    profiles : dict, optional
        Per response factor column a profile along x from the
        `calculate_rf_*_x` functions (index x, one column per layer), e.g.
        `{"rf_steady_mod": calculate_rf_steady_x(...)}`.
    figsize : tuple of float, optional
        Figure size. Default is `(10, 3 * nlayers)`.
    units : dict, optional
        Units for the axis labels, see `DEFAULT_UNITS` (key 'x').

    Returns
    -------
    fig : matplotlib.figure.Figure
    axes : numpy.ndarray of matplotlib.axes.Axes
        One axes per layer.
    """
    columns = columns or [c for c in df_rf.columns if c.startswith("rf_")]
    layers = sorted(df_rf["modellayer"].dropna().astype(int).unique())
    methods = list(dict.fromkeys(_split_rf_column(c)[0] for c in columns))
    colors = {method: f"C{i}" for i, method in enumerate(methods)}

    figsize = figsize or (10, 3 * len(layers))
    fig, axes = plt.subplots(
        len(layers), 1, figsize=figsize, sharex=True, sharey=True, layout="constrained"
    )
    axes = np.atleast_1d(axes)

    for ax, layer in zip(axes, layers):
        selected = df_rf[df_rf["modellayer"] == layer].sort_values("x_crosssection")
        for col in columns:
            data = selected[["x_crosssection", col]].dropna()
            method, kind = _split_rf_column(col)
            profile = (profiles or {}).get(col)
            if profile is not None and layer in profile.columns:
                ax.plot(profile.index, profile[layer], color=colors[method], label=col)
                ax.plot(data["x_crosssection"], data[col], "o", color=colors[method])
                continue
            if data.empty:
                continue
            if kind == "obs":
                style = {"marker": "s", "linestyle": "none", "markerfacecolor": "none"}
            else:
                style = {"marker": "o", "linestyle": "-"}
            ax.plot(data["x_crosssection"], data[col], color=colors[method], label=col, **style)

        ax.legend(loc=(0, 1), frameon=False, ncol=3, fontsize="x-small")
        ax.set_ylabel("response factor [-]")
        ax.set_title(f"layer {layer}", loc="right")
        ax.grid(True)
    axes[-1].set_xlabel(_label("x", units, "x"))
    return fig, axes


def plot_rf_peaks(obsloc, h_river, series, peaks, title=None, figsize=(10, 8), units=None):
    """Plot the tidal response per peak for one observation location.

    Upper graph: river and piezometer heads with the matched peaks.
    Lower graph: response factor (left axis) and time lag in hours (right
    axis) per river peak, with the median response factor as dotted line.

    Parameters
    ----------
    obsloc : str
        Name of the observation location.
    h_river : pandas.Series
        River head relative to its average, with time [days] as index.
    series : dict
        Per kind (e.g. "mod", "obs") the head series of this location, with
        time [days] as index. A value of None is skipped.
    peaks : dict
        Per kind a table from `calculate_rf_peaks` (all locations).
    title : str, optional
        Title of the upper graph. Default is `obsloc`.
    figsize : tuple of float, optional
        Figure size. Default is `(10, 8)`.
    units : dict, optional
        Units for the axis labels, see `DEFAULT_UNITS` (keys 'head_rel' and
        'time').

    Returns
    -------
    fig : matplotlib.figure.Figure
    axes : numpy.ndarray of matplotlib.axes.Axes
        `[upper, lower]`; the lower axes has a twin axes for the time lag.
    """
    fig, axes = plt.subplots(2, 1, figsize=figsize, sharex=True, layout="constrained")
    ax_h, ax_rf = axes
    ax_lag = ax_rf.twinx()

    # Drop NaN values (series with different time steps), otherwise no line is drawn
    h_river = h_river.dropna()
    ax_h.plot(h_river.index, h_river.values, label="river", color="C0")
    river_marked = False
    for i, (kind, s) in enumerate(series.items()):
        color = f"C{i + 1}"
        table = peaks.get(kind)
        loc_peaks = table[table["obsloc"] == obsloc] if table is not None else pd.DataFrame()
        if s is None:
            continue
        s = s.dropna()
        ax_h.plot(s.index, s.values, label=kind, color=color)
        if loc_peaks.empty:
            continue
        if not river_marked:
            ax_h.plot(loc_peaks["t_peak_river"], loc_peaks["h_peak_river"], "x", ms=5, color="C0")
            river_marked = True
        ax_h.plot(loc_peaks["t_peak_piezo"], loc_peaks["h_peak_piezo"], "x", ms=5, color=color)

        rf_median = loc_peaks["response_factor"].median()
        ax_rf.plot(loc_peaks["t_peak_river"], loc_peaks["response_factor"], ".-", color=color,
                   label=f"RF {kind}")
        ax_rf.axhline(rf_median, linestyle=":", color=color, label=f"median {kind} ({rf_median:.3f})")
        ax_lag.plot(loc_peaks["t_peak_river"], loc_peaks["t_offset"] * 24, "x--", color=color,
                    alpha=0.5, label=f"lag {kind}")

    ax_h.legend(loc=(0, 1), frameon=False, ncol=3, fontsize="x-small")
    ax_h.set_ylabel(_label("head", units, "head_rel"))
    ax_h.set_title(title or obsloc, loc="right")
    ax_h.grid(True)

    lines1, labels1 = ax_rf.get_legend_handles_labels()
    lines2, labels2 = ax_lag.get_legend_handles_labels()
    ax_rf.legend(lines1 + lines2, labels1 + labels2, loc=(0, 1), frameon=False, ncol=3,
                 fontsize="x-small")
    ax_rf.set_ylabel("response factor [-]")
    ax_lag.set_ylabel("time lag [hours]")
    ax_rf.set_xlabel(_label("time of river peak", units, "time"))
    ax_rf.grid(True)
    return fig, axes
