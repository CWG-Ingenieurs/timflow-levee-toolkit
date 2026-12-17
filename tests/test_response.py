import numpy as np
import pandas as pd
import pytest

import timflow_levee_toolkit as tlt

TIDE = 12.42 / 24  # tidal period [days]


def tidal_series(amplitude=1.0, lag=0.0, days=5.0, dt=10 / 1440):
    t = np.arange(0, days, dt)
    return pd.Series(amplitude * np.sin(2 * np.pi * (t - lag) / TIDE), index=t)


def obslocs_table():
    return pd.DataFrame(
        {"x_crosssection": [50.0, 0.0, 0.0], "modellayer": [1, 1, 0]},
        index=pd.Index(["far", "toe_deep", "toe_shallow"], name="name"),
    )


def test_rf_peaks_amplitude_and_lag():
    lag = 6 * 10 / 1440  # one hour, a multiple of the time step
    river = tidal_series()
    heads = pd.DataFrame({"piezo": tidal_series(amplitude=0.4, lag=lag)})
    peaks = tlt.calculate_rf_peaks(heads, river)
    assert len(peaks) >= 9
    assert peaks["response_factor"].median() == pytest.approx(0.4, abs=1e-3)
    assert peaks["t_offset"].median() == pytest.approx(lag, abs=1e-9)


def test_rf_peaks_one_value_per_tide_with_irregular_tide():
    # Alternating high and low high waters; in the damped head the low high waters disappear as peaks
    t = np.arange(0, 5, 10 / 1440)
    w = 2 * np.pi / TIDE
    river = pd.Series(np.cos(w * t) + 0.8 * np.cos(w * t / 2), index=t)
    lag = 6 * 10 / 1440
    heads = pd.DataFrame({"deep": 0.1 * np.cos(w * (t - lag)) + 0.6 * np.cos(w * (t - lag) / 2)}, index=t)
    peaks = tlt.calculate_rf_peaks(heads, river)
    n_river = len(tlt.calculate_rf_peaks(pd.DataFrame({"r": river}), river))
    assert len(peaks) == n_river
    # Every tide has its own piezometer peak, within the window after the river peak
    assert peaks["t_peak_piezo"].nunique() == n_river
    assert peaks["t_offset"].between(-1 / 24, 6 / 24).all()


def test_summarize_rf_tidal_medians_per_location():
    obslocs = obslocs_table()
    peaks = pd.DataFrame({
        "obsloc": ["far", "far", "far", "toe_deep"],
        "response_factor": [0.1, 0.2, 0.9, 0.5],
        "t_offset": [1 / 24, 2 / 24, 3 / 24, 0.0],
    })
    df = tlt.summarize_rf_tidal({"mod": peaks}, obslocs)
    assert df.loc["far", "rf_tidal_mod"] == pytest.approx(0.2)
    assert df.loc["far", "lag_tidal_mod_hours"] == pytest.approx(2.0)
    assert df.loc["far", "n_peaks_mod"] == 3
    assert np.isnan(df.loc["toe_shallow", "rf_tidal_mod"])


def test_rf_mhw_is_peak_head_over_peak_river():
    obslocs = obslocs_table()
    t = np.linspace(0, 10, 101)
    h_river = pd.Series(np.interp(t, [0, 5, 10], [0.0, 2.0, 0.0]), index=t)
    # The head lags behind the river: after the river peak, h / h_river exceeds the peak ratio
    h = pd.DataFrame({(1, "far"): np.interp(t, [0, 6, 10], [0.0, 1.2, 0.6])}, index=t)
    h.columns = pd.MultiIndex.from_tuples(h.columns, names=["layer", "obsloc"])
    df = tlt.calculate_rf_mhw(h, h_river, obslocs)
    assert df.loc["far", "rf_mhw_mod"] == pytest.approx(0.6)
    assert df.loc["far", "t_mhw_mod"] == pytest.approx(6.0)
    assert df.loc["far", "x_crosssection"] == 50.0


def test_combine_rf_profiles_long_table():
    x = np.array([0.0, 50.0])
    steady = pd.DataFrame({0: [0.5, 0.1], 1: [0.9, 0.8]}, index=pd.Index(x, name="x [m]"))
    steady.columns.name = "layer"
    mhw = steady * 0.9
    df = tlt.combine_rf_profiles({"rf_steady_mod": steady, "rf_mhw_mod": mhw})
    assert list(df.columns) == ["layer", "x [m]", "rf_steady_mod", "rf_mhw_mod"]
    assert list(df["layer"]) == [0, 0, 1, 1]
    assert list(df["x [m]"]) == [0.0, 50.0, 0.0, 50.0]
    assert df.loc[(df["layer"] == 1) & (df["x [m]"] == 50.0), "rf_mhw_mod"].item() == pytest.approx(0.72)


def test_combine_rf_sorted_and_without_duplicate_columns():
    obslocs = obslocs_table()
    a = obslocs.assign(rf_steady_mod=[0.1, 0.9, 0.5])
    b = obslocs.assign(rf_tidal_mod=[0.05, 0.4, 0.2])
    df = tlt.combine_rf(obslocs, a, b)
    assert list(df.columns) == ["x_crosssection", "modellayer", "rf_steady_mod", "rf_tidal_mod"]
    assert list(df.index) == ["toe_shallow", "toe_deep", "far"]
    assert df.index.name == "obsloc"


