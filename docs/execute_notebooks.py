"""Execute the workflow notebooks on the example project, for the documentation.

The notebooks are executed in place (the outputs are saved in the notebooks), in the order of the
workflow: each notebook uses the results of the previous ones. Notebook 60 combines the results of
both transects, so notebooks 51 and 52 run for Papendrecht East first (outputs not saved) and then
for Papendrecht West (outputs saved).

The optional notebooks 11, 12, 15 and 21 download data from external services (BRO, Rijkswaterstaat,
PDOK, REGIS and GeoTOP). To keep the load on these services low, they run only for the documentation
of releases (Read the Docs version 'stable' and release tags), or with `--downloads`; otherwise (e.g.
'latest', which follows `dev`) they appear without outputs. They run after the minimal path and do not
replace series in the pastastore, so they do not change the model results. An error in one of them
(e.g. a service that is down) stops that notebook: it appears without outputs (no tracebacks in the
documentation), the build log names the cell and the error, and the build continues. To stay within the
15 minutes of Read the Docs, the download notebooks must be done 11 minutes after the start of this
script: a cell that takes too long (a service that does not respond) leaves that notebook without outputs,
and a download notebook is not started after 9 minutes. Notebook 21 may take at most 120 seconds
(`DOWNLOAD_MAX_DURATION`): when it was slower, Sphinx did not finish in time afterwards. To stay within
it, notebook 21 downloads only the first CPT and borehole of each transect in this build, not all of
them (`DOCS_CELLS`): the cell that downloads them took over a minute on Read the Docs. The size of
each saved notebook is printed in the build log, and for the download notebooks also the cells that
take long or have large outputs, and the cell that was running when a notebook was stopped.

Progress output is useful when running a notebook, but not in the documentation: the dots of the
calibration (one per model run) and the progress bars of the downloads (tqdm) are removed from the
outputs.

Run from the repository root: `python docs/execute_notebooks.py [--downloads]`. This writes results
in the example project and outputs in the notebooks: use it in the documentation build, not in a
clone you work in.
"""

import os
import re
import sys
import time
from pathlib import Path

import nbformat
from nbclient import NotebookClient

from timflow_levee_toolkit.runner import prepare_notebook

NOTEBOOKS = Path(__file__).resolve().parents[1] / "notebooks"

# (notebook, transect or None, save outputs)
MINIMAL_PATH = [
    ("00 Set up project", None, True),
    ("10 Import time series from Excel", None, True),
    ("13 Piezometer locations", None, True),
    ("20 Geohydrological scheme", None, True),
    ("51 Prepare model inputs", "Papendrecht East", False),
    ("52 Timflow model", "Papendrecht East", False),
    ("51 Prepare model inputs", "Papendrecht West", True),
    ("52 Timflow model", "Papendrecht West", True),
    ("60 Summary over transects", None, True),
]
DOWNLOADS = [
    ("11 Download BRO groundwater levels", None, True),
    ("12 Download river levels (Rijkswaterstaat)", None, True),
    ("15 Overview of measurements", None, True),
    ("21 Subsurface data", None, True),
]


def run_downloads():
    """Whether to execute the download notebooks: with --downloads, or for releases on Read the Docs."""
    if "--downloads" in sys.argv:
        return True
    version = os.environ.get("READTHEDOCS_VERSION", "")
    version_type = os.environ.get("READTHEDOCS_VERSION_TYPE", "")
    return version == "stable" or version_type == "tag"


# Rows of progress dots, e.g. one per model run of the calibration
DOTS = re.compile(r"(?m)^\.{3,}\n?")
# Progress bars of tqdm, e.g. " 50%|█████     | 2/4 [00:08<00:08,  4.31s/it]" or "Get stresses: 0it [00:00, ?it/s]"
PROGRESS_BAR = re.compile(r"[^\r\n]*(?:\d+%\|[^\r\n|]*\||\d+it \[[^\]\r\n]*(?:it/s|s/it)\])[^\r\n]*[\r\n]*")


def merge_streams(outputs):
    """Merge consecutive outputs of the same stream (stdout or stderr) into one, as Jupyter shows them.

    Output that is flushed in parts, e.g. one dot per model run of the calibration
    (`print(".", end="", flush=True)`), is stored as one output per part.
    """
    merged = []
    for output in outputs:
        previous = merged[-1] if merged else None
        if (output.get("output_type") == "stream" and previous is not None
                and previous.get("output_type") == "stream" and previous["name"] == output["name"]):
            previous["text"] += output["text"]
        else:
            merged.append(output)
    return merged


