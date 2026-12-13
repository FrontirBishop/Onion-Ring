# E2 review candidate 1 • 12 December 2026

Open onion_ring.kicad_pro in KiCad 9. This standalone study starts from the first fully routed E2 board. The packaged board, schematic and libraries belong together. No production files are included. The repository generators and prior assembly coordinates still describe the original layout. Regeneration from them will lose the changes.

## Results

- KiCad 9.0.2 after filling, local library loaded, all severities and schematic parity enabled. Zero violations, opens, parity issues and ERC findings. The project file is unchanged. The original checker reports 92 nets with zero problems. All 452 pad assignments compare equal, including the tool-generated unconnected labels.
- The unchanged project checks give 37/37 layout, 21/21 nominal power, SI pass and flex pass. Dock input drop 25.2 mV, buck switch 0.7 mV, motor low side still 44.2 mV of 50 mV. These scenarios do not cover the adverse stall and protection cases in the full review.
- The same-net collision replay went from 218 to zero, including after another refill. Run the real 9.0.9 or newer DRC on the frozen design before release. The replay uses 9.0.2 geometry bindings and covers only that specific test.
- All eight TVS pads clear the via drill and copper disk on their mounting face. Minimum nominal drill-edge clearance is 52.5 µm. The minimum gap to a via copper disk is 15 µm. These are geometry measurements on connected copper. Obtain mask registration, paste, fill and minimum distance approval from the assembler. No tolerance margin is certified.

## Candidate changes

|Ref|Old center mm|New center mm|Side|
|---|---|---|---|
|D32|26.90, 4.30|26.66, 4.35|B|
|D33|1.25, 5.85|1.02, 5.97|B|
|D34|26.65, 4.50|26.56, 4.735|F|
|D54|15.80, 3.65|15.80, 3.633|F|

Used rectangular 0.20 × 0.28 mm lands on 0.40 mm centers per the supplied AN11046 interpretation. Confirm applicability against controlled drawings for both PESD5V0H1BSF and PESD15VV1BSF. Updated the local TVS footprint. The prior courtyard is retained. Check assembly, enclosure and mechanical model at these new positions. Other component centers, rotations, sides and pad dimensions are unchanged.

Moved D54's two microvias and reconnected local traces. Simplified the In3 ground bend by D32. An independent check restricted the exemption for joints inside pads or vias to the same layer and net. This exposed a 40.4° ground corner at 26.85, 4.625 on the original board. Three other acute centerline joins lie in same-net fills in both versions. Review etched contours, local teardrops and the extra stubs with the fabricator. The centerline scan alone cannot certify etch quality.

Changed 192 teardrop priorities from 30 to 31–33 and one ground return from 6 to 7. No exclusions added. An intermediate refill triggered the power check on the 55 µm buck link at 100 mA against a 67.2 mA screen. Both short In1 and In4 PMIC_SW1 links are now 130 µm wide. Compare EMI, switching current and ESD return against the real device specifications. No full-wave or transient requalification was performed for this layout.

## Motor firmware test

The supplied host test compiles haptic.c with synchronous Zephyr stubs and the actual ring_haptic.c. With the simulated 80% BAS value it derives 4140 mV. All 101 valid percentages give voltages above the cutoff. Ten back-to-back long commands produced 724 permille peak in software. With PWM absent, no output requests occurred. With a mock PWM alias, the request was nonzero for 7950 ms out of 8000 ms including ramps. This measures commanded duration, not electrical on-time, heating or actual motion.

Before enabling the driver, require a valid fresh supply measurement, a verified motor pin, driver-ready and error checks, current limits, a cumulative time limit and cooldown independent of repeated commands. Verify with a current-limited cell emulator. The target overlay does not define the alias. Verify generated DTS with the chosen SDK. No firmware edits are included.

## Reproduction

Extract this folder as trial/ alongside a clean src/ archive of the target commit. Work from src/ with a scratch copy. Use /usr/bin/python3 with KiCad 9.0.2 pcbnew bindings and the original project dependencies. Run ../trial/verify.py and ../trial/angles.py with that interpreter, then bash ../trial/checks.sh and python3 ../trial/haptic_test.py. The latter needs a host C compiler. The optional layout.py regenerates the board in trial/ from src/ and overwrites it. Added track UUIDs can differ. Keep the supplied modified footprint library. In trial/ run the following separately.

    kicad-cli pcb drc --severity-all --schematic-parity --format json -o warnings.json onion_ring.kicad_pcb
    kicad-cli sch erc --severity-all --format json -o erc.json onion_ring.kicad_sch
    kicad-cli sch export netlist -o onion_ring.net onion_ring.kicad_sch
    /usr/bin/python3 ../src/hardware/ring/check_netlist.py onion_ring.net

## Release remains blocked

Battery-side fault containment, independent charge cutoffs, cell ratings and sensor lag, repeated motor load, shell and cell clearance, drop and bend validation, actual winding and case, RF tuning and target firmware remain open. See docs/rev-e3/first-power.md for first-power precautions. Do not order from this study or combine it with the old Gerbers, placement files or STEP model.
