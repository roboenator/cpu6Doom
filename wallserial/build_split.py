"""Generate the native GAME and DRAW tasks from the GAME2 reference."""

from pathlib import Path

from build_drawb import compact_source
from build_game1 import ANGLES, words
from build_game2 import BAYS, CREATURE, EXIT_Z, PICKUP, START, build as build_game2

ROOT = Path(__file__).parent
GAME = ROOT / 'ZGAME.CPL'
DRAW = ROOT / 'ZDRAW.CPL'
DRAWB = ROOT / 'ZDRAWB.CPL'

SPRITE_PREFIX = b'SPRITE_SPAN\0'
ARM_IDLE = ' 3 176 156 128 84 0 80'
ARM_POWERED = ' 4 168 148 128 92 0 80'

CRT = 'FILE CRT:SYSIPT,CLASS=1,SEQ\n'
MAILBOX = """; The same disposable random file must be assigned to each SYS001.
FILE MBX:SYS001,RND,CLASS=1,RECSIZ=400,KEY=RKEY
SET RKEY:1
SET ISEQ:1
SET IVERS:6
SET IMAP:2
SET KREQ:1
SET KSTOP:2
SET KACK:3
SET KBAD:4
SET KFX:5
SET KSHOT:6
SET KPICK:7
SET KWIN:8
SET KDRY:9
SET KAGAIN:10
SET KBLOCK:11
SET IKEY1:0
SET IKEY2:0
SET ISEEN:0
INTEGER ITYPE,IMODE,ILIMIT,IPHASE,IERR,IFAIL
INTEGER IKEEP,INCHECK,IT0,IT1,IELAP,ITAG
INTEGER IGVER,IGSTUN,IGSEQ,IGTYPE,IGTAIL
; Shared layout. 13 leading integers, 344 padding bytes, and a tail.
; Replies reuse the request buffer with a different type and tag.
RECORD DREC(400)
; MSTUN is 1 after the creature is stunned. It was reserved before.
INTEGER MVER,MSTUN,MSEQ,MTYPE,MMAP,MXPOS,MZPOS,MHDG,MCARRY
INTEGER MCX,MCZ,MPX,MPZ
; Each padding string takes 171 bytes plus one terminator.
STRING MPAD1(171),MPAD2(171)
INTEGER MTAIL
ENDREC
FORMAT FIPC:C24,N12,N12
"""

CONNECT = """OPEN IO(CRT)
IF (STATUS) STOP 1
WRITE(CRT,FTXT) 'SYS001 MUST BE THE SHARED DISPOSABLE IPC FILE.'
WRITE(CRT,FTXT) 'RECORDS 3 AND 4 ARE OVERWRITTEN DURING PLAY.'
OPEN IO MBX
IF (STATUS) GO TO IOPBAD
"""

EARLY_EXIT = """IOPBAD:
WRITE(CRT,FTXT) 'CANNOT OPEN SYS001 IPC FILE.'
IENDCRT:
CLOSE CRT
STOP 1
"""

