# Handoff: update notification for extension and server

Status: discussion only, no code. Project: asr-studio. Repo: `nguyencanhtrung/asr-studio`. Latest release: v0.2.6.

## Request

User asked: can the extension or server update automatically when a new GitHub release ships?

## Facts verified

- Extension: Chrome MV3, `extensions/chrome/manifest.json` version `0.2.6`, stable `key`, permissions include `alarms`, `storage`. `optional_host_permissions` covers localhost and `https://*/*`.
- Users install it with **Load unpacked** (`extensions/chrome/README.md`, "Updates and verification limits"). Chrome never auto-updates unpacked extensions. An extension cannot replace its own files.
- `docs/chrome-extension-distribution-research.md` sets the scope: internal extension, **no Chrome Web Store**, unpacked + versioned bundle + SHA-256. Self-hosted CRX works without policy only on Linux. Windows/macOS need enterprise policy. Its A2 section defines the safe update order: stop capture, wait for upload ACK, replace the whole install directory, reload.
- Release assets: `asr-studio-extension-vX.Y.Z.zip`, `.zip.sha256`, `.zip.metadata.json`, plus source tarballs and evidence.
- Server: Docker Compose (`compose.yaml`), image `ghcr.io/nguyencanhtrung/asr-studio`. App container runs `read_only`, `cap_drop: ALL`, `no-new-privileges`, and has no docker socket.
- Install/upgrade flow (`docs/user-guide.md`): check out the release tag, set `ASR_IMAGE=asr-studio:vX.Y.Z` (or a GHCR tag), run `./scripts/start.sh --pull`. `--pull` rejects `local`, `latest` and `edge`.
- The `--offline` mode exists. The network docs keep the external egress allowlist empty.
- `EXTENSION_API_VERSION = 1` in `src/asr_studio/extension_auth.py`. The server returns it in `src/asr_studio/extension_routes.py:245`.

## Options rejected

- Server self-update from inside the container: needs the docker socket, which breaks the hardening.
- Watchtower: needs a mutable tag. Compose files and schema can change between tags, so pulling only a new image is unsafe.
- Self-hosted CRX + `update_url`: blocked on Windows/macOS without enterprise policy.
- Chrome Web Store (unlisted): real auto-update, but it conflicts with the documented no-Web-Store scope. Use it only if the user reverses that decision.

## Recommended scope (needs user confirmation before implementing)

1. **Extension notify-only.** The service worker uses `chrome.alarms` (about once a day) to fetch `https://api.github.com/repos/nguyencanhtrung/asr-studio/releases/latest`, compares `tag_name` with `chrome.runtime.getManifest().version`, and stores the result. It shows a badge and a popup link to the release zip and its SHA-256. It needs host permission `https://api.github.com/*`. Prefer an optional permission requested on opt-in. It must not prompt during active capture or upload.
2. **Server notify-only.** The app checks the latest release (cached, opt-in, disabled under `--offline` and when egress is blocked) and shows a banner in the web UI with the upgrade command.
3. **`scripts/update.sh` on the host.** It fetches tags, finds the latest stable `v*` tag, checks it out, sets the versioned `ASR_IMAGE` and runs `./scripts/start.sh --pull`. It refuses a dirty tree. A cron/systemd timer stays optional and documented, not installed.
4. **Optional mismatch warning:** warn when the extension and server versions or `EXTENSION_API_VERSION` are incompatible.

## Open decisions for the user

- Should the update check be opt-in or on by default? Where is the setting?
- Is a new outbound host (`api.github.com`) acceptable given the empty egress allowlist?
- Should the Web Store question be reopened?

## Before coding

Read `AGENTS.md`, `CLAUDE.md`, `CODING_STANDARDS.md`, `docs/agents/development.md`, and `docs/agents/issue-tracker.md` (the tracker is GitHub Issues). Docs are in English and concise. Use a Worktrunk branch (`wt switch --create <branch>`).
