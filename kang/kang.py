#!/usr/bin/python3
# -*- coding: utf-8 -*-

from kang.cms_error import CmsError
import kang.relays
import kang.scheduler
import kang.sim

import datetime
import json
import locale
import logging
import os.path
import pkgutil
import re
import subprocess
import sys
import time

AUTH_FILE = os.path.expanduser("authorized.txt")
CONFIG_FILE = os.path.expanduser("kang.json")
EVENTS_FILE = os.path.expanduser("events.txt")

log = logging.getLogger(__name__)

scheduler_thread = kang.scheduler.SchedulerThread(
    EVENTS_FILE, [kang.relays.start, kang.relays.stop]
)


def is_authorized(sender):
    """
    @return: True if the sender is contained in the authorized file
    """
    with open(AUTH_FILE, "r") as auth_fd:
        return "%s\n" % sender in auth_fd.readlines()


def load_configuration():
    """
    Load and apply the configuration from kang.json
    """
    config = {}
    if os.path.isfile(CONFIG_FILE):
        with open(CONFIG_FILE, "r") as config_fd:
            try:
                config = json.loads(config_fd.read())
            except:
                log.error("Failed to load configuration from %s", CONFIG_FILE)

    global PLACE_NAMES
    PLACE_NAMES = _place_names(config.get("places", DEFAULT_PLACES))

    level = config.get("log_level", "warning")
    all_levels = [logging.DEBUG, logging.INFO, logging.WARNING, logging.ERROR]
    matching = [
        lvl for lvl in all_levels if logging.getLevelName(lvl).lower() == level.lower()
    ]
    logging.basicConfig(
        format="%(asctime)s:%(levelname)s:%(message)s",
        level=matching[0] if matching else logging.WARNING,
    )

    return config


ACCENTS_MAP = {
    "[éèêë]": "e",
    "[àâ]": "a",
}

ACCENTED_MONTHS = {
    "fevrier": "février",
    "aout": "août",
    "decembre": "décembre",
}


def _normalize(text):
    text = text.strip().lower()
    for pattern, repl in ACCENTS_MAP.items():
        text = re.sub(pattern, repl, text)
    return re.sub(" +", " ", text)


def _place_names(places):
    """Validate display names without allowing configuration to change the wiring."""
    pins = kang.relays.START_PINS
    if not isinstance(places, dict) or set(places) != {str(pin) for pin in pins}:
        raise ValueError(f"places must specify a name for each relay in {pins}")
    names = {}
    for pin in pins:
        name = places[str(pin)]
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"places must have a non-empty name for relay {pin}")
        names[pin] = name.strip()
    if len({_normalize(name) for name in names.values()}) != len(names):
        raise ValueError("places must have distinct names")
    return names


DEFAULT_PLACES = json.loads(pkgutil.get_data("kang", "places.json"))
PLACE_NAMES = _place_names(DEFAULT_PLACES)


class UnknownPlaceError(ValueError):
    pass


