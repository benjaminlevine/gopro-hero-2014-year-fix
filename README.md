# GoPro HERO (2014) Year Fix

Patch the GoPro HERO (2014) firmware so the camera can use a later 12-year date window instead of the original **2014–2025** range.

This repository contains two separate Python patchers:

1. `gopro_year_patch.py`, the conservative fixed patcher for **2020–2031**.
2. `gopro_year_bitmap_patch.py`, the configurable patcher for windows extending beyond 2031, including the hardware-tested **2026–2037** window.

The two tools are kept separate because they solve different problems and have different risk profiles. The fixed patcher changes only Block 4 and reuses bitmap assets already present in the firmware. The configurable bitmap patcher also modifies Block 5, generates later year graphics and renames resource entries.

Firmware 1.09 can be downloaded here: https://gopro.com/en/us/support/hero-2014-product-update/windows

---

# Status

Current status: **working and hardware verified**.

✅ Firmware installs successfully
✅ Years 2020–2031 selectable and verified on hardware - `gopro_year_patch.py`
✅ Years 2026 - 2037 patched verified on hardware - `gopro_year_bitmap_patch.py`
✅ Correct EXIF timestamps
✅ Correct date/menu persistence
✅ 2031 retained correctly after power cycle
✅ Checksums automatically updated

---

# Supported Firmware

Developed and tested against:

```text
Camera: GoPro HERO (2014)
Firmware: HD3.20
Version: 1.09
Build: 2015-07-30
File size: 13,696,100 bytes
```

Hardware validation has been performed on a real GoPro HERO (2014) running the above firmware.

Other firmware revisions may use different offsets, constants, resource layouts, or checksum values and should not be assumed compatible without independent verification.

---

# Disclaimer

This repository contains reverse-engineering notes and patching tools only.

No GoPro firmware, proprietary assets, or copyrighted GoPro content are distributed here.

Users must obtain firmware images from their own devices or from legitimate sources and generate patched images themselves using the provided tooling.

This project is not affiliated with, endorsed by, sponsored by, or approved by GoPro.

Flashing modified firmware always carries a risk of data loss, device instability, or permanently rendering a device unusable. You assume all responsibility for any modifications performed using the information or software contained in this repository.

Use at your own risk.

---

# Choosing a Patcher

## `gopro_year_patch.py`: fixed 2020–2031 patch

Use the fixed patcher if the **2020–2031** window is all that's needed.

This is the simpler and lower-risk option because the required year graphics already exist in the stock firmware. It modifies only Block 4:

- Changes both date-picker lookup tables from 2014–2025 to 2020–2031.
- Changes the menu year base from `14` to `20`.
- Changes the main RTC validation base from `-2014` to `-2020`.
- Changes the earlier startup RTC guard base from `-2013` to `-2019`.
- Recalculates the Block 4 CRC and global firmware CRC.

It does not modify bitmap pixels, resource filenames or Block 5.

### Usage

1. Download the UPDATE.zip from GoPro
2. Extract to folder UPDATE
3. Patch the firmware image:

```bash
python3 gopro_year_patch.py HD3_20-firmware.bin patched.bin
```

Dry run:

```bash
python3 gopro_year_patch.py HD3_20-firmware.bin patched.bin --dry-run
```

## `gopro_year_bitmap_patch.py`: configurable later windows

Use the bitmap patcher when you need a 12-year window extending beyond 2031.

The stock resource filesystem includes complete normal and selected graphics through 2031. Later years are not available as stock assets. The bitmap patcher therefore performs the same logical year changes as the fixed patcher and also creates the missing year graphics in Block 5.

The configured window may start from 2020 through 2028.

This window has been hardware tested for dates below the signed 32-bit time boundary in January 2038.
The firmware uses 32-bit seconds-based time paths so values beyond 2038-01-19 03:14:07 - the Y2K38 problem - are untested.

In addition to the Block 4 changes of `gopro_year_patch.py` - this patcher creates bitmap assets in Block 5.

### Usage

1. Download the UPDATE.zip from GoPro
2. Extract to folder UPDATE
3. Patch the firmware image:

Generate a 2026–2037 firmware image:

```bash
python3 gopro_year_bitmap_patch.py \
    HD3.20-firmware.bin \
    patched-2026-2037.bin \
    --window-start 2026
```