IPC_ROUTINES = """; IMODE 0 acquires, 1 observes busy, 2 observes free.
; Short-lived probe ownership is tracked along with the signal keys.
SUBROUTINE IWAIT
IERR=0
INCHECK=0
GTIME(INTEGER,IT0)
IWPOLL:
HOLD(MBX)
IF (STATUS.EQ.0) GO TO IWACQ
IF (STATUS.EQ.1) GO TO IWHELD
IERR=1
RETURN
IWACQ:
IF (RKEY.EQ.1) IKEY1=1
IF (RKEY.EQ.2) IKEY2=1
IF (IMODE.EQ.0) RETURN
CALL IRELS
IF (IERR.NE.0) RETURN
IF (IMODE.EQ.2) RETURN
GO TO IWSLEEP
IWHELD:
IF (IMODE.EQ.1) RETURN
IWSLEEP:
DIRECT
        SVC     7
        SVC     7
        SVC     7
        SVC     7
CPL
INCHECK=INCHECK+1
IF (INCHECK.LT.32) GO TO IWPOLL
INCHECK=0
GTIME(INTEGER,IT1)
IELAP=IT1-IT0
IF (IELAP.LT.0) IELAP=IELAP+864000
IF (IELAP.LT.ILIMIT) GO TO IWPOLL
IERR=2
RETURN
; On a failed FREE keep ownership registered for exit cleanup.
SUBROUTINE IRELS
FREE(MBX)
IF (STATUS) GO TO IRFAIL
IF (RKEY.EQ.1) IKEY1=0
IF (RKEY.EQ.2) IKEY2=0
RETURN
IRFAIL:
IERR=3
RETURN
; Retain the initial reason and key when cleaning up after failure.
SUBROUTINE ICLOSE
IKEEP=IERR
IFAIL=RKEY
IF (IKEY1.EQ.0) GO TO ICSECOND
RKEY=1
CALL IRELS
ICSECOND:
IF (IKEY2.EQ.0) GO TO ICCLOSE
RKEY=2
CALL IRELS
ICCLOSE:
CLOSE MBX
IF (STATUS) IERR=4
IF (IKEEP.NE.0) IERR=IKEEP
RETURN
; Save input before either task changes the record or closes the file.
SUBROUTINE ICAP
IGVER=MVER
IGSTUN=MSTUN
IGSEQ=MSEQ
IGTYPE=MTYPE
IGTAIL=MTAIL
ISEEN=1
RETURN
SUBROUTINE IREPORT
WRITE(CRT,FNUM) 'IPC ERROR',IERR
WRITE(CRT,FNUM) 'PHASE',IPHASE
WRITE(CRT,FNUM) 'SEQUENCE',ISEQ
WRITE(CRT,FNUM) 'RECORD KEY',IFAIL
IF (ISEEN.EQ.0) RETURN
WRITE(CRT,FNUM) 'STUN READ',IGSTUN
WRITE(CRT,FIPC) 'SEQ READ / EXPECTED',IGSEQ,ISEQ
WRITE(CRT,FIPC) 'VERSION / TYPE READ',IGVER,IGTYPE
WRITE(CRT,FIPC) 'MAP / TAIL READ',MMAP,IGTAIL
IF (IPHASE.LT.11) RETURN
WRITE(CRT,FIPC) 'CAMERA X / Z',MXPOS,MZPOS
WRITE(CRT,FIPC) 'HEADING / CARRY',MHDG,MCARRY
WRITE(CRT,FIPC) 'CREATURE X / Z',MCX,MCZ
WRITE(CRT,FIPC) 'PICKUP X / Z',MPX,MPZ
RETURN
"""

SEND = """; Write a whole snapshot before raising the request signal on key 1.
SUBROUTINE ISEND
ILIMIT=600
IPHASE=1
RKEY=2
IMODE=2
CALL IWAIT
IF (IERR.NE.0) RETURN
MVER=IVERS
MSTUN=GSTUN
MSEQ=ISEQ
MTYPE=ITYPE
MMAP=IMAP
MXPOS=CAMX
MZPOS=CAMZ
MHDG=HDG
MCARRY=PCARRY
MCX=CXOBJ
MCZ=CZOBJ
MPX=PXOBJ
MPZ=PZOBJ
MTAIL=ISEQ+1000
IPHASE=2
RKEY=3
WRITEB(MBX,DREC)
IF (STATUS) GO TO ISWRITE
IPHASE=3
RKEY=1
IMODE=0
CALL IWAIT
IF (IERR.NE.0) RETURN
IPHASE=4
RKEY=2
IMODE=1
; Allow the renderer time to start and run preflight for frame one.
IF (ISEQ.EQ.1) ILIMIT=6000
CALL IWAIT
IF (IERR.NE.0) RETURN
ILIMIT=600
IPHASE=5
RKEY=4
READB(MBX,DREC)
IF (STATUS) GO TO ISREAD
IF (MVER.NE.IVERS) GO TO ISTAGS
IF (MSEQ.NE.ISEQ) GO TO ISTAGS
ITAG=ISEQ+2000
IF (MTAIL.NE.ITAG) GO TO ISTAGS
IF (MTYPE.EQ.KACK) GO TO ISACK
IF (MTYPE.NE.KBAD) GO TO ISTAGS
GO TO ISREL
ISACK:
IF (MSTUN.NE.GSTUN) GO TO ISTAGS
; Release both signals normally even if the renderer rejected the view.
ISREL:
IPHASE=6
RKEY=1
CALL IRELS
IF (IERR.NE.0) RETURN
IPHASE=7
RKEY=2
IMODE=2
CALL IWAIT
IF (IERR.NE.0) RETURN
IF (MTYPE.EQ.KBAD) GO TO ISDENY
ISEQ=ISEQ+1
RETURN
ISWRITE:
IERR=5
RETURN
ISREAD:
IERR=6
RETURN
ISTAGS:
CALL ICAP
IERR=7
RETURN
ISDENY:
CALL ICAP
IERR=8
RETURN
"""