COMMANDS = [
    {
        "pattern": re.compile("^(?:demarrer?|allumer?)$", re.IGNORECASE),
        "fn": "start_heating",
        "command": "Démarrer",
        "help": "démarre le chauffage dans tous les lieux",
        "help_group": "demarrer",
    },
    {
        "pattern": re.compile(
            r"^(?:demarrer?|allumer?)(?: +dans +(?P<place>.+))? +le +(?P<day>[0-9]{1,2})(?:[ /]+(?P<month>\w+|[0-9]{1,2})(?:[ /]+(?P<year>20[0-9]{2}))?)? +a +(?P<hour>[0-9]{1,2}) *[h:](?: *(?P<min>[0-9]{1,2}))? +pendant +(?P<duration>[0-9]+) *[h:](?: *(?P<duration_minutes>[0-9]{1,2}))?$",
            re.IGNORECASE,
        ),
        "fn": "schedule_heating",
        "command": "Démarrer dans ... le ... à ... pendant ...h...",
        "help": "Programme le chauffage",
        "help_group": "programmer",
    },
    {
        "pattern": re.compile(
            r"^annuler?(?: dans (?P<place>.+))? le (?P<day>[0-9]{1,2})(?:[ /](?P<month>\w+|[0-9]{1,2})(?:[ /](?P<year>20[0-9]{2}))?)? a (?P<hour>[0-9]{1,2})[h:](?:(?P<min>[0-9]{1,2}))? pendant (?P<duration>[0-9]+) *[h:](?: *(?P<duration_minutes>[0-9]{1,2}))?$",
            re.IGNORECASE,
        ),
        "fn": "cancel_heating",
        "command": "Annuler dans ... le ... à ... pendant ...h...",
        "help": "Annule la programmation du chauffage",
        "help_group": "programmer",
    },
    {
        "pattern": re.compile(
            "^(?:demarrer?|allumer?) dans (?P<place>.+)$", re.IGNORECASE
        ),
        "fn": "start_heating",
        "command": "Démarrer dans {places}",
        "help": "démarre le chauffage dans un lieu",
        "help_group": "demarrer",
    },
    {
        "pattern": re.compile("^(?:arreter?|eteindre|eteind)$", re.IGNORECASE),
        "fn": "stop_heating",
        "command": "Arrêter",
        "help": "arrête le chauffage dans tous les lieux",
        "help_group": "arreter",
    },
    {
        "pattern": re.compile(
            "^(?:arreter?|eteindre|eteind) dans (?P<place>.+)$", re.IGNORECASE
        ),
        "fn": "stop_heating",
        "command": "Arrêter dans {places}",
        "help": "arrête le chauffage dans un lieu",
        "help_group": "arreter",
    },
    {
        "pattern": re.compile("^(?:programmation|lister)$", re.IGNORECASE),
        "fn": "list_events",
        "command": "Lister",
        "help": "Liste des commandes programmées",
        "help_group": "programmer",
    },
    {
        "pattern": re.compile(
            r"^ajouter? (\+?[0-9. -]+) aux numeros autorises$", re.IGNORECASE
        ),
        "fn": "add_authorized",
        "command": "Ajouter 06... aux numéros autorisés",
        "help": "autorise le numéro à utiliser le système",
        "help_group": "administrer",
    },
    {
        "pattern": re.compile(
            r"^supprimer? (\+?[0-9. -]+) des numeros autorises$", re.IGNORECASE
        ),
        "fn": "remove_authorized",
        "command": "Supprimer 06... des numéros autorisés",
        "help": "ne plus autoriser le numéro à utiliser le système",
        "help_group": "administrer",
    },
    {
        "pattern": re.compile(r"^lister? les numeros autorises$", re.IGNORECASE),
        "fn": "list_authorized",
        "command": "Lister les numéros autorisés",
        "help": "lister les numéros autorisés à utiliser le système",
        "help_group": "administrer",
    },
    {
        "pattern": re.compile(r"^afficher l'heure$", re.IGNORECASE),
        "fn": "show_date",
        "command": "Afficher l'heure",
        "help": "Afficher la date et l'heure du système",
        "help_group": "administrer",
    },
    {
        "pattern": re.compile(r"^version$", re.IGNORECASE),
        "fn": "version",
        "command": "Afficher la version",
        "help": "Afficher la version du système",
        "help_group": "administrer",
    },
    {
        "pattern": re.compile("^(?:aide|help)(?: ([a-z]+))?$", re.IGNORECASE),
        "fn": "help",
        "command": "Aide ...",
        "help": "Fourni de l'aide sur une commande",
    },
    {
        "pattern": re.compile("^merci$", re.IGNORECASE),
        "fn": "thanks",
    },
]


def version(dest):
    """
    The running version of the code.
    """
    path = os.path.dirname(os.path.abspath(__file__))
    try:
        version_file = open(os.path.join(path, "VERSION"))
        version = version_file.read().strip()
    except:
        # Couldn't read the version file, use the last git commit id
        process = subprocess.run(
            ["git", "show", "--format=%h", "-s"],
            capture_output=True,
            cwd=path,
            text=True,
        )
        if process.returncode != 0:
            version = "unknown version"
        else:
            version = process.stdout.strip()
    return kang.sim.Sms(dest, version)