def test_rf_peaks_warns_for_low_river_peaks():
    # A trend of 3 m over 5 days: relative to the average, the last river peaks lie below zero
    river = tidal_series() - 3.0 * (tidal_series().index.to_numpy() / 5.0 - 0.5)
    heads = pd.DataFrame({"piezo": 0.5 * river})
    with pytest.warns(UserWarning, match="river peaks are lower than"):
        tlt.calculate_rf_peaks(heads, river)


def test_rf_peaks_no_warning_for_a_regular_tide(recwarn):
    tlt.calculate_rf_peaks(pd.DataFrame({"piezo": tidal_series(amplitude=0.4)}), tidal_series())
    assert not [w for w in recwarn if "river peaks" in str(w.message)]


def test_fit_leakage_lengths_on_the_piezometers():
    x = [-5.0, 0.0, 40.0, 80.0, 180.0, 0.0]
    df_rf = pd.DataFrame({
        "x_crosssection": x,
        "modellayer": [1, 1, 1, 1, 1, 0],
        "rf_mhw_mod": tlt.response_profile_trwd(np.array(x), 150.0, 900.0),
    }, index=[f"pb{i}" for i in range(len(x))])
    df_rf.loc["pb0", "rf_mhw_mod"] = 2.0  # x < 0: not used
    df_rf.loc["pb5", "rf_mhw_mod"] = 0.1  # other layer: not used
    fit = tlt.fit_leakage_lengths(df_rf, "rf_mhw_mod")  # deepest layer
    assert fit["leakage_length_riverside_m"] == pytest.approx(150.0, rel=1e-6)
    assert fit["leakage_length_landside_m"] == pytest.approx(900.0, rel=1e-6)
    assert fit["r_squared"] == pytest.approx(1.0)
    assert (fit["n_points"], fit["layer"], fit["column"]) == (4, 1, "rf_mhw_mod")
    assert tlt.response_profile_trwd(0.0, 150.0, 900.0) == pytest.approx(1 / (1 + 150 / 900))
    fig, ax = tlt.plot_leakage_lengths(df_rf, {"MHW": fit})
    assert any("λ3 = 900 m" in t.get_text() for t in ax.get_legend().get_texts())
    with pytest.raises(ValueError, match="at least two"):
        tlt.fit_leakage_lengths(df_rf, "rf_mhw_mod", layer=0)


def steady_model(h_river=1.0, h_polder=-2.0):
    """Steady two-aquifer cross-section: river for x < 0, hinterland (polder) for x > 0."""
    import timflow as tf

    ml = tf.steady.ModelXsection(naq=2)
    z = [0, -2, -12, -15, -35]
    tf.steady.XsectionMaq(ml, x1=-np.inf, x2=0, kaq=[10, 20], z=z, c=[50, 500],
                          topboundary="semi", hstar=h_river)
    tf.steady.XsectionMaq(ml, x1=0, x2=np.inf, kaq=[10, 20], z=z, c=[500, 500],
                          topboundary="semi", hstar=h_polder)
    ml.solve(silent=True)
    return ml


def test_rf_steady_explicit_farfield():
    h_river, h_polder = 1.0, -2.0
    ml = steady_model(h_river, h_polder)
    obslocs = obslocs_table()
    df = tlt.calculate_rf_steady(ml, obslocs, h_river - h_polder, h_farfield=h_polder)
    for name, row in obslocs.iterrows():
        layer = int(row["modellayer"])
        h = float(np.squeeze(ml.head(row["x_crosssection"], 0, layers=layer)))
        assert df.loc[name, "rf_steady_mod"] == pytest.approx((h - h_polder) / (h_river - h_polder))
    assert ((df["rf_steady_mod"] > 0) & (df["rf_steady_mod"] < 1)).all()

    x = np.array([-100.0, 0.0, 50.0, 50000.0])
    profile = tlt.calculate_rf_steady_x(ml, x, h_river - h_polder, h_farfield=h_polder)
    assert profile.shape == (4, 2)
    assert profile.loc[50000.0].to_numpy() == pytest.approx(0.0, abs=1e-6)


def test_rf_steady_without_farfield_warns_and_uses_far_head():
    h_river, h_polder = 1.0, -2.0
    ml = steady_model(h_river, h_polder)
    obslocs = obslocs_table()
    explicit = tlt.calculate_rf_steady(ml, obslocs, h_river - h_polder, h_farfield=h_polder)
    with pytest.warns(UserWarning, match="h_farfield"):
        implicit = tlt.calculate_rf_steady(ml, obslocs, h_river - h_polder)
    pd.testing.assert_series_equal(implicit["rf_steady_mod"], explicit["rf_steady_mod"])
    with pytest.warns(UserWarning, match="h_farfield"):
        tlt.calculate_rf_steady_x(ml, [0.0], h_river - h_polder)
