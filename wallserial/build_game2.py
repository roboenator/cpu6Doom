"""Build the three-bay Green Exit from the verified GAME1 renderer."""

from pathlib import Path
import struct

from build_game1 import RADIUS, START, build as build_game1, scene_reference, words

OUTPUT = Path(__file__).with_name('ZGAME2.CPL')
# Each bay is (left, right, south, north), in raw Q8.8 units.
BAYS = ((0, 1024, 0, 1024), (640, 1792, 1024, 2048),
        (1152, 2304, 2048, 3072))
EXIT_Z = 2752
CREATURE = (1510, 2800, 384)
PICKUP = (1284, 2436, 144)
PICKUP_RANGE = 80


def perimeter():
    """Walk the perimeter, leaving both inter-bay openings clear."""
    left, right, south, _ = BAYS[0]
    walls = [(left, south, right, south, 0x7F)]
    for index, (_, right, south, north) in enumerate(BAYS):
        walls.append((right, south, right, north, (0x3F, 0x1F, 0x7F)[index]))
        if index + 1 < len(BAYS):
            walls.append((right, north, BAYS[index + 1][1], north, 0x6F))
    left, right, _, north = BAYS[-1]
    walls.append((right, north, left, north, 0xAF))
    for index in reversed(range(len(BAYS))):
        left, _, south, north = BAYS[index]
        walls.append((left, north, left, south, (0x1F, 0x3F, 0x5F)[index]))
        if index:
            walls.append((left, south, BAYS[index - 1][0], south, 0x6F))
    return walls


def collision():
    """Compile safe X intervals for each bay and both seam bands."""
    lines = ['; Test X at the old Z, then test the new Z at the new X.',
             '; Within a radius of a join both bays must admit the player.',
             'GCHECK:', f'IF (CKZ.LT.{RADIUS}) GO TO GBLOCK',
             f'IF (CKZ.GT.{BAYS[-1][3] - RADIUS}) GO TO GBLOCK']
    for index, (left, right, _, north) in enumerate(BAYS):
        if index + 1 < len(BAYS):
            lines.extend((f'IF (CKZ.LT.{north - RADIUS}) GO TO GBAY{index}',
                          f'IF (CKZ.GT.{north + RADIUS}) GO TO GSEAM{index}',
                          f'IF (NX.LT.{BAYS[index + 1][0] + RADIUS}) GO TO GBLOCK',
                          f'GBAY{index}:'))
        lines.extend((f'IF (NX.LT.{left + RADIUS}) GO TO GBLOCK',
                      f'IF (NX.GT.{right - RADIUS}) GO TO GBLOCK',
                      'GO TO GLEG'))
        if index + 1 < len(BAYS):
            lines.append(f'GSEAM{index}:')
    return '\n'.join(lines) + '\n'


SPRITES = """; Draw the farther object first. The cell hovers above the floor.
; OQ uses the same reciprocal depth scale as the wall buffer.
OORDER=(CXOBJ-PXOBJ)*SINV+(CZOBJ-PZOBJ)*COSV
OID=0
IF (OORDER.LT.0) OID=1
OREM=2
OLOOP:
IF (OID.EQ.0) GO TO OCRTR
IF (PCARRY.NE.0) GO TO OMORE
ODX=PXOBJ-CAMX
ODZ=PZOBJ-CAMZ
OSIZE=PHEIGHT
OBASE=40960
GO TO OPROJ
OCRTR:
ODX=CXOBJ-CAMX
ODZ=CZOBJ-CAMZ
OSIZE=CHEIGHT
OBASE=81920
OPROJ:
OHPROD=ODX*COSV-ODZ*SINV
ODPROD=ODX*SINV+ODZ*COSV
DIRECT
* Shift signed Q8.8 products just as in the wall transform.
        ZAD     /OHPROD(3),/OHCAM(4)
        ZAD     /ODPROD(3),/ODCAM(4)
CPL
IF (ODCAM.LT.CUTZ) GO TO OMORE
OQ=QNUM/ODCAM
OH=OSIZE*FOCAL/ODCAM
OW=OH*3/4
IF (OW.EQ.0) GO TO OMORE
OL=CENTER+OHCAM*FOCAL/ODCAM-OW/2
ORIGHT=OL+OW
IF (ORIGHT.LE.0) GO TO OMORE
IF (OL.GE.320) GO TO OMORE
OT=120+OBASE/ODCAM-OH
IF (OT.GE.240) GO TO OMORE
OSI=0
IF (OL.GE.0) OSI=OL/4
OEND=NSLICE
IF (ORIGHT.LT.320) OEND=(ORIGHT+3)/4
; A run covers consecutive slices whose walls are farther away.
; Use the first word in each four-byte WFRAME entry.
OSRUN=NSLICE
OSCOUNT=0
OSCAN:
IF (OSI.GE.OEND) GO TO OSDONE
OSOFF=OSI*4
DIRECT
        STK     X,6
        LDA/    OSOFF+2
        LDB=    WFRAME
        AAB
        XFR     B,Y
        LDA+    Y+
        STA/    WVAL+2
        ZAD     /WVAL+2(2),/OQW(4)
        POP     X,6
CPL
IF (OQ.LE.OQW) GO TO OSHIDE
IF (OSRUN.EQ.NSLICE) OSRUN=OSI
GO TO OSADV
OSHIDE:
IF (OSRUN.EQ.NSLICE) GO TO OSADV
WRITE(TX,FSPR) 'SPRITE_SPAN',OID,OL,OT,OW,OH,OSRUN,OSI
IF (STATUS) GO TO FTXERR
OSRUN=NSLICE
OSADV:
OSI=OSI+1
OSCOUNT=OSCOUNT+1
IF (OSCOUNT.LT.SBATCH) GO TO OSCAN
OSCOUNT=0
DIRECT
        SVC     7
CPL
GO TO OSCAN
OSDONE:
IF (OSRUN.EQ.NSLICE) GO TO OMORE
WRITE(TX,FSPR) 'SPRITE_SPAN',OID,OL,OT,OW,OH,OSRUN,OSI
IF (STATUS) GO TO FTXERR
OMORE:
DIRECT
        SVC     7
CPL
OID=1-OID
OREM=OREM-1
IF (OREM.GT.0) GO TO OLOOP
"""


