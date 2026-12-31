"""Build the small-packet renderer from the proven split renderer."""

PACK = '''; Split the 80 height/style pairs into heights and style runs.
; Heights are exact bytes. Each run holds its exclusive end and style.
CPACK:
CMODE=0
CINDEX=0
CRUN=0
CHPTR=0
CRPTR=0
CHEND=0
SIPTR=WBAS
DIRECT
        STK     X,6
        LDA=    CBUF
        STA/    CHPTR+2
        LDA=    CSTYLES
        STA/    CRPTR+2
        POP     X,6
CPL
CBATCH:
CLEFT=SBATCH
CPHASE=0
DIRECT
        STK     X,6
        LDA/    SIPTR+2
        XAY
        LDA/    CHPTR+2
        XFR     A,X
        LDA/    CRPTR+2
        XAZ
CLOOP EQU *
        LDA+    Y+
        STA/    CWORD+2
        LDA/    CPHASE+2
        BNZ     CSECOND
        ZAD     /CWORD+2(1),/CPAIR+2(1)
        LDA=    1
        STA/    CPHASE+2
        JMP/    CCHANGE
CSECOND EQU *
        ZAD     /CWORD+2(1),/CPAIR+3(1)
        LDA/    CPAIR+2
        STA+    X+
        LDA=    0
        STA/    CPHASE+2
CCHANGE EQU *
        LDA/    CINDEX+2
        BZ      CNEW
        C       /CWORD+3(1),/CRUN+3(1)
        BZ      CSAME
        ZAD     /CINDEX+3(1),/CRUN+2(1)
        LDA/    CRUN+2
        STA+    Z+
CNEW EQU *
        ZAD     /CWORD+3(1),/CRUN+3(1)
CSAME EQU *
        A       /CONE+2(2),/CINDEX+2(2)
        LDA/    CLEFT+2
        DCA
        STA/    CLEFT+2
        LDA/    CLEFT+2
        BNZ     CLOOP
        XFR     X,A
        STA/    CHPTR+2
        XFR     Y,A
        STA/    SIPTR+2
        XFR     Z,A
        STA/    CRPTR+2
        POP     X,6
CPL
DIRECT
        SVC     7
CPL
IF (CINDEX.LT.NSLICE) GO TO CBATCH
IF (SIPTR.NE.WEND) GO TO SPBAD
; Append the last run. Six-byte encoder groups fit the C widths below.
DIRECT
        STK     X,6
        ZAD     /CINDEX+3(1),/CRUN+2(1)
        LDA/    CRPTR+2
        XAZ
        LDA/    CRUN+2
        STA+    Z+
        XFR     Z,A
        STA/    CRPTR+2
        LDA=    CSTYLES
        STA/    CHEND+2
        LDA=    CBUF
        STA/    SIPTR+2
        ZAD     /CBGUAR(4),/GVAL(4)
        POP     X,6
CPL
IF (GVAL.NE.12345678) GO TO WGBAD
IF (CHPTR.NE.CHEND) GO TO SPBAD
CPAD=0
CPEND=SIPTR+96
CLIMIT=16
IF (CRPTR.LE.CPEND) GO TO CZERO
CPEND=SIPTR+108
CLIMIT=18
IF (CRPTR.LE.CPEND) GO TO CZERO
CPEND=SIPTR+120
CLIMIT=20
IF (CRPTR.LE.CPEND) GO TO CZERO
CPEND=SIPTR+144
CLIMIT=24
IF (CRPTR.LE.CPEND) GO TO CZERO
; Raw fallback when style runs cost more than the original pairs.
SIPTR=WBAS
CPEND=WEND
CPAD=1
CLIMIT=27
GO TO CENC
CZERO:
IF (CRPTR.EQ.CPEND) GO TO CENC
CLEFT=(CPEND-CRPTR)/2
DIRECT
        STK     X,6
        LDA/    CRPTR+2
        XAZ
CPZERO EQU *
        LDA=    0
        STA+    Z+
        LDA/    CLEFT+2
        DCA
        STA/    CLEFT+2
        LDA/    CLEFT+2
        BNZ     CPZERO
        POP     X,6
CPL
CENC:
'''

