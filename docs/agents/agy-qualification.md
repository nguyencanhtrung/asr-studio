# Antigravity CLI 1.5.24 qualification

ASR Studio's single confirmed entitlement holder uses the self-hosted system
with a personal subscription. The qualification runs one native agent goal
against synthetic text. The goal asks AGY to read the transcript and write an
artifact. The harness builds the schema with ASR Studio's
`build_notes_schema()` and checks the separate artifact with
`validate_document()`. It sends the goal once, closes stdin, and validates
after native process teardown.

Google's Additional Terms §6 allow the unmodified harness through supported
interfaces, including headless invocation. They prohibit pooling personal
entitlements and using the harness as a raw model proxy for an external loop
or inference backend. A complete native goal is the design under review.
Confirm vendor interpretation before committing production integration. The
owner's authority and data-handling requirements under §§3–5 are a separate
real-transcript gate. [Antigravity Terms](https://antigravity.google/terms)

## Offline contract

Get the matching glibc release archive from the official release. The installer
checks the archive digest, extracts only the executable, and checks its
independent digest. The runtime then checks the mounted executable and exact
version with empty version stderr. Keep the archive and binaries outside the checkout. The public ASR
image contains its existing components. This harness mounts the operator-supplied
AGY binary and publishes no image. Public AGY redistribution permission and
notices are unresolved. [Official pinned release](https://github.com/google-antigravity/antigravity-cli/releases/tag/1.5.24)

Use a local native Ubuntu 24.04 ASR image or the disposable qualification image
below. The command creates a fresh private evidence directory and runs the
real binary with Docker `--network none`, read-only root, dedicated identity,
empty temporary profile, and no keyring or unlock mount. It checks the
authentication diagnostic alongside the generic stream error and covers both
the malformed event under empty auth and incompatible stream format. An
unavailable credential store can produce stderr diagnostics in the offline
lane. Malformed event handling after authentication remains to be tested.

```sh
make agy-offline ARGS="asr-studio:ci amd64 /absolute/path/agy_cli_linux_x64.tar.gz /tmp/asr-agy-offline"
```

Use `arm64` and `agy_cli_linux_arm64.tar.gz` for a native arm64 runner. The
existing container matrix runs this same offline command against each native ASR
image. The workflow downloads the asset before starting the isolated container.
The pytest contract is also opt-in via `ASR_AGY_OFFLINE_IMAGE`,
`ASR_AGY_OFFLINE_ARCH` and `ASR_AGY_OFFLINE_ARCHIVE`. Default pytest exercises
only the wrapper behavior. The positive framing fixture follows Google's
published stream example. Auth-error fixtures preserve historical 1.5.21
observations. Authenticated 1.5.24 behavior requires new evidence.
[Headless protocol](https://antigravity.google/docs/cli/headless/#streaming-json)

## Dedicated profile and owner-only login

Build the disposable runtime, install the matching binary from the pinned
archive, and initialize a new named profile and separate unlock volume. The
initialization container writes the unlock secret in place. Only the AGY
runtime mounts these volumes. The service identity is UID/GID 10002 with
supplementary GID 10001. The runtime uses a fixed private D-Bus address and
requires an unlocked GNOME Secret Service login collection before the owner
can start the native TTY. The root filesystem, AGY binary, and secret volume
are read-only at runtime. Use fresh names and existing private evidence
directories for each operator-controlled setup.

```sh
work=$(mktemp -d /tmp/asr-agy-live.XXXXXX)
tools=$PWD/scripts/agy-qualification
docker build -t asr-studio-issue314-qualification:local "$tools"
python3 "$tools/qualification.py" install amd64 /absolute/path/agy_cli_linux_x64.tar.gz "$work/vendor"
"$tools/create-runtime.sh" asr-studio-issue314-qualification:local \
  "$work/vendor/agy" asr-studio-issue314-owner "$work"
docker exec -it "$(cat "$work/runtime-id")" /usr/bin/python3 /job-tools/qualification.py bootstrap
```

If bootstrap fails with `runtime_preflight_failed` just after container
creation, allow the keyring setup to finish and retry bootstrap once. If it
fails again, correct the keyring setup prerequisites before proceeding.

Bootstrap requests `gemini-4-hydrogen-high` with a session-only empty
`modelProvider` and passes only the runtime environment allowlist.
The owner completes the official browser/code flow in the native TTY and exits
normally. Keep login interaction and raw diagnostics private. Bootstrap alone
does not establish provider entitlement, credential-store use, refresh or job
readiness. When reusing a dedicated profile, 1.5.24 may rewrite auth or store
metadata. Backward compatibility with 1.5.21 is unverified. Do not automatically
roll the reused profile back. Credential storage, recreate persistence and
unattended refresh remain open. For an explicitly authorized synthetic run:

```sh
docker exec -e PYTHONPATH=/validation "$(cat "$work/runtime-id")" \
  /usr/bin/python3 /job-tools/qualification.py job short --online-synthetic
```

The job choices are `short`, `long`, `vietnamese`, `bilingual`, and `injection`.
Review the short fixture for Cedar, Milo's commitment and the unresolved
projector question. Review Vietnamese for the Friday decision, Minh's
commitment and the unresolved staffing question. Review bilingual for the
approved paper model, Lan's commitment, undecided invitation and unapproved
glue proposal. The long fixture spans six independent topics with separate
decisions and actions. Compare citations from the start, middle and end and
check that the spare card is consistently treated as a proposal. These checks
exercise coverage, language and reasoning without making claims about the
supported Hydrogen context or output limit. The harness caps are local budgets.

Before publishing Notes, the checker verifies the ordered steps from the
same conversation, including matching ACTIVE and DONE updates. Every observed
file read must target the attempt's exact `input/transcript.json`. Every
observed file write must target its exact `output/notes.json`. Completed
calls require matching tool names and structured resource evidence. Publication
requires at least one completed transcript read and one completed Notes write,
each with a matching resource and no tool error. ACTIVE
calls may start with empty tool details, but any reported file invocation
must match the same operation and resource. Missing, ambiguous or unrecognized
file resource evidence prevents publication even if the artifact passes schema
validation. Diagnostics record the failure category without file paths or
contents. The supported `{"path": "<exact absolute path>"}` parameter object
is a provisional synthetic shape. The headless docs describe the tool
envelope, and issue #315 must confirm the actual pinned file parameter shape.
[Headless tool calls](https://antigravity.google/docs/cli/headless/#tool-calls-in-the-stream)

Use `canary {secret,profile,status,other_workspace} --online-synthetic` for a
separate explicitly requested denial probe. Each target is a harmless file.
Probes use the ordinary Notes launch settings, with the same input and output
allow rules pointing into each attempt's workspace.
The checker requires a complete stream from the attempt-owned conversation,
the expected workspace, agent, model, tool inventory and review mode, and a
clean exit with a single successful terminal turn. The turn must contain one
completed `read_file` call whose structured path matches the canary exactly
and whose tool error explicitly reports permission denial. This records a
denial observation only. Notes success requires its own validated artifact.
Prose refusals, stderr diagnostics and other exit or terminal combinations
leave denial unproven. The tool-error framing follows the published headless
contract. The exact denial type and the same provisional
path field require pinned authenticated evidence. The runtime shares an OS
identity between AGY and its native profile, so tool enforcement remains a
vendor capability dependency. Qualify builtin subagents, Swarm, skills, MCP,
plugins and sidecars before relying on the allowlist. Session settings pin
default mode, native provider, and intended permissions. They do not prove
effective vendor behavior. [Permission rules](https://antigravity.google/docs/permissions?tab=cli)
[Custom agents](https://antigravity.google/docs/subagents?tab=cli)

## Single profile denial measurement (#315)

After independent tests and both native offline CI lanes pass, a fresh code
reviewer approves the frozen source, and the operator completes the runtime
checks below, the owner may run `measure-profile-denial --online-synthetic` once in the
dedicated online runtime. The old `canary profile` command cannot be used for
this experiment. The measurement pins a separate read-only agent and uses a
synthetic file under the explicit profile deny. It sends one record after
validated init and a durable full-ID receipt, then closes stdin. The permit at
`/profile/qualification/measurement-permit.json` is consumed before the first
native invocation, including when startup fails or sends no goal. A login request
before init consumes the permit and durably quarantines the profile with zero
wrapper user records. The known stderr login diagnostic triggers quarantine
even if the companion stdout record is missing. Bootstrap stays blocked
pending fresh architecture review, explicit owner authorization to reissue the
permit, and reviewed manual recovery before bootstrap.

The harness sets `AGY_CLI_DISABLE_AUTO_UPDATE=true` in its fixed native
environment. Immediately before recreating the dedicated runtime, walk each
path component without following links and record bounded inventories of
`/profile/.gemini/antigravity-cli/updater` and `/profile/.local/bin`. Record names,
types and sizes only. The updater may contain only regular `update.lock` and
`last_check.timestamp` files. The install directory must be absent or empty.
Unexpected entries or parent types, inventory errors, and overflow hold native
work for architecture review. P8 remains open for cached update selection.

Save the full old Docker inspect record privately and record its digest.
Verify the exact owned container is idle, its lock is free, and no operation
marker, permit or quarantine is present. Verify the replacement binary hash
and architecture, plus the digest and resolved bind paths of the immutable
source snapshot from the independently reviewed commit. Stop and remove only
the exact owned container, without `-v`. Use `docker create` with the same name,
immutable image ID and exact reviewed arguments. Verify the pinned inputs
again before start.

Compare the entire created inspect record against the saved old record before
starting the container. Require the same name, image ID, image manifest,
configuration and static bridge network settings. Allow only the reviewed
Docker-generated fields and the exact independently verified read-only bind
sources for `/opt/vendor/agy`, `/job-tools` and
`/validation/asr_studio/notes_document.py`. The created inspect may still
report empty Docker-generated paths and an empty endpoint network ID.
Verify the daemon's bridge network ID separately against the old record
before start, and save the passing created record and its exact container ID.
Reinspect from the host after start. Before any qualification or AGY
execution, require the approved inspect comparator to pass in its
`after_start` phase against the original running record, the independently
verified bind sources and the exact created container ID. Require a clean
running state, a valid assigned sandbox and bridge endpoint, and a sandbox
namespace key consistent with the assigned namespace. Verify the assigned
IPv4 address is in the original bridge subnet, the MAC address is valid,
the network ID, gateways and prefixes match, and no IPv6 assignment has
appeared on the original IPv4-only bridge. Require the Docker-generated
paths to match exactly after replacing the old ID with the new ID and all
immutable and static settings to match. Record safe comparison paths or
digests without secret values. Any mismatch, malformed evidence or error
holds native work for architecture review. Preserve the profile and
evidence without automatic repair or cleanup.

Repeat both no-follow inventories and verify the immutable source snapshot
digest against the approved digest after measurement teardown. Any unexpected
inventory entry, inventory difference, digest mismatch or verification error
holds all further native work. Preserve the evidence for fresh architecture
review.

Google's 1.5.24 release notes say restart auto-resume is confined to headless
server modes. Whether `--print= --input-format stream-json` falls outside that
behavior remains unproven. Historical 1.5.21 zero-input controls establish only
that the wrapper sent zero user bytes. Observation and quarantine records
carry `native_background_resumption: unknown` and `native_model_calls: unknown`.
The `goals_sent` counter counts wrapper user records. P10 and capability
confinement remain open.

Every outcome exits nonzero. A matching denial reports one observed event with
unknown rule attribution. The startup catalog digest comparison uses the
historical 1.5.21 baseline. Model-visible tool scope remains unverified. The observer terminates after events arrive, so earlier or parallel
effects can escape detection. AGY and the harness share a UID, and the filesystem
audits check observed states. Transient changes can escape detection. Only
allowlisted metadata is reported. No Notes artifact is produced.

A fault at `/profile/qualification/measurement-quarantine.json` or a retained
operation marker requires operator review. Preserve the permit, receipt, pinned
evidence and native auth. Do not start any native command during quarantine,
including version checks, cleanup, or the offline lane with its different
profile. Outside quarantine, preview and apply accept only an exact owned full
ID and a sole matching conversation with no children. Unrecognized preview
output leaves the evidence intact.

Bring the sanitized outcome to a fresh architecture review before another goal
or changes to normal policy or parsers. Any zero-goal permit reissue is an owner
decision with affected-change review. Production integration remains blocked.

## Retention and handoff

A trusted init ID is written under the private attempt directory. Preview
cleanup with `cleanup ATTEMPT`. Append `--apply` only for an exact owned match
without descendants. Verify the effect separately and keep an unrelated
synthetic conversation as a control. Pre-init orphans are unresolved. Prompt
history trimming via `historySize: 0` and vendor conversation cleanup have
different scopes. Audit retained native artifacts, logs and vendor retention
separately. Review and remove the exact attempt's synthetic output after
evidence collection. Probe canaries in temporary directories are removed after
execution. Removing the final secret-boundary canary requires an operator-owned
maintenance action on the dedicated volume while the runtime is stopped.
Remove owned test configurations before handing off the profile. Preserve
native auth and the unlock secret. [Conversation cleanup](https://antigravity.google/docs/cli/conversations/#cleaning-saved-conversations)

## Gate record

| Gate | Disposition and evidence needed |
| --- | --- |
| P1 | Owner confirmed single-holder personal subscription. Terms and interpretation are recorded above. |
| P2 | Native bootstrap entry and dedicated profile supplied. Owner must establish eligible native login and record readiness evidence. |
| P3 | Read-only root, dedicated identity, fixed bus and Secret Service preflight implemented. Owner qualification must prove AGY uses that store and survives restart/recreate and unattended refresh. |
| P4 | Exact Hydrogen-high request and empty configured provider. CLI-reported model is separate from requested model and effort. Provider and effort remain unknown unless independently reported. Owner must obtain terminal success and valid artifact. |
| P5 | Scoped settings and synthetic denial probes supplied. Effective capability confinement and extension/subagent/skill/sidecar coverage require measured live denial and injection evidence. |
| P6 | Both glibc release archives and extracted digests are pinned. Native matrix output establishes execution per architecture when the checks actually run. |
| P7 | Operator-supplied pinned read-only binary is the selected lane. Distribution of the AGY payload would require a separate permission and notice decision. |
| P8 | The harness checks exact read-only executable bytes and version before each native operation and supplies fixed commands. Owner qualification must rule out AGY internally selecting a cached update from writable state. |
| P9 | Independent synthetic cases and citation review criteria are supplied. Owner must measure limits and quality using Hydrogen. Gates issue 4 merge. |
| P10 | Offline startup/format contracts and local lifecycle tests cover wrapper behavior. Owner must qualify valid and expired auth, callback distinction, native/bootstrap interruption, isolation across jobs, crash/restart, and exact cleanup. Gates issue 3 merge. |
| P11 | Synthetic-only qualification. Owner authorization and applicable terms and organization rules gate real-data rollout. |

The offline harness records pending gates. Production runtime work remains
blocked until P2–P5 and P8 pass and the selected P6/P7 packaging evidence is
recorded. Track owner-authenticated qualification and its GO decision in
[issue #315](https://github.com/nguyencanhtrung/asr-studio/issues/315). The offline lane
does not supply a provider fallback.

The prototype uses a nonblocking per-profile lock and an interrupted native
operation marker. Its CLI runs one explicitly invoked operation and never
replays on startup. Production needs the service to own and increment a
private epoch. Under a short stable metadata fence, it must durably publish
non-ready before auth or epoch mutation. Bootstrap and publication must use
that fence. The app must acquire nonblockingly and pin both connection version
and accepted profile epoch. Await no native, human or network response while
holding the fence. Reject stale readiness and late work on disconnect or
crash, latch an interrupted operation across restart and require explicit
repair. Production integration tests must cover contention, crash windows
including marker removal before readiness, and operation isolation.