def thanks(dest):
    """
    Be polite
    """
    return kang.sim.Sms(dest, "De rien !")


def help(dest, matcher):
    """
    Display the help in a returned SMS

    :param dest: number to send the SMS to
    """
    commands_help = {
        f"- Aide {cmd.get('help_group')}" for cmd in COMMANDS if cmd.get("help_group")
    }
    if matcher.group(1):
        group = _normalize(matcher.group(1))
        places = " ou ".join(PLACE_NAMES.values())
        commands_help = [
            "- " + cmd["command"].format(places=places)
            for cmd in COMMANDS
            if cmd.get("help_group") == group
        ]

    message = "Taper une des {} commandes suivantes:\n{}".format(
        len(commands_help), "\n".join(commands_help)
    )
    return kang.sim.Sms(dest, message)


def _get_places(matcher):
    """
    Convert the text sent by the user into a known place
    """
    if not matcher or matcher.group("place") is None:
        return list(PLACE_NAMES)
    for pin, name in PLACE_NAMES.items():
        if _normalize(name) == matcher.group("place"):
            return [pin]
    raise UnknownPlaceError


def _get_date_time(matcher):
    """
    Parse the input date into a struct_time
    """
    now = time.localtime()
    day = int(matcher.group("day"))
    month = matcher.group("month") or now.tm_mon
    try:
        month = int(month)
    except ValueError:
        month = time.strptime(ACCENTED_MONTHS.get(month, month), "%B").tm_mon
    year = int(matcher.group("year") or now.tm_year)

    hour = int(matcher.group("hour"))
    minute = int(matcher.group("min") or "0")

    return time.mktime((year, month, day, hour, minute, 0, 0, 1, -1))


def _format_places(places):
    """
    Convert the places into user-readable strings
    """
    return [PLACE_NAMES[place] for place in places]


def start_heating(dest, matcher=None):
    """
    Trigger the heating start or schedule it

    :param dest: the number sending the command
    :param matcher: the regexp matcher with the groups
    """
    places = _get_places(matcher)
    for place in places:
        kang.relays.start(place)

    return kang.sim.Sms(
        dest, "Démarré dans {}".format(", ".join(_format_places(places)))
    )


def stop_heating(dest, matcher=None):
    """
    Trigger the heating stop

    :param dest: the number sending the command
    :param matcher: the regexp matcher with the groups
    """
    places = _get_places(matcher)
    for place in places:
        kang.relays.stop(place)

    return kang.sim.Sms(
        dest, "Arrêté dans {}".format(", ".join(_format_places(places)))
    )


def schedule_heating(dest, matcher):
    """
    Schedule the start and stop of the heating

    :param dest: the number sending the command
    :param matcher: the regexp matcher with the groups
    """
    places = _get_places(matcher)
    start_time = _get_date_time(matcher)

    # Heating duration
    duration = int(matcher.group("duration"))
    duration_minutes = int(matcher.group("duration_minutes") or "0")
    stop_time = start_time + duration * 3600 + duration_minutes * 60

    for place in places:
        scheduler_thread.enterabs(start_time, 0, kang.relays.start, argument=(place,))
        scheduler_thread.enterabs(stop_time, 0, kang.relays.stop, argument=(place,))

    return kang.sim.Sms(
        dest, "Programmé dans {}".format(", ".join(_format_places(places)))
    )


