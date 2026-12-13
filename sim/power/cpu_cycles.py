"""CPU time of the on-ring heart-rate code, measured on an emulated Cortex-M33.

firmware/lib/ring_hr.c is cross-compiled with the Zephyr SDK's arm-zephyr-eabi-gcc
for the nRF54LM20B application core (Cortex-M33, single-precision FPU, -O2) and
run instruction by instruction in the Unicorn CPU emulator. Every call of
ring_hr_push() is counted: a plain sample, and a sample that completes an 8 s
window and runs the spectral estimate (every 2 s), at rest and with motion
(motion adds the accelerometer regression).

Instruction counts are exact for this build. Cycles assume a CPI of 1.3 (M33
with FPU, code from cached RRAM), which is an assumption to check with the
nRF54's DWT cycle counter on real silicon.

    pip install unicorn pyelftools
    python3 sim/power/cpu_cycles.py      # needs ZEPHYR_SDK (default /home/user/zephyr-sdk-1.0.1)
"""
import json
import os
import pathlib
import struct
import subprocess
import tempfile

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
LIB = HERE.parents[1] / "firmware" / "lib"
SDK = pathlib.Path(os.environ.get("ZEPHYR_SDK", "/home/user/zephyr-sdk-1.0.1"))
GCC = SDK / "gnu" / "arm-zephyr-eabi" / "bin" / "arm-zephyr-eabi-gcc"
CPI = 1.3            # assumption
F_CPU = 128e6        # nRF54LM20B application core clock


def build(out):
    cmd = [str(GCC), "-mcpu=cortex-m33", "-mthumb", "-mfloat-abi=hard", "-mfpu=fpv5-sp-d16", "-O2",
           "-ffunction-sections", "-fdata-sections", "-fstack-usage", "-specs=picolibc.specs",
           "-nostartfiles", "-T", str(HERE / "cpu" / "link.ld"), "-Wl,--gc-sections",
           "-Wl,-e,harness_push", "-Wl,--undefined=harness_init", f"-I{LIB}",
           str(HERE / "cpu" / "harness.c"), str(LIB / "ring_hr.c"), "-lm", "-o", str(out)]
    subprocess.run(cmd, check=True, cwd=out.parent)


def stack_bytes(build_dir):
    """Largest single-function stack frame from gcc's .su files."""
    worst = (0, "")
    for su in pathlib.Path(build_dir).glob("*.su"):
        for line in su.read_text().splitlines():
            parts = line.split("\t")
            if len(parts) >= 2 and int(parts[1]) > worst[0]:
                worst = (int(parts[1]), parts[0].split(":")[-1])
    return worst


def run(elf_path, moving, seconds=40, fs=25):
    from elftools.elf.elffile import ELFFile
    from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
    from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_SP, UC_CPU_ARM_CORTEX_M33

    elf = ELFFile(open(elf_path, "rb"))
    sym = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS, cpu=UC_CPU_ARM_CORTEX_M33)
    mu.mem_map(0, 0x100000)
    mu.mem_map(0x20000000, 0x80000)
    for seg in elf.iter_segments():
        if seg["p_type"] == "PT_LOAD" and seg["p_filesz"]:
            mu.mem_write(seg["p_paddr"], seg.data())
    ret = 0x000FFFF0
    mu.mem_write(ret, b"\x00\xbf\x00\xbf")
    count = [0]
    mu.hook_add(UC_HOOK_CODE, lambda uc, a, s, d: count.__setitem__(0, count[0] + 1))

    def call(fn):
        mu.reg_write(UC_ARM_REG_SP, 0x20080000 - 16)
        mu.reg_write(UC_ARM_REG_LR, ret | 1)
        count[0] = 0
        mu.emu_start(sym[fn] | 1, ret, count=50_000_000)
        return count[0], mu.reg_read(UC_ARM_REG_R0)

    call("harness_init")
    t = np.arange(seconds * fs) / fs
    ppg = np.sin(2 * np.pi * 1.3 * t) + 0.3 * np.sin(2 * np.pi * 2.6 * t)
    acc = np.column_stack([0.2 * np.sin(2 * np.pi * 0.8 * t) * moving, 0 * t, 1 + 0 * t])
    plain, est, hr = [], [], []
    for i in range(len(t)):
        mu.mem_write(sym["g_ppg"], struct.pack("<f", ppg[i]))
        mu.mem_write(sym["g_acc"], struct.pack("<3f", *acc[i]))
        n, r = call("harness_push")
        (est if r else plain).append(n)
        if r:
            hr.append(struct.unpack("<f", mu.mem_read(sym["g_out"], 4))[0])
    assert abs(np.median(hr) - 78.0) < 1.5, f"estimator gave {np.median(hr)} for a 78/min input"
    return float(np.mean(plain)), float(np.mean(est))


def main():
    with tempfile.TemporaryDirectory() as d:
        elf = pathlib.Path(d) / "hr.elf"
        build(elf)
        frame, fn = stack_bytes(d)
        res = {"cpi": CPI, "f_cpu_hz": F_CPU, "largest_stack_frame_bytes": frame,
               "largest_stack_frame_fn": fn}
        for name, moving in (("still", False), ("moving", True)):
            plain, est = run(elf, moving)
            # per 2 s: 49 plain samples and one that runs the estimate
            instr_2s = 49 * plain + est
            res[name] = {"instr_per_sample": round(plain), "instr_per_estimate": round(est),
                         "cpu_duty": instr_2s * CPI / F_CPU / 2.0}
    for k in ("still", "moving"):
        r = res[k]
        print(f"{k:7}: {r['instr_per_sample']} instructions per sample, {r['instr_per_estimate']} "
              f"per estimate; CPU duty {100 * r['cpu_duty']:.2f}% at {F_CPU / 1e6:.0f} MHz, CPI {CPI}")
    print(f"largest stack frame: {res['largest_stack_frame_bytes']} B in {res['largest_stack_frame_fn']}")
    (HERE / "cpu_cycles.json").write_text(json.dumps(res, indent=1) + "\n")
    print(f"wrote {HERE / 'cpu_cycles.json'}")


if __name__ == "__main__":
    main()