Dry run:

```bash
python3 gopro_year_bitmap_patch.py \
    HD3.20-firmware.bin \
    patched-2026-2037.bin \
    --window-start 2026 \
    --dry-run
```

The `--window-start` value is the first year in the 12-year picker.

For example:

```text
--window-start 2024 -> 2024–2035
--window-start 2026 -> 2026–2037
--window-start 2028 -> 2028–2039
```

---

# Flashing

Use the normal GoPro manual firmware-update procedure.

1. Put the patched firmware (patched.bin) into the official `UPDATE` directory - renaming it to HD3_20-firmware.bin
2. Keep all original filenames unchanged.
3. Copy the entire `UPDATE` folder to the SD card root.
4. Insert SD card.
5. Power on the camera.
6. Wait for update completion.

---

# Verification

After flashing test the years:

```text
2026
2030
2031
2032
2035
2037
```

For each test, verify:

- Menu display
- Reopening of menu
- EXIF timestamps
- Filesystem timestamps
- Persistence after power cycle

---

# What These Patches Do

The patches perform the following coordinated modifications.

## 1. Date Picker Window

Changes the visible year picker from 2014-2025 to:

gopro_year_patch.py: 2020–2031
gopro_year_bitmap_patch.py: window-start - (window-start + 11) e.g. 2026 - 2037

by modifying the bitmap lookup tables in Block 4.
The firmware from GoPro already includes graphics and art for the years 2026 - 2031.

---

## 2. Menu Year Base

Changes the internal menu year base from 14 to:

gopro_year_patch.py: 20
gopro_year_bitmap_patch.py: window-start - 2000 e.g. 26

For example, this causes the date picker menu to interpret:

```text
slot 0  -> 2020
slot 1  -> 2021
...
slot 11 -> 2031
```

instead of:

```text
slot 0  -> 2014
slot 1  -> 2015
...
slot 11 -> 2025
```

---

## 3. RTC Validation Base

Changes the RTC validation base from -2014 to:

gopro_year_patch.py: -2020
gopro_year_bitmap_patch.py: -window-start e.g. -2026

while preserving the camera's original 12-year validation window.

For example, the result is:

```text
Valid years:
2020–2031
```

instead of:

```text
2014–2025
```

---

## 4. Early System RTC Guard
  
Changes an earlier, broader RTC validation base from -2013 to:

gopro_year_patch.py: -2019
gopro_year_bitmap_patch.py: -window-start+1 e.g. -2025

This guard runs during camera startup. Without this change, a retained date of 1 January 2031 is rejected and replaced with 1 January 2013. The later RTC guards then 2013 and resets the date again to, for example, 1 January 2020.
Moving the base preserves the firmware's original design, where the broader system guard begins one year before the menu year window.

## 5. Bitmap assets (gopro_bitmap_patch.py only)

In addition to the changes made in the gopro_year_patch.py the bitmap patcher also generates bitmap assets in Block 5 of the firmware:

The firmware contains normal and selected bitmap assets for 2012–2031. For later years, the patcher repurposes unused older slots beginning at 2012.

For a 2026–2037 window, the mapping is:

```text
2012 -> 2032
2013 -> 2033
2014 -> 2034
2015 -> 2035
2016 -> 2036
2017 -> 2037
```

For each generated year, the patcher:

- Reads the existing 2030 bitmap as the template.
- Extracts the required final digit from a matching stock year asset.
- Replaces the verified ones-glyph columns.
- Writes separate normal and selected bitmap pixels.
- Renames the corresponding Block 5 resource-directory entry.
- Keeps the original BMP dimensions, file size and allocation.

The year images are monochrome Windows BMP files:

```text
Dimensions:  58 x 11 pixels
Depth:       1 bit
File size:   150 bytes
Pixel data:  88 bytes
Row stride:  8 bytes
Storage:     bottom-to-top, MSB-first
```

The patch does not enlarge the resource filesystem or move any file allocation.

# Firmware Structure

The firmware image is a container made up of six independently loaded blocks.

Each block contains:

```text
256-byte header
+
payload
```

Header fields:

```text
CRC32
Version
Build date
Payload length
Load address
Type
Magic number (0xA324EB90)
```

