#!/bin/sh
# Create a fresh, explicitly named synthetic profile. This never performs login.
set -eu
if [ "$#" -ne 4 ]; then
    echo "Usage: create-runtime.sh IMAGE VERIFIED_BINARY NEW_NAME EXISTING_EVIDENCE_DIRECTORY" >&2
    exit 2
fi
image=$1
binary=$(realpath -- "$2")
name=$3
evidence=$(realpath -- "$4")
case "$name" in
    asr-studio-issue314-?*) ;;
    *) echo "Use a unique asr-studio-issue314- name" >&2; exit 2 ;;
esac
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
root=$(CDPATH='' cd -- "$here/../.." && pwd -P)
profile="$name-profile"
secret="$name-unlock"
init="$name-init"
umask 077
for volume in "$profile" "$secret"; do
    if docker volume inspect "$volume" >/dev/null 2>&1; then
        echo "Volume already exists: $volume" >&2
        exit 1
    fi
done
docker volume create --label dev.asr-studio.issue=314 "$profile"
docker volume create --label dev.asr-studio.issue=314 "$secret"
docker create --pull=never --network none --read-only --label dev.asr-studio.issue=314 \
    --name "$init" --user 0 \
    --mount "type=volume,src=$secret,dst=/run/secrets" \
    --mount "type=bind,src=$here/init-secret.py,dst=/init-secret.py,readonly" \
    --entrypoint /usr/bin/python3 "$image" /init-secret.py > "$evidence/runtime-init-id"
timeout 20s docker start -a "$init"
docker create --pull=never --init --read-only --cap-drop ALL --security-opt no-new-privileges \
    --group-add 10001 --pids-limit 128 --label dev.asr-studio.issue=314 --name "$name" \
    --tmpfs /session:rw,noexec,nosuid,nodev,uid=10002,gid=10002,mode=0700,size=32m \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,mode=1777,size=128m \
    --mount "type=volume,src=$profile,dst=/profile" \
    --mount "type=volume,src=$secret,dst=/run/secrets,readonly" \
    --mount "type=bind,src=$binary,dst=/opt/vendor/agy,readonly" \
    --mount "type=bind,src=$here,dst=/job-tools,readonly" \
    --mount "type=bind,src=$root/src/asr_studio/notes_document.py,dst=/validation/asr_studio/notes_document.py,readonly" \
    "$image" > "$evidence/runtime-id"
timeout 20s docker start "$name"
# Record only resource metadata. Inspecting volume contents would expose auth material.
python3 - "$image" "$name" "$evidence" <<'PY'
import json
import subprocess
import sys
from pathlib import Path
image, name, evidence = sys.argv[1:]
evidence = Path(evidence)
def inspect(kind, resource, field):
    args = ["docker", kind, "inspect", "--format", field, resource]
    return subprocess.check_output(args, text=True, timeout=10).strip()
resources = [
    {"type": "image", "id": inspect("image", image, "{{.Id}}"), "status": "built"},
    *(
        {"type": "container", "name": container, "id": inspect("container", container, "{{.Id}}"),
         "status": inspect("container", container, "{{.State.Status}}")}
        for container in (name, f"{name}-init")
    ),
    *(
        {"type": "volume", "id": volume, "status": "created"}
        for volume in (f"{name}-profile", f"{name}-unlock")
    ),
]
(evidence / "resources.json").write_text(json.dumps({
    "owner": "ASR Studio issue 314", "label": "dev.asr-studio.issue=314", "resources": resources,
}, indent=2) + "\n")
PY
