# Handoff to Neon: Independent Verification & Tie-Breaker Review

## Context
Repo: `FrontirBishop/Onion-Ring`, branch `patch-v1` (forked from `oniondas/Onion-Ring`, rev E3).

We have completed:
1. Initial specs: `docs/patch-v1.md` (lifestyle chest/arm patch) and `docs/field-diagnostics-v1.md` (low-cost diagnostics hub).
2. Researcher-grade review: `docs/deep-review-multiplex-platform.md`.
3. Grok Bot adversarial critique (`docs/grok-bot-handoff.md`) reconciled into **Section 9** of `docs/deep-review-multiplex-platform.md` (commit `a6d5e70`).

## Already independently verified
- **WHO March 2026 nPOC-NAAT / Pluslife MiniDock MTB:** Verified. WHO created the nPOC-NAAT class for initial TB detection, endorsed tongue swabs for patients unable to produce sputum, and used Pluslife MiniDock MTB as the first-in-class benchmark (~$3.60/test card via Stop TB Partnership Global Drug Facility).
- **`AS7058A` vs `AS7058`:** Verified. `AS7058A-BWLM` (`WLCSP42`) is tied to ams OSRAM's proprietary algorithm ecosystem; `AS7058-BWLT` is the bare raw AFE. Factory standard lead times run ~20–30 weeks when distributor stock is depleted.

## Unverified claims from Grok Bot — please fact-check directly
1. **WHO Sept 25, 2026 PQ expansion:** Did WHO formally expand Prequalification to medical devices / digital screening software (CAD-TB) on Sept 25, 2026? Confirm the exact date, scope, and whether smartphone RDT readers are explicitly covered as IVD accessories / SaMD.
2. **NEB colorimetric pH-LAMP patent thicket:** Verify active status and claim scope (not just titles) for `US10968493B1`, `US11008629B1`, `US11155887B2`, `US11345970B2`, `US11492673B2`, `US11525166B2`, `US11732315B2`, plus MultiplexDX `US20240026435A1`. Do they genuinely block the July 2025 Vienna BioCenter / WACCBIP lyophilized RT-LAMP formulation in the US/EU?
3. **Electrochemical hematocrit patents:** Verify active status and claim breadth for Bionime `US8840776B2`, `US9261477B2`, `EP2751554A1`, `EP3032250B1`, and `DE102022107214B4`.
4. **India Patents Act Section 3(i) / SSA coverage:** Confirm whether diagnostic method exclusions and regional patent gaps actually give meaningful FTO for local manufacturing of Stage C assays in India/Ghana/Kenya/South Africa.
5. **Pluslife unit figures:** Confirm whether Pluslife really reached 10,000+ MiniDock units / 3M+ cartridges and ~$155/instrument pricing by late 2026.

## Architectural & 30-day decision check
Review **Section 9** of `docs/deep-review-multiplex-platform.md` and judge:
1. Did reconciling Grok's critique **over-correct** anywhere (e.g., killing Stage B too early, or assuming Audere HealthPulse already solves Stage A)?
2. Are there any remaining **silent killers** in either:
   - **Path A:** Stage A open RDT dark box + calibration across 3 cheap Android phones (MediaTek/Unisoc) + offline SQLite -> SMS/2G -> DHIS2 + inspectable WHO IMCI rules.
   - **Path B:** Patch v1 wellness/research wearable on flat 4-layer rigid PCB (~36 × 20 mm) with bare `AS7058-BWLT` (or QFN `MAX30003` + `MAX30102`), zero medical claims.
3. Give **one decisive recommendation** (Path A vs. Path B) with exact reasoning and the **first 3 concrete deliverables** for the next 30 days.

## Format requested
- **Verification table:** Claim | Status (Verified / Partially True / False / Unverifiable) | Primary source / nuance.
- **Over-corrections or remaining blind spots** (3 bullets max, plain language).
- **Final vote:** Path A or Path B + first 3 concrete deliverables.