def strip_progress(nb):
    """Remove progress output (dots and tqdm progress bars) from the stream outputs of a notebook."""
    for cell in nb.cells:
        if cell.cell_type != "code":
            continue
        cell.outputs = merge_streams(cell.get("outputs", []))
        for output in cell.outputs:
            if output.get("output_type") == "stream":
                output["text"] = PROGRESS_BAR.sub("", DOTS.sub("", output["text"]))
        cell.outputs = [o for o in cell.get("outputs", []) if o.get("output_type") != "stream" or o["text"].strip()]


# The download notebooks depend on external services that are sometimes very slow (a cell of notebook 21
# once hung for more than 15 minutes). Read the Docs stops a build after 15 minutes (about 1 minute of it
# for the installation and 1-2 minutes for Sphinx), so the download notebooks must be done DOWNLOAD_DEADLINE
# seconds after the start of this script: a notebook is not started after DOWNLOAD_LAST_START, a cell may
# take at most DOWNLOAD_CELL_TIMEOUT (and not beyond the deadline), and no cell starts after the deadline.
DOWNLOAD_CELL_TIMEOUT = 300  # [s]
DOWNLOAD_LAST_START = 540  # [s] since the start of this script
DOWNLOAD_DEADLINE = 660  # [s] since the start of this script
# Maximum duration of a single download notebook. Notebook 21 took 80 s on Read the Docs for v0.1.13, of
# which about 50 s to get REGIS and GeoTOP, so it depends on the speed of those services. Twice it took
# about 150 s (a slow service) and then Sphinx did not finish within the 15 minutes. A notebook that takes
# longer than this appears without outputs.
DOWNLOAD_MAX_DURATION = {"21 Subsurface data": 120}  # [s]
# Cells replaced in this build, per notebook: {text in the one code cell: new source}. Notebook 21 downloads
# the XML and graph of every CPT and borehole one by one; on Read the Docs that took 65 s of its 90 s then. The
# documentation only shows the first CPT and borehole of each transect (the next cell reads them), so only
# these are downloaded here.
DOCS_CELLS = {
    "21 Subsurface data": {
        "tlt.download_cpt_graphs(": (
            "# Documentation build: only the first CPT and borehole of each transect, which the next cell shows,\n"
            "# to stay within the time limit of Read the Docs. In a project this cell downloads all of them:\n"
            '#     tlt.download_cpt_graphs(locations["cpt"], bro_folder)\n'
            '#     tlt.download_bhr_graphs(locations["bhr"], bro_folder, z_limits[transect])\n'
            "for transect, locations in bro_locations.items():\n"
            '    bro_folder = project.transect_dir(transect, "subsurface") / "bro"\n'
            '    if len(locations["cpt"]) > 0:\n'
            '        tlt.download_cpt_graphs(locations["cpt"].iloc[:1], bro_folder)\n'
            '    if len(locations["bhr"]) > 0:\n'
            '        tlt.download_bhr_graphs(locations["bhr"].iloc[:1], bro_folder, z_limits[transect])'
        ),
    },
}
# Cells of the download notebooks that take at least SLOW_CELL seconds, or have at least LARGE_OUTPUT kB of
# outputs, are printed in the build log: it shows which service was slow or which output was large.
SLOW_CELL = 5  # [s]
LARGE_OUTPUT = 500  # [kB]


class DeadlineExceeded(RuntimeError):
    """The download notebooks ran past DOWNLOAD_DEADLINE."""


def cell_label(cell):
    """The first code line of a cell (not a comment), for the build log."""
    lines = [line.strip() for line in cell.source.splitlines() if line.strip()]
    code = [line for line in lines if not line.startswith("#")]
    return ((code or lines or [""])[0])[:70]


def output_size(cell):
    """The size of the outputs of a cell [kB], as stored in the notebook."""
    return len(nbformat.writes(nbformat.v4.new_notebook(cells=[cell]))) / 1e3


