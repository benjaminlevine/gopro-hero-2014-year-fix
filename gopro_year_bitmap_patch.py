#!/usr/bin/env python3
"""Patch GoPro HERO (2014) HD3.20 for a configurable 12-year window.

Use --window-start from 2020 through 2028. All three year bases are moved
together, including the earlier startup RTC guard. Existing assets are reused through
2031; later years through 2039 are generated in unused 2012-2019 slots.
"""
import argparse, struct, sys, zlib
from pathlib import Path

MAGIC=0xA324EB90; HEADER=0x100; OFF_LEN=0x0C; OFF_MAGIC=0x18
B4=0x050800; B5=0x66B000
PICK_N=0x645049; PICK_S=0x645409; PICK_STRIDE=0x50
MIN_START=2020; MAX_START=2028
MENU_BASE=0x62271C; RTC_BASE=0x18D3E4; EARLY_RTC_BASE=0x18D044
DIR_N=0x67B980; DIR_S=0x67C380; DIR_STRIDE=0x80
BMP_N=0x786100; BMP_S=0x790100; BMP_STRIDE=0x800
BMP_SIZE=150; PIX_OFF=62; WIDTH=58; HEIGHT=11; ROW_BYTES=8; PIX_LEN=88
ONES=slice(23,29)  # Verified by pixel-diffing original 2020 against 2022-2025.

def u32(d,o): return struct.unpack_from('<I',d,o)[0]
def s32(d,o): return struct.unpack_from('<i',d,o)[0]
def put_u32(d,o,v): struct.pack_into('<I',d,o,v&0xffffffff)
def put_s32(d,o,v): struct.pack_into('<i',d,o,v)
def bmp_addr(y,sel=False): return (BMP_S if sel else BMP_N)+(y-2012)*BMP_STRIDE
def dir_addr(y,sel=False): return (DIR_S if sel else DIR_N)+(y-2012)*DIR_STRIDE
def name(y,sel=False): return f"bmp_60x75/menu_item_date_time_{y}{'_selected' if sel else ''}.bmp".encode()

def check_bmp(d,a,label):
    got=(bytes(d[a:a+2]),u32(d,a+2),u32(d,a+10),struct.unpack_from('<i',d,a+18)[0],struct.unpack_from('<i',d,a+22)[0],struct.unpack_from('<H',d,a+28)[0])
    exp=(b'BM',150,62,58,11,1)
    if got!=exp: raise ValueError(f'{label}: bad BMP at 0x{a:x}: {got}')

