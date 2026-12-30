import logging
import RPi.GPIO as GPIO
import time

# Each relay uses consecutive pins for start and stop. Persisted events use the start pin.
START_PINS = (22, 24)

log = logging.getLogger(__name__)


def setup():
    """
    Initiliaze the GPIO pins for the relay board
    """
    GPIO.setmode(GPIO.BCM)
    for pin in START_PINS:
        GPIO.setup(pin, GPIO.OUT, initial=GPIO.HIGH)
        GPIO.setup(pin + 1, GPIO.OUT, initial=GPIO.HIGH)


def clean():
    """
    Reset the GPIO pins
    """
    GPIO.cleanup()


def start(place):
    """
    Start the heating
    @param place: start pin of the relay to turn on
    """
    if place not in START_PINS:
        raise ValueError
    log.info("start: relay %s", place)
    GPIO.output(place, GPIO.LOW)
    time.sleep(0.2)
    GPIO.output(place, GPIO.HIGH)


def stop(place):
    """
    Stop the heating
    @param place: start pin of the relay to turn off
    """
    if place not in START_PINS:
        raise ValueError
    log.info("stop: relay %s", place)
    GPIO.output(place + 1, GPIO.LOW)
    time.sleep(0.2)
    GPIO.output(place + 1, GPIO.HIGH)
