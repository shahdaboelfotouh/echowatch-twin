# v2-lite: decision recorded BEFORE any CERT r4.2 v2 result was read (2026-11-27, 00:13)

v2-lite = all v2 improvements EXCEPT `retrain` and `peer_fallback`:
`three_way_split,sparse_poisson,volume,rebaseline`

Basis (SandboxPay only):
- `peer_fallback`: removing it raises twin AP on the TRAIN period from 0.047 to 0.077 (v1: 0.082).
  The train period is in-sample, but it is the validation the project used before.
- `retrain`: has no effect on train-period scores (train always uses the first model). On the TEST
  period, removing it raises insiders caught from 8/12 to 11/12. This was learned from the test
  period, so it is NOT a clean result. That is why the decision is checked on CERT r4.2.
- SandboxPay's validation period contains no insiders (0/0), so it could not be used.

Confirmation plan: run v1 (three_way_split), v2 (all) and v2-lite on CERT r4.2 and compare them on
the r4.2 validation period first, then the test period, with paired bootstrap CIs. Whatever r4.2
shows is reported as it is.