WALL_WRITE = '''IF (CMODE.NE.0) GO TO CSWRITE
IF (FRM.EQ.0) GO TO FOPEN
; The selected record width is the exact encoded payload length.
IF (CLIMIT.EQ.16) GO TO CW16
IF (CLIMIT.EQ.18) GO TO CW18
IF (CLIMIT.EQ.20) GO TO CW20
IF (CLIMIT.EQ.24) GO TO CW24
WRITE(TX,FC27) 'BR',TXDATA
IF (STATUS) GO TO FTXERR
GO TO CWDONE
CW16:
WRITE(TX,FC16) 'BW',TXDATA
IF (STATUS) GO TO FTXERR
GO TO CWDONE
CW18:
WRITE(TX,FC18) 'BW',TXDATA
IF (STATUS) GO TO FTXERR
GO TO CWDONE
CW20:
WRITE(TX,FC20) 'BW',TXDATA
IF (STATUS) GO TO FTXERR
GO TO CWDONE
CW24:
WRITE(TX,FC24) 'BW',TXDATA
IF (STATUS) GO TO FTXERR
CWDONE:
'''

SPRITES = '''; Six words preserve signed coordinates and sprite bounds exactly.
; The first word holds skin and first slice. The last holds end slice.
CSPRIT:
CMODE=1
CPAD=0
CLIMIT=2
SIPTR=0
CPEND=0
DIRECT
        STK     X,6
        LDA=    CSPBUF
        STA/    SIPTR+2
        XAZ
        ZAD     /OSKIN+3(1),/CPAIR+2(1)
        ZAD     /OSRUN+3(1),/CPAIR+3(1)
        LDA/    CPAIR+2
        STA+    Z+
        LDA/    OL+2
        STA+    Z+
        LDA/    OT+2
        STA+    Z+
        LDA/    OW+2
        STA+    Z+
        LDA/    OH+2
        STA+    Z+
        LDA/    OSI+2
        STA+    Z+
        XFR     Z,A
        STA/    CPEND+2
        POP     X,6
CPL
GO TO CENC
CSWRITE:
WRITE(TX,FCSP) 'BS',TXDATA
IF (STATUS) GO TO FTXERR
IF (CRET.EQ.0) GO TO OMORE
OSRUN=NSLICE
GO TO OSADV
'''


