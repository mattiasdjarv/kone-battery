# kone-battery

Battery monitor for the Roccat Kone Pro Air on Linux.

I couldn't find anything that worked so I made this script. In 2.4GHz wireless
mode (and over a USB cable), the mouse exposes battery and charging state over
a vendor HID interface that `upower` does not read. `kone-daemon` listens to it,
queries it for the current state, and writes the latest value to a per-user
cache file. The other scripts read that file and put the value in a status bar,
a tmux status line, a terminal command, or a desktop notification.

It works for me. That is about all I can promise.

## Dependencies

- Python `hidapi` module. `install.sh` checks for it and tells you how to
  install it on common distros (or tries pip on unknown ones).
- `notify-send`, only for `kone-notify` notifications

## Install

    git clone https://github.com/mattiasdjarv/kone-battery.git
    cd kone-battery
    ./install.sh

The installer copies the scripts to `~/.local/bin/`, checks for `hidapi`, and
offers to set up a systemd user service (default no) and a udev rule (defaults
to yes only if it detects your user cannot read the HID node, otherwise no).

Options: `--yes` (non-interactive), `--no-systemd`, `--no-udev`, and `--help`.
`PREFIX=...` changes the install prefix.

    ./uninstall.sh

`uninstall.sh` also accepts `--yes`.

## Autostart

`kone-daemon` must be running for the rest of the scripts to work. Pick one.

systemd user service (the installer can do this for you):

    mkdir -p ~/.config/systemd/user
    cp kone-daemon.service ~/.config/systemd/user/
    systemctl --user daemon-reload
    systemctl --user enable --now kone-daemon.service

Window manager, no systemd. Hyprland:

    exec-once = ~/.local/bin/kone-daemon

i3 / sway:

    exec ~/.local/bin/kone-daemon &

GNOME: drop a `.desktop` file into `~/.config/autostart/`.

Re-running `install.sh` with the systemd option reloads and restarts the
service so updated scripts take effect.

## Scripts

| Script        | Purpose                                                                 |
| ------------- | ----------------------------------------------------------------------- |
| `kone-daemon` | Background listener and poller. Queries the mouse every 30 seconds and writes the exact battery percentage and charging state to the cache file. |
| `kone-status` | Print the cached status (`48%`, `48% (charging)`, `Charging`, or `No data`), or Waybar JSON with `--waybar`. Works with status bars and one-shot CLI use. |
| `kone-notify` | Desktop notification on low battery / charging start.                  |

The cache file is `$XDG_RUNTIME_DIR/kone_battery_live.txt`, falling back to
`/run/user/<uid>/kone_battery_live.txt` if `XDG_RUNTIME_DIR` is unset or empty.

### Waybar

    "modules-right": ["custom/kone"],
    "custom/kone": {
        "exec": "~/.local/bin/kone-status --waybar",
        "return-type": "json",
        "interval": 5
    }

`--waybar` emits JSON with the percentage wrapped in Pango markup for the
level color, interpolated smoothly across every percentage: deep green at
100%, drifting toward greenish yellow around 30%, orange around 15%, then
red at 0%. The icon and any `(charging)` suffix keep the normal module color.
It also sets a CSS class (`green` at 50%+, `orange` at 20–49%, `red` below
20%, `charging` when charging has no percentage yet, or `nodata`) if you want
to style the module further in `style.css`.

Without `--waybar`, `kone-status` still prints plain text for Polybar,
i3blocks, tmux, and one-shot CLI use.

### Polybar

    [module/kone]
    type = custom/script
    exec = ~/.local/bin/kone-status
    interval = 5

### i3blocks

    [kone]
    command=~/.local/bin/kone-status
    interval=5

### tmux

    set -g status-right '#(kone-status) | %H:%M'

### Command line

    $ kone-status
    48%
    # While charging:
    $ kone-status
    48% (charging)
    # Prints 'No data' if the daemon has not reported yet.

### Low-battery notification

Add `kone-notify` to your autostart. Sends a notification the first time the
battery drops below 20% and once when charging starts (no repeats while the
status stays low/charging). `KONE_LOW_THRESHOLD` (0–100) and
`KONE_POLL_INTERVAL` (seconds, greater than 0) override the defaults; invalid
values make it exit with a clear error. Needs `notify-send`; it exits with an
error if `notify-send` is missing.

## Permissions

If you get a permission error opening `/dev/hidrawN`, install the udev rule:

    sudo cp 99-kone-pro-air.rules /etc/udev/rules.d/
    sudo udevadm control --reload-rules
    sudo udevadm trigger

The rule covers both the wireless dongle (`1e7d:2c8e`) and USB cable mode
(`1e7d:2c92`). Then unplug and replug the dongle or cable so the rule applies.

## Compatibility

I only have the Roccat Kone Pro Air, so that is all I know this works with.
The protocol is undocumented and the daemon matches the vendor HID interfaces
for the wireless dongle (`1e7d:2c8e`) and USB cable mode (`1e7d:2c92`); other
mice in the Kone family might work too. If you try one, open an issue and let
me know.

Battery level is not limited to 10% steps: the mouse's battery reply carries
both an exact percentage and a coarse 10%-step level. `kone-daemon` reports
the exact percentage (1% resolution) and falls back to the 10%-step value only
if the exact reading is unavailable. Charging state is read from the same
battery reply, so while charging the status includes both (`48% (charging)`).
The original implementation read only the coarse 10% byte.

## Troubleshooting

If `kone-status` says `No data`:

- The mouse sleeps after inactivity and ignores battery queries while asleep.
  Move it to wake it; the daemon queries the battery on connect and every 30
  seconds afterwards, and also listens for unsolicited packets.
- If it still shows `No data`, turn the mouse off and on, or unplug and replug
  the dongle/cable.
- Check it is running: `pgrep -fl kone-daemon` or `systemctl --user status kone-daemon`
- Read the logs: `journalctl --user -u kone-daemon -n 50` (systemd) or your window manager's startup log (WM autostart)

## Tests

    python3 -m unittest discover -s tests

## License

MIT.
