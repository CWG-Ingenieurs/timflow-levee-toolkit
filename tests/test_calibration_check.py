import pytest
import timflow as tf

import timflow_levee_toolkit as tlt


def test_check_calibration_names_parameters_that_select_nothing(transient_model):
    naq = transient_model.aq.naq
    cal = tf.Calibrate(transient_model=transient_model)
    with pytest.raises(ValueError, match="No calibration parameters"):
        tlt.check_calibration(cal)

    cal.set_aquifer_parameter("c", layers=0, pmin=1, pmax=100, log_scale=True, inhoms=["river"], model="transient")
    assert len(tlt.check_calibration(cal)) == 1

    # A layer the model does not have: selects nothing
    cal.set_aquifer_parameter("Saq", layers=naq, pmin=1e-6, pmax=1e-2, log_scale=True,
                              inhoms=["river", "foreland", "hinterland"], model="transient")
    with pytest.raises(ValueError, match=f"(?s)1 calibration parameter.*The model has {naq} aquifer") as error:
        tlt.check_calibration(cal)
    assert "run again from the cell that creates `cal`" in str(error.value)
