"""Build the first native cpu6Doom level using the XWALLP renderer."""

from pathlib import Path
import struct

from build_wallm import scene_reference
from build_wallp import build as build_wallp

OUTPUT = Path(__file__).with_name('ZGAME1.CPL')
START = (384, 384)
RADIUS = 64
JOINT = 1024
LOW_RIGHT = 1024
UP_LEFT = 640
UP_RIGHT = 1792
UP_END = 2048
EXIT_Z = 1728

# Clockwise perimeter of two offset bays. Green marks the far wall.
WALLS = (
    (0, 0, LOW_RIGHT, 0, 0x7F),
    (LOW_RIGHT, 0, LOW_RIGHT, JOINT, 0x3F),
    (LOW_RIGHT, JOINT, UP_RIGHT, JOINT, 0x6F),
    (UP_RIGHT, JOINT, UP_RIGHT, UP_END, 0x1F),
    (UP_RIGHT, UP_END, UP_LEFT, UP_END, 0xAF),
    (UP_LEFT, UP_END, UP_LEFT, JOINT, 0x3F),
    (UP_LEFT, JOINT, 0, JOINT, 0x6F),
    (0, JOINT, 0, 0, 0x1F),
)

# Q8.8 cosine, sine, forward delta X, forward delta Z. Right turns
# increase the index. Cardinal steps are half a world unit.
ANGLES = (
    (256, 0, 0, 128), (181, 181, 90, 90),
    (0, 256, 128, 0), (-181, 181, 90, -90),
    (-256, 0, 0, -128), (-181, -181, -90, -90),
    (0, -256, -128, 0), (181, -181, -90, 90),
)

ENTRY = f"""ENTRYPOINT CRT
ENTRY
OPEN IO(CRT)
IF (STATUS) STOP 1
WRITE(CRT,FTXT) 'CPU6DOOM: THE GREEN EXIT.'
CAMX={START[0]}
CAMZ={START[1]}
HDG=0
FRM=0
FSENT=0
FRESET:
VCMP=0
IF (CAMX.NE.{START[0]}) GO TO GANGLE
IF (CAMZ.NE.{START[1]}) GO TO GANGLE
IF (HDG.NE.0) GO TO GANGLE
VCMP=1
GANGLE:
AOFF=HDG*8
REFPTR=0
REND=0
DIRECT
        STK     X,6
        LDA=    WREF
        STA/    REFPTR+2
        LDA=    WRGUAR
        STA/    REND+2
        LDA/    AOFF+2
        LDB=    WANGLE
        AAB
        XFR     B,Y
        LDA+    Y+
        STA/    WVAL+2
        ZAD     /WVAL+2(2),/COSV(4)
        LDA+    Y+
        STA/    WVAL+2
        ZAD     /WVAL+2(2),/SINV(4)
        LDA+    Y+
        STA/    WVAL+2
        ZAD     /WVAL+2(2),/STEPX(4)
        LDA+    Y+
        STA/    WVAL+2
        ZAD     /WVAL+2(2),/STEPZ(4)
        POP     X,6
CPL
"""

