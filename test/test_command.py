# -*- coding: utf-8 -*-

import locale
from threading import local
from datetime import datetime, timedelta
import time
import kang.kang
from unittest.mock import MagicMock, patch
import pytest
from json import dumps as _dumps


@patch("kang.sim")
@patch("kang.relays")
def test_start(mock_relays, mock_sim, make_sms):
    """
    Test the processing of command Démarrer
    """
    serial = MagicMock()
    mock_sms = make_sms("+33123456789", "Démarrer")

    kang.kang.process_command(mock_sms, serial)

    # Test that the relays are actioned
    mock_relays.start.assert_any_call(22)
    mock_relays.start.assert_called_with(24)

    # Test that the confirmation SMS is sent back
    mock_sim.Sms.assert_called_with("+33123456789", "Démarré dans l'église, le hall")
    mock_sim.Sms.return_value.send.assert_called_with(serial)


@patch("kang.sim")
@patch("kang.relays")
def test_start_place(mock_relays, mock_sim, make_sms, place):
    """
    Test the processing of the command Démarrer in specific places
    """
    serial = MagicMock()
    mock_sms = make_sms("+33123456789", "Démarrer dans " + place)

    kang.kang.process_command(mock_sms, serial)

    # Test that the relays are actioned
    mock_relays.start.assert_called_once_with(24 if place == "le hall" else 22)

    # Test that the confirmation SMS is sent back
    mock_sim.Sms.assert_called_once_with("+33123456789", "Démarré dans " + place)
    mock_sim.Sms.return_value.send.assert_called_with(serial)


@patch("kang.sim")
@patch("kang.relays")
def test_stop(mock_relays, mock_sim, make_sms):
    """
    Test the processing of command Arrêter
    """
    serial = MagicMock()
    mock_sms = make_sms("+33123456789", "Arrêter")

    kang.kang.process_command(mock_sms, serial)

    # Test that the relays are actioned
    mock_relays.stop.assert_any_call(22)
    mock_relays.stop.assert_called_with(24)

    # Test that the confirmation SMS is sent back
    mock_sim.Sms.assert_called_with("+33123456789", "Arrêté dans l'église, le hall")
    mock_sim.Sms.return_value.send.assert_called_with(serial)


@patch("kang.sim")
@patch("kang.relays")
def test_stop_place(mock_relays, mock_sim, make_sms, place):
    """
    Test the processing of the command Arrêter in specific places
    """
    serial = MagicMock()
    mock_sms = make_sms("+33123456789", "Arrêter dans " + place)

    kang.kang.process_command(mock_sms, serial)

    # Test that the relays are actioned
    mock_relays.stop.assert_called_once_with(24 if place == "le hall" else 22)

    # Test that the confirmation SMS is sent back
    mock_sim.Sms.assert_called_with("+33123456789", "Arrêté dans " + place)
    mock_sim.Sms.return_value.send.assert_called_with(serial)


@patch("kang.sim")
@patch("kang.relays")
def test_command_lenient(mock_relays, mock_sim, make_sms):
    """
    Test the processing of commands with variations of accents, added spaces, different caps
    """
    serial = MagicMock()
    mock_sms = make_sms("+33123456789", " demarrer  ")

    kang.kang.process_command(mock_sms, serial)

    # Test that the relays are actioned
    mock_relays.start.assert_any_call(22)
    mock_relays.start.assert_called_with(24)

    # Test that the confirmation SMS is sent back
    mock_sim.Sms.assert_called_with("+33123456789", "Démarré dans l'église, le hall")
    mock_sim.Sms.return_value.send.assert_called_with(serial)


def dumps_wapper(*args, **kwargs):
    return _dumps(*args, **(kwargs | {"default": lambda obj: "mock"}))


