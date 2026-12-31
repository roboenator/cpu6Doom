"""Build the standalone native serial test from the verified viewport source."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path(__file__).with_name('ZWALLS.CPL')

SERIAL_DECLARATIONS = """INTEGER SIPTR,SDPTR,SEND,SGRP,SLEFT,SPASS,SDATA,STMP
INTEGER SD0,SD1,SD2,SD3,SCHAR,SCLOW,SPAIR,SACK
INTEGER SSEL
STRING TXDATA(218)
STRING TXHEAD(12)
FORMAT FPKT:C11,C216,C4
FORMAT FGFX:C7
FORMAT FIN:N1
"""

SERIAL_ROUTINE = """WRITE(CRT,FTXT) '1=CRT FRAME, 2=SYS002 PROBE, 3=SYS002 FRAME, 0=EXIT.'
READ(CRT,FIN) SSEL
IF (STATUS) GO TO SFAIL
IF (SSEL.EQ.0) STOP 0
IF (SSEL.EQ.2) GO TO STXPRB
IF (SSEL.EQ.1) GO TO SSERIAL
IF (SSEL.NE.3) STOP 1
SSERIAL:
SIPTR=WBAS
SDPTR=0
SEND=0
DIRECT
        STK     X,6
        LDA=    TXDATA
        STA/    SDPTR+2
        STA/    SEND+2
        POP     X,6
CPL
SEND=SEND+216
SGRP=1
SLOAD:
SLEFT=27-SGRP
DIRECT
        STK     X,6
        LDA/    SIPTR+2
        XAY
        LDA+    Y+
        STA/    SBUF
        LDA+    Y+
        STA/    SBUF+2
        LDA/    SLEFT+2
        BZ      SPAD
        LDA+    Y+
        JMP/    SSTORE
SPAD EQU *
        LDA=    0
SSTORE EQU *
        STA/    SBUF+4
        XFR     Y,A
        STA/    SIPTR+2
        POP     X,6
CPL
SPASS=1
SENC:
DIRECT
        LDA/    SPASS+2
        DCA
        BZ      SFIRST
        ZAD     /SBUF+3(3),/SDATA(4)
        JMP/    SRAW
SFIRST EQU *
        ZAD     /SBUF(3),/SDATA(4)
SRAW EQU *
CPL
IF (SDATA.LT.0) SDATA=SDATA+16777216
SD0=SDATA/262144
STMP=SD0*262144
SDATA=SDATA-STMP
SD1=SDATA/4096
STMP=SD1*4096
SDATA=SDATA-STMP
SD2=SDATA/64
STMP=SD2*64
SD3=SDATA-STMP
IF (SLEFT.NE.0) GO TO SCHARS
IF (SPASS.NE.2) GO TO SCHARS
SD2=64
SD3=64
SCHARS:
DIRECT
        STK     X,6
        LDA/    SDPTR+2
        XAZ
__PACK_PAIRS__
        XFR     Z,A
        STA/    SDPTR+2
        POP     X,6
CPL
IF (SPASS.EQ.2) GO TO SADV
SPASS=2
GO TO SENC
SADV:
DIRECT
        SVC     7
