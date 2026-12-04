#!/bin/sh
set -eu
umask 077

secret=/run/secrets/qualification-unlock
test -s "$secret"
test -r "$secret"
test "$(stat -c '%u:%a' "$secret")" = "10002:400"
test -w "$HOME"
test -w "$XDG_RUNTIME_DIR"

dbus-daemon --session --nofork --address="$DBUS_SESSION_BUS_ADDRESS" &
bus=$!
trap 'kill "$bus" 2>/dev/null || true' EXIT
for _ in 1 2 3 4 5; do
    test ! -S /session/bus || break
    sleep 1
done
test -S /session/bus
timeout 10s gnome-keyring-daemon --unlock --components=secrets < "$secret" >/dev/null
timeout 10s dbus-send --session --print-reply --dest=org.freedesktop.secrets \
    /org/freedesktop/secrets org.freedesktop.Secret.Service.ReadAlias string:default \
    | grep -q '/org/freedesktop/secrets/collection/login'
timeout 10s dbus-send --session --print-reply --dest=org.freedesktop.secrets \
    /org/freedesktop/secrets/collection/login org.freedesktop.DBus.Properties.Get \
    string:org.freedesktop.Secret.Collection string:Locked | grep -q 'boolean false'

touch /session/keyring-ready
wait "$bus"
