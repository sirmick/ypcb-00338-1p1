"""Prepare pinned upstream YPCB demos. Fetch individual source blobs without running upstream scripts."""
from hashlib import sha256
import os
import re
from pathlib import Path
import subprocess
import sys


def sources(project, lock="controls.lock"):
    for line in Path(__file__).with_name(lock).read_text().splitlines():
        repo, rev, path, expected = line.split()
        if repo.split("/")[1] != project:
            continue
        cache = Path(os.environ.get("BOARD_CACHE", Path(__file__).resolve().parents[1] / "build/sources"))
        file = cache / rev / Path(path).name
        data = file.read_bytes() if file.exists() else subprocess.check_output(
            ["curl", "-fsSL", "--proto", "=https", "--retry", "2", "--max-time", "60",
             f"https://raw.githubusercontent.com/{repo}/{rev}/{path}"])
        if sha256(data).hexdigest() != expected:
            raise ValueError(f"source mismatch in {file}")
        if not file.exists():
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        if file.suffix in (".v", ".xdc"):
            yield file.name, data.decode()


def scan(width, expr):
    return f"""
  // Diagnostic snapshots only. Read stable values repeatedly across clock domains.
  wire drck, capture, shift;
  reg [{width-1}:0] sample;
  BSCANE2 #(.JTAG_CHAIN(1)) monitor (.DRCK(drck), .CAPTURE(capture), .SHIFT(shift), .TDO(sample[0]));
  always @(posedge drck)
    if (capture) sample <= {{{expr}}};
    else if (shift) sample <= sample >> 1;
"""