@patch("kang.sim")
@patch("kang.relays")
@patch("kang.kang.scheduler_thread")
@pytest.mark.parametrize(
    "pattern,duration",
    [
        ("Démarrer le 01/02/2023 à 12:34 pendant 1h", timedelta(hours=1)),
        (
            "Démarrer  le 1  février  2023  à  12  :  34  pendant  1 h",
            timedelta(hours=1),
        ),
        (
            "allumer le 1 février 2023 a 12h34 pendant 1:12",
            timedelta(hours=1, minutes=12),
        ),
    ],
)
def test_add_schedule(
    mock_scheduler, mock_relays, mock_sim, make_sms, pattern, duration
):
    """
    Test the processing of start command with schedule under various forms
    """
    serial = MagicMock()
    mock_sms = make_sms("+33123456789", pattern)

    current_locale = locale.setlocale(locale.LC_ALL)
    locale.setlocale(locale.LC_ALL, "fr_FR")

    mock_relays.start = MagicMock()
    mock_relays.start.__name__ = "start"
    mock_relays.stop = MagicMock()
    mock_relays.stop.__name__ = "stop"

    kang.kang.process_command(mock_sms, serial)

    locale.setlocale(locale.LC_ALL, current_locale)

    # Test that the event has been scheduled
    start = datetime(2023, 2, 1, 12, 34)
    start_time = start.timestamp()
    stop_time = (start + duration).timestamp()

    mock_scheduler.enterabs.assert_any_call(
        start_time, 0, mock_relays.start, argument=(22,)
    )
    mock_scheduler.enterabs.assert_any_call(
        start_time, 0, mock_relays.start, argument=(24,)
    )

    mock_scheduler.enterabs.assert_any_call(
        stop_time, 0, mock_relays.stop, argument=(22,)
    )
    mock_scheduler.enterabs.assert_any_call(
        stop_time, 0, mock_relays.stop, argument=(24,)
    )

    # Test that the confirmation SMS is sent back
    mock_sim.Sms.assert_called_with("+33123456789", "Programmé dans l'église, le hall")
    mock_sim.Sms.return_value.send.assert_called_with(serial)


@patch("kang.sim")
def test_cancel_schedule(mock_sim, make_sms, tmp_path):
    """
    Test the processing of the cancel command
    """
    serial = MagicMock()
    mock_sms = make_sms(
        "+33123456789", "Annuler dans l'église le 29 janvier 2024 à 8:45 pendant 1h"
    )

    current_locale = locale.setlocale(locale.LC_ALL)
    locale.setlocale(locale.LC_ALL, "fr_FR")

    # Load the persisted pin without racing a running scheduler on past dates.
    start_time = datetime(2024, 1, 29, 8, 45).timestamp()
    path = tmp_path / "events.txt"
    path.write_text(
        f"{start_time},10,start,[22],{{}}\n{start_time + 3600},10,stop,[22],{{}}\n"
    )
    scheduler = kang.scheduler.SchedulerThread(
        str(path), [kang.relays.start, kang.relays.stop]
    )
    try:
        with patch("kang.kang.scheduler_thread", scheduler):
            kang.kang.process_command(mock_sms, serial)
    finally:
        locale.setlocale(locale.LC_ALL, current_locale)
    assert not scheduler.events

    # Test that the confirmation SMS is sent back
    mock_sim.Sms.assert_called_with("+33123456789", "Démarrage et arrêt annulés")
    mock_sim.Sms.return_value.send.assert_called_with(serial)


@patch("kang.kang.subprocess")
@patch("kang.sim")
def test_version(mock_sim, mock_subprocess, make_sms):
    """
    Test the processing of command version
    """
    serial = MagicMock()
    mock_sms = make_sms("+33123456789", "version")

    git_mock = MagicMock()
    git_mock.returncode = 0
    git_mock.stdout = "Fake version"
    mock_subprocess.run.return_value = git_mock

    kang.kang.process_command(mock_sms, serial)

    # Test that the result SMS is sent back
    mock_sim.Sms.assert_called_with("+33123456789", "Fake version")
    mock_sim.Sms.return_value.send.assert_called_with(serial)
