#!/bin/sh
# Exercise the release executable in a network-disabled, disposable Linux runtime.
set -eu

if [ "$#" -ne 4 ]; then
    echo "Usage: offline.sh IMAGE ARCHITECTURE RELEASE_ARCHIVE NEW_EVIDENCE_DIRECTORY" >&2
    exit 2
fi
image=$1
architecture=$2
archive=$3
evidence=$4
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
root=$(CDPATH='' cd -- "$here/../.." && pwd -P)
case "$architecture" in
    amd64 | arm64) ;;
    *) echo "Unsupported architecture" >&2; exit 2 ;;
esac
umask 077
mkdir -- "$evidence"
evidence=$(cd -- "$evidence" && pwd -P)
python3 "$here/qualification.py" install "$architecture" "$archive" "$evidence/vendor" > "$evidence/install.json"
cat "$evidence/install.json"
# A bind-mounted binary needs execute traversal by the isolated UID. Docker
# mounts the file directly, so host evidence directories stay private.
cid="$evidence/container-id"
cleanup() {
    if [ -s "$cid" ]; then
        container=$(cat "$cid")
        if [ "$(docker container inspect --format '{{index .Config.Labels "dev.asr-studio.issue"}}' "$container" 2>/dev/null)" = 314 ]; then
            timeout 10s docker rm -f "$container" >> "$evidence/removed-container-id"
        fi
    fi
}
trap cleanup EXIT
trap 'exit 130' HUP INT TERM
timeout -k 5s 55s docker run --pull=never --init --network none --read-only \
    --cidfile "$cid" --label dev.asr-studio.issue=314 \
    --user 10002:10002 --group-add 10001 --cap-drop ALL --security-opt no-new-privileges \
    --pids-limit 128 --env PYTHONPATH=/validation --workdir /session \
    --tmpfs /profile:rw,noexec,nosuid,nodev,uid=10002,gid=10002,mode=0700,size=64m \
    --tmpfs /session:rw,noexec,nosuid,nodev,uid=10002,gid=10002,mode=0700,size=32m \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,mode=1777,size=64m \
    --mount "type=bind,src=$evidence/vendor/agy,dst=/opt/vendor/agy,readonly" \
    --mount "type=bind,src=$here,dst=/job-tools,readonly" \
    --mount "type=bind,src=$root/src/asr_studio/notes_document.py,dst=/validation/asr_studio/notes_document.py,readonly" \
    --entrypoint /usr/bin/python3 "$image" /job-tools/qualification.py offline \
    > "$evidence/result.json"
cat "$evidence/result.json"
