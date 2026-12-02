# timflow-levee-toolkit

[![version](https://img.shields.io/badge/version-0.1.10-blue)](https://github.com/CWG-Ingenieurs/timflow-levee-toolkit/releases)
[![documentation](https://readthedocs.org/projects/timflow-levee-toolkit/badge/?version=stable)](https://timflow-levee-toolkit.readthedocs.io/en/stable/)

Piezometer analysis of levees with Timflow.

Documentation, with the notebooks executed on the example project:
[timflow-levee-toolkit.readthedocs.io](https://timflow-levee-toolkit.readthedocs.io/en/stable/)
(`stable`: the latest release; `latest`: the development branch `dev`).

Workflow and Python toolkit to derive the geohydrological properties of a levee from piezometer
measurements, with transient cross-section models in [Timflow](https://github.com/timflow-org/timflow).
The calibrated models give the response of the groundwater heads to the river level (response factors,
leakage factors, flow resistances) and the heads during a design storm event.

The toolkit was developed for the piezometer analysis of the levees in the Alblasserwaard
(Waterschap Rivierenland; CWG Ingenieurs), but the workflow is generic: one project with any number
of transects.

## Method in short

For each transect (a cross-section through the levee, perpendicular to the river):

1. Piezometer series and the river level are collected for a short period with clear tidal
   fluctuations, typically about one week.
2. A geohydrological scheme (aquifers and aquitards, for the river, foreland and hinterland) is
   set up as a Timflow cross-section model.
3. The model is calibrated on the observed heads (transmissivity, resistance, storage).
4. The calibrated model gives response factors along the cross-section: steady state, tidal
   and for the design hydrograph (MHW: the storm event, with the *maatgevende hoogwaterstand* as its peak).
   Their exact definitions are in [docs/response_factors.md](docs/response_factors.md).
   The leakage factors of foreland and hinterland follow from the model schematisation, as in the
   *Technisch Rapport Waterspanningen bij Dijken* (TAW, 2004).
5. The heads during a storm event (river level of a given return period) are calculated.

## Built on

The toolkit combines a few open-source packages. The notebooks call them directly where that is one
step, so they also show how to use them; the toolkit adds what is specific to this workflow (project
folders, the geohydrological scheme, response factors, figures). Where a toolkit function wraps one of
these packages, its docstring names the call it uses.

| Package | Used for | Notebooks |
|---|---|---|
| [Timflow](https://github.com/timflow-org/timflow) ([docs](https://timflow.readthedocs.io)) | steady and transient cross-section models, calibration | 52 |
| [pastastore](https://github.com/pastas/pastastore) ([docs](https://pastastore.readthedocs.io)) | storage of the time series, one store per transect | 10, 11, 12, 15, 51 |
| [hydropandas](https://github.com/ArtesiaWater/hydropandas) ([docs](https://hydropandas.readthedocs.io)) | download of BRO groundwater levels and Rijkswaterstaat river levels | 11, 12 |
| [brodata](https://github.com/ArtesiaWater/brodata) | BRO CPTs, boreholes and monitoring wells, DINO borehole samples | 21 |
| [nlmod](https://github.com/gwmod/nlmod) ([docs](https://nlmod.readthedocs.io)) | REGIS and GeoTOP layer models (TNO) | 21 |
| [geopandas](https://geopandas.org) and [contextily](https://contextily.readthedocs.io) | maps with a background | 13, 15, 21 |

## Getting started

Requirements: Python 3.11 or newer. Timflow 0.5 or newer is installed from PyPI, with lmfit for the
calibration.

```
git clone https://github.com/CWG-Ingenieurs/timflow-levee-toolkit.git
cd timflow-levee-toolkit
pip install -e .     # or: uv pip install -e .
```

This also installs the packages for the download notebooks: hydropandas, for BRO and Rijkswaterstaat
data (notebooks 11 and 12), and nlmod and brodata, for CPTs, boreholes, REGIS and GeoTOP (notebook 21).
An older install command with `[download,subsurface]` still works.

The notebooks in [`notebooks/`](notebooks/README.md) use the example project
[`examples/papendrecht`](examples/papendrecht/README.md): two transects along the Beneden-Merwede,
with public BRO and Rijkswaterstaat data from one week in December 2025. Run them in order to see how
the workflow goes; the minimal path runs offline. For your own data, work in your own project folder,
not in the toolkit: see [Your own project](#your-own-project).

## Workflow

| Step | Notebook | Required |
|---|---|---|
| 0 | `00 Set up project` | yes |
| 1 | `10 Import time series from Excel`, or `11 Download BRO groundwater levels` and `12 Download river levels (Rijkswaterstaat)` | yes (Example uses Excel) |
| 2 | `13 Piezometer locations` | yes |
| | `15 Overview of measurements` | optional |
| 3 | `20 Geohydrological scheme` | yes |
| | `21 Subsurface data` | optional |
| 4 | `51 Prepare model inputs` | yes |
| 5 | `52 Timflow model`: model, calibration, response factors, storm event | yes |
| 6 | `60 Summary over transects` | optional |

See [`notebooks/README.md`](notebooks/README.md) for the input and output of each step and the
layout of a project folder.

## Your own project

Work in a project folder of your own, outside the toolkit: your data, results and notebooks are kept
there, and the toolkit folder stays unchanged. Then `git pull` updates the toolkit without conflicts,
and one installed toolkit serves all your projects.

**1. Create the project folder** (once), anywhere, e.g. next to the toolkit or in a repository of the
project: in section 0 of notebook `00 Set up project` of the toolkit (fill in `new_project_folder`), or with:

```python
import timflow_levee_toolkit as tlt
tlt.create_project(r"C:\Projects\My levee", name="My levee")
```

Choose a convenient folder name (letters, digits, spaces, `-`, `_`, `.`, `(` and `)`) and keep the
full path short, at most about 100 characters: files deep in the project come close to the limit of 260
characters of Windows (`tlt.check_project_folder` checks both). This gives the input files of the example
as empty templates (each Excel file has a sheet
`explanation` describing its columns), a `run.py`, and the folder `notebooks/` with copies of the
workflow notebooks that work in this project:

```
My levee/
├── project_settings.toml
├── run.py
├── data/
│   ├── general/            transects_metadata.xlsx, piezometers.xlsx, timeseries.xlsx, ...
│   └── transects/          one folder per transect: model parameters, pastastore, results
└── notebooks/              00 Set up project.ipynb ... 60 Summary over transects.ipynb
```

**2. Fill in the input** (see below), and **3. open the notebooks in `My levee/notebooks`** and run
them in order. They need no changes: their `project_dir` is already the project folder (relative to
the notebook, so the folder can be moved or synchronised). Do not open the notebooks in the toolkit
folder for your project: they belong to the example, and changes there conflict with updates.

**After an update of the toolkit** (`git pull`), the copies in your project stay as they are: they may
hold your own changes. To get the new version of a notebook, copy it again; this replaces your copy:

```python
tlt.copy_notebooks(r"C:\Projects\My levee", ["52 Timflow model"], overwrite=True)
```

For a project created with an older version of the toolkit, without `notebooks/`, use
`tlt.copy_notebooks(project_dir)` once.

### Input

A project is a folder with a `project_settings.toml` (optional) and the input in Excel:

- `transects_metadata.xlsx`: one row per transect, with the polder level, undisturbed head, river
  gauge, and widths of river, foreland and hinterland. Optional:
  - a rectangle around the transect (`xmin_extent` .. `ymax_extent`), only needed to download data
    from the BRO: monitoring wells (notebook 11) and the Dutch subsurface data, CPTs and boreholes
    (notebook 21);
  - a cross-section line (`x1_xsec` .. `y2_xsec`), for the maps and the REGIS and GeoTOP profiles.

  The model period is not part of it: you choose it in notebook 51, from the figures of the complete
  series (notebook 15 ranks candidate periods).
- `piezometers.xlsx`: one row per piezometer filter. The minimal columns are `name`, `transect`, `x`,
  `y`, `modellayer`, `x_crosssection` and `use_calibration`; the last three you fill in by hand
  (notebook 13 explains how). The filter screen (`screen_top`, `screen_bottom`) is optional: the model
  doesn't use it, but it helps to choose the `modellayer`.
- `timeseries.xlsx`: heads and river levels, one column per series. Instead of this file, you can
  download the series from BRO and Rijkswaterstaat with notebooks 11 and 12.
- `model_parameters_<transect>.xlsx`: the geohydrological scheme per transect.
- Optional: `storm_event_<id>.xlsx`, a river level scenario per location.

### Running all transects

`create_project` also writes `run.py`: the settings of the project for running the notebooks without
opening them, with `tlt.run_notebooks` and `tlt.run_transects`. The notebooks of the toolkit are not
changed: a copy is filled in (project folder, transect, model period, calibration set) and executed,
and the executed copy is saved in the project: notebooks 00-15 in `notebooks/` (so they replace
the copies there, including your own changes), notebooks 51 and 52 in the results folder of each
transect, and notebook 60 in `results/`. You can work interactively, with `run.py`, or both: the
executed notebooks are ordinary notebooks of the project.

```
python run.py setup         # notebooks 00, 11, 12, 13 and 15
python run.py               # notebooks 51 and 52 for each transect, then 60
python run.py <transect>    # notebooks 51 and 52 for this transect, then 60
```

In `run.py` you set the download period, the model period (`PERIOD`), the transects and a
calibration set per transect (`CALIBRATION`: the code of the calibration cell of notebook 52).

## Repository layout

```
├── timflow_levee_toolkit/   the Python package (import timflow_levee_toolkit as tlt)
├── notebooks/               the workflow notebooks
└── examples/papendrecht/    example project with public data
```

The package has the modules `project`, `timeseries`, `model`, `response`, `subsurface`, `maps`,
`output` and `runner`. All public functions are also available at the top level, e.g. `tlt.load_project`.

## Development

Install with the test dependencies and run the tests from the repository root:

```
pip install -e ".[test]"
pytest -m "not slow"      # unit tests, a few seconds
pytest -m slow            # runs notebooks 00-52 on a copy of the example (about 2 minutes)
ruff check timflow_levee_toolkit tests
```

GitHub Actions runs ruff and the unit tests on every push and pull request. The example notebooks run once a week and on request (*Actions → tests → Run workflow*), because they download background maps from OpenStreetMap; run them before merging a change to the notebooks.
Once a month (and on request, *Actions → security audit → Run workflow*) the dependencies are checked for
known vulnerabilities with `pip-audit`: a fix for a direct dependency is proposed as a pull request (raised
minimum version in `pyproject.toml`); other findings are reported in an issue with the label `security`.

The version is set in `__version__` in `timflow_levee_toolkit/__init__.py`, and each release is tagged
(`v0.1.0`, ...). The version badge at the top of this README is static: update it
together with `__version__`; a test checks that they match. The notebooks print the version, so the executed notebooks record which version
produced the results. To reproduce results of a project, check out the tag in your clone (`git checkout v0.1.0`).

## Status and limitations

- Calibration, analysis and storm event share one notebook (52), because calibrated Timflow models
  cannot yet be saved and loaded in an efficient way. Once that is possible
  (see discussion at [timflow PR #171](https://github.com/timflow-org/timflow/pull/171)), the notebook can be split.
- Some plot functions are copies of functionality proposed for Timflow itself (e.g. PR #191).
  These might be moved to Timflow and then removed here.
- The calibration parameters are set in notebook 52; the example uses the set of the Papendrecht
  transects (two aquifers). Adapt it to the geohydrological scheme of each transect.

## Conventions

- Heads and water levels in m+ref (m NAP); coordinates in RD New (EPSG:28992).
- Times without time zone, in Dutch winter time (UTC+1).
- In the model, x = 0 is the boundary between foreland and hinterland (usually the crest of the
  levee). The river is at negative x and the hinterland at positive x.

## License

The code, the notebooks and the geohydrological schemes of the example (created by CWG Ingenieurs from
an interpretation of REGIS and soil investigations) are licensed under the [MIT License](LICENSE).

The other example data keep the terms of their source: open data from the BRO (groundwater levels) and
Rijkswaterstaat (river levels), and storm events created with the
[Waterstandsverlopen tool](https://iplo.nl/thema/water/applicaties-modellen/waterveiligheidsmodellen/waterstandsverlopen-tool/);
see [`examples/papendrecht/README.md`](examples/papendrecht/README.md).