def compact_source(source):
    """Reuse the renderer's geometry, IPC and Base64 encoder."""
    source = source.replace('SYSTEM DRAW ', 'SYSTEM DRAWB ', 1)
    source = source.replace('renderer task.', 'compact renderer.')
    source = source.replace('STRING TXHEAD(12)\n', '')
    source = source.replace('FORMAT FPKT:C11,C216,C4\n', '''SET CONE:1
INTEGER CMODE,CINDEX,CRUN,CHPTR,CRPTR,CHEND,CPEND,CLIMIT
INTEGER CLEFT,CPHASE,CWORD,CPAIR,CPAD,CRET
FORMAT FC16:C2,C128
FORMAT FC18:C2,C144
FORMAT FC20:C2,C160
FORMAT FC24:C2,C192
FORMAT FC27:C2,C216
FORMAT FCSP:C2,C16
FORMAT FCMD:C2
''')
    for line in ('FORMAT FSPR:C11,N4,N6,N6,N5,N5,N4,N4', 'FORMAT FGFX:C7',
                 'STRING TXSPRT(12)', 'FORMAT FSND:C12', 'FORMAT FARM:C11,C22',
                 'FORMAT FNOTE:C16'):
        source = source.replace(line + '\n', '')
    source = source.replace('SIPTR=WBAS\nSDPTR=0\n', PACK + 'SDPTR=0\n', 1)
    # Preserve CPL left-to-right arithmetic when forming the end pointer.
    source = source.replace('SEND=SEND+216', 'SLEFT=CLIMIT*8\nSEND=SEND+SLEFT')
    source = source.replace('SLEFT=27-SGRP', 'SLEFT=CLIMIT-SGRP')
    source = source.replace('; Gather six raw bytes per group. The final group holds\n'
                            '; four bytes and uses a zero word to complete the buffer.',
                            '; Compact records use complete six-byte groups. Only the\n'
                            '; raw wall fallback needs a zero word and Base64 padding.')
    source = source.replace('        BZ      SPAD\n        LDA+    Y+',
                            '        BNZ     SFULL\n'
                            '        LDA/    CPAD+2\n'
                            '        BNZ     SPAD\n'
                            'SFULL EQU *\n        LDA+    Y+', 1)
    source = source.replace('IF (SPASS.NE.2) GO TO SCHARS\n',
                            'IF (SPASS.NE.2) GO TO SCHARS\n'
                            'IF (CPAD.EQ.0) GO TO SCHARS\n')
    start = source.index('; Check both encoder cursors')
    end = source.index('; Draw the farther object', start)
    source = source[:start] + '''; Check both encoder cursors and terminate the CPL string.
SSEND:
IF (SIPTR.NE.CPEND) GO TO SPBAD
IF (SDPTR.NE.SEND) GO TO SPBAD
DIRECT
        STK     X,6
        LDA/    SDPTR+2
        XAZ
        LDA=    0
        STA+    Z+
        POP     X,6
CPL
''' + WALL_WRITE + source[end:]
    span = 'WRITE(TX,FSPR) TXSPRT,OSKIN,OL,OT,OW,OH,OSRUN,OSI\nIF (STATUS) GO TO FTXERR\n'
    assert source.count(span) == 2
    source = source.replace(span + 'OSRUN=NSLICE\n', 'CRET=1\nGO TO CSPRIT\n')
    source = source.replace(span, 'CRET=0\nGO TO CSPRIT\n')
    start = source.index('; Draw the arm after world sprites')
    end = source.index('FSENT=FSENT+1', start)
    source = source[:start] + '''; The commit record selects the fixed arm overlay and presents.
IF (PCARRY.EQ.1) GO TO FPOWER
WRITE(TX,FCMD) 'B0'
IF (STATUS) GO TO FTXERR
GO TO FARMOK
FPOWER:
WRITE(TX,FCMD) 'B1'
IF (STATUS) GO TO FTXERR
FARMOK:
''' + source[end:]
    start = source.index('; Copy the sprite opcode')
    end = source.index("WRITE(CRT,FNUM) 'PREFLIGHT", start)
    source = source[:start] + source[end:]
    for text, opcode, fmt in (('GFX ON', 'BG', 'FGFX'), ('PULSE', 'BP', 'FGFX'),
                              ('SOUND PICKUP', 'BC', 'FSND'), ('SOUND STUN', 'BT', 'FSND'),
                              ('SOUND EXIT', 'BX', 'FSND'), ('PULSE MISS', 'BM', 'FSND'),
                              ('PULSE AGAIN', 'BA', 'FSND'),
                              ('NOTICE UNPOWERED', 'BU', 'FNOTE'),
                              ('NOTICE BLOCKED', 'BL', 'FNOTE')):
        source = source.replace(f"WRITE(TX,{fmt}) '{text}'", f"WRITE(TX,FCMD) '{opcode}'")
    source = source.replace('FOPEN:\n', SPRITES + 'FOPEN:\n', 1)
    start = source.index('SPREFIX EQU *')
    tables = source.index('* Eight headings', start)
    obsolete = source.index('SOPCODE EQU *', tables)
    end = source.index('CPL\nEND\n', obsolete)
    return source[:start] + source[tables:obsolete] + '''* Space for 80 heights and up to 80 two-byte style runs.
CBUF EQU *
        DB      0,80
CSTYLES EQU *
        DB      0,160
CBGUAR EQU *
        DW      X'00BC'
        DW      X'614E'
CSPBUF EQU *
        DB      0,12
''' + source[end:]