# Test an X leg at the old Z followed by a Z leg at the new X.
# The safe corridor is closed at both ends, and max |delta Z| is
# no greater than its length, so neither leg can tunnel across it.
PLAY = f"""IF (FRM.EQ.0) GO TO FOPEN
FSEND:
WRITE(TX,FPKT) TXHEAD,TXDATA,' 8 0'
IF (STATUS) GO TO FTXERR
WRITE(TX,FGFX) 'PRESENT'
IF (STATUS) GO TO FTXERR
FSENT=FSENT+1
IF (CAMZ.GE.{EXIT_Z}) GO TO GWIN
FPROM:
READB(CRT,KREC)
IF (STATUS) GO TO FRDERR
DIRECT
        ZAD     /KBYTE(1),/KEYV(4)
CPL
IF (KEYV.LT.0) KEYV=KEYV+128
IF (KEYV.EQ.48) GO TO FEXIT
IF (KEYV.EQ.52) GO TO FTURN
IF (KEYV.EQ.54) GO TO FTURN
IF (KEYV.EQ.56) GO TO FMOVE
IF (KEYV.EQ.50) GO TO FMOVE
GO TO FPROM
FTURN:
NHDG=HDG-1
IF (KEYV.EQ.54) NHDG=HDG+1
IF (NHDG.LT.0) NHDG=7
IF (NHDG.GT.7) NHDG=0
HDG=NHDG
GO TO FNEXT
FMOVE:
NX=CAMX+STEPX
NZ=CAMZ+STEPZ
IF (KEYV.EQ.50) NX=CAMX-STEPX
IF (KEYV.EQ.50) NZ=CAMZ-STEPZ
CKZ=CAMZ
CLEG=0
GCHECK:
IF (CKZ.LT.{RADIUS}) GO TO GBLOCK
IF (CKZ.GT.{UP_END - RADIUS}) GO TO GBLOCK
IF (CKZ.LT.{JOINT - RADIUS}) GO TO GLOW
IF (NX.LT.{UP_LEFT + RADIUS}) GO TO GBLOCK
IF (CKZ.GT.{JOINT + RADIUS}) GO TO GUPPER
GLOW:
IF (NX.LT.{RADIUS}) GO TO GBLOCK
IF (NX.GT.{LOW_RIGHT - RADIUS}) GO TO GBLOCK
GO TO GLEG
GUPPER:
IF (NX.GT.{UP_RIGHT - RADIUS}) GO TO GBLOCK
GLEG:
IF (CLEG.NE.0) GO TO GCOMMIT
CLEG=1
CKZ=NZ
GO TO GCHECK
GCOMMIT:
CAMX=NX
CAMZ=NZ
FNEXT:
FRM=FSENT+1
GO TO FRESET
GBLOCK:
WRITE(CRT,FTXT) 'WALL BLOCKED.'
GO TO FPROM
GWIN:
WRITE(CRT,FTXT) 'EXIT REACHED. LEVEL COMPLETE.'
GO TO FEXIT
FEXIT:
CLOSE TX
IF (STATUS) GO TO FTXBAD
WRITE(CRT,FNUM) 'FRAMES SENT',FSENT
CLOSE CRT
IF (STATUS) STOP 1
STOP 0
FOPEN:
WRITE(CRT,FNUM) 'PREFLIGHT SLICES VERIFIED',DONE
WRITE(CRT,FTXT) '4=LEFT 6=RIGHT 8=FORWARD 2=BACKWARD 0=QUIT.'
WRITE(CRT,FTXT) 'REACH THE GREEN EXIT WALL.'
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
CLOSE CRT
STOP 1
"""


def words(label, values):
    return f'{label} EQU *\n' + ''.join(f"        DW      X'{value & 0xffff:04X}'\n"
                                        for value in values)


