# Workflow notebooks

The notebooks work on a **project** with one or more **transects** (cross-sections through a levee).
The project folder is set in the second cell of each notebook (`project_dir`). The notebooks in
this folder use the example project `examples/papendrecht`. **For your own project, work in copies of
the notebooks in your project folder, not here:** `tlt.create_project(path)` creates a project with
these copies in `<project>/notebooks/`, with `project_dir` already set (for an existing project:
`tlt.copy_notebooks(path)`). See [Your own project](../README.md#your-own-project) in the README of
the repository. Notebooks that work on one transect have a cell
`transect_name` (tagged `parameters`, so they can also be run for all transects with papermill).

## Installation

The functions used by the notebooks are in the package `timflow_levee_toolkit` (folder
`timflow_levee_toolkit/` in the repository root). Install it once in your Python environment,
from the repository root:

```
pip install -e .                    # or: uv pip install -e .
```

This also installs hydropandas (notebooks 11 and 12) and nlmod and brodata (notebook 21).

With `-e` (editable) changes to the package are used directly, without installing again. In the
notebooks the package is imported as `import timflow_levee_toolkit as tlt`; all functions are
available at the top level (e.g. `tlt.load_project`, `tlt.plot_xsection`). The package consists of
the modules:

| Module | Contents |
|---|---|
| `project` | project settings, new projects (`create_project`), transects metadata, piezometer tables, geopackage (piezometers and river gauges, with a QGIS style) |
| `timeseries` | importing observed series into a pastastore, selecting, summarizing and plotting them, candidate model periods |
| `model` | Timflow cross-section models: geohydrological scheme (Excel), plots of the model and results, storm events |
| `response` | response factors, flow resistance |
| `gauges` | river gauges of Rijkswaterstaat (Matroos): the names for `loc_river`, nearest gauges, interactive map |
| `subsurface` | BRO CPTs and boreholes, REGIS and GeoTOP |
| `output` | saving figures (`finalize_and_save`) and tables (`export_to_excel`) |
| `runner` | running the notebooks for a project without opening them (`run_notebooks`, `run_transects`) |

## Route

| Step | Notebook | Path | Input | Output |
|---|---|---|---|---|
| 0 | [`00 Set up project`](00%20Set%20up%20project.ipynb) | minimal | `transects_metadata.xlsx` | folders per transect |
| 1 | [`10 Import time series from Excel`](10%20Import%20time%20series%20from%20Excel.ipynb) | minimal | `timeseries.xlsx`, `piezometers.xlsx` | pastastore per transect |
| 1 | [`11 Download BRO groundwater levels`](11%20Download%20BRO%20groundwater%20levels.ipynb) | optional | rectangle per transect | pastastore per transect, new filters in `piezometers.xlsx` |
| 1 | [`12 Download river levels (Rijkswaterstaat)`](12%20Download%20river%20levels%20%28Rijkswaterstaat%29.ipynb) | optional | `loc_river` per transect | pastastore per transect, layer `river_gauges` in `project_data.gpkg` |
| 2 | [`13 Piezometer locations`](13%20Piezometer%20locations.ipynb) | minimal | `piezometers.xlsx` | `project_data.gpkg` |
| 2 | [`15 Overview of measurements`](15%20Overview%20of%20measurements.ipynb) | optional | pastastore, piezometers | overview table and figures, candidate model periods |
| 3 | [`20 Geohydrological scheme`](20%20Geohydrological%20scheme.ipynb) | minimal | `model_parameters_<transect>.xlsx` | checked scheme |
| 3 | [`21 Subsurface data`](21%20Subsurface%20data.ipynb) | optional | rectangle and cross-section line | BRO CPTs and boreholes, REGIS and GeoTOP |
| 4 | [`51 Prepare model inputs`](51%20Prepare%20model%20inputs.ipynb) | minimal | pastastore, metadata | `observations_model_period.xlsx` |
| 5 | [`52 Timflow model`](52%20Timflow%20model.ipynb) | minimal (storm event optional) | all of the above | calibrated parameters, figures, response factors, `model_summary.xlsx` |
| 6 | [`60 Summary over transects`](60%20Summary%20over%20transects.ipynb) | optional | results of notebook 52 | tables and figures over all transects |

Notebooks 11 and 12 are alternatives or additions to notebook 10. Notebook 11 adds the downloaded
filters that are not yet in `piezometers.xlsx` at the end of the table; rows that are already there
are not changed. Fill in `modellayer` and `x_crosssection` of the new filters (by hand), or set
`use_calibration` to 0 for a filter you don't want to use, and run notebook 13. Notebook 13 comes
after the time series for that reason: it writes the checked piezometer table to the geopackage that
the later notebooks use.

Notebook 15 also ranks candidate model periods, for a river with tide (`mode = "tide"`: a calm
week) or without (`mode = "wave"`: a high-water wave); choose the model period of notebook 51 from them.

## Running the notebooks for a project

Instead of opening each notebook and filling in the project folder, transect and model period, the
notebooks can be run for a project with `tlt.run_notebooks` (e.g. the set-up and download notebooks)
and `tlt.run_transects` (notebooks 51 and 52 for each transect, then 60). A project keeps these
settings in `run.py`, written by `tlt.create_project`; see the README of the repository. The executed
notebooks are saved in the project: 00-21 in `notebooks/`, 51 and 52 in `results_final/notebooks/` of
the transect, and 60 in `results/`.

## Project folder

A project folder contains `project_settings.toml` (optional: folder names, file names and units;
see `examples/papendrecht/project_settings.toml` for all settings) and the input data. A new project
is made with `tlt.create_project(path)`. The default layout:

```
<project>/
├── project_settings.toml
├── run.py                             (settings to run the notebooks, created by create_project)
├── notebooks/                         (your copies of the workflow notebooks, created by create_project
│                                       or copy_notebooks; run_notebooks saves 00-21 here, executed)
├── results/                           (created by notebook 60; model_period/ by notebook 15)
└── data/
    ├── general/
    │   ├── transects_metadata.xlsx
    │   ├── piezometers.xlsx               (notebook 11 adds the BRO filters)
    │   ├── timeseries.xlsx
    │   ├── project_data.gpkg              (layers piezometers (notebook 13) and river_gauges (notebook 12))
    │   └── storm_events/storm_event_<id>.xlsx
    └── transects/<transect>/
        ├── model_parameters_<transect>.xlsx
        ├── pastastore/                    (created by notebook 10, 11 or 12)
        ├── subsurface/                    (created by notebook 21)
        ├── timeseries/                    (created by notebook 51)
        ├── results_intermediate/          (other figures of notebook 52, only with save_all_figures = True)
        └── results_final/                 (main figures and tables of notebook 52)
```

## Why is the model notebook not split further?

Notebook 52 builds the models, calibrates them and uses the calibrated models for the analysis and
the storm event. Splitting it requires saving and loading the calibrated models. Once Timflow can
do that (JSON, see [PR #171](https://github.com/timflow-org/timflow/pull/171)), notebook 52 can be
split into separate notebooks for calibration, analysis and the storm event.
