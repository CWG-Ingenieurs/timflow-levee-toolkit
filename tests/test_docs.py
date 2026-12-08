import importlib.util
from pathlib import Path

import nbformat

SCRIPT = Path(__file__).parents[1] / "docs" / "execute_notebooks.py"
spec = importlib.util.spec_from_file_location("execute_notebooks", SCRIPT)
execute_notebooks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(execute_notebooks)


def test_docs_cells_fit_the_notebooks():
    # Each replacement must find its one cell, e.g. after a change of notebook 21
    for name, cells in execute_notebooks.DOCS_CELLS.items():
        nb = execute_notebooks.prepare_notebook(name, None, cells=cells)
        sources = [c.source for c in nb.cells if c.cell_type == "code"]
        for source in cells.values():
            assert source in sources
            compile(source, name, "exec")
    first_only = execute_notebooks.DOCS_CELLS["21 Subsurface data"]["tlt.download_cpt_graphs("]
    assert '.iloc[:1]' in first_only


def stream(text, name="stdout"):
    return nbformat.v4.new_output("stream", name=name, text=text)


def test_strip_progress_dots_flushed_one_by_one():
    # The calibration prints one dot per model run, each flushed: one output per dot
    cell = nbformat.v4.new_code_cell("cal.fit()")
    cell.outputs = [stream(".") for _ in range(20)] + [stream("\nFit succeeded.\n")]
    nb = nbformat.v4.new_notebook(cells=[cell])
    execute_notebooks.strip_progress(nb)
    assert [o["text"] for o in nb.cells[0].outputs] == ["Fit succeeded.\n"]


def test_download_notebook_with_an_error_is_not_saved(tmp_path, monkeypatch, capsys):
    # A download notebook whose second cell fails, like a service that is down
    nb = nbformat.v4.new_notebook(cells=[
        nbformat.v4.new_code_cell("x = 1"),
        nbformat.v4.new_code_cell("# download\nraise TimeoutError('The handshake operation timed out')"),
        nbformat.v4.new_code_cell("print('not reached')"),
    ])
    path = tmp_path / "99 Download.ipynb"
    nbformat.write(nb, path)
    before = path.read_text(encoding="utf-8")
    monkeypatch.setattr(execute_notebooks, "NOTEBOOKS", tmp_path)

    execute_notebooks.run_download("99 Download", None, True, started=execute_notebooks.time.perf_counter())

    assert path.read_text(encoding="utf-8") == before  # not saved: no outputs, no traceback
    log = capsys.readouterr().out
    assert "cell 1: TimeoutError: The handshake operation timed out  (raise TimeoutError(" in log
    assert "99 Download: not executed (CellExecutionError), it appears without outputs" in log


def test_strip_progress_keeps_other_output():
    cell = nbformat.v4.new_code_cell("print(...)")
    cell.outputs = [
        stream("a\n"),
        stream("warning\n", name="stderr"),
        nbformat.v4.new_output("execute_result", data={"text/plain": "1"}, execution_count=1),
        stream(" 50%|█████     | 2/4 [00:08<00:08,  4.31s/it]\r"),
        stream("b\n"),
    ]
    nb = nbformat.v4.new_notebook(cells=[cell])
    execute_notebooks.strip_progress(nb)
    outputs = nb.cells[0].outputs
    assert [o.get("text") for o in outputs] == ["a\n", "warning\n", None, "b\n"]
