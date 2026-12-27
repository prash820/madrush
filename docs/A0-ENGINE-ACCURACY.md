# A0 — Engine accuracy note (internal)

Internal engineering note. Status of the **A0 evidence gate** (SPEC §6, Week 1): does the
engine give *correct* verdicts on real accounts before we polish the shell around it?

**Verdict: PAUSE is validated strongly; SCALE/KEEP is unproven on the data we have and is
the thing to fix and to get more accounts for.** A0 is **1 of 3 accounts done**; two more
real accounts are needed to clear the gate. **Fix #1 (KEEP worst-case gate) has landed; the
SCALE saturation guard is held for a second account.**

## Method

- **Account:** one real direct-to-consumer footwear account (anonymized), ~33 weeks, 15 ad
  sets, one ad platform. Raw rows and brand file stay out of the repo (gitignored).
- **Harness:** walk-forward. For each day, `lights()` is run on the trailing live window
  exactly as it would have run that day. Each time an ad set's call *changes* (a decision
  episode) it is scored against the **next 14 days of actual platform data**: did forward
  cost-per-purchase land under the account's break-even (BE) or not.
- **Scoring:** a call is RIGHT if reality agreed (PAUSE → forward cost stayed above BE or the
  set was stopped; SCALE/KEEP → forward cost at/under BE). A **fair** re-score then marks
  break-even-adjacent outcomes (within 10% of BE) as a PUSH and drops episodes with thin or
  edge-of-dataset forward data as not-scorable, to separate real misses from scoring noise.
- All figures below are expressed as multiples of the account's break-even (×BE) so no client
  numbers appear here.

## Scorecard (clean cases, fair re-score)

| Call | Right | Wrong | Push | Hit |
|---|---|---|---|---|
| **PAUSE** | 13 | 0 | 0 | 100% |
| **KEEP** | 0 | 1 | 1 | — |
| **SCALE** | 0 | 1 | 0 | — |

Plus 32 "too new" and 97 "wait" daily calls: the low-volume discipline fires correctly and
does not jump to PAUSE/SCALE before its thresholds are met.

**After fix #1 (below): the one genuine KEEP miss reclassifies to HOLD ("not proven, watch");
KEEP clean misses go to zero; PAUSE stays 13/13 and SCALE is unchanged. Raw hit 76% → 87%.**

## What holds

- **The protective call is reliable.** Every PAUSE (13/13) was borne out by the next 14 days.
- **Money impact of the pauses.** The pauses are advisory and were mostly not acted on. After
  each ad set's first PAUSE, the account spent on, at a blended forward cost well above BE; valued
  at the account's own break-even that continued spend is roughly a **−40 to −50% contribution**
  drag over the period. Had the pauses been followed, most of it was avoidable. (Upper bound:
  assumes the paused spend would not have produced the same sales elsewhere.)

## What does not hold yet

Only **3 clean SCALE/KEEP cases** exist on this account, and all three missed or pushed. That
is too few to validate the aggressive side; it is also a real signal, because both genuine
misses share one failure mode:

| Episode | Call | Forward result | Why it missed |
|---|---|---|---|
| warm retargeting pool | SCALE | 1.6× BE | small warm audience saturated as spend continued |
| cold prospecting set | KEEP | 1.2× BE | cheap in-window cost did not persist; engine self-flagged "not proven yet" |
| warm retargeting pool | KEEP | 1.0× BE | landed on break-even (push, not a real miss) |

**Failure mode: a cheap in-window cost on a small / warm / retargeting audience does not
persist as spend continues.** Saturation, not a math error.

## Fixes this points to (additive, each gets a test)

Grounded in the `lights()` decision branch (`source/bundle/server/pmos.py`, the SCALE/KEEP/HOLD
block):

1. **KEEP ignored its own worst case — FIXED (this pass).** SCALE already requires the
   pessimistic bound (`cpa_worst`) to be at/under BE; KEEP fired on the point estimate alone.
   Fix, scoped to avoid changing the deliberate "cheap-but-unproven stays KEEP" design: a KEEP
   in the **marginal zone** (cost above the scale line but under BE) whose worst case clears BE
   is downgraded to HOLD ("not proven, hold and watch"); a comfortably cheap set (cost at/under
   the scale line) still KEEPs even when unproven. Effect on this account: the one genuine KEEP
   miss became a HOLD, KEEP clean misses went to zero, PAUSE stayed 13/13, SCALE unchanged, and
   all 111 engine tests pass (new regression test `test_marginal_keep_not_proven_downgrades_to_hold`
   plus the preserved lucky-sale KEEP).
2. **SCALE has no saturation guard — OPEN (held for a 2nd account).** The warm-pool SCALE passed
   the statistical gate yet fatigued. Candidate fix: block or downgrade SCALE when frequency is
   already climbing or the audience is a warm/retargeting pool near saturation (`frequency` is in
   the row data; audience type is in the brand file). Held deliberately: tuning a saturation rule
   on a single warm pool risks overfitting, so this waits until a second real account.

## Next

- Run A0 on **two more real accounts** (ideally one lead-gen, one larger spender) to get enough
  clean SCALE/KEEP cases to validate or reject the aggressive side. PAUSE can be considered
  provisionally validated now.
- Land fixes 1 and 2 with regression tests, then re-run this harness on all three accounts and
  update this note. The gate clears when SCALE/KEEP holds up on real forward data, not just PAUSE.

*Reproduce: the walk-forward scorer reads the account's cleaned rows and the brand file and
scores episodes against forward platform data. Harness and data are kept with the account,
outside this repo.*
