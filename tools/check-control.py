"""Check the assembled feature input of either experimental control."""
from pathlib import Path
import os
import re
import sys


def verify(mode, lines):
    pull = {l for l in lines if l.startswith("LIOB33_SING_X0Y150.IOB_Y0.PULLTYPE.")}
    if pull != {"LIOB33_SING_X0Y150.IOB_Y0.PULLTYPE.PULLUP"}:
        raise ValueError("missing or conflicting AC24 pull")
    if mode == "pcie-x8":
        width = int(os.environ.get("PCIE_WIDTH", "8"))
        for field in ("LINK_CAP_MAX_LINK_WIDTH", "LTSSM_MAX_LINK_WIDTH"):
            values = [l.split(" = ")[-1] for l in lines if f".PCIE.{field}[" in l]
            if width not in (4, 8) or values != [f"6'b{width:06b}"]:
                raise ValueError(field)
        for key, expected in [("QPLL_CFG", 0x0680181), ("QPLL_FBDIV", 0b0101110000)]:
            found = re.findall(r"^(GTX_COMMON_\w+)\.GTXE2_COMMON\." + key +
                               r"\[\d+:0\] = \d+'b([01]+)$", "\n".join(lines), re.M)
            if len(found) != 2 or len({tile for tile, _ in found}) != 2 or any(
                    int(bits, 2) != expected for _, bits in found):
                raise ValueError(f"check nextpnr QPLL support for {key}")
        if sum(l.endswith(".GTXE2_COMMON_GTGREFCLK.GTXE2_CLK0_2") for l in lines) != 1:
            raise ValueError("missing cross-quad reference")
    elif mode == "uberddr3-full":
        if any(re.search(r"\.IOI_(?!.*DYNCLK)[^.]*CLK[^.]*\.IOI_IMUX", line) for line in lines):
            raise ValueError("fabric route to a serializer clock, check nextpnr #373")
        refs = {line for line in lines if ".VREF." in line}
        if refs != {f"HCLK_IOI3_X1Y{y}.VREF.V_750_MV" for y in (26, 78, 130)}:
            raise ValueError("expected 750 mV internal VREF on channel A only")
    else:
        raise ValueError(mode)


if __name__ == "__main__":
    verify(sys.argv[1], Path(sys.argv[2]).read_text().splitlines())
