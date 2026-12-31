"""Build the native one-frame-per-command camera test from XWALLM."""

from pathlib import Path

from build_wallm import build as build_wallm

OUTPUT = Path(__file__).with_name('ZWALLP.CPL')

ENTRY = """WRITE(CRT,FTXT) 'WALLP: INTERACTIVE CAMERA TEST.'
WRITE(CRT,FTXT) 'SYS002 MUST BE ASSIGNED TO THE GRAPHICS DEVICE.'
CAMX=256
CAMZ=512
HDG=1
FRM=0
FSENT=0
FRESET:
VCMP=0
IF (CAMX.NE.256) GO TO FPSEL
IF (CAMZ.NE.512) GO TO FPSEL
VCMP=1
FPSEL:
"""

SEND_AND_INPUT = """IF (FRM.EQ.0) GO TO FOPEN
FSEND:
WRITE(TX,FPKT) TXHEAD,TXDATA,' 8 0'
IF (STATUS) GO TO FTXERR
WRITE(TX,FGFX) 'PRESENT'
IF (STATUS) GO TO FTXERR
FSENT=FSENT+1
FPROM:
WRITE(CRT,FTXT) '4=LEFT 6=RIGHT 8=FORWARD 2=BACKWARD 0=EXIT.'
READ(CRT,FIN) KEYV
IF (STATUS) GO TO FRDERR
IF (KEYV.EQ.0) GO TO FEXIT
IF (KEYV.EQ.4) GO TO FTURN
IF (KEYV.EQ.6) GO TO FTURN
IF (KEYV.EQ.8) GO TO FMOVE
IF (KEYV.EQ.2) GO TO FMOVE
WRITE(CRT,FTXT) 'ENTER 4, 6, 8, 2 OR 0.'
GO TO FPROM
FTURN:
NHDG=HDG-1
IF (KEYV.EQ.6) NHDG=HDG+1
IF (NHDG.LT.0) GO TO FYLIM
IF (NHDG.GT.2) GO TO FYLIM
HDG=NHDG
GO TO FNEXT
FMOVE:
NX=CAMX+STEPX
NZ=CAMZ+STEPZ
IF (KEYV.EQ.2) NX=CAMX-STEPX
IF (KEYV.EQ.2) NZ=CAMZ-STEPZ
IF (NX.LT.160) GO TO FMLIM
IF (NX.GT.352) GO TO FMLIM
IF (NZ.LT.416) GO TO FMLIM
IF (NZ.GT.608) GO TO FMLIM
CAMX=NX
CAMZ=NZ
FNEXT:
FRM=FSENT+1
GO TO FRESET
FYLIM:
WRITE(CRT,FTXT) 'CAMERA TURN LIMIT.'
GO TO FPROM
FMLIM:
WRITE(CRT,FTXT) 'CAMERA POSITION LIMIT.'
GO TO FPROM
FEXIT:
CLOSE TX
IF (STATUS) GO TO FTXBAD
WRITE(CRT,FNUM) 'FRAMES SENT',FSENT
WRITE(CRT,FTXT) 'WALL CAMERA TEST COMPLETE.'
STOP 0
FOPEN:
WRITE(CRT,FNUM) 'PREFLIGHT SLICES VERIFIED',DONE
WRITE(CRT,FTXT) 'OPENING SYS002 FOR CAMERA TEST.'
OPEN OUTPUT TX
IF (STATUS) GO TO FTXBAD
WRITE(TX,FGFX) 'GFX ON'
IF (STATUS) GO TO FTXERR
FRM=1
GO TO FSEND
FRDERR:
CLOSE TX
WRITE(CRT,FTXT) 'CRT INPUT ERROR.'
WRITE(CRT,FNUM) 'FRAMES SENT',FSENT
STOP 1
"""


def build():
    source = build_wallm()

    def replace(old, new):
        nonlocal source
        assert source.count(old) == 1, old
        source = source.replace(old, new)

    replace('SYSTEM WALLM ', 'SYSTEM WALLP ')
    replace('SET CAMX:256\nSET CAMZ:512\nINTEGER COSV,SINV',
            'INTEGER CAMX,CAMZ,COSV,SINV,STEPX,STEPZ')
    replace('INTEGER FSEL,NFRM,FRM,FSENT,GTOT,VTOT,ETOT,STOT\n'
            'INTEGER T0,TG,TV,TE,TS,TBEG,TDEL,ELAP,FRATE',
            'INTEGER KEYV,HDG,NHDG,NX,NZ,FRM,FSENT,VCMP')
    start = source.index("WRITE(CRT,FTXT) 'WALLM:")
    end = source.index('REFPTR=0\nREND=0\n', start)
    source = source[:start] + ENTRY + source[end:]
    replace('IF (FRM.EQ.2) GO TO FPOSEB\nIF (FRM.EQ.4) GO TO FPOSEC',
            'IF (HDG.LT.1) GO TO FPOSEB\nIF (HDG.GT.1) GO TO FPOSEC')

    # Forward is the camera +Z axis in world coordinates, (sin, cos).
    # Scale the Q8.8 pair by 64 raw units and round each component.
    for cosine, sine in ((237, 98), (251, 50), (213, 142)):
        pose = f'COSV={cosine}\nSINV={sine}\n'
        replace(pose, pose + f'STEPX={(sine + 2) // 4}\nSTEPZ={(cosine + 2) // 4}\n')

    replace('IF (FRM.EQ.0) GO TO FVSCAN\nGTIME(INTEGER,TG)\nFVSCAN:\n', '')
    # At the start position, compare both words per slice to the tested
    # heading's table. At translated positions, copy the freshly rasterized
    # pair while retaining the same batch, frame and wire cursor checks.
    replace('WVLOOP EQU *\n', '''WVLOOP EQU *
        LDA/    VCMP+2
        BNZ     WVREF
        LDA+    Y+
        LDA+    Y+
        JMP/    WVPUT
WVREF EQU *
''')
    replace('        LDA/    ACT+2\n        STA+    Z+\n',
            '        LDA/    ACT+2\nWVPUT EQU *\n        STA+    Z+\n')
    replace('IF (REFPTR.NE.REND) GO TO WPBAD\n',
            'IF (VCMP.EQ.0) GO TO WPKCHK\n'
            'IF (REFPTR.NE.REND) GO TO WPBAD\nWPKCHK:\n')
    replace('IF (FRM.EQ.0) GO TO SSERIAL\nGTIME(INTEGER,TV)\nSSERIAL:\n', '')
    start = source.index('IF (FRM.EQ.0) GO TO FOPEN\n')
    end = source.index('FTXERR:\n', start)
    source = source[:start] + SEND_AND_INPUT + source[end:]
    assert max(map(len, source.splitlines())) <= 72
    return source


if __name__ == '__main__':
    OUTPUT.write_bytes(build().encode('ascii'))