def build():
    source = build_game1()
    walls = perimeter()
    preflight, _ = scene_reference(walls, 256, 0, camera=START)

    def replace(old, new):
        nonlocal source
        assert source.count(old) == 1, old
        source = source.replace(old, new)

    def replace_section(start, end, new):
        replace(source[source.index(start):source.index(end)], new)

    replace('build_game1.py', 'build_game2.py')
    replace('SYSTEM GAME1 ', 'SYSTEM GAME2 ')
    replace('One scene has eight walls.', 'The scene has twelve walls.')
    replace('SET NWALLS:8', f'SET NWALLS:{len(walls)}')
    replace('Transform all eight walls.', 'Transform up to eight walls per batch.')
    replace('WGEODO:\nDIRECT', '''GWLEFT=NWALLS
WGEODO:
GWBATCH=GWLEFT
IF (GWBATCH.GT.SBATCH) GWBATCH=SBATCH
DIRECT''')
    replace('LDA/    NWALLS+2', 'LDA/    GWBATCH+2')
    replace('IF (IPTR.NE.IEND)', 'GWLEFT=GWLEFT-GWBATCH\n'
            'IF (GWLEFT.GT.0) GO TO WGEODO\nIF (IPTR.NE.IEND)')
    replace('INTEGER AOFF,CKZ,CLEG\n', '''INTEGER AOFF,CKZ,CLEG,GWLEFT,GWBATCH
; Entity state and scratch for projected rectangles and clipped runs.
INTEGER PCARRY,OID,OREM,OORDER,ODX,ODZ,OSIZE,OBASE
INTEGER OHPROD,ODPROD,OHCAM,ODCAM,OQ,OL,OT,OW,OH,ORIGHT
INTEGER OSI,OEND,OSRUN,OSCOUNT,OSOFF,OQW
''' + ''.join(f'SET {name}:{value}\n' for name, value in zip(
        ('CXOBJ', 'CZOBJ', 'CHEIGHT', 'PXOBJ', 'PZOBJ', 'PHEIGHT'), CREATURE + PICKUP)))
    replace('FORMAT FGFX:C7', 'FORMAT FSPR:C11,N4,N6,N6,N5,N5,N4,N4\nFORMAT FGFX:C7')
    replace('FSENT=0', 'FSENT=0\nPCARRY=0')
    replace("WRITE(TX,FGFX) 'PRESENT'", SPRITES + "WRITE(TX,FGFX) 'PRESENT'")
    replace('IF (CAMZ.GE.1728)', f'IF (CAMZ.GE.{EXIT_Z})')
    replace_section('GCHECK:\n', 'GLEG:\n', collision())
    checks = '\n'.join(
        f'IF ({axis}.{comparison}.{bound}) GO TO FNEXT'
        for axis, center in zip(('CAMX', 'CAMZ'), PICKUP)
        for comparison, bound in (('LT', center - PICKUP_RANGE), ('GT', center + PICKUP_RANGE)))
    replace('CAMZ=NZ\nFNEXT:', f'''CAMZ=NZ
; Collect once on an accepted move. This also suppresses the sprite.
IF (PCARRY.NE.0) GO TO FNEXT
{checks}
PCARRY=1
WRITE(CRT,FTXT) 'PICKUP COLLECTED.'
FNEXT:''')
    replace_section('WSCENE EQU *\n', '* Guard labels',
                    words('WSCENE', (value for wall in walls for value in wall)))
    replace('* Map perimeter. Eight records', '* Map perimeter. Twelve records')
    replace('* Two offset rooms share an opening at Z = 1024 raw.',
            '* Three offset bays join at Z = 1024 and 2048 raw.')
    replace('* bounds in the generator when changing the perimeter.',
            '* bounds and the perimeter are generated from the bays.')
    replace('* Eight six-word records.', '* Twelve six-word records.')
    replace('WGEOM EQU *\n        DB      0,96', f'WGEOM EQU *\n        DB      0,{12 * len(walls)}')
    replace_section('WREF EQU *\n', 'WRGUAR EQU *\n',
                    words('WREF', struct.unpack('>160H', preflight)))
    assert all(len(line) <= 72 for line in source.splitlines())
    return source


if __name__ == '__main__':
    OUTPUT.write_text(build(), encoding='ascii', newline='\n')
