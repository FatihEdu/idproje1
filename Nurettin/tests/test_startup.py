import pytest
from unittest.mock import patch

import main as app


@pytest.mark.parametrize(
    "stage",
    [
        "tune",
        "rds_on",
        "gps_start",
        "configure",
    ],
)
def test_startup_failure(tmp_path, stage):
    with patch("main.ADBService"), \
         patch("main.FMService") as fm, \
         patch("main.GPSService") as gps, \
         patch("main.StreamSession"), \
         patch("main.RDSStore"):

        f = fm.return_value
        f.status.return_value = {
            "fm": {
                "on": True,
                "frequency_khz": 103000,
                "rds_enabled": True,
                "rds_listener_registered": True,
            }
        }
        g = gps.return_value

        error = RuntimeError("Startup failed")

        if stage == "gps_start":
            g.start.side_effect = error
        elif stage == "configure":
            g.configure.side_effect = error
        else:
            getattr(f, stage).side_effect = error

        with pytest.raises(RuntimeError, match="Startup failed"):
            app.prepare_device("test-device", tmp_path)

        f.stop.assert_called_once()

        if stage == "configure":
            g.stop.assert_called_once()
        else:
            g.stop.assert_not_called()


def test_unconfirmed_initial_stream(tmp_path):
    with patch("main.ADBService"), \
         patch("main.FMService") as fm, \
         patch("main.GPSService") as gps, \
         patch("main.StreamSession") as session, \
         patch("main.RDSStore"):

        session.return_value.wait_state.side_effect = TimeoutError()

        with pytest.raises(TimeoutError):
            app.prepare_device("test-device", tmp_path)

        fm.return_value.stop.assert_not_called()
        gps.return_value.start.assert_not_called()


def test_unconfirmed_fm_start(tmp_path):
    with patch("main.ADBService"), \
         patch("main.FMService") as fm, \
         patch("main.GPSService"), \
         patch("main.StreamSession"), \
         patch("main.RDSStore"):

        fm.return_value.start.side_effect = TimeoutError()

        with pytest.raises(TimeoutError):
            app.prepare_device("test-device", tmp_path)

        fm.return_value.stop.assert_not_called()