def cancel_heating(dest, matcher):
    """
    Cancel the start and stop of the heating

    :param dest: the number sending the command
    :param matcher: the regexp matcher with the groups
    """
    places = _get_places(matcher)
    start_time = _get_date_time(matcher)

    # Heating duration
    duration = int(matcher.group("duration"))
    duration_minutes = int(matcher.group("duration_minutes") or "0")
    stop_time = start_time + duration * 3600 + duration_minutes * 60

    errors = {}
    for place in places:
        try:
            scheduler_thread.cancel(start_time, kang.relays.start, argument=(place,))
        except ValueError:
            place_errors = errors.get(place, [])
            place_errors.append(
                time.strftime("%d/%m/%Y %H:%M", time.localtime(start_time))
            )
            errors[place] = place_errors

        try:
            scheduler_thread.cancel(stop_time, kang.relays.stop, argument=(place,))
        except ValueError:
            place_errors = errors.get(place, [])
            place_errors.append(
                time.strftime("%d/%m/%Y %H:%M", time.localtime(stop_time))
            )
            errors[place] = place_errors

    if errors:
        error_messages = [
            "- {}: {}\n".format(_format_places([place])[0], ", ".join(errors[place]))
            for place in errors.keys()
        ]
        return kang.sim.Sms(dest, "Annulé sauf:\n{}".format(",".join(error_messages)))
    return kang.sim.Sms(dest, "Démarrage et arrêt annulés")


def cut(l, n):
    n = max(1, n)
    return [l[i : i + n] for i in range(0, len(l), n)]


def list_events(dest):
    """
    List the scheduled events

    :param dest: the number sending the command
    """
    events = scheduler_thread.events
    if events:
        name_map = {
            kang.relays.start: "démarrer",
            kang.relays.stop: "arrêter",
        }
        messages = []
        chunks = cut(events, 4)
        for i, batch in enumerate(chunks):
            events_message = [
                "- {}: {} - {}".format(
                    time.strftime("%d/%m/%Y %H:%M", time.localtime(event.time)),
                    name_map[event.action],
                    "".join(_format_places(event.argument)),
                )
                for event in batch
            ]
            messages.append(
                kang.sim.Sms(
                    dest,
                    "Programmation {}/{}:\n{}".format(
                        i + 1, len(chunks), "\n".join(events_message)
                    ),
                )
            )
        return messages
    return kang.sim.Sms(dest, "Aucune programmation")


def add_authorized(dest, matcher):
    """
    Add a number to the authorized file

    :param dest: the number sending the command
    :param matcher: the regexp matcher with the groups
    """
    new_number = re.sub("[ .-]", "", matcher.group(1))
    if new_number.startswith("00"):
        new_number = "+{}".format(new_number[2:])
    if not new_number.startswith("+"):
        new_number = "+33{}".format(new_number.lstrip("0"))

    log.debug("Adding number {} to authorized".format(new_number))

    with open(AUTH_FILE, "r+") as auth_fd:
        all_numbers = auth_fd.readlines()
        if "{}\n".format(new_number) in all_numbers:
            return kang.sim.Sms(dest, "Numéro déjà autorisé")

        all_numbers.append("{}\n".format(new_number))
        auth_fd.seek(0)
        auth_fd.write("".join(all_numbers))
        auth_fd.truncate()
    return kang.sim.Sms(dest, "Numéro ajouté")


def remove_authorized(dest, matcher):
    """
    Remove a number from the authorized file

    :param dest: the number sending the command
    :param matcher: the regexp matcher with the groups
    """
    number = re.sub("[ .-]", "", matcher.group(1))
    if number.startswith("00"):
        number = "+{}".format(number[2:])
    if not number.startswith("+"):
        number = "+33{}".format(number.lstrip("0"))

    log.debug("Removing number {} from authorized".format(number))

    with open(AUTH_FILE, "r+") as auth_fd:
        all_numbers = auth_fd.readlines()
        if "{}\n".format(number) not in all_numbers:
            return kang.sim.Sms(dest, "Numéro déjà pas autorisé")

        all_numbers.remove("{}\n".format(number))
        auth_fd.seek(0)
        auth_fd.write("".join(all_numbers))
        auth_fd.truncate()
    return kang.sim.Sms(dest, "Numéro supprimé")


