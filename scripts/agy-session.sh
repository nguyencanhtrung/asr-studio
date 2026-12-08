#!/bin/sh
# Run "$@" with an AGY profile in the provider volume and an unlocked GNOME keyring.
# AGY keeps its login in the Secret Service. Without the unlock secret the command still
# runs, only AGY cannot sign in.
set -u
umask 077

# Fail open: defaults keep `set -u` from exiting before exec when compose env is missing.
: "${HOME:=/tmp}"
: "${XDG_CONFIG_HOME:=$HOME/.config}"
: "${XDG_DATA_HOME:=$HOME/.local/share}"
: "${XDG_STATE_HOME:=$HOME/.local/state}"
: "${XDG_RUNTIME_DIR:=$HOME/run}"
: "${DBUS_SESSION_BUS_ADDRESS:=unix:path=$XDG_RUNTIME_DIR/bus}"
export HOME XDG_CONFIG_HOME XDG_DATA_HOME XDG_STATE_HOME XDG_RUNTIME_DIR DBUS_SESSION_BUS_ADDRESS

secret="${ASR_AGY_KEYRING_SECRET:-/run/secrets/agy-keyring-unlock}"
# HOME, XDG_* and DBUS_SESSION_BUS_ADDRESS come from compose, so `compose exec` sees them too.
unlocked() {
    dbus-send --session --print-reply --dest=org.freedesktop.secrets \
        /org/freedesktop/secrets/collection/login org.freedesktop.DBus.Properties.Get \
        string:org.freedesktop.Secret.Collection string:Locked 2>/dev/null | grep -q 'boolean false'
}

if ! mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_STATE_HOME" "$XDG_RUNTIME_DIR" \
    || ! chmod 0700 "$HOME" "$XDG_RUNTIME_DIR"; then
    echo "agy-session: cannot create $HOME; AGY login unavailable" >&2
elif [ ! -s "$secret" ]; then
    echo "agy-session: no keyring secret at $secret; AGY login unavailable" >&2
elif dbus-daemon --session --fork --address="$DBUS_SESSION_BUS_ADDRESS" >/dev/null \
    && timeout 10s gnome-keyring-daemon --unlock --components=secrets <"$secret" >/dev/null; then
    unlocked || echo "agy-session: keyring still locked (wrong password?); AGY login unavailable" >&2
else
    echo "agy-session: keyring unlock failed; AGY login unavailable" >&2
fi
exec "$@"
