#!/usr/bin/env python3
"""Patch GoPro HERO (2014) HD3.20 firmware to the 2020-2031 year window.

This fixed-purpose patch:

1. Changes both 12-entry bitmap tables from 2014-2025 to 2020-2031.
2. Changes the ARMv6 menu year base from 14 to 20. The setter adds the base
   to the slot and the getter subtracts the same base, preserving symmetry.
3. Changes the application RTC validation base from -2014 to -2020. The
   existing unsigned comparison against 12 remains unchanged, moving the
   accepted window and fallback year to 2020-2031.
4. Changes the earlier system RTC guard base from -2013 to -2019. Its existing
   width of 18 remains unchanged, moving its accepted range from 2013-2030 to
   2019-2036 and preserving the original one-year offset from the menu window.
5. Recalculates the block 4 CRC32 and the big-endian whole-file CRC32 trailer.

Usage:

    python3 gopro_year_patch.py input.bin output.bin
    python3 gopro_year_patch.py input.bin output.bin --dry-run

The script validates every patch site and is idempotent: target values are
accepted as already patched. Modified firmware can render a camera unusable;
test the first, middle and last years, menu reopening, EXIF and persistence.
"""

import argparse
import struct
import sys
import zlib

MAGIC = 0xA324EB90
HEADER_SIZE = 0x100
OFF_CRC = 0x00
OFF_LENGTH = 0x0C
OFF_MAGIC = 0x18

BLOCK4_HEADER_OFFSET = 0x050800
BLOCK4_PAYLOAD_OFFSET = BLOCK4_HEADER_OFFSET + HEADER_SIZE

TABLE_RECORD_STRIDE = 0x50
TABLE_SLOT_COUNT = 12
STOCK_WINDOW_START_YEAR = 2014
TARGET_WINDOW_START_YEAR = 2020
TARGET_WINDOW_END_YEAR = 2031
NORMAL_TABLE_FIRST_YEAR_OFFSET = 0x645049
SELECTED_TABLE_FIRST_YEAR_OFFSET = 0x645409

# Runtime 0xC06D1E1C. The setter adds this to the slot; the getter subtracts it.
MENU_YEAR_BASE_OFFSET = 0x62271C
MENU_YEAR_BASE_STOCK = 14
MENU_YEAR_BASE_TARGET = 20

# Runtime 0xC023CAE4. The guards accept unsigned(year + base) < 12 and negate
# this signed base for the invalid-date fallback year.
RTC_BASE_OFFSET = 0x18D3E4
RTC_BASE_STOCK = -2014
RTC_BASE_TARGET = -2020
RTC_WINDOW_WIDTH = 12


# Runtime 0xC023C744. An earlier system guard accepts
# unsigned(year + base) < 18 and negates this base for its fallback year.
# Moving -2013 to -2019 preserves the stock relationship: this broader guard
# starts one year before the menu/application window.
EARLY_RTC_BASE_OFFSET = 0x18D044
EARLY_RTC_BASE_STOCK = -2013
EARLY_RTC_BASE_TARGET = -2019
EARLY_RTC_WINDOW_WIDTH = 18