CPL
IF (SLEFT.EQ.0) GO TO SSEND
SGRP=SGRP+1
GO TO SLOAD
SSEND:
IF (SIPTR.NE.WEND) GO TO SPBAD
IF (SDPTR.NE.SEND) GO TO SPBAD
DIRECT
        STK     X,6
        LDA/    SDPTR+2
        XAZ
        LDA=    0
        STA+    Z+
        LDA=    SPREFIX
        XAY
        LDA=    TXHEAD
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
IF (SSEL.EQ.3) GO TO STXSND
WRITE(CRT,FTXT) 'PI FRAME FOLLOWS. ENTER 0 TO RETURN TO CONSOLE.'
IF (STATUS) GO TO SFAIL
WRITE(CRT,FGFX) 'GFX ON'
IF (STATUS) GO TO SIOERR
WRITE(CRT,FPKT) TXHEAD,TXDATA,' 8 0'
IF (STATUS) GO TO SIOERR
WRITE(CRT,FGFX) 'PRESENT'
IF (STATUS) GO TO SIOERR
READ(CRT,FIN) SACK
IF (STATUS) GO TO SIOERR
WRITE(CRT,FGFX) 'GFX OFF'
IF (STATUS) GO TO SFAIL
STOP 0
SIOERR:
WRITE(CRT,FGFX) 'GFX OFF'
SFAIL:
WRITE(CRT,FTXT) 'WALL SERIAL I/O ERROR.'
STOP 1
SPBAD:
WRITE(CRT,FTXT) 'WALL SERIAL ENCODING CURSOR BAD.'
STOP 1
STXPRB:
WRITE(CRT,FTXT) 'SYS002 OPENING.'
IF (STATUS) GO TO SFAIL
OPEN OUTPUT TX
IF (STATUS) GO TO STXBAD
WRITE(CRT,FTXT) 'SYS002 OPEN OK. WRITING PROBE.'
IF (STATUS) GO TO STXERR
WRITE(TX,FTXT) 'MUX3 TEXT PROBE.'
IF (STATUS) GO TO STXERR
WRITE(CRT,FTXT) 'SYS002 WRITE OK. CLOSING.'
IF (STATUS) GO TO STXERR
CLOSE TX
IF (STATUS) GO TO STXBAD
WRITE(CRT,FTXT) 'SYS002 PROBE SENT.'
STOP 0
STXSND:
OPEN OUTPUT TX
IF (STATUS) GO TO STXBAD
WRITE(TX,FGFX) 'GFX ON'
IF (STATUS) GO TO STXERR
WRITE(TX,FPKT) TXHEAD,TXDATA,' 8 0'
IF (STATUS) GO TO STXERR
WRITE(TX,FGFX) 'PRESENT'
IF (STATUS) GO TO STXERR
CLOSE TX
IF (STATUS) GO TO STXBAD
WRITE(CRT,FTXT) 'SYS002 FRAME SENT.'
STOP 0
STXERR:
CLOSE TX
STXBAD:
WRITE(CRT,FTXT) 'SYS002 I/O ERROR. CHECK DEVICE ASSIGNMENT.'
STOP 1
"""


def pack_pair(high_index, low_index):
    return f"""        LDA/    {high_index}+2
        SLA
        LDB=    SALPHA
        AAB
        XFR     B,X
        LDA+    X+
        STA/    SCHAR+2
        LDA/    {low_index}+2
        SLA
        LDB=    SALPHA
        AAB
        XFR     B,X
        LDA+    X+
        STA/    SCLOW+2
        ZAD     /SCHAR+2(2),/SPAIR(4)
        M       /HBYTE+2(2),/SPAIR(4)
        A       /SCLOW+2(2),/SPAIR(4)
        LDA/    SPAIR+2
        STA+    Z+"""


def build():
    source = (ROOT / 'wallview' / 'ZWALLV.CPL').read_text(encoding='ascii')

    def replace(old, new):
        nonlocal source
        assert source.count(old) == 1, old
        source = source.replace(old, new)

    replace('SYSTEM WALLV (EXP=D)', 'SYSTEM WALLS (EXP=D,LL=240)')
    replace('FILE CRT:SYSIPT\n', 'FILE CRT:SYSIPT\nFILE TX:SYS002,SEQ,CLASS=1\n')
    replace('FORMAT FTXT:C60\n', SERIAL_DECLARATIONS + 'FORMAT FTXT:C60\n')
    pack = '\n'.join((pack_pair('SD0', 'SD1'), pack_pair('SD2', 'SD3')))
    routine = SERIAL_ROUTINE.replace('__PACK_PAIRS__', pack)
    replace("'WALL VIEWPORT TEST COMPLETE.'\nSTOP 0\n",
            "'WALL VIEWPORT TEST COMPLETE.'\n" + routine)
    alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/='
    lookup_words = ''.join(f"        DW      X'{ord(char):04X}'\n" for char in alphabet)
    prefix = b'WALL_FRAME \0'
    prefix_words = ''.join(
        f"        DW      X'{prefix[index:index + 2].hex().upper()}'\n"
        for index in range(0, len(prefix), 2)
    )
    replace('\nCPL\nEND\n',
            '\nSBUF EQU *\n        DB      0,6\nSALPHA EQU *\n' + lookup_words
            + 'SPREFIX EQU *\n' + prefix_words + 'CPL\nEND\n')
    assert max(map(len, source.splitlines())) <= 72
    return source


if __name__ == '__main__':
    OUTPUT.write_bytes(build().encode('ascii'))