def prepare(project, destination):
    out = Path(destination)
    out.mkdir(parents=True, exist_ok=True)
    if any(out.glob("gen_*")):
        raise ValueError("Use a fresh BUILD directory")
    training = os.environ.get("DDR3_TRAINING", "legacy") if project == "UberDDR3" else "legacy"
    if training not in ("legacy", "shifted", "advance7"):
        raise ValueError("DDR3_TRAINING must be legacy, shifted or advance7")
    files = dict(sources(project, "controls.lock" if training == "legacy" else "shifted.lock"))
    if project == "UberDDR3":
        speed = int(os.environ.get("DDR3_SPEED", "667"))
        period = {667: 12, 800: 10, 1066: 7.5}[speed]
        top = "ypcb_00338_1p1_ddr3.v"
        if training != "legacy":
            if speed not in (800, 1066):
                raise ValueError("Shifted DQS requires DDR3_SPEED=800 or 1066")
            files[top] = "`define UBERDDR3_WRITE_DQS_180\n" + files[top]
        if training == "advance7":
            # One extra candidate at the first exhausted alignment search.
            # The controller still rewrites and checks the complete training word.
            rtl = files["ddr3_controller.v"]
            old = "data_start_index[lane] <= 1;"
            if rtl.count(old) != 1 or "9177298cd0ad51c1" not in rtl:
                raise ValueError("unrecognized alignment fallback or training pattern")
            begin = rtl.index("if(start_index_check == 48)begin", rtl.index("CHECK_STARTING_DATA: if(prep_done[3])"))
            branch = rtl.index("if(!lane_write_dq_late[lane])", begin)
            if not branch < rtl.index(old) < rtl.index("lane_write_dq_late[lane] <= 1'b1;", branch):
                raise ValueError("unexpected alignment branch")
            files["ddr3_controller.v"] = rtl.replace(old,
                "data_start_index[lane] <= read_lane_data[63:56] == 8'hc1 ? 7'd8 : 7'd1;")
        for name in ("ddr3_controller.v", "ddr3_top.v"):
            files[name], n = re.subn(r"output\s+wire\s*\[31:0\]\s+o_debug1,", "output wire [95:0] o_debug1,", files[name])
            if n != 1:
                raise ValueError(name)
        files["ddr3_controller.v"] = files["ddr3_controller.v"].replace(
            "assign o_debug1 = {27'd0,", "assign o_debug1 = {wrong_read_data, correct_read_data, 27'd0,")
        files[top] = files[top].replace("DDR3_SPEED = 667", f"DDR3_SPEED = {speed}").replace(
            "wire [31:0] debug1;", "wire [95:0] debug1;")
        monitor = scan(128, "debug1[95:32], 25'b0, clk_locked, calib_complete, debug1[4:0], 32'h55424552")
        constraints = "set_property PULLTYPE PULLUP [get_ports {board_rst_n}]\n"
        for net, ns in [("controller_clk", period), ("ddr3_clk", period/4),
                        ("ddr3_clk_90", period/4), ("{ref_clk clk_wiz_inst.clk_out3}", 5)]:
            constraints += f"create_clock -period {ns:.3f} [get_nets {net}]\n"
    else:
        top = "pcie_7x_top_aximm_ypcb_480t_x8.v"
        width = int(os.environ.get("PCIE_WIDTH", "8"))
        if width not in (4, 8):
            raise ValueError("PCIE_WIDTH must be 4 or 8")
        for field in ("LINK_CAP_MAX_LINK_WIDTH", "LTSSM_MAX_LINK_WIDTH"):
            files[top], n = re.subn(r"(\." + field + r"\s*\()6'h08\)", rf"\g<1>6'h0{width})", files[top])
            if n != 1:
                raise ValueError(field)
        for port in ("txresetdone", "rxresetdone", "rxchanisaligned"):
            files[top], n = re.subn(r"\.dbg_" + port + r"\s*\(\)", f".dbg_{port}({port})", files[top])
            if n != 1:
                raise ValueError(port)
        files[top] = files[top].replace("wire [7:0]   dbg_cpll_lock;",
            "wire [7:0]   dbg_cpll_lock, txresetdone, rxresetdone, rxchanisaligned;")
        monitor = scan(96, "rxchanisaligned, rxresetdone, txresetdone, dbg_cpll_lock, cfg_lstatus, "
                            "3'b0, gt_reset_fsm, pl_ltssm_state, dbg_qpll_lock, 32'h50434938")
        constraints = """create_clock -period 4.000 [get_nets {user_clk pcie_7x_x8_i.PIPE_USERCLK2_IN}]
create_clock -period 4.000 [get_nets pcie_7x_x8_i.PIPE_OOBCLK_IN]
create_clock -period 2.000 [get_nets pcie_7x_x8_i.PIPE_USERCLK1_IN]
"""
    if files[top].count("endmodule") != 1:
        raise ValueError(top)
    files[top] = files[top].replace("endmodule", monitor + "endmodule")
    for name, text in files.items():
        if name.endswith(".xdc"):
            text = text.replace("create_clock -name clk_50 ", "create_clock ").replace(
                "create_clock -name clk50 ", "create_clock ")
            text += "\n" + constraints + "create_clock -period 20.000 [get_nets drck]\n"
        (out / ("gen_" + name)).write_text(text)


def bist_passed(samples):
    # The top exposes the two 32-bit comparison counters above the status word.
    expected = (33554431 << 64) | ((0x60 | 23) << 32) | 0x55424552
    return len(samples) == 6 and all(value == expected for _, value in samples)


if __name__ == "__main__":
    from jtagdr import read_dr
    name = sys.argv[1]
    samples = list(read_dr({"pcie": 96, "ddr": 128}[name], count=6, gap_ms=500))
    for t, v in samples:
        if v & 0xffffffff != {"pcie": 0x50434938, "ddr": 0x55424552}[name]:
            sys.exit("unexpected USER1 image")
        x = v >> 32
        if name == "ddr":
            print(t, f"lock={x>>6&1} done={x>>5&1} state={x&31} good={x>>32&0xffffffff} wrong={x>>64}")
        else:
            print(t, f"qpll={x&3:x} ltssm={x>>2&63:02x} gt={x>>8&31} link={x>>16&65535:04x} "
                     f"cpll={x>>32&255:02x} tx={x>>40&255:02x} rx={x>>48&255:02x} aligned={x>>56:02x}")
    if name == "ddr" and not bist_passed(samples):
        sys.exit("DDR BIST incomplete or failed. Check state and comparison counts across all samples.")
