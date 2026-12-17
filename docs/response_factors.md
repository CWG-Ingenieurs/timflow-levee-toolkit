# Response factors

A response factor tells which part of a change of the river level reaches the groundwater at a location
$x$ in an aquifer:

$$r(x) = \frac{\Delta h(x)}{\Delta h_R}$$

The term is used in several ways in practice. They differ in the *reference* of the changes $\Delta$
(the polder level, the average level, the low water before a peak), in what is compared (peak, amplitude
from low to high water, a fitted amplitude, a regression slope) and in how the values of several tides are
combined. Values from different definitions cannot be compared directly. This page gives the exact
definitions the toolkit uses.

The toolkit calculates three response factors, for three time scales of the river level: **steady**,
**tidal** and the **design hydrograph (MHW)**. They are calculated in notebook 52 (sections 4.2, 4.5
and 6.3.1) and combined in `responsefactors.xlsx` (one row per piezometer) and `responsefactors_x.xlsx`
(along $x$, all layers).

## Notation

| Symbol | Meaning |
|---|---|
| $x$ | position along the cross-section [m]; $x = 0$ is the boundary between foreland and hinterland (usually the crest of the levee), the river at $x < 0$, the hinterland at $x > 0$ |
| $i$ | model layer (aquifer) of a piezometer: column `modellayer` of the piezometer table |
| $h_R(t)$ | measured river level at the gauge `loc_river` of the transects metadata [m NAP] |
| $h_P(t)$ | measured far-field reference `farfield` of the transects metadata, e.g. the polder level [m NAP] |
| $h_j(t)$ | measured head of piezometer $j$ [m NAP] |
| $\overline{h}$ | average of a series over the model period (the period of notebook 51) |
| $\varphi_i(x)$ | head of the steady model in layer $i$ [m NAP] |
| $s_i(x, t)$ | head of the transient model in layer $i$: the change relative to the average situation [m] |

The steady and the transient model are separate (notebook 52): the steady model gives the average
situation, the transient model only the changes relative to it, starting at rest at $t = 0$.

## Steady response factor

For the long-term average river level, relative to the far-field reference.

**Modeled** (`rf_steady_mod`, `tlt.calculate_rf_steady` and `tlt.calculate_rf_steady_x`):

$$r_{\text{steady,mod}}(x, i) = \frac{\varphi_i(x) - \overline{h_P}}{\overline{h_R} - \overline{h_P}}$$

In the steady model the river and the foreland have the average river level $\overline{h_R}$ as top
boundary, and the hinterland the average far-field reference $\overline{h_P}$ (`hstar_polder` in
notebook 52). Pass this reference explicitly with `h_farfield=hstar_polder`. If it is not given, the
modeled head far in the hinterland, $\varphi_i(x = 10^6 \text{ m})$, is used instead, with a warning;
this only equals $\overline{h_P}$ if the hinterland lies on the positive $x$ side, extends to infinity
with a semi-confined top, and has leakage factors much smaller than $10^6$ m.

**Observed** (`rf_steady_obs`), with the average measured heads (`tlt.summarize_observations`):

$$r_{\text{steady,obs},j} = \frac{\overline{h_j} - \overline{h_P}}{\overline{h_R} - \overline{h_P}}$$

## Tidal response factor

For the tidal fluctuation of the river, with the peaks of each tide (`rf_tidal_mod`, `rf_tidal_obs`;
`tlt.calculate_rf_peaks`, `tlt.summarize_rf_tidal` and `tlt.calculate_rf_tidal_x`).

Each series is taken relative to its own average over the model period:

$$\Delta h_R(t) = h_R(t) - \overline{h_R} \qquad \Delta h_j(t) = h_j(t) - \overline{h_j}$$

For the model, $\Delta h_j(t) = s_i(x_j, t)$: the transient model with $\Delta h_R(t)$ (as averages per time
step) as top boundary of the river zone; the foreland is dry in the daily situation. The model starts at rest,
so the tides of the first day are somewhat too small; the median limits their effect.

