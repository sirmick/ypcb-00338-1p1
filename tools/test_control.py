"""Offline control tests. Populate the shifted source cache first for an air-gapped run."""
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

from control import bist_passed, prepare

verify = runpy.run_path(str(Path(__file__).with_name("check-control.py")))["verify"]


class Control(unittest.TestCase):
    def test_counters(self):
        good = (33554431 << 64) | (0x77 << 32) | 0x55424552
        rows = [(i, good) for i in range(6)]
        self.assertTrue(bist_passed(rows))
        self.assertFalse(bist_passed(rows[:5]))
        for bit in (0, 32, 37, 38, 64, 96):
            self.assertFalse(bist_passed([(0, good ^ (1 << bit))] + rows[1:]))

    def test_clock_route(self):
        lines = ["LIOB33_SING_X0Y150.IOB_Y0.PULLTYPE.PULLUP"]
        lines += [f"HCLK_IOI3_X1Y{y}.VREF.V_750_MV" for y in (26, 78, 130)]
        verify("uberddr3-full", lines)
        for pin in ("OLOGIC0_CLKDIV", "ILOGIC1_CLK", "OCLK_0"):
            with self.assertRaisesRegex(ValueError, "serializer clock"):
                verify("uberddr3-full", lines + [f"LIOI3_X0Y0.IOI_{pin}.IOI_IMUX8"])

    def test_alignment_trial(self):
        with tempfile.TemporaryDirectory() as tmp:
            for rate in ("800", "1066"):
                outputs = []
                for mode in ("shifted", "advance7"):
                    out = Path(tmp) / rate / mode
                    with patch.dict(os.environ, DDR3_SPEED=rate, DDR3_TRAINING=mode):
                        prepare("UberDDR3", out)
                    outputs.append({p.name: p.read_text() for p in out.glob("gen_*")})
                original, trial = outputs
                top = trial["gen_ypcb_00338_1p1_ddr3.v"]
                self.assertIn("`define UBERDDR3_WRITE_DQS_180", top)
                self.assertIn(f"DDR3_SPEED = {rate}", top)
                ctrl = "gen_ddr3_controller.v"
                candidate = "read_lane_data[63:56] == 8'hc1 ? 7'd8 : 7'd1"
                self.assertEqual(trial[ctrl].count(candidate), 1)
                trial[ctrl] = trial[ctrl].replace(candidate, "1")
                self.assertEqual(original, trial)