def annotate(source):
    """Add native comments to the completed source and data tables."""
    comments = {
        'SYSTEM GAME1 (EXP=D,LL=240)': (
            'cpu6Doom - The Green Exit',
            'Render the starting view and each successful move or turn.',
            'CPL owns input, movement and output. DIRECT handles the',
            'fixed-width geometry, rasterization and buffer operations.',
            'Regenerate with wallserial/build_game1.py.',
        ),
        'FILE CRT:SYSIPT,CLASS=1,SEQ': (
            'SYSIPT takes keys and prints status. SYS002 carries graphics',
            'records and is normally assigned to the CRT2/MUX2 route.',
        ),
        'INTEGER IPTR,IEND,GPTR,GEND,RPTR,REND': (
            'IPTR reads WSCENE. GPTR writes WGEOM and RPTR reads it back.',
            'FPTR walks WFRAME, WPTR walks WWIRE, REFPTR walks WREF.',
            'Buffer ends are exclusive. DIRECT uses the low 16-bit',
            'address at offset +2 of each four-byte CPL INTEGER.',
        ),
        'INTEGER CSUM,SDIF,DX,DZ,P1,P2,P3,RX,RZ': (
            'Geometry scratch holds camera-relative coordinates,',
            'rotation products, clipped endpoints and projected X.',
        ),
        'INTEGER LPIX,RPIX,LDEP,RDEP,WSPAN,LO,HI,SLICE': (
            'LPIX/RPIX are projected endpoints. LO/HI delimit slices',
            'within the viewport. The Q fields interpolate scaled 1/depth.',
        ),
        'SET NWALLS:8': (
            'One scene has eight walls. The 320-pixel view has 80',
            'four-pixel slices. SBATCH bounds clear, draw and pack work.',
        ),
        'INTEGER CAMX,CAMZ,COSV,SINV,STEPX,STEPZ': (
            'Camera position, heading coefficients and forward offsets',
            'are Q8.8 values. One world unit is 256 raw units.',
            'CUTZ is the near plane. FOCAL and CENTER are in pixels.',
        ),
        'INTEGER SIPTR,SDPTR,SEND,SGRP,SLEFT,SPASS,SDATA,STMP': (
            'SIPTR reads raw slice pairs. SDPTR writes Base64 text up',
            'to SEND. SGRP counts groups and SPASS selects a triplet.',
        ),
        'INTEGER KEYV,HDG,NHDG,NX,NZ,FRM,FSENT,VCMP': (
            'HDG indexes the current heading. NX/NZ hold a tentative',
            'move. FRM is zero during preflight and the frame number',
            'thereafter. FSENT counts completed PRESENT writes.',
        ),
        'STRING TXDATA(218)': (
            'TXHEAD holds the 11-byte command prefix plus a zero byte.',
            'TXDATA holds 216 Base64 bytes plus a zero word.',
        ),
        'RECORD KREC(1)': (
            'READB fills exactly one byte, so a key needs no Enter.',
        ),
        'FRESET:': (
            'Compare against WREF only when both position and heading',
            'match the initial view, including when play returns there.',
        ),
        'GANGLE:': (
            'Read one eight-byte heading entry and sign-extend its',
            'four words into the rotation and movement variables.',
        ),
        'IPTR=0': (
            'Zero cursor variables before loading their low words.',
            'Precompute cos+sin and sin-cos once per frame.',
        ),
        'WGEODO:': (
            'Transform all eight walls. Y walks WSCENE and Z walks',
            'WGEOM. Save the cursors and restore X/Y/Z before yielding.',
        ),
        'RVERT EQU *': (
            'Subtract the camera position. Three multiplies rotate X/Z.',
            'The upper three product bytes implement the Q8.8 shift.',
            'Reject coordinates that cannot fit a signed word.',
        ),
        'WCLIP EQU *': (
            'Discard segments wholly behind CUTZ. For a crossing wall,',
            'interpolate X at CUTZ and replace the hidden endpoint.',
            'CTEST drops segments whose endpoints then coincide.',
        ),
        'WPROJ EQU *': (
            'Project each x as CENTER + trunc(FOCAL * x / z).',
            'Divide the signed 24-bit product by the 16-bit depth.',
        ),
        'WCLR:': (
            'Clear reciprocal depth and packed height/material for',
            'eight slices at a time. Depth zero means no wall yet.',
        ),
        'WREAD:': (
            'Read one geometry record. Skip rejected and zero-width',
            'walls. Sort retained endpoints by screen X with depth.',
        ),
        'WVCLP:': (
            'Clip coverage to the viewport and derive a half-open',
            'slice range. Interpolate from the original endpoints at',
            'the center pixel of each slice, x = 4 * slice + 2.',
        ),
        'WSBAT:': (
            'Visit at most SBATCH slices before yielding. Higher',
            'reciprocal depth wins. On a tie, keep the earlier wall.',
        ),
        'WWIN EQU *': (
            'Scale winning depth to height, round, and cap at 255.',
            'Pack height into the high byte and color into the low.',
        ),
        'WVERIFY:': (
            'When VCMP is set, compare both words of each slice and',
            'stop at the first mismatch. Copy just the height and',
            'material word to WWIRE for transmission on all views.',
        ),
        'WPKCHK:': (
            'Check final cursors and sentinel words before encoding.',
            'A failed check suppresses the affected frame.',
        ),
        'SLOAD:': (
            'Gather six raw bytes per group. The final group holds',
            'four bytes and uses a zero word to complete the buffer.',
        ),
        'SENC:': (
            'Each pass splits a 24-bit triplet into four 6-bit',
            'indices. The last pass emits two equals signs.',
        ),
        'SSEND:': (
            'Check both encoder cursors, terminate TXDATA and copy',
            'the WALL_FRAME prefix. Preflight also supplies frame one.',
        ),
        'FSEND:': (
            'Send the slice payload with ceiling and floor palette',
            'indices. PRESENT displays the completed frame at once.',
        ),
        'FPROM:': (
            'Wait on CRT0 after each presented frame. Clear the high',
            'bit of the sign-extended key before comparing ASCII.',
            'Ignore keys outside the movement and quit controls.',
        ),
        'FTURN:': (
            'Turn in 45-degree increments. Wrap the table index at',
            'both ends so the heading covers a full circle.',
        ),
        'FMOVE:': (
            'Propose a step along or against the current heading.',
            'Sweep X at the old Z first, then sweep Z at the new X.',
            'Commit both coordinates only after both checks succeed.',
        ),
        'GCHECK:': (
            'Apply player clearance at the walls. Near the join,',
            'require X to fit both rooms within the narrowed opening.',
            'The maximum Z step cannot jump across the join band.',
        ),
        'GWIN:': (
            'The send loop reaches here after presenting the view',
            'inside the exit band. Quit and win share device cleanup.',
        ),
        'FABORT:': (
            'Report the failed frame. During preflight SYS002 has',
            'not opened yet. Close CRT on all render failure paths.',
        ),
        'WMIN EQU *': (
            'Four-byte signed limits for rotated coordinates.',
        ),
        'WSCENE EQU *': (
            'Map perimeter. Eight records of signed words in order',
            'X1, Z1, X2, Z2, material. Each word is big-endian.',
            'Material uses a palette nibble above a shade nibble.',
            'Two offset rooms share an opening at Z = 1024 raw.',
            'The far green wall uses AF hex. Update the collision',
            'bounds in the generator when changing the perimeter.',
        ),
        'WSGUAR EQU *': (
            'Guard labels mark the ends of buffers and tables.',
            'WPKCHK checks their four-byte sentinel values.',
        ),
        'WGEOM EQU *': (
            'Eight six-word records. In order, each holds keep flag,',
            'Z1, Z2, projected X1, projected X2, and material.',
            'Keep is 0 for culled, 1 for retained, or 2 for overflow.',
        ),
        'WFRAME EQU *': (
            '80 entries of four bytes each. The first word holds',
            'reciprocal depth. The second holds height and material.',
        ),
        'WWIRE EQU *': (
            '80 height/material byte pairs in left-to-right order.',
            'Each pair represents a four-pixel slice on the display.',
        ),
        'WREF EQU *': (
            'Expected WFRAME at spawn, built by the reference model.',
            'Both words per slice are used for preflight comparison.',
        ),
        'SBUF EQU *': (
            'Encoder workspace for two consecutive three-byte groups.',
        ),
        'SALPHA EQU *': (
            'Base64 lookup stores one ASCII byte in each word.',
            'Index 64 is the equals sign used for padding.',
        ),
        'WANGLE EQU *': (
            'Eight Q8.8 records of four signed words each. In order',
            'they hold cosine, sine, forward delta X, forward delta Z.',
            'Heading zero faces +Z. The index increases to the right.',
        ),
    }
    annotated = []
    marker = ';'
    for line in source.splitlines():
        annotated.extend(f'{marker} {text}' for text in comments.pop(line, ()))
        annotated.append(line)
        if line == 'DIRECT':
            marker = '*'
        elif line == 'CPL':
            marker = ';'
    assert not comments, f'Missing comment anchors: {list(comments)}'
    return '\n'.join(annotated) + '\n'