RECEIVE = """; Accept the complete record, acknowledge it, then render its copy.
IRECV:
ILIMIT=6000
IPHASE=11
RKEY=1
IMODE=1
CALL IWAIT
IF (IERR.NE.0) GO TO IOUT
IPHASE=12
RKEY=3
READB(MBX,DREC)
IF (STATUS) GO TO IGETBAD
ITYPE=MTYPE
IF (MSEQ.LT.1) GO TO IBADTAG
IF (MSEQ.GT.9999999) GO TO IBADTAG
IF (MVER.NE.IVERS) GO TO IBADREQ
IF (MSTUN.LT.0) GO TO IBADREQ
IF (MSTUN.GT.1) GO TO IBADREQ
IF (MSEQ.NE.ISEQ) GO TO IBADREQ
IF (MMAP.NE.IMAP) GO TO IBADREQ
ITAG=ISEQ+1000
IF (MTAIL.NE.ITAG) GO TO IBADREQ
IF (ITYPE.EQ.KSTOP) GO TO IVALID
IF (ITYPE.EQ.KWIN) GO TO IPOSE
IF (ITYPE.EQ.KBLOCK) GO TO IPOSE
IF (ITYPE.NE.KDRY) GO TO ICUE
IF (MCARRY.NE.0) GO TO IBADREQ
GO TO IPOSE
ICUE:
; Pickup and pulse events accompany a powered state.
IF (ITYPE.EQ.KREQ) GO TO IPOSE
IF (ITYPE.EQ.KPICK) GO TO IPLS
IF (ITYPE.EQ.KFX) GO TO IPLS
IF (ITYPE.EQ.KAGAIN) GO TO ICHIT
IF (ITYPE.NE.KSHOT) GO TO IBADREQ
ICHIT:
IF (MSTUN.NE.1) GO TO IBADREQ
IPLS:
IF (MCARRY.NE.1) GO TO IBADREQ
IPOSE:
IF (MXPOS.LT.64) GO TO IBADREQ
IF (MXPOS.GT.2240) GO TO IBADREQ
IF (MZPOS.LT.64) GO TO IBADREQ
IF (MZPOS.GT.3008) GO TO IBADREQ
IF (MHDG.LT.0) GO TO IBADREQ
IF (MHDG.GT.7) GO TO IBADREQ
IF (MCARRY.LT.0) GO TO IBADREQ
IF (MCARRY.GT.1) GO TO IBADREQ
IF (MCX.LT.0) GO TO IBADREQ
IF (MCX.GT.2304) GO TO IBADREQ
IF (MCZ.LT.0) GO TO IBADREQ
IF (MCZ.GT.3072) GO TO IBADREQ
IF (MPX.LT.0) GO TO IBADREQ
IF (MPX.GT.2304) GO TO IBADREQ
IF (MPZ.LT.0) GO TO IBADREQ
IF (MPZ.GT.3072) GO TO IBADREQ
CAMX=MXPOS
CAMZ=MZPOS
HDG=MHDG
PCARRY=MCARRY
GSTUN=MSTUN
CXOBJ=MCX
CZOBJ=MCZ
PXOBJ=MPX
PZOBJ=MPZ
IVALID:
MTYPE=KACK
GO TO IREPLY
IBADTAG:
CALL ICAP
MSEQ=ISEQ
GO TO INAK
IBADREQ:
CALL ICAP
INAK:
MTYPE=KBAD
IREPLY:
IPHASE=13
MVER=IVERS
MTAIL=MSEQ+2000
RKEY=4
WRITEB(MBX,DREC)
IF (STATUS) GO TO IPUTBAD
ILIMIT=600
IPHASE=14
RKEY=2
IMODE=0
CALL IWAIT
IF (IERR.NE.0) GO TO IOUT
IPHASE=15
RKEY=1
IMODE=2
CALL IWAIT
IF (IERR.NE.0) GO TO IOUT
IPHASE=16
RKEY=2
CALL IRELS
IF (IERR.NE.0) GO TO IOUT
IF (MTYPE.EQ.KBAD) GO TO IREJECT
IF (ITYPE.EQ.KSTOP) GO TO IOUT
IF (ITYPE.EQ.KWIN) GO TO IWINFX
ISEQ=ISEQ+1
IF (ITYPE.EQ.KREQ) GO TO INEWF
IF (ITYPE.EQ.KPICK) GO TO INEWF
; These messages apply to the current view and do not send a frame.
IF (ITYPE.EQ.KDRY) GO TO IDRY
IF (ITYPE.EQ.KBLOCK) GO TO IBLOCK
IF (ITYPE.EQ.KFX) GO TO IMISS
IF (ITYPE.EQ.KAGAIN) GO TO IAGAIN
WRITE(TX,FGFX) 'PULSE'
IF (STATUS) GO TO FTXERR
WRITE(TX,FSND) 'SOUND STUN'
IF (STATUS) GO TO FTXERR
INEWF:
FRM=FSENT+1
GO TO FRESET
IDRY:
WRITE(TX,FNOTE) 'NOTICE UNPOWERED'
IF (STATUS) GO TO FTXERR
GO TO IRECV
IBLOCK:
WRITE(TX,FNOTE) 'NOTICE BLOCKED'
IF (STATUS) GO TO FTXERR
GO TO IRECV
IMISS:
WRITE(TX,FSND) 'PULSE MISS'
IF (STATUS) GO TO FTXERR
GO TO IRECV
IAGAIN:
WRITE(TX,FSND) 'PULSE AGAIN'
IF (STATUS) GO TO FTXERR
GO TO IRECV
IWINFX:
WRITE(TX,FSND) 'SOUND EXIT'
IF (STATUS) GO TO FTXERR
GO TO IOUT
IGETBAD:
IERR=6
GO TO IOUT
IPUTBAD:
IERR=5
GO TO IOUT
IREJECT:
IERR=8
GO TO IOUT
"""


