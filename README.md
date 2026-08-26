# GoPro HERO (2014) Year Fix

Patch the GoPro HERO (2014) firmware so the camera supports years **2020–2031** instead of the original **2014–2025** range.

This repository contains a Python patcher that modifies the firmware image and recalculates all required integrity checks so the camera accepts the update.

Firmware 1.09 can be downloaded here: https://gopro.com/en/us/support/hero-2014-product-update/windows

---

# Status

Current status: **working and hardware verified**.

✅ Firmware installs successfully
✅ Years 2020–2031 selectable
✅ Correct EXIF timestamps
✅ Correct date/menu persistence
✅ 2031 retained correctly after power cycle
✅ Full 2020–2031 range verified on hardware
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

# Python Patcher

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

The patcher:

1. Updates the bitmap tables.
2. Changes:
   ```text
   14 -> 20
   ```
3. Changes:
   ```text
   -2014 -> -2020
   ```
4. Recalculates the Block 4 CRC.
5. Recalculates the global firmware CRC.
6. Verifies both.

---

# Flashing

Use the normal GoPro manual firmware-update procedure.

1. Put the patched firmware into the official `UPDATE` directory - renaming it to HD3_20-firmware.bin
2. Keep all original filenames unchanged.
3. Copy the entire `UPDATE` folder to the SD card root.
4. Insert SD card.
5. Power on the camera.
6. Wait for update completion.

---

# Verification

After flashing:

1. Select:
   ```text
   2020
   ```
2. Select:
   ```text
   2026
   ```
3. Select:
   ```text
   2031
   ```

For each test, verify:

- Menu display
- Reopening of menu
- EXIF timestamps
- Filesystem timestamps
- Persistence after power cycle, particularly for 2031

---

# What This Patch Does

The patch performs four coordinated modifications.

## 1. Date Picker Window

Changes the visible year picker from:

```text
2014–2025
```

to:

```text
2020–2031
```

by modifying the bitmap-reference tables in Block 4.
The firmware from GoPro already includes graphics and art for the years 2026 - 2031.

---

## 2. Menu Year Base

Changes the internal menu year base:

```text
14 -> 20
```

This causes:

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

Changes the RTC validation base:

```text
-2014 -> -2020
```

while preserving the camera's original 12-year validation window.

The result is:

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
  
Changes an earlier, broader RTC validation base:-2013 -\> -2019  
while preserving the original 18-year validation window.  
The valid range becomes:2019–2036  
instead of:2013–2030  
This guard runs during camera startup. Without this change, a retained date of 1 January 2031 is rejected and replaced with 1 January 2013. The later 2020–2031 guard then rejects 2013 and resets the date again to 1 January 2020.  
Moving the base to -2019 preserves the firmware's original design, where the broader system guard begins one year before the menu year window.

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

Only Block 4 is modified by this project.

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

The CRC covers only the Block 4 payload.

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
This accepts 2013–2030, so 2031 was rejected after a power cycle even though 2031 worked while the camera remained powered on. Changing its signed base from:-2013  
to:-2019  
moves the broader range to 2019–2036 and allows the complete 2020–2031 menu range to survive a power cycle.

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