def build():
    source = build_wallp()

    def replace(old, new):
        nonlocal source
        assert source.count(old) == 1, old
        source = source.replace(old, new)

    replace('SYSTEM WALLP ', 'SYSTEM GAME1 ')
    replace('FILE CRT:SYSIPT\n', 'FILE CRT:SYSIPT,CLASS=1,SEQ\n')
    replace('FORMAT FIN:N1\n', '')
    replace('STRING TXDATA(218)\n', 'INTEGER AOFF,CKZ,CLEG\nSTRING TXDATA(218)\n')
    replace('STRING TXHEAD(12)\n', 'STRING TXHEAD(12)\n'
            'RECORD KREC(1)\nSTRING KBYTE(1)\nENDREC\n')
    start = source.index('\nENTRY\n') + 1
    end = source.index('FPINIT:\n') + len('FPINIT:\n')
    replace(source[start:end], ENTRY)
    replace(source[source.index('IF (FRM.EQ.0) GO TO FOPEN\n'):
                   source.index('FTXERR:\n')], PLAY)
    replace("WRITE(CRT,FNUM) 'FRAMES SENT',FSENT\nSTOP 1\nSPBAD:",
            "WRITE(CRT,FNUM) 'FRAMES SENT',FSENT\nCLOSE CRT\nSTOP 1\nSPBAD:")
    replace('IF (FRM.EQ.0) STOP 1\nCLOSE TX\nSTOP 1\nDIRECT\nWMIN',
            'IF (FRM.EQ.0) GO TO GFAIL\nCLOSE TX\nGFAIL:\n'
            'CLOSE CRT\nSTOP 1\nDIRECT\nWMIN')
    replace('DIRECT\n        ZAD     /WRBGUA(4),/GVAL(4)\nCPL\n'
            'IF (GVAL.NE.12345678) GO TO WGBAD\n', '')
    replace('/WRCGUA(4)', '/WAGUAR(4)')
    replace(source[source.index('WSCENE EQU *\n'):source.index('WSGUAR EQU *\n')],
            words('WSCENE', (value for wall in WALLS for value in wall)))

    frame, _ = scene_reference(WALLS, *ANGLES[0][:2], camera=START)
    start = source.index('WREF EQU *\n')
    end = source.index('WRGUAR EQU *\n', start)
    replace(source[start:end], words('WREF', struct.unpack('>160H', frame)))
    start = source.index('WREFB EQU *\n')
    end = source.index('CPL\nEND\n', start)
    replace(source[start:end], words('WANGLE', (value for angle in ANGLES for value in angle))
            + words('WAGUAR', (0x00BC, 0x614E)))
    source = annotate(source)
    assert max(map(len, source.splitlines())) <= 72
    return source


if __name__ == '__main__':
    OUTPUT.write_bytes(build().encode('ascii'))
