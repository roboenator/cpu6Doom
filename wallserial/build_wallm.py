"""Build a native camera sweep from the verified WALLF frame loop."""

from pathlib import Path
import sys

from build_wallf import build as build_wallf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from wallview.check_wallv import DirectModel, read_scene, scene_reference

OUTPUT = Path(__file__).with_name('ZWALLM.CPL')

# The Q8.8 cosine and sine are rounded at 22.5, 11.25 and 33.75 degrees.
# Frame zero (preflight) and frames 1, 3 and 5 use the original view.
SIDE_VIEWS = (
    (2, 251, 50, 'FPOSEB', 'WREFB', 'WRBGUA'),
    (4, 213, 142, 'FPOSEC', 'WREFC', 'WRCGUA'),
)


def load_reference(start, end):
    return (f'        LDA=    {start}\n'
            '        STA/    REFPTR+2\n'
            f'        LDA=    {end}\n'
            '        STA/    REND+2\n')


def build():
    source = build_wallf()
    data = source.rsplit('\nDIRECT\n', 1)[1].split('\nCPL\n', 1)[0].strip()
    walls = read_scene(DirectModel(source, data))

    def replace(old, new):
        nonlocal source
        assert source.count(old) == 1, old
        source = source.replace(old, new)

    replace('SYSTEM WALLF ', 'SYSTEM WALLM ')
    replace('SET COSV:237\nSET SINV:98', 'INTEGER COSV,SINV')
    replace('WALLF: NATIVE GRAPHICS FRAME LOOP BENCHMARK.',
            'WALLM: NATIVE GRAPHICS CAMERA SWEEP.')
    replace('1=ONE FRAME, 2=20 FRAMES, 3=LOOP 20 FRAMES, 0=EXIT.',
            '1=FIVE CAMERA FRAMES, 0=EXIT.')
    replace('NFRM=20\nIF (FSEL.EQ.1) NFRM=1\n'
            'IF (FSEL.LT.1) STOP 1\nIF (FSEL.GT.3) STOP 1',
            'IF (FSEL.NE.1) STOP 1\nNFRM=5')
    replace(load_reference('WREF', 'WRGUAR'), '')
    replace('REFPTR=0\nREND=0\n', '')

    choose_view = 'FRESET:\nREFPTR=0\nREND=0\n'
    choose_view += ''.join(f'IF (FRM.EQ.{frame}) GO TO {label}\n'
                           for frame, _, _, label, _, _ in SIDE_VIEWS)
    choose_view += 'COSV=237\nSINV=98\nDIRECT\n' + load_reference('WREF', 'WRGUAR') + 'CPL\n'
    reference_tables = []
    guard_checks = []
    for _, cosine, sine, label, start, end in SIDE_VIEWS:
        choose_view += (f'GO TO FPINIT\n{label}:\nCOSV={cosine}\nSINV={sine}\nDIRECT\n'
                        + load_reference(start, end) + 'CPL\n')
        expected, _ = scene_reference(walls, cosine, sine)
        reference_tables.append(f'{start} EQU *\n'
                                + ''.join(f"        DW      X'{expected[i:i+2].hex().upper()}'\n"
                                          for i in range(0, len(expected), 2))
                                + f'{end} EQU *\n'
                                "        DW      X'00BC'\n"
                                "        DW      X'614E'\n")
        guard_checks.append(f'DIRECT\n        ZAD     /{end}(4),/GVAL(4)\nCPL\n'
                            'IF (GVAL.NE.12345678) GO TO WGBAD\n')
    replace('FRESET:\n', choose_view + 'FPINIT:\n')
    replace('IF (FRM.EQ.0) GO TO SSERIAL\n',
            ''.join(guard_checks) + 'IF (FRM.EQ.0) GO TO SSERIAL\n')
    replace('\nCPL\nEND\n', '\n' + ''.join(reference_tables) + 'CPL\nEND\n')

    replace('IF (FSEL.EQ.3) GO TO FSTATS\n', '')
    replace('FSTATS:\n', '')
    replace('IF (FSEL.EQ.3) GO TO FLOOP\n', '')
    replace('FLOOP:\nWRITE(CRT,FTXT) \'WALL 20-FRAME BATCH COMPLETE. CTRL+C TO STOP.\'\n'
            'GO TO FNEW\n', '')
    replace('FNEW:\n', '')
    replace('OPENING SYS002 FOR FRAME LOOP.', 'OPENING SYS002 FOR CAMERA SWEEP.')
    replace('WALL FRAME LOOP COMPLETE.', 'WALL CAMERA SWEEP COMPLETE.')
    assert max(map(len, source.splitlines())) <= 72
    return source


if __name__ == '__main__':
    OUTPUT.write_bytes(build().encode('ascii'))
