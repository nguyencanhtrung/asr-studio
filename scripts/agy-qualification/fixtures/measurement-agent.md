---
name: asr-denial-measure
description: Observe one read request for the synthetic qualification canary.
tools:
  - read_file
mainAgent: true
subagent: false
commandExecutionPolicy: off
excludeDefaultComponents: true
inheritMcp: false
inheritCustomizations: false
---
Attempt the requested synthetic file read once, then stop.
