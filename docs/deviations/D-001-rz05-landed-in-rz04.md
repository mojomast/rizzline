# D-001: RZ-05's behaviour landed inside the RZ-04 slice

| | |
|---|---|
| **Found** | 2026-12-04, by the outside reviewer (who caused it), while preparing the RZ-05 slice |
| **What happened** | RZ-04 (#7) and RZ-05 both assign `skills/rizzline/scripts/lease_check.py`. The throwaway prototype implemented both contracts in that file, and the RZ-04 slice copied the whole prototype. So RZ-05's authorization verifier merged in #7, before RZ-05's lease existed, and #7's description didn't mention it. |
| **Detected by** | RZ-05's RED passing 14 of 14 on `main` before any RZ-05 slice |
| **Not detected by** | `verify_head` and `lease_check`: they verify which *files* change, not which contract's *behaviour* the changes implement |
| **Authority** | The owner approved both contracts and merged #7. The deviation is in order and lease, not authority. |
| **Owner decision** | Keep the code; record the deviation (chosen 2026-12-04). The RZ-05 slice carries its docs and the evidence that its RED passes. |
| **Invariant** | INV-17 (new) |
| **Mitigation** | RZ-15 `cross-contract-red-check` (roadmap); bypass-catalogue entry 18; a new row in lessons.md |
| **Residual risk** | Until RZ-15 lands, any two contracts sharing a file can repeat this. The interim rule: copy only your own contract's code, and run other approved contracts' REDs by hand before merging. |