def list_authorized(dest):
    """
    List the authorized numbers

    :param dest: the number sending the command
    :param matcher: the regexp matcher with the groups
    """

    log.debug("Listing authorized numbers")

    with open(AUTH_FILE, "r+") as auth_fd:
        all_numbers = [
            line.strip()
            for line in auth_fd.readlines()
            if line.strip() != "" and not line.startswith("#")
        ]
        messages = []
        chunks = cut(all_numbers, 10)
        for i, batch in enumerate(chunks):
            message_body = ["- " + number for number in batch]
            messages.append(
                kang.sim.Sms(
                    dest,
                    "Numéros autorisés {}/{}:\n{}".format(
                        i + 1, len(chunks), "\n".join(message_body)
                    ),
                )
            )
        return messages


def show_date(dest):
    """
    Output the current date and time of the system
    """
    now = datetime.datetime.now().isoformat(sep=" ", timespec="seconds")
    return kang.sim.Sms(dest, now)


def process_command(sms, sim):
    """
    Process the received message and trigger the proper action
    """
    message = _normalize(sms.message)

    processed = False
    for cmd in COMMANDS:
        matcher = cmd["pattern"].fullmatch(message)
        if matcher:
            processed = True
            if cmd["pattern"].groups > 0:
                try:
                    response = globals()[cmd["fn"]](sms.number, matcher)
                except UnknownPlaceError:
                    response = kang.sim.Sms(sms.number, "Lieu inconnu")
            else:
                response = globals()[cmd["fn"]](sms.number)

            # Send the response SMS if needed
            if response and isinstance(response, list):
                for message in response:
                    try:
                        message.send(sim)
                    except CmsError as err:
                        log.error("Failed to send SMS to %s: %s", message.number, err)
            else:
                try:
                    response.send(sim)
                except CmsError as err:
                    log.error("Failed to send SMS to %s: %s", response.number, err)
            break
    if not processed:
        kang.sim.Sms(
            sms.number,
            "Commande inconnue, envoyer 'aide' pour vérifier les commandes disponibles",
        )


def setTime(ts):
    """
    Set the system time. Requires running as root

    @param ts: the timestamp
    """
    process = subprocess.run(
        ["date", ts.strftime("%m%d%H%M%y.%S")], capture_output=True
    )
    if process.returncode != 0:
        logging.error("Failed to set date: %s", process.stderr)


def main():
    locale.setlocale(locale.LC_ALL, "fr_FR.utf-8")
    config = load_configuration()
    log.info("Starting")
    sim = kang.sim.setup()
    kang.relays.setup()

    # Set the time from the GSM network
    now = kang.sim.getTime(sim)
    if now:
        setTime(now)

    scheduler_thread.start()

    ret = 0
    while True:
        sms = None
        try:
            ids = kang.sim.getAllSmsIds(sim)
            for idx in ids:
                try:
                    sms = kang.sim.Sms.read(sim, idx)
                    if is_authorized(sms.number):
                        process_command(sms, sim)
                    else:
                        log.info("Unauthorized message from %s", sms.number)
                finally:
                    # Remove the message to avoid processing twice
                    # Also remove if the message triggered an error while processing
                    kang.sim.Sms.delete(sim, idx)

                # How frequent do we need to check? are 15s OK?
                time.sleep(15)
        except KeyboardInterrupt:
            log.warning("Stopped by user")
            break
        except Exception as err:
            log.debug("admins {}".format(config.get("admins", [])))
            message = (
                "Erreur inattendue: veuillez consulter les logs.\n > {}: {}".format(
                    type(err).__name__, err
                )
            )
            for admin in config.get("admins", []):
                try:
                    kang.sim.Sms(admin, message).send(sim)
                except CmsError as cms_err:
                    log.error("Failed to send SMS to %s: %s", admin, cms_err)
            # We want to stay alive as much as possible, log errors and continue
            log.exception("Unexpected error")

    scheduler_thread.stop()
    scheduler_thread.join()
    kang.relays.clean()
    sim.close()
    sys.exit(ret)


if __name__ == "__main__":
    main()
