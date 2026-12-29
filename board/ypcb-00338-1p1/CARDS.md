# Identifying the two YPCB cards we tested

We have two XC7K480T cards sold under the YPCB-00338-1P1 name.
**Look at the label beside the PCIe fingers and the logos on the DDR3
packages.** The original card has Micron memory. The second has SK hynix
memory and a Celestica assembly label.

| What to look for | Original card | Second card |
|---|---|---|
| Rear label beside the PCIe edge | Part number begins `YZCA-00338` | `SCH-001-003`, `Product by Celestica`, `REV 3.3` |
| Rear memory packages | Micron logo | SK hynix wordmark |
| Other clues on our examples | White RoHS sticker among the rear DRAMs and a large REFLOW arrow on the cooler side | No RoHS sticker among the rear DRAMs |
| Cooler fasteners visible from the rear | Black push pins | Slotted metal heads |

These are two specimens. A sticker or cooler can change. We have no
evidence that a given assembly label always implies one memory vendor.
`SCH-001-003` also occurs in the original card's flash, so that string
alone does not identify a Celestica assembly. The Micron **BPI flash**
and the DDR3 packages are separate parts.

Both cards have nine DRAM positions on the rear. The board design has
two 72-bit channels, each with 64 payload bits and eight extra bits for
ECC. The tests below used only the eight payload lanes of channel A.
We could not establish the exact DRAM speed grades from the photos.

## Same images on both cards

On 28 December 2026 we swapped cards in the same host and repeated
volatile JTAG loads. We checked the bitstream hashes across cards for
each row. These are small samples with independent reloads. Temperature
was not controlled.

| Probe | Micron card | SK hynix card |
|---|---|---|
| UberDDR3 at 667 MT/s | Passed once | Passed twice |
| 800 MT/s, half-cycle write DQS shift enabled | Last retry on lane 0 twice | Last retry on lane 0 twice |
| 800 MT/s, shift disabled | Last retry on lane 4 twice | Last retry on lane 5 twice |
| Gen2 x8 BAR probe, original receiver settings | One x8 pass, one enumeration failure with lane 7 underflow | One x4 link, one x8 pass |
| Same BAR probe with RXCDR_CFG bit 63 set on every lane | Two x8 passes | Two x8 passes |

**DDR3.** Each 667 pass reached state 23 with 33,554,431 correct
comparisons and zero wrong. Both 800 images retried in state 14
before making any comparisons. The monitor records just the last retry.
The shifted and unshifted builds also differed in placement and clock
routing. These results do not identify a bad chip or a faster board.

**PCIe.** These were separate lab BAR probes. Each x8 pass included
enumeration, byte writes, scratch-register restoration and 65,536 extra
round trips. One Micron run with bit 63 set recorded one additional
correctable root-port error. Bus mastering stayed off. The x4 load
stopped before BAR writes. This comparison tested neither DMA nor
cold-start reliability. Keep it separate from the
[upstream CSR example](../../CONTROLS.md#pcie).

## What changed after the swap

The later [seven-beat alignment experiment](../../CONTROLS.md#seven-beat-experiment)
passed at 800 and 1066 MT/s on the **SK hynix card**. The same-route
comparison is still outstanding on the Micron card. The 1066 result
uses internal VREF beyond the published MIG limit. The
[single-hart Linux build](https://github.com/sirmick/ypcb-riscv-linux)
remains at 667 MT/s.

For another specimen, record the assembly revision, DRAM markings,
bitstream hash, cold or volatile startup, and actual negotiated PCIe
width. Check the [AC24 pull-up](README.md#ac24-the-board-reset-pin)
and [JTAG connector](README.md#j1-jtag-header) before bring-up.