def rows(d,a):
    check_bmp(d,a,'bitmap'); p=d[a+PIX_OFF:a+BMP_SIZE]; out=[]
    for fr in range(HEIGHT):
        raw=p[fr*ROW_BYTES:(fr+1)*ROW_BYTES]
        out.append([(raw[x//8]>>(7-x%8))&1 for x in range(WIDTH)])
    return list(reversed(out))

def rowbytes(rs):
    if len(rs)!=HEIGHT or any(len(r)!=WIDTH for r in rs): raise ValueError('bad rows')
    out=bytearray()
    for r in reversed(rs):
        q=list(r)+[1]*(ROW_BYTES*8-WIDTH)
        for k in range(0,ROW_BYTES*8,8):
            v=0
            for j in range(8): v|=q[k+j]<<(7-j)
            out.append(v)
    if len(out)!=PIX_LEN: raise ValueError('bad pixel length')
    return bytes(out)

def compose(d,target,sel=False):
    # Keep the original 2030 template and replace exactly the true ones-glyph
    # columns with the matching state-specific glyph from 2022-2025.
    t=rows(d,bmp_addr(2030,sel)); g=rows(d,bmp_addr(2020+target%10,sel))
    out=[r[:] for r in t]
    for i in range(HEIGHT): out[i][ONES]=g[i][ONES]
    return out

def make_plan(start):
    if not MIN_START <= start <= MAX_START:
        raise ValueError(f'--window-start must be {MIN_START}-{MAX_START}')
    targets=list(range(start,start+12))
    generated=[y for y in targets if y>2031]
    donors=dict(zip(range(2012,2012+len(generated)),generated))
    return targets,donors

def validate_input(d,start,donors):
    if len(d)<BMP_S+20*BMP_STRIDE: raise ValueError('firmware too short')
    for h in (B4,B5):
        if u32(d,h+OFF_MAGIC)!=MAGIC: raise ValueError(f'bad magic at 0x{h+OFF_MAGIC:x}')
    if u32(d,MENU_BASE) not in {14,20,24,start-2000}: raise ValueError('unexpected menu base')
    if s32(d,RTC_BASE) not in {-2014,-2020,-2024,-start}: raise ValueError('unexpected main RTC base')
    if s32(d,EARLY_RTC_BASE) not in {-2013,-2019,-2023,-(start-1)}: raise ValueError('unexpected early RTC base')
    for sel in (False,True):
        for y in range(2012,2032): check_bmp(d,bmp_addr(y,sel),f'{y} {sel}')
        for donor,target in donors.items():
            a=dir_addr(donor,sel); cur=bytes(d[a:a+64]).split(b'\0',1)[0]
            if cur not in {name(donor,sel),name(target,sel)}: raise ValueError(f'bad directory at 0x{a:x}: {cur!r}')

def patch(d,start,targets,donors,dry=False):
    for sel in (False,True):
        for donor,target in donors.items():
            a=bmp_addr(donor,sel); pix=rowbytes(compose(d,target,sel))
            if not dry: d[a+PIX_OFF:a+BMP_SIZE]=pix
            a=dir_addr(donor,sel); old,new=name(donor,sel),name(target,sel)
            if bytes(d[a:a+len(new)])!=new:
                if bytes(d[a:a+len(old)])!=old: raise ValueError(f'bad name at 0x{a:x}')
                if not dry: d[a:a+len(new)]=new
    for base in (PICK_N,PICK_S):
        for i,y in enumerate(targets):
            a=base+i*PICK_STRIDE; cur=bytes(d[a:a+4])
            if not cur.isdigit(): raise ValueError(f'bad picker at 0x{a:x}')
            if not dry: d[a:a+4]=str(y).encode()
    if not dry:
        put_u32(d,MENU_BASE,start-2000)
        put_s32(d,RTC_BASE,-start)
        put_s32(d,EARLY_RTC_BASE,-(start-1))

def fix_block(d,h):
    n=u32(d,h+OFF_LEN); old=u32(d,h); new=zlib.crc32(bytes(d[h+HEADER:h+HEADER+n]))&0xffffffff; put_u32(d,h,new); return old,new

def verify_block(d,h):
    n=u32(d,h+OFF_LEN); stored=u32(d,h); calc=zlib.crc32(bytes(d[h+HEADER:h+HEADER+n]))&0xffffffff
    if stored!=calc: raise ValueError(f'CRC mismatch at 0x{h:x}')

def fix_global(d):
    old=int.from_bytes(d[-4:],'big'); new=zlib.crc32(bytes(d[:-4]))&0xffffffff; d[-4:]=new.to_bytes(4,'big'); return old,new

def verify_output(path,original_len,start,targets,donors):
    d=bytearray(Path(path).read_bytes())
    if len(d)!=original_len: raise ValueError('output size changed')
    validate_input(d,start,donors)
    if u32(d,MENU_BASE)!=start-2000: raise ValueError('menu base mismatch')
    if s32(d,RTC_BASE)!=-start: raise ValueError('main RTC base mismatch')
    if s32(d,EARLY_RTC_BASE)!=-(start-1): raise ValueError('early RTC base mismatch')
    for base in (PICK_N,PICK_S):
        for i,y in enumerate(targets):
            if bytes(d[base+i*PICK_STRIDE:base+i*PICK_STRIDE+4])!=str(y).encode(): raise ValueError(f'picker mismatch {y}')
    for sel in (False,True):
        for donor,target in donors.items():
            a=dir_addr(donor,sel)
            if bytes(d[a:a+len(name(target,sel))])!=name(target,sel): raise ValueError(f'name mismatch {target}')
            a=bmp_addr(donor,sel)
            if bytes(d[a+PIX_OFF:a+BMP_SIZE])!=rowbytes(compose(d,target,sel)): raise ValueError(f'pixel mismatch {target}')
    verify_block(d,B4); verify_block(d,B5)
    if int.from_bytes(d[-4:],'big')!=(zlib.crc32(bytes(d[:-4]))&0xffffffff): raise ValueError('global CRC mismatch')
    return d

def main():
    ap=argparse.ArgumentParser(description='Patch GoPro HERO (2014) HD3.20 for a configurable 12-year window')
    ap.add_argument('input'); ap.add_argument('output')
    ap.add_argument('--window-start',type=int,required=True,help='first year, 2020-2028')
    ap.add_argument('--dry-run',action='store_true'); a=ap.parse_args()
    try:
        targets,donors=make_plan(a.window_start); original=Path(a.input).read_bytes(); d=bytearray(original)
        validate_input(d,a.window_start,donors)
        print(f'Target window: {targets[0]}-{targets[-1]}')
        print(f'Menu base: {a.window_start-2000}; main RTC base: {-a.window_start}; early RTC base: {-(a.window_start-1)}')
        if targets[-1] >= 2038:
            print('WARNING: window includes 2038 or later. Dates at and after 2038-01-19 03:14:08 are experimental and may overflow 32-bit signed time paths or produce incorrect EXIF, filesystem, active-clock or restored RTC dates.')
        print('Generated assets: '+(', '.join(f'{x}->{y}' for x,y in donors.items()) if donors else 'none'))
        patch(d,a.window_start,targets,donors,a.dry_run)
        if a.dry_run: print('Dry run passed; no output written.'); return 0
        o4,n4=fix_block(d,B4); o5,n5=fix_block(d,B5); og,ng=fix_global(d)
        Path(a.output).write_bytes(d); reread=verify_output(a.output,len(original),a.window_start,targets,donors)
        print(f'Block 4 CRC: 0x{o4:08x} -> 0x{n4:08x}')
        print(f'Block 5 CRC: 0x{o5:08x} -> 0x{n5:08x}')
        print(f'Global CRC:  0x{og:08x} -> 0x{ng:08x}')
        print(f'Wrote, reread and verified {a.output} ({len(reread):,} bytes)'); return 0
    except (OSError,ValueError,struct.error) as e:
        print(f'ERROR: {e}',file=sys.stderr); return 1
if __name__=='__main__': sys.exit(main())