ACTION = f"""; One pulse can stun the creature in the third bay.
GACT:
IF (PCARRY.EQ.0) GO TO GDRY
IF (GSTUN.NE.0) GO TO GSTILL
; A pulse stays inside the rectangular third bay.
IF (CAMZ.LT.{BAYS[2][2]}) GO TO GMISS
IF (CAMX.LT.{BAYS[2][0]}) GO TO GMISS
; Dot products use the movement vector, whose length is about 128.
; Accept 0.25 to 2 units ahead and within 80 Q8.8 units to either side.
ADX=CXOBJ-CAMX
ADZ=CZOBJ-CAMZ
; Evaluate each product before adding or subtracting in CPL.
AFWD=ADX*STEPX
ASIDE=ADX*STEPZ
ATEMP=ADZ*STEPZ
AFWD=AFWD+ATEMP
ATEMP=ADZ*STEPX
ASIDE=ASIDE-ATEMP
IF (AFWD.LT.8192) GO TO GMISS
IF (AFWD.GT.65536) GO TO GMISS
IF (ASIDE.LT.0) ASIDE=0-ASIDE
IF (ASIDE.GT.10240) GO TO GMISS
GSTUN=1
WRITE(CRT,FTXT) 'CREATURE STUNNED.'
ITYPE=KSHOT
GO TO GSEND
GDRY:
WRITE(CRT,FTXT) 'ARM UNPOWERED. FIND THE POWER CELL.'
ITYPE=KDRY
GO TO GNOTICE
GMISS:
WRITE(CRT,FTXT) 'PULSE MISSED.'
ITYPE=KFX
GO TO GNOTICE
GSTILL:
WRITE(CRT,FTXT) 'CREATURE ALREADY STUNNED.'
ITYPE=KAGAIN
GNOTICE:
; The renderer already has the current view. Publish the event only.
CALL ISEND
IF (IERR.NE.0) GO TO GOUT
GO TO FPROM
"""


def between(source, start, end):
    return source[source.index(start):source.index(end)]


