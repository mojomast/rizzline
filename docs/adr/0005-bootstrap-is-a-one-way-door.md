# ADR-0005: Bootstrap is temporary, authorized and one-way

**Status:** proposed (2026-12-04)

## Decision

- **Before initialization:** gate workflows run in *bootstrap* state only while
  `.rizzline/config.json` on the base is absent, or has `"initialized": false`. In that state
  they report a **neutral** notice: "governance not initialized". It is never a success claim
  about scope.
- **Initialization** is the owner-approved PR that sets `"initialized": true`. After that:
  - a missing config, scripts or lease directory fails the gate;
  - a malformed config fails the gate;
  - setting `initialized` back to `false` is itself a governance change, which needs the owner's
    code-owner review and is listed by the doctor.
- **Recording:** the bootstrap exception, and its end, are recorded in the channel and the
  config.

## For the rizzline repository itself

Until RZ-08 merges and the owner turns on the ruleset, rizzline is developed in the advisory
profile, with the protocol followed by convention. The owner authorizes this with a typed line
(see `docs/roadmap.md`, Phase 0).
