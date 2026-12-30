import json
from unittest.mock import MagicMock, call, patch

import pytest

import kang.kang

NUMBER = "+33123456789"


@pytest.fixture
def configure(tmp_path, monkeypatch):
    config_file = tmp_path / "kang.json"
    monkeypatch.setattr(kang.kang, "CONFIG_FILE", str(config_file))
    monkeypatch.setattr(kang.kang, "PLACE_NAMES", {})

    def load(config):
        config_file.write_text(json.dumps(config))
        kang.kang.load_configuration()

    return load


@patch("kang.sim.Sms")
@patch("kang.relays.start")
@patch("kang.relays.stop")
def test_custom_places(stop, start, sms, configure, make_sms):
    configure({"places": {"24": "le bureau", "22": "la véranda"}})
    serial = MagicMock()
    kang.kang.process_command(make_sms(NUMBER, "Démarrer dans LA  VERANDA"), serial)
    start.assert_called_once_with(22)
    sms.assert_called_once_with(NUMBER, "Démarré dans la véranda")
    sms.return_value.send.assert_called_once_with(serial)

    kang.kang.process_command(make_sms(NUMBER, "Arrêter"), serial)
    assert stop.call_args_list == [call(22), call(24)]
    sms.assert_called_with(NUMBER, "Arrêté dans la véranda, le bureau")

    kang.kang.process_command(make_sms(NUMBER, "Démarrer dans le hall"), serial)
    start.assert_called_once_with(22)
    sms.assert_called_with(NUMBER, "Lieu inconnu")

    kang.kang.process_command(make_sms(NUMBER, "Aide démarrer"), serial)
    assert "Démarrer dans la véranda ou le bureau" in sms.call_args[0][1]


def test_legacy_configuration(configure):
    configure({"log_level": "warning"})
    assert kang.kang.PLACE_NAMES == {22: "l'église", 24: "le hall"}


@patch("kang.sim.Sms")
@patch("kang.kang.scheduler_thread")
def test_scheduled_place(scheduler, sms, configure, make_sms):
    configure({"places": {"22": "la cuisine", "24": "le bureau"}})
    serial = MagicMock()
    command = "dans le bureau le 01/02/2030 à 12:34 pendant 1h"
    kang.kang.process_command(make_sms(NUMBER, "Démarrer " + command), serial)
    assert scheduler.enterabs.call_count == 2
    for args, kwargs in scheduler.enterabs.call_args_list:
        assert kwargs["argument"] == (24,)
    sms.assert_called_with(NUMBER, "Programmé dans le bureau")

    scheduler.events = [MagicMock(time=0, action=kang.relays.start, argument=(24,))]
    kang.kang.process_command(make_sms(NUMBER, "Lister"), serial)
    assert "démarrer - le bureau" in sms.call_args[0][1]

    kang.kang.process_command(make_sms(NUMBER, "Annuler " + command), serial)
    assert scheduler.cancel.call_count == 2
    for args, kwargs in scheduler.cancel.call_args_list:
        assert kwargs["argument"] == (24,)


@pytest.mark.parametrize(
    "places",
    [
        None,
        {"22": "la cuisine"},
        {"22": "la cuisine", "23": "le bureau"},
        {"22": "la cuisine", "24": " "},
        {"22": 123, "24": "le bureau"},
        {"22": "La Véranda", "24": " la  veranda "},
    ],
)
def test_invalid_places(configure, places):
    with pytest.raises(ValueError, match="places"):
        configure({"places": places})


@patch("kang.relays.time.sleep")
@patch("kang.relays.GPIO")
def test_relay_wiring(gpio, sleep):
    kang.relays.setup()
    assert gpio.setup.call_args_list == [
        call(pin, gpio.OUT, initial=gpio.HIGH) for pin in (22, 23, 24, 25)
    ]
    for pin in (22, 24):
        kang.relays.start(pin)
        kang.relays.stop(pin)
    assert gpio.output.call_args_list == [
        call(pin, level)
        for pin in (22, 23, 24, 25)
        for level in (gpio.LOW, gpio.HIGH)
    ]
    with pytest.raises(ValueError):
        kang.relays.start(23)
