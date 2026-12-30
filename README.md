A [kang (炕)](https://en.wikipedia.org/wiki/Kang_bed-stove) is a heating system in northern China.
This project is a project used to remote control a heating system using SMS.

# Dependencies #

Rasbian dependencies:

* python3-serial
* python3-rpi.gpio

Installing:

```
sudo pip install .
cp kang.json /home/pi
cp authorized.txt /home/pi
cp kang.service.example kang.service
```

Add the administrator phone number to the `kang.json` `admins` property.
Also add at least one phone number allowed to control the system using SMS in the `authorized.txt` file.

To rename the two heated areas, add a `places` object to `kang.json`.
Each key is the start pin of an existing relay. The wiring and saved events stay the same.

```json
{
    "places": {
        "22": "la véranda",
        "24": "le bureau"
    }
}
```

Use two distinct, non-empty names including any article. For example,
`Démarrer dans la veranda` selects relay 22 and the reply uses `la véranda`.
Commands without a place still apply to both relays. If `places` is omitted,
the original names in [places.json](kang/places.json) are used.

Enable the service to be started when the raspberry pi starts:

```
sudo systemctl enable --now $PWD/kang.service
```

Accessing the logs:

```
journalctl -u kang
```

Note that the kang process needs to run as root since it sets the date and time of the system when starting.