def game_source(reference):
    state = ('INTEGER CAMX,CAMZ,HDG,NHDG,NX,NZ,STEPX,STEPZ\n'
             'INTEGER PCARRY,FCOUNT,IWIN,AOFF,WVAL,CKZ,CLEG,KEYV\n'
             'INTEGER GSTUN,ADX,ADZ,AFWD,ASIDE,ATEMP\n')
    entities = between(reference, 'SET CXOBJ:', '; TXHEAD')
    entities = ''.join(line for line in entities.splitlines(keepends=True)
                       if 'HEIGHT' not in line)
    controls = between(reference, 'RECORD KREC(1)\n', 'FORMAT FPKT:')
    formats = between(reference, 'FORMAT FTXT:', 'ENTRYPOINT CRT')
    play = between(reference, 'FPROM:\n', '; The send loop reaches here')
    play = play.replace('IF (KEYV.EQ.48)', 'IF (KEYV.EQ.53) GO TO GACT\nIF (KEYV.EQ.48)')
    play = play.replace('FRM=FSENT+1\nGO TO FRESET', 'GO TO GPUB')
    play = play.replace("WRITE(CRT,FTXT) 'WALL BLOCKED.'\nGO TO FPROM",
                        "WRITE(CRT,FTXT) 'WALL BLOCKED.'\n"
                        'ITYPE=KBLOCK\nGO TO GNOTICE')
    play = play.replace("WRITE(CRT,FTXT) 'PICKUP COLLECTED.'\nFNEXT:",
                        "WRITE(CRT,FTXT) 'PICKUP COLLECTED.'\n"
                        'ITYPE=KPICK\nGO TO GSEND\nFNEXT:')
    return ('; cpu6Doom game task. Player and entity state live here.\n'
            '; Generate with wallserial/build_split.py.\n'
            'SYSTEM GAME (EXP=D,LL=240)\n'
            'EXTERNAL CLREC\n' + CRT + MAILBOX + state + entities
            + controls + formats + 'ENTRYPOINT CRT\nENTRY\n' + CONNECT
            + f"""; Clear the record before publishing the first snapshot.
CALL CLREC(DREC)
CAMX={START[0]}
CAMZ={START[1]}
HDG=0
PCARRY=0
GSTUN=0
FCOUNT=0
IWIN=0
WRITE(CRT,FTXT) 'CPU6DOOM: THE GREEN EXIT.'
WRITE(CRT,FTXT) '4=LEFT 6=RIGHT 8=FORWARD 2=BACKWARD 5=PULSE 0=QUIT.'
WRITE(CRT,FTXT) 'REACH THE GREEN EXIT WALL.'
WRITE(CRT,FTXT) 'CONNECTING TO RENDERER.'
GPUB:
ITYPE=KREQ
GSEND:
CALL ISEND
IF (IERR.NE.0) GO TO GOUT
FCOUNT=FCOUNT+1
IF (CAMZ.GE.{EXIT_Z}) GO TO GWIN
; Read two signed deltas at the current heading index.
AOFF=HDG*4
DIRECT
        STK     X,6
        LDA/    AOFF+2
        LDB=    WSTEP
        AAB
        XFR     B,Y
        LDA+    Y+
        STA/    WVAL+2
        ZAD     /WVAL+2(2),/STEPX(4)
        LDA+    Y+
        STA/    WVAL+2
        ZAD     /WVAL+2(2),/STEPZ(4)
        POP     X,6
CPL
""" + play + ACTION + """GWIN:
IWIN=1
ITYPE=KWIN
GO TO GHALT
FEXIT:
ITYPE=KSTOP
GHALT:
CALL ISEND
GO TO GOUT
FRDERR:
; Notify the renderer even if console input failed.
ITYPE=KSTOP
CALL ISEND
IF (IERR.EQ.0) IERR=9
GOUT:
CALL ICLOSE
IF (IERR.NE.0) CALL IREPORT
IF (IERR.NE.0) GO TO IENDCRT
IF (IWIN.EQ.1) WRITE(CRT,FTXT) 'EXIT REACHED. LEVEL COMPLETE.'
WRITE(CRT,FNUM) 'SNAPSHOTS ACCEPTED',FCOUNT
CLOSE CRT
IF (STATUS) STOP 1
STOP 0
""" + EARLY_EXIT + SEND + IPC_ROUTINES + 'DIRECT\n'
            + words('WSTEP', (value for angle in ANGLES for value in angle[2:]))
            + 'CPL\nEND\n')