def run(name, transect, save, allow_errors=False, timeout=900, deadline=None, max_duration=None,
        log_cells=False):
    """Execute a notebook; with `deadline` (a `time.perf_counter()` value) no cell starts after it.

    A notebook that takes longer than `max_duration` seconds is not saved: it appears without outputs.
    The size of a saved notebook is printed, so that unusually large outputs show up in the build log.
    With `log_cells`, the cells that take at least SLOW_CELL seconds or have at least LARGE_OUTPUT kB of
    outputs are printed, and when the notebook stops, the cell that was running or that failed.
    """
    path = NOTEBOOKS / f"{name}.ipynb"
    # The notebooks run in place on the example (project_dir not changed); only the transect is filled in
    nb = prepare_notebook(name, None, transect, cells=DOCS_CELLS.get(name), notebooks_dir=NOTEBOOKS)
    running = {}  # the cell that is running: index, cell and start time
    failed = {}  # the cell with an error: index and cell

    def on_cell_error(cell, cell_index, **kwargs):
        failed.update(index=cell_index, cell=cell)

    def on_cell_start(cell, cell_index, **kwargs):
        if deadline is not None and time.perf_counter() > deadline:
            raise DeadlineExceeded(f"{name}: past the deadline of the download notebooks")
        running.update(index=cell_index, cell=cell, start=time.perf_counter())

    def on_cell_executed(cell, cell_index, **kwargs):
        seconds = time.perf_counter() - running.pop("start", time.perf_counter())
        running.clear()
        if not log_cells:
            return
        size = output_size(cell)
        if seconds >= SLOW_CELL or size >= LARGE_OUTPUT:
            print(f"  cell {cell_index}: {seconds:.0f} s, {size:.0f} kB of outputs  ({cell_label(cell)})", flush=True)

    start = time.perf_counter()
    try:
        NotebookClient(nb, timeout=timeout, kernel_name="python3", allow_errors=allow_errors,
                       on_cell_start=on_cell_start, on_cell_executed=on_cell_executed,
                       on_cell_error=on_cell_error, resources={"metadata": {"path": str(NOTEBOOKS)}}).execute()
    except Exception as e:
        if log_cells and failed:
            error = f"{getattr(e, 'ename', type(e).__name__)}: {str(getattr(e, 'evalue', '')).strip()}"
            print(f"  cell {failed['index']}: {error.splitlines()[0][:200]}  ({cell_label(failed['cell'])})",
                  flush=True)
        elif log_cells and "start" in running:
            seconds = time.perf_counter() - running["start"]
            print(f"  cell {running['index']}: stopped after {seconds:.0f} s  ({cell_label(running['cell'])})",
                  flush=True)
        raise
    elapsed = time.perf_counter() - start
    label = f"{name} ({transect or 'project'}): {elapsed:.0f} s"
    if max_duration is not None and elapsed > max_duration:
        print(f"{label}, more than {max_duration} s: not saved, it appears without outputs", flush=True)
        return
    if save:
        strip_progress(nb)
        nbformat.write(nb, path)
        label += f", saved ({path.stat().st_size / 1e3:.0f} kB)"
    print(label, flush=True)


def run_download(name, transect, save, started):
    """Run a download notebook; a time-out or other failure is reported and does not stop the build.

    An error in a cell (e.g. a service that is down), a cell that does not finish in time, or the
    deadline of the download notebooks stops the notebook: it then appears without outputs, so the
    documentation shows no tracebacks. The build log names the cell and the error.
    """
    elapsed = time.perf_counter() - started
    if elapsed > DOWNLOAD_LAST_START:
        print(f"{name}: skipped, the build has already run for {elapsed:.0f} s", flush=True)
        return
    deadline = started + DOWNLOAD_DEADLINE
    max_duration = DOWNLOAD_MAX_DURATION.get(name)
    if max_duration is not None:
        deadline = min(deadline, time.perf_counter() + max_duration)
    timeout = int(max(30, min(DOWNLOAD_CELL_TIMEOUT, deadline - time.perf_counter())))
    try:
        run(name, transect, save, timeout=timeout, deadline=deadline, max_duration=max_duration, log_cells=True)
    except Exception as e:  # CellExecutionError (e.g. a service that is down), CellTimeoutError, DeadlineExceeded
        print(f"{name}: not executed ({type(e).__name__}), it appears without outputs", flush=True)


if __name__ == "__main__":
    started = time.perf_counter()
    for args in MINIMAL_PATH:
        run(*args)
    if run_downloads():
        for args in DOWNLOADS:
            run_download(*args, started=started)
    else:
        print("Download notebooks not executed (only for releases, or with --downloads)")
