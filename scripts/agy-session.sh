#!/bin/sh
# Run "$@" with an AGY profile in the provider volume and an unlocked GNOME keyring.
# AGY keeps its login in the Secret Service. Without the unlock secret the command still
# runs, only AGY cannot sign in.
set -u
umask 077

secret="${ASR_AGY_KEYRING_SECRET:-/run/secrets/agy-keyring-unlock}"
profile="${ASR_PROVIDER_DIR:-/var/lib/asr-studio/provider}/agy"
run="${TMPDIR:-/tmp}/agy-run"

if mkdir -p "$profile/config" "$profile/data" "$profile/state" "$run" \
    && chmod 0700 "$profile" "$run"; then
    export HOME="$profile" XDG_CONFIG_HOME="$profile/config" XDG_DATA_HOME="$profile/data" \
        XDG_STATE_HOME="$profile/state" XDG_RUNTIME_DIR="$run" \
        DBUS_SESSION_BUS_ADDRESS="unix:path=$run/bus"
    if [ ! -s "$secret" ]; then
        echo "agy-session: no keyring secret at $secret; AGY login unavailable" >&2
    elif dbus-daemon --session --fork --address="$DBUS_SESSION_BUS_ADDRESS" >/dev/null \
        && timeout 10s gnome-keyring-daemon --unlock --components=secrets <"$secret" >/dev/null; then
        :
    else
        echo "agy-session: keyring unlock failed; AGY login unavailable" >&2
    fi
else
    echo "agy-session: cannot create $profile; AGY login unavailable" >&2
fi
exec "$@"