def draw_source(reference):
    declarations = between(reference, 'FILE TX:SYS002', 'ENTRYPOINT CRT')
    declarations = declarations.replace('INTEGER CAMX,CAMZ,COSV,SINV,STEPX,STEPZ',
                                        'INTEGER CAMX,CAMZ,COSV,SINV')
    declarations = declarations.replace(
        between(declarations, '; HDG indexes', '; Entity state'),
        '; FRM is zero during preflight. FSENT counts completed frames.\n'
        'INTEGER HDG,FRM,FSENT,VCMP,AOFF,GWLEFT,GWBATCH\n')
    declarations = declarations.replace(
        between(declarations, 'SET CXOBJ:', '; TXHEAD'),
        f'INTEGER CXOBJ,CZOBJ,PXOBJ,PZOBJ,ITX,GSTUN,OSKIN\n'
        f'SET CHEIGHT:{CREATURE[2]}\nSET PHEIGHT:{PICKUP[2]}\n'
        '; Vertical projection numerators for floor and hovering cell.\n'
        'SET OFLOOR:40960\nSET OCELL:30720\n'
        'SET PNEAR:128\nINTEGER OOTHER,OSDEP\n')
    declarations = declarations.replace(between(declarations, '; READB fills', 'FORMAT FPKT'), '')
    declarations += 'STRING TXSPRT(12)\nFORMAT FSND:C12\nFORMAT FNOTE:C16\n'
    declarations += f'FORMAT FARM:C11,C{len(ARM_IDLE)}\n'
    geometry = between(reference, '; Compare against WREF', f'IF (CAMZ.GE.{EXIT_Z})')
    delta = between(geometry, '        ZAD     /WVAL+2(2),/STEPX(4)',
                    '; Zero cursor variables')
    geometry = geometry.replace('        LDA+    Y+\n        STA/    WVAL+2\n' + delta,
                                '        POP     X,6\nCPL\n')
    geometry = geometry.replace('AOFF=HDG*8', 'AOFF=HDG*4')
    geometry = geometry.replace(
        'OORDER=(CXOBJ-PXOBJ)*SINV+(CZOBJ-PZOBJ)*COSV',
        'OORDER=(CXOBJ-PXOBJ)*SINV\nOOTHER=(CZOBJ-PZOBJ)*COSV\n'
        'OORDER=OORDER+OOTHER')
    geometry = geometry.replace(
        'OHPROD=ODX*COSV-ODZ*SINV\nODPROD=ODX*SINV+ODZ*COSV',
        '; Each product is separate because CPL evaluates left to right.\n'
        'OHPROD=ODX*COSV\nOOTHER=ODZ*SINV\nOHPROD=OHPROD-OOTHER\n'
        'ODPROD=ODX*SINV\nOOTHER=ODZ*COSV\nODPROD=ODPROD+OOTHER')
    geometry = geometry.replace(
        'IF (ODCAM.LT.CUTZ) GO TO OMORE\nOQ=QNUM/ODCAM\nOH=OSIZE*FOCAL/ODCAM\n',
        '; A nearby cell can stay visible inside the wall near plane.\n'
        '; Cap its projected size while keeping true bearing and depth.\n'
        'IF (ODCAM.LE.0) GO TO OMORE\nOSDEP=ODCAM\n'
        'IF (ODCAM.GE.CUTZ) GO TO ORECT\nIF (OID.NE.1) GO TO OMORE\n'
        'IF (OSDEP.LT.PNEAR) OSDEP=PNEAR\nORECT:\n'
        'OQ=QNUM/ODCAM\nOH=OSIZE*FOCAL/OSDEP\n')
    geometry = geometry.replace('OL=CENTER+OHCAM*FOCAL/ODCAM-OW/2',
                                'OL=OHCAM*FOCAL/ODCAM\nOL=CENTER+OL-(OW/2)')
    geometry = geometry.replace('OBASE=40960', 'OBASE=OCELL')
    geometry = geometry.replace('OBASE=81920', 'OBASE=OFLOOR')
    geometry = geometry.replace('OT=120+OBASE/ODCAM-OH',
                                '; Project the creature feet or cell base before anchoring.\n'
                                'IF (OSKIN.EQ.2) OH=OH*2/3\n'
                                'OT=OBASE/OSDEP\nOT=120+OT-OH')
    geometry = geometry.replace('OLOOP:\n', 'OLOOP:\nOSKIN=OID\n')
    geometry = geometry.replace('OCRTR:\n', 'OCRTR:\nIF (GSTUN.EQ.1) OSKIN=2\n')
    geometry = geometry.replace("'SPRITE_SPAN',OID,", 'TXSPRT,OSKIN,')
    geometry = geometry.replace("WRITE(TX,FGFX) 'PRESENT'", f"""; Draw the arm after world sprites and before presenting the frame.
IF (PCARRY.EQ.1) GO TO FPOWER
WRITE(TX,FARM) TXSPRT,'{ARM_IDLE}'
IF (STATUS) GO TO FTXERR
GO TO FARMOK
FPOWER:
WRITE(TX,FARM) TXSPRT,'{ARM_POWERED}'
IF (STATUS) GO TO FTXERR
FARMOK:
WRITE(TX,FGFX) 'PRESENT'""")
    geometry = geometry.replace('FSENT=FSENT+1', """FSENT=FSENT+1
; Play the collection cue once the powered arm is visible.
IF (ITYPE.NE.KPICK) GO TO FAUDOK
WRITE(TX,FSND) 'SOUND PICKUP'
IF (STATUS) GO TO FTXERR
FAUDOK:""")
    failures = between(reference, 'SPBAD:\n', '; Report the failed frame.')
    data = reference[reference.index('DIRECT\n* Four-byte signed limits'):]
    angles = ('* Eight headings, each with signed Q8.8 cosine and sine.\n'
              + words('WANGLE', (value for angle in ANGLES for value in angle[:2])))
    data = data.replace(between(data, '* Eight Q8.8 records', 'WAGUAR EQU *'), angles)
    prefix = words('SOPCODE', (int.from_bytes(SPRITE_PREFIX[i:i + 2], 'big')
                               for i in range(0, len(SPRITE_PREFIX), 2)))
    data = data.removesuffix('CPL\nEND\n') + prefix + 'CPL\n'
    return ('; cpu6Doom renderer task. Projection and SYS002 live here.\n'
            '; Generate with wallserial/build_split.py.\n'
            'SYSTEM DRAW (EXP=D,LL=240)\n' + CRT + MAILBOX + declarations
            + 'ENTRYPOINT CRT\nENTRY\n' + CONNECT + f"""CAMX={START[0]}
CAMZ={START[1]}
HDG=0
FRM=0
FSENT=0
GSTUN=0
ITX=0
""" + geometry + """GO TO IRECV
FOPEN:
; Copy the sprite opcode as raw bytes, including the underscore.
DIRECT
        STK     X,6
        LDA=    SOPCODE
        XAY
        LDA=    TXSPRT
        XAZ
        LDA+    Y+
        STA+    Z+
        LDA+    Y+
        STA+    Z+
        LDA+    Y+
        STA+    Z+
        LDA+    Y+
        STA+    Z+
        LDA+    Y+
        STA+    Z+
        LDA+    Y+
        STA+    Z+
        POP     X,6
CPL
WRITE(CRT,FNUM) 'PREFLIGHT SLICES VERIFIED',DONE
OPEN OUTPUT TX
IF (STATUS) GO TO FTXERR
ITX=1
WRITE(TX,FGFX) 'GFX ON'
IF (STATUS) GO TO FTXERR
WRITE(CRT,FTXT) 'RENDERER READY. WAITING FOR GAME SNAPSHOTS.'
GO TO IRECV
FTXERR:
WRITE(CRT,FTXT) 'SYS002 I/O ERROR. CHECK DEVICE ASSIGNMENT.'
IERR=10
GO TO IOUT
""" + failures + """FABORT:
WRITE(CRT,FNUM) 'FAILED FRAME (0=PREFLIGHT)',FRM
IERR=11
IOUT:
CALL ICLOSE
IF (ITX.EQ.0) GO TO IODONE
CLOSE TX
ITX=STATUS
IF (ITX.EQ.0) GO TO IODONE
IF (IERR.EQ.0) IERR=10
WRITE(CRT,FTXT) 'CANNOT CLOSE SYS002.'
IODONE:
IF (IERR.NE.0) CALL IREPORT
WRITE(CRT,FNUM) 'FRAMES SENT',FSENT
IF (IERR.NE.0) GO TO IENDCRT
CLOSE CRT
IF (STATUS) STOP 1
STOP 0
""" + RECEIVE + EARLY_EXIT + IPC_ROUTINES + data + 'END\n')


def build():
    reference = build_game2()
    draw = draw_source(reference)
    sources = {GAME: game_source(reference), DRAW: draw, DRAWB: compact_source(draw)}
    for source in sources.values():
        assert all(len(line) <= 72 for line in source.splitlines())
    return sources


if __name__ == '__main__':
    for path, source in build().items():
        path.write_text(source, encoding='ascii', newline='\n')