1. **River peaks.** The peaks $t_k$ of $\Delta h_R(t)$ are its local maxima at least 11 hours apart
   (`scipy.signal.find_peaks`).
2. **Peak of the piezometer.** Per river peak, the maximum of the piezometer in a window from 1 hour before to
   6 hours after it:

   $$t'_{j,k} = \underset{t_k - 1\,\text{h} \,\le\, t \,\le\, t_k + 6\,\text{h}}{\arg\max}\; \Delta h_j(t)$$

3. **Response factor and time lag per tide:**

   $$r_{j,k} = \frac{\Delta h_j(t'_{j,k})}{\Delta h_R(t_k)} \qquad \tau_{j,k} = t'_{j,k} - t_k$$

4. **One value per piezometer:** the median over all tides $k$:

   $$r_{\text{tidal},j} = \operatorname{median}_k\, r_{j,k} \qquad \tau_{\text{tidal},j} = \operatorname{median}_k\, \tau_{j,k}$$

   (columns `rf_tidal_<mod|obs>` and `lag_tidal_<mod|obs>_hours`, and `n_peaks_<mod|obs>` for the number of tides).

So the tidal response factor compares the *high waters* relative to the average level. It is **not** the ratio
of the tidal ranges (high water minus low water) and not the ratio of amplitudes of a harmonic analysis; with an
asymmetric tide these give other values. A warning is given for river peaks below 0.25 times the median river
peak (e.g. by a trend in the period): their ratio is meaningless.

## Response factor for the design hydrograph (MHW)

For a storm event: the design hydrograph (*waterstandsverloop*) with the design high water level
(*maatgevende hoogwaterstand*, MHW) as its peak (`rf_mhw_mod`, `tlt.calculate_rf_mhw` and
`tlt.calculate_rf_mhw_x`). Only modeled: no storm event was measured.

The design hydrograph $h_{R,\text{storm}}(t)$ is taken relative to the average river level of the model period:

$$\Delta h_{R}(t) = h_{R,\text{storm}}(t) - \overline{h_R}$$

The transient model, now with $\Delta h_R(t)$ as top boundary of the river zone *and* of the foreland (the foreland
is flooded), gives $s_i(x, t)$. The response factor is the peak of the head divided by the peak of the river level:

$$r_{\text{mhw}}(x, i) = \frac{\max_t\, s_i(x, t)}{\max_t\, \Delta h_R(t)}$$

The peak of the head comes later than that of the river; its time is in column `t_mhw_mod` [days]. The head during
the storm in m NAP is the steady head plus the transient head, $\varphi_i(x) + s_i(x, t)$ (notebook 52, section 7).

## Leakage lengths of the exponential model (TRWD)

For comparison with the *Technisch Rapport Waterspanningen bij Dijken* (TRWD, TAW 2004, appendix 4, model 4A)
and earlier reports, the response profile of that model is fitted to the modeled response factors at the
piezometers in the deepest layer at $x \ge 0$ (`tlt.fit_leakage_lengths`):

$$r(x) = \frac{1}{1 + \lambda_1 / \lambda_3}\; e^{-x / \lambda_3}$$

It is fitted (least squares) to $r_{\text{steady,mod}}$ and to $r_{\text{mhw,mod}}$; for the latter, $\lambda_1$
and $\lambda_3$ are *equivalent* leakage lengths that include the damping by storage. The derivation from the
flow resistances $W_1$ and $W_3$ of the TRWD, with $x = 0$ at the crest instead of the inner toe, is in notebook
52, section 4.1.

## Quick estimate from the maxima

`tlt.calculate_max_response` gives a quick estimate from the single highest value of two series (each relative to
its average): $\max_t \Delta h_j(t) / \max_t \Delta h_R(t)$, and the time between both maxima. The workflow
notebooks do not use it; for a series with several tides the tidal response factor above is the one to use.