## Blocks

| Block | Header Offset | Load Address | Purpose |
|---------|---------|---------|---------|
| 1 | 0x01C000 | Data | Small config tables |
| 2 | 0x01E800 | 0xC0000000 | Secondary bootloader |
| 3 | 0x041000 | 0xC00A0000 | Small executable |
| 4 | 0x050800 | 0xC0100000 | Main application and GUI |
| 5 | 0x66B000 | Data | Bitmap/resource filesystem |
| 6 | 0x912800 | 0xC4CFFFB0 | DSP firmware |

---

# Block 4

The entire date system lives in Block 4.

```text
Header:          0x050800
Payload:         0x050900
Load address:    0xC0100000
Payload length:  0x61A004
```

Block 4 contains:

- Date picker logic
- RTC validation
- EXIF timestamp generation
- Menu rendering
- Settings subsystem
- Resource lookup code

This is where all year-limit fixes were applied.

---

# Checksums

The firmware uses **two separate CRC32 mechanisms**.

## Block CRC

Each block contains its own CRC32 in the header.

Example:

```text
Block 4 CRC field:
0x050800
```

---

## Global Firmware CRC

The firmware also contains a second CRC32 covering:

```text
Entire firmware file
minus the final four bytes
```

The resulting CRC is stored big-endian in the final four bytes of the file.

The patcher automatically recalculates:

1. Block CRC
2. Global firmware CRC

every time a firmware image is modified.

---

# Reverse Engineering Highlights

A few important discoveries made during analysis:

## The firmware is ARMv6

Recommended Ghidra language:

```text
ARM:LE:32:v6
```

---

## Date Preferences Use a Year Base

The menu internally stores years as:

```text
slot + base
```

where the original base was:

```text
14
```

The firmware later reconstructs:

```text
year = 2000 + (slot + base)
```

This mechanism turned out to be the source of the year window.

---

## RTC Validation Uses Signed Bases
  
The main RTC validation functions do not explicitly compare against 2025.
Instead they use:(year - 2014) \< 12
implemented via a signed constant:-2014
Changing that constant to:-2020 
moves the accepted range while preserving the original 12-year design.
A separate startup guard uses:(year - 2013) \< 18 
This accepts 2013–2030, so 2031 was rejected after a power cycle even though 2031 worked while the camera remained powered on.
Changing its signed base from:-2013 to:-2019 (for example) moves the broader range to 2019–2036 and allows the complete 2020–2031 menu range to survive a power cycle.

# Key Addresses

These are the primary runtime addresses in Block 4.

```text
Block 4 base                     0xC0100000

Logger                           0xC010B4B8

Early system RTC guard           0xC023C494
Early system RTC base            0xC023C744
RTC guard 1                      0xC023C8A8
RTC guard 2                      0xC023C8DA

RTC validation base              0xC023CAE4

Menu value helper                0xC0323552

set_app_pref_from_menu           0xC0325350
Year setter branch               0xC03256EA

get_app_pref_for_menu            0xC032578E
Year getter branch               0xC0325900

Menu year base                   0xC06D1E1C

Bitmap table (normal)            0xC06F4749
Bitmap table (selected)          0xC06F4B09
```

---

# Ghidra Setup

## Import Settings

Import:

```text
HD3_20-firmware.bin
```

as:

```text
Format:   Raw Binary
Language: ARM:LE:32:v6
Base:     0x00000000
```

Then add a second memory block:

```text
Name: BLOCK4
Start: 0xC0100000
Offset in file: 0x050900
Length: 0x61A004
```

This mirrors the runtime layout used by the camera.

---

## Logger Fix

Ghidra often marks the logger as:

```text
No Return
```

which truncates analysis of key functions.

Function:

```text
0xC010B4B8
```

To fix:

1. Open the function.
2. Edit Function.
3. Uncheck:

```text
No Return
```

4. Re-disassemble affected regions.

---

## Thumb Mode

Some functions lose Thumb mode after the logger call.

If you see nonsense instructions such as:

```asm
ldc
andcs
rsc
```

instead of meaningful Thumb code:

```text
Set:
TMode = 1
```

then disassemble again.

---

# License

MIT License.

Use at your own risk. Flashing modified firmware can render a camera unusable.
