# DDR3 and PCIe controls on the YPCB-00338-1P1

These standalone experiments keep the working x1 and DDR3-667 builds
available. Thanks to haomjc for the [silicon report and upstream changes](https://github.com/sirmick/ypcb-00338-1p1/issues/1).
The public adapters here include a small read-only USER1 monitor. They
passed source verification and Yosys hierarchy checks. Hardware observations
below come from related lab builds with additional telemetry. They do not
qualify a fresh route.

## Memory rate

[TiferKing's board inspection](https://www.tiferking.cn/index.php/2024/12/19/650/)
identifies [Micron MT41K256M8DA-125:K](https://www.micron.com/products/memory/dram-components/ddr3-sdram/part-catalog/part-detail/mt41k256m8da-125-k)
devices rated at 1600 MT/s. Check the actual package marking on your card.
The FPGA, reference voltage and PHY impose their own limits.

[AMD DS182, Table 18 and notes 1–2](https://docs.amd.com/api/khub/documents/BhulK6GRrzUpQYw0lzrnMA/content#page=15)
lists DDR3 at 1066 Mb/s per pin for a -2 FF package with HR banks and a
4:1 controller. VREF tracking is required. **Internal VREF limits the
published maximum to 800 Mb/s per pin.** These are MIG specifications.
The board's SSTL15 settings select the DDR3 row. A working 1066 design
using a different PHY or external VREF cannot establish that our open
design will run at that rate.

The new [channel A demo](designs/uberddr3-full/prebuild.py) combines
[PHY #47](https://github.com/AngeloJacobo/UberDDR3/pull/47),
[controller #48](https://github.com/AngeloJacobo/UberDDR3/pull/48) and
[demo #49](https://github.com/AngeloJacobo/UberDDR3/pull/49). Eight byte
lanes, no ECC. We checked the PLL, calibration state and the controller's
own comparison counters. The 667 image completed twice with 33,554,431
correct comparisons and zero incorrect per load. One load retried calibration.
800 retried calibration. In a 1066 trial changing only the PLL controller
phase over 0°, 11.25°, 22.5°, 33.75° and 45°, none completed cleanly.
The 0° trial reached BIST and counted errors. The others retried write
alignment. A stopped or retrying test with zero comparisons is a failure.

## PCIe

The [x8 example](designs/pcie-x8/prebuild.py) uses [pcie_7x #6](https://github.com/regymm/pcie_7x/pull/6).
Both ends reported 5 GT/s capability. In two volatile tests of the upstream
BAR design the root port reached x8 and reported an active data link, yet
Linux found no endpoint after rescan. In separate instrumented experiments
using the same GTX shell, Gen2 x4 passed BAR0 register checks. Four x8
runs showed both QPLLs locked, all eight TX/RX reset-done flags and
RXCHANISALIGNED = 0x7f both before and after rescan. Moving the bonding
master and delaying endpoint reset release did not change that result.
A subsequent per-lane trace showed RXBUFSTATUS 101 (elastic buffer
underflow) on lane 7 even with the link capped at Gen1. Replacing the
two width fields with x4 on that Gen2 trace design gave two successful
enumerations, with 65,536 extra scratch-register round trips on the
second load. This neither establishes x8 operation nor proves a bad
transceiver. Use PCIE_WIDTH=4 to try the same width limit with the
upstream CSR example. This leaves the eight physical lanes instantiated.
The contributor's cold-boot DMA measurement is a different experiment.

## Reproduce

Use a new build directory per run. The prebuild scripts fetch only files
listed in [controls.lock](tools/controls.lock) and check SHA256. Set
BOARD_CACHE for a shared cache. Keep the external licenses with any source
redistribution. No upstream build scripts run.

```sh
python3 designs/uberddr3-full/prebuild.py build/test-ddr
python3 designs/pcie-x8/prebuild.py build/test-pcie
```

The old toolchain in the getting-started guide predates the required
[QPLL fix](https://github.com/openXC7/nextpnr/pull/347). Use a compatible
nextpnr and matching device database that support the GTGREFCLK route
and correct SSTL15 reference voltage. The build rejects the wrong QPLL
settings, unexpected bank VREF or a conflicting AC24 pull before assembly.

```sh
BUILD=build-667 DDR3_SPEED=667 FREQ=83.333 tools/xc7-build.sh designs/uberddr3-full ypcb_00338_1p1_ddr3
PCIE_WIDTH=4 BUILD=build-x4 FREQ=250 SYNTH_ARGS=-nosrl tools/xc7-build.sh designs/pcie-x8 pcie_7x_top_aximm_ypcb_480t_x8
BUILD=build-x8 FREQ=250 SYNTH_ARGS=-nosrl tools/xc7-build.sh designs/pcie-x8 pcie_7x_top_aximm_ypcb_480t_x8
```

Check setup, hold and clock coverage before loading. Look for 500 and
250 MHz on PCIe, and 83.33 MHz controller at 667. A passing controller
clock leaves the serializer pins and board timing open. DDR3_SPEED=800
and 1066 are experimental build options. Do not treat a successful build
as permission to operate beyond the electrical limits.

With xsdb on PATH, after a successful volatile load, run
`python3 tools/control.py ddr` or `python3 tools/control.py pcie`.
The DDR demo overwrites memory at startup. On PCIe, sample before and
after rescan on an isolated idle host. Read-only debug crosses asynchronous
clock domains. Check repeated values and expect transient samples to tear.