def u32(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def s32(data, offset):
    return struct.unpack_from("<i", data, offset)[0]


def set_u32(data, offset, value):
    struct.pack_into("<I", data, offset, value & 0xFFFFFFFF)


def set_s32(data, offset, value):
    struct.pack_into("<i", data, offset, value)


def verify_firmware(data):
    required_end = max(
        MENU_YEAR_BASE_OFFSET + 4,
        RTC_BASE_OFFSET + 4,
        EARLY_RTC_BASE_OFFSET + 4,
        NORMAL_TABLE_FIRST_YEAR_OFFSET + TABLE_RECORD_STRIDE * TABLE_SLOT_COUNT,
        SELECTED_TABLE_FIRST_YEAR_OFFSET + TABLE_RECORD_STRIDE * TABLE_SLOT_COUNT,
    )
    if len(data) < required_end:
        raise ValueError(
            f"Firmware is too short: need at least 0x{required_end:x} bytes, "
            f"found 0x{len(data):x}."
        )

    magic_offset = BLOCK4_HEADER_OFFSET + OFF_MAGIC
    magic = u32(data, magic_offset)
    if magic != MAGIC:
        raise ValueError(
            f"Block 4 magic mismatch at 0x{magic_offset:x}: expected "
            f"0x{MAGIC:08x}, found 0x{magic:08x}."
        )

    length = u32(data, BLOCK4_HEADER_OFFSET + OFF_LENGTH)
    payload_end = BLOCK4_PAYLOAD_OFFSET + length
    if payload_end > len(data) - 4:
        raise ValueError(
            f"Block 4 payload extends past the firmware body: end "
            f"0x{payload_end:x}, file size 0x{len(data):x}."
        )

    menu_base = u32(data, MENU_YEAR_BASE_OFFSET)
    if menu_base not in (MENU_YEAR_BASE_STOCK, MENU_YEAR_BASE_TARGET):
        raise ValueError(
            f"Unexpected menu year base at 0x{MENU_YEAR_BASE_OFFSET:x}: "
            f"expected {MENU_YEAR_BASE_STOCK} or {MENU_YEAR_BASE_TARGET}, "
            f"found {menu_base}."
        )

    rtc_base = s32(data, RTC_BASE_OFFSET)
    if rtc_base not in (RTC_BASE_STOCK, RTC_BASE_TARGET):
        raise ValueError(
            f"Unexpected RTC base at 0x{RTC_BASE_OFFSET:x}: expected "
            f"{RTC_BASE_STOCK} or {RTC_BASE_TARGET}, found {rtc_base}."
        )


def patch_early_rtc_base(data, dry_run, log):
    current = s32(data, EARLY_RTC_BASE_OFFSET)
    if current == EARLY_RTC_BASE_TARGET:
        log(
            f"Early RTC validation base at 0x{EARLY_RTC_BASE_OFFSET:x}: "
            f"already {EARLY_RTC_BASE_TARGET}"
        )
        return
    if current != EARLY_RTC_BASE_STOCK:
        raise ValueError(
            f"Unexpected early RTC base at 0x{EARLY_RTC_BASE_OFFSET:x}: "
            f"expected {EARLY_RTC_BASE_STOCK} or {EARLY_RTC_BASE_TARGET}, "
            f"found {current}."
        )
    log(
        f"Early RTC validation range: 2013-2030 -> 2019-2036 "
        f"(base {EARLY_RTC_BASE_STOCK} -> {EARLY_RTC_BASE_TARGET}, "
        f"width remains {EARLY_RTC_WINDOW_WIDTH})"
    )
    if not dry_run:
        set_s32(data, EARLY_RTC_BASE_OFFSET, EARLY_RTC_BASE_TARGET)


def patch_bitmap_tables(data, dry_run, log):
    log(
        f"Year bitmap window: {STOCK_WINDOW_START_YEAR}-2025 -> "
        f"{TARGET_WINDOW_START_YEAR}-{TARGET_WINDOW_END_YEAR}"
    )

    for label, table_base in (
        ("normal", NORMAL_TABLE_FIRST_YEAR_OFFSET),
        ("selected", SELECTED_TABLE_FIRST_YEAR_OFFSET),
    ):
        for slot in range(TABLE_SLOT_COUNT):
            offset = table_base + slot * TABLE_RECORD_STRIDE
            stock = str(STOCK_WINDOW_START_YEAR + slot).encode("ascii")
            target = str(TARGET_WINDOW_START_YEAR + slot).encode("ascii")
            current = bytes(data[offset:offset + 4])

            if current == target:
                log(f"  [{label}] 0x{offset:x}: already {target.decode()}")
                continue
            if current != stock:
                raise ValueError(
                    f"Unexpected year bytes at 0x{offset:x} in the {label} "
                    f"table: expected {stock!r} or {target!r}, found "
                    f"{current!r}."
                )

            log(
                f"  [{label}] 0x{offset:x}: {stock.decode()} -> "
                f"{target.decode()}"
            )
            if not dry_run:
                data[offset:offset + 4] = target


def patch_menu_year_base(data, dry_run, log):
    current = u32(data, MENU_YEAR_BASE_OFFSET)
    if current == MENU_YEAR_BASE_TARGET:
        log(
            f"Menu year base at 0x{MENU_YEAR_BASE_OFFSET:x}: already "
            f"{MENU_YEAR_BASE_TARGET}"
        )
        return
    if current != MENU_YEAR_BASE_STOCK:
        raise ValueError(
            f"Unexpected menu year base at 0x{MENU_YEAR_BASE_OFFSET:x}: "
            f"expected {MENU_YEAR_BASE_STOCK}, found {current}."
        )

    log(
        f"Menu year base at 0x{MENU_YEAR_BASE_OFFSET:x}: "
        f"{MENU_YEAR_BASE_STOCK} -> {MENU_YEAR_BASE_TARGET}"
    )
    if not dry_run:
        set_u32(data, MENU_YEAR_BASE_OFFSET, MENU_YEAR_BASE_TARGET)


def patch_rtc_base(data, dry_run, log):
    current = s32(data, RTC_BASE_OFFSET)
    if current == RTC_BASE_TARGET:
        log(
            f"RTC validation base at 0x{RTC_BASE_OFFSET:x}: already "
            f"{RTC_BASE_TARGET}"
        )
        return
    if current != RTC_BASE_STOCK:
        raise ValueError(
            f"Unexpected RTC base at 0x{RTC_BASE_OFFSET:x}: expected "
            f"{RTC_BASE_STOCK}, found {current}."
        )

    log(
        f"RTC validation base at 0x{RTC_BASE_OFFSET:x}: "
        f"{RTC_BASE_STOCK} -> {RTC_BASE_TARGET}"
    )
    log(
        f"  The comparison remains {RTC_WINDOW_WIDTH}; valid years and the "
        f"fallback year move to {TARGET_WINDOW_START_YEAR}-"
        f"{TARGET_WINDOW_END_YEAR}."
    )
    if not dry_run:
        set_s32(data, RTC_BASE_OFFSET, RTC_BASE_TARGET)


def recompute_block4_crc(data):
    length = u32(data, BLOCK4_HEADER_OFFSET + OFF_LENGTH)
    payload_end = BLOCK4_PAYLOAD_OFFSET + length
    old_crc = u32(data, BLOCK4_HEADER_OFFSET + OFF_CRC)
    new_crc = zlib.crc32(bytes(data[BLOCK4_PAYLOAD_OFFSET:payload_end])) & 0xFFFFFFFF
    set_u32(data, BLOCK4_HEADER_OFFSET + OFF_CRC, new_crc)
    return old_crc, new_crc


def recompute_global_crc(data):
    old_crc = int.from_bytes(bytes(data[-4:]), "big")
    new_crc = zlib.crc32(bytes(data[:-4])) & 0xFFFFFFFF
    data[-4:] = new_crc.to_bytes(4, "big")
    return old_crc, new_crc


def verify_checksums(data):
    length = u32(data, BLOCK4_HEADER_OFFSET + OFF_LENGTH)
    payload_end = BLOCK4_PAYLOAD_OFFSET + length

    stored_block_crc = u32(data, BLOCK4_HEADER_OFFSET + OFF_CRC)
    calculated_block_crc = (
        zlib.crc32(bytes(data[BLOCK4_PAYLOAD_OFFSET:payload_end])) & 0xFFFFFFFF
    )
    if stored_block_crc != calculated_block_crc:
        raise ValueError(
            f"Block 4 CRC verification failed: stored "
            f"0x{stored_block_crc:08x}, calculated "
            f"0x{calculated_block_crc:08x}."
        )

    stored_global_crc = int.from_bytes(bytes(data[-4:]), "big")
    calculated_global_crc = zlib.crc32(bytes(data[:-4])) & 0xFFFFFFFF
    if stored_global_crc != calculated_global_crc:
        raise ValueError(
            f"Global CRC verification failed: stored "
            f"0x{stored_global_crc:08x}, calculated "
            f"0x{calculated_global_crc:08x}."
        )


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Patch GoPro HERO (2014) HD3.20 firmware to the fixed "
            "2020-2031 date-menu and RTC window."
        )
    )
    parser.add_argument("input", help="Input HD3.20 firmware image")
    parser.add_argument("output", help="Output path for patched firmware")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and report changes without writing an output file",
    )
    args = parser.parse_args()

    def log(message=""):
        print(message)

    try:
        with open(args.input, "rb") as firmware_file:
            data = bytearray(firmware_file.read())

        log(f"Loaded {args.input} ({len(data)} bytes)")
        verify_firmware(data)

        log("\n=== Patching year bitmap tables ===")
        patch_bitmap_tables(data, args.dry_run, log)

        log("\n=== Patching menu year base ===")
        patch_menu_year_base(data, args.dry_run, log)

        log("\n=== Patching RTC validation base ===")
        patch_rtc_base(data, args.dry_run, log)

        log("\n=== Patching early system RTC validation base ===")
        patch_early_rtc_base(data, args.dry_run, log)

        if args.dry_run:
            log("\nDry run complete. No output file was written.")
            return 0

        log("\n=== Recomputing checksums ===")
        old_block_crc, new_block_crc = recompute_block4_crc(data)
        log(
            f"Block 4 CRC32: 0x{old_block_crc:08x} -> "
            f"0x{new_block_crc:08x}"
        )

        old_global_crc, new_global_crc = recompute_global_crc(data)
        log(
            f"Global CRC32:  0x{old_global_crc:08x} -> "
            f"0x{new_global_crc:08x}"
        )

        verify_checksums(data)

        with open(args.output, "wb") as firmware_file:
            firmware_file.write(data)

        log(f"\nWrote patched firmware to {args.output}")
        log("Verified block 4 and whole-file CRC32 values.")
        return 0

    except (OSError, ValueError, struct.error) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
