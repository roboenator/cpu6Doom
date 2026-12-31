from pathlib import Path
import re
geo=Path('geoopt/ZGEOOPT.CPL').read_text()
proj=Path('projtst/ZPROJ.CPL').read_text()

def segment(s,a,b):
    return s[s.index(a):s.index(b,s.index(a))]

# Retain the exact tested setup, camera constants, input data, and baseline.
head=segment(geo,'SYSTEM GEOOPT','IF (ANGSEL.EQ.2) GO TO ANG22')
head=head.replace('SYSTEM GEOOPT','SYSTEM GEOINT').replace('INTEGER NBAT,BLEN,SSTEP,FRM,BATCH,SMOKE,ILFT,NCHK','INTEGER NBAT,BLEN,SSTEP,FRM,BATCH,SMOKE,ILFT')
head=head.replace('INTEGER CFX,CFZ,CFP,CFV,BADFLG','''INTEGER CFX,CFZ,CFP,CFV
INTEGER PROD,COEF,CURX,CURV,REFX,REFV
INTEGER REFXX,REFZZ,NVAL,IVAL,VCNT
INTEGER ERR,ERRMAX,ERRSUM,ERRCNT,APSUM,EMAX,ESUM,ECNT
INTEGER TBAS,VPS,FPS100,SPD100,YCOUNT,YLDMS''')
head=head.replace('SET CENTER:160','''SET CENTER:160
SET ZPRZ0:0
SET ZMAX:4095
SET BIAS:65535''')
head=head.replace('GEOOPT: EXACT GEOMETRY OPTIMIZATION TEST.','GEOINT: INTEGRATED HORIZONTAL GEOMETRY TEST.')
head=head.replace('FRAMES: 1=20, 2=100, 0=EXIT.','FRAMES: 1=20, 2=100, 3=400, 0=EXIT.').replace('IF (SEL.GT.2) STOP 1\nNFRM=20','IF (SEL.GT.3) STOP 1\nNFRM=20').replace('IF (SEL.EQ.2) NFRM=100','IF (SEL.EQ.2) NFRM=100\nIF (SEL.EQ.3) NFRM=400')
head=head.replace('NCHK=NV/8\n','').replace('CHECKSUMS AND EXACT WORD MATCH REQUIRED.','EXACT X/Z/NEAR; LUT PIXEL ERRORS CHECKED.')
head+='''IF (ANGSEL.EQ.2) GO TO ANG22
ANGOFF=8
ECOS=181
ESIN=181
GO TO GINIT
ANG22:
ANGOFF=4
ECOS=237
ESIN=98
'''
init=segment(geo,'GINIT:\n','PASSLO:\n').replace('COSV=0\n','COEF=0\nTBAS=0\nCOSV=0\n',1)
# Pass selection, capped batch size, and the identical known-good LUT index test.
passes='''PASSLO:
BLEN=64
IF (NV.LT.64) BLEN=NV
IF (GMODE.EQ.1) BLEN=8
IF (GMODE.EQ.1) WRITE(CRT,FTXT) 'PASS 1: FOUR M, 32/32 D, RELOAD Y/Z'
IF (GMODE.EQ.2) WRITE(CRT,FTXT) 'PASS 2: THREE M, 32/32 D, LIVE Y/Z'
IF (GMODE.EQ.3) WRITE(CRT,FTXT) 'PASS 3: THREE M, 24/16 D, LIVE Y/Z'
IF (GMODE.EQ.4) WRITE(CRT,FTXT) 'PASS 4: THREE M, Q16 LUT, LIVE Y/Z'
NBAT=NV/BLEN
YCOUNT=NBAT*NFRM
WRITE(CRT,FNUM) 'VERTICES PER BATCH',BLEN
WRITE(CRT,FNUM) 'SVC 7 CALLS PER FRAME',NBAT
'''
passes+=segment(proj,'IF (GMODE.NE.4) GO TO PREFLT\n','PREFLT:\n')
passes+=segment(geo,'PREFLT:\n','BASBAT:\n').replace('IF (GMODE.LT.3) GO TO FREADY','IF (GMODE.EQ.1) GO TO FREADY').replace('IF (GMODE.EQ.2) GO TO LIVBAT\nGO TO TRIBAT','IF (GMODE.EQ.2) GO TO TRIBAT\nIF (GMODE.EQ.3) GO TO D24BAT\nGO TO LUTBAT')
base=segment(geo,'BASBAT:\n','LIVBAT:\n')
tri=segment(geo,'TRIBAT:\n','YLDNOW:\n')
# Use the previously verified 24-bit and LUT projection instruction sequences.
# Keep rotation and output code identical except for local branch labels.
old=segment(tri,'TPROJ EQU *\n','TSTOR EQU *\n')
new24=segment(proj,'TPROJ EQU *\n','TSTOR EQU *\n').replace('        LDA=    1\n        STA/    VIS+2\n','')
newlut=segment(proj,'LPROJ EQU *\n','LSTOR EQU *\n').replace('        LDA=    1\n        STA/    VIS+2\n','')

def rename(s,mp):
    return re.sub(r'\b(?:'+ '|'.join(map(re.escape,mp))+r')\b',lambda m:mp[m.group()],s)

wide=rename(tri.replace(old,new24),{'TRIBAT':'D24BAT','TVERT':'WVERT','TPROJ':'WPROJ','TSTOR':'WSTOR','TEND':'WEND'})
lut=rename(tri,{'TRIBAT':'LUTBAT','TVERT':'LVERT','TPROJ':'LPROJ','TSTOR':'LSTOR','TEND':'LEND'})
lut=lut.replace(rename(old,{'TPROJ':'LPROJ'}),newlut)
assert 'LPROJ EQU *\n        C       /ZMAX(4),/RZ(4)' in lut
# Clock calls bracket the repeated frames, not input, smoke or validation.
timing=segment(geo,'YLDNOW:\n','EXIP=IBAS+NBYI\n')
timing+='''NVAL=NV
EXIP=IBAS+NBYI
EXOP=OBAS+NBYO
IF (GMODE.NE.1) GO TO METRIC
TBAS=ELAP
METRIC:
IF (ELAP.EQ.0) GO TO METEND
VPS=NOPS*10/ELAP
FPS100=NFRM*1000/ELAP
SPD100=TBAS*100/ELAP
YLDMS=ELAP*100/YCOUNT
WRITE(CRT,FNUM) 'VERTICES PER SECOND',VPS
WRITE(CRT,FNUM) 'GEOMETRY FPS X100',FPS100
WRITE(CRT,FNUM) 'SPEED VS BASELINE X100',SPD100
WRITE(CRT,FNUM) 'MEAN MS PER TIMED YIELD',YLDMS
GO TO VSTART
METEND:
WRITE(CRT,FTXT) 'CLOCK TOO COARSE FOR RATE CALCULATION.'
GO TO VSTART
SMKCHK:
NVAL=8
EXIP=IBAS+32
EXOP=OBAS+64
'''
# Extend the proven ZPROJ scan from two words to four. All arithmetic is
# sign-extended into CPL integers; baseline copy and checks are untimed.
verify=segment(proj,'VSTART:\n','IF (ANGSEL.EQ.2) GO TO EXP22\n')
verify=verify.replace('OUTSUM=0\nNEARCT=0','CFX=0\nCFZ=0\nCFP=0\nCFV=0').replace('OUTSUM=OUTSUM+CURX\nNEARCT=NEARCT+CURV','CFX=CFX+RX\nCFZ=CFZ+RZ\nCFP=CFP+CURX\nCFV=CFV+CURV')
verify=verify.replace('VLOOP:\nDIRECT\n        STK     X,6\n        LDA/    CPTR+2\n        XAY\n','''VLOOP:
DIRECT
        STK     X,6
        LDA/    CPTR+2
        XAY
        LDA+    Y+
        STA/    WX+2
        LDA+    Y+
        STA/    WZ+2
        ZAD     /WX+2(2),/RX(4)
        ZAD     /WZ+2(2),/RZ(4)
''')
verify=verify.replace('        BZ      VCPY\n        LDA+    Z+','''        BZ      VCPY
        LDA+    Z+
        STA/    WX+2
        LDA+    Z+
        STA/    WZ+2
        ZAD     /WX+2(2),/REFXX(4)
        ZAD     /WZ+2(2),/REFZZ(4)
        LDA+    Z+''')
verify=verify.replace('VCPY EQU *\n        LDA/    CURX+2','''VCPY EQU *
        LDA/    RX+2
        STA+    Z+
        LDA/    RZ+2
        STA+    Z+
        ZAD     /RX(4),/REFXX(4)
        ZAD     /RZ(4),/REFZZ(4)
        LDA/    CURX+2''')
verify=verify.replace('IF (CURV.NE.REFV) GO TO BADVIS','IF (RX.NE.REFXX) GO TO BADXYZ\nIF (RZ.NE.REFZZ) GO TO BADXYZ\nIF (CURV.NE.REFV) GO TO BADVIS')
verify=verify.replace('IF (IVAL.LT.NVAL) GO TO VLOOP\n','''IF (IVAL.LT.NVAL) GO TO VLOOP
IF (CPTR.NE.EXOP) GO TO BADSCAN
''')
# Projection expectations from ZPROJ; rotation expectations from ZGEOOPT
# and independently modeled first-eight output sums.
exp=segment(proj,'IF (ANGSEL.EQ.2) GO TO EXP22\n','VRESULT:\n')
vals=[(-3954,3467),(-14734,14949),(-30917,31346),(-67626,68486),(-2327,4727),(-7891,19487),(-16566,40870),(-36268,89324)]
for (ang,n),(x,z) in zip([(a,n) for a in (1,2) for n in (8,32,64,128)],vals):
    exp=exp.replace(f'E{ang}N{n}:\nEXSUM=',f'E{ang}N{n}:\nEXX={x}\nEXZ={z}\nEXSPX=')
exp=exp.replace('EXVIS=','EXV=')
results=segment(proj,'VRESULT:\n','BADIDX:\n').replace('EXSUM','EXSPX').replace('EXVIS','EXV').replace('OUTSUM','CFP').replace('NEARCT','CFV')
results=results.replace('VVERIFY:\n','VVERIFY:\nIF (CFX.NE.EXX) GO TO BADSUM\nIF (CFZ.NE.EXZ) GO TO BADSUM\n')
results=results.replace("VPRINT:\nWRITE(CRT,FNUM) 'SUM PROJECTED X',CFP", "VPRINT:\nWRITE(CRT,FNUM) 'SUM OF X WORDS',CFX\nWRITE(CRT,FNUM) 'SUM OF Z WORDS',CFZ\nWRITE(CRT,FNUM) 'SUM PROJECTED X',CFP")
results=results.replace('EXACT BASELINE BUFFER VERIFIED.','BASELINE OUTPUT BUFFER AND CHECKSUMS VERIFIED.').replace('RECIPROCAL ERROR STATISTICS VERIFIED.','X/Z/NEAR EXACT; LUT ERROR STATISTICS VERIFIED.').replace('PROJECTION TEST COMPLETE.','INTEGRATED GEOMETRY TEST COMPLETE.')
# Error handlers retain the tested CPL syntax and expose actual versus expected.
errors=segment(geo,'BADIDX:\n','BADSUM:\n')+segment(proj,'BADLUT:\n','BADGRD:\n')+segment(proj,'BADPTR:\n','BADSUM:\n')
errors+='''BADXYZ:
WRITE(CRT,FTXT) 'TRANSFORMED X/Z DOES NOT MATCH BASELINE.'
WRITE(CRT,FNUM) 'VERTEX (ZERO BASED)',IVAL
WRITE(CRT,FNUM) 'ACTUAL X',RX
WRITE(CRT,FNUM) 'REFERENCE X',REFXX
WRITE(CRT,FNUM) 'ACTUAL Z',RZ
WRITE(CRT,FNUM) 'REFERENCE Z',REFZZ
STOP 1
BADSCAN:
WRITE(CRT,FTXT) 'OUTPUT VERIFICATION SCAN POINTER FAILED.'
WRITE(CRT,FNUM) 'SCAN POINTER',CPTR
WRITE(CRT,FNUM) 'EXPECTED POINTER',EXOP
STOP 1
BADSUM:
WRITE(CRT,FTXT) 'CHECKSUM OR PROJECTION ERROR CHECK FAILED.'
WRITE(CRT,FNUM) 'SUM X ACTUAL',CFX
WRITE(CRT,FNUM) 'SUM X EXPECTED',EXX
WRITE(CRT,FNUM) 'SUM Z ACTUAL',CFZ
WRITE(CRT,FNUM) 'SUM Z EXPECTED',EXZ
'''
errors+=segment(proj,"WRITE(CRT,FNUM) 'SUM X ACTUAL',OUTSUM",'DIRECT\nIN45 EQU *\n').replace("'SUM X ACTUAL',OUTSUM","'SUM SCREEN X ACTUAL',CFP").replace("'SUM X EXPECTED',EXSUM","'SUM SCREEN X EXPECTED',EXSPX").replace('NEARCT','CFV').replace('EXVIS','EXV')
data=segment(geo,'DIRECT\nTRIGTAB EQU *\n','VOUT EQU *\n')+segment(proj,'RCTAB EQU *\n','VOUT EQU *\n')+geo[geo.index('VOUT EQU *\n'):]
out=head+init+passes+base+tri+wide+lut+timing+verify+exp+results+errors+data
# Keep only variables used by the integrated benchmark. Avoid stale smoke-only
# declarations from ZGEOOPT, leaving at most 72 columns per card.
out=out.replace('INTEGER ECOS,ESIN,SX8,SZ8,EXX,EXZ,EXSPX,EXV','INTEGER ECOS,ESIN,EXX,EXZ,EXSPX,EXV')
# Final edits made after the initial generation on 2026-12-29:
out=out.replace('IF (GMODE.EQ.1) WRITE(CRT,FTXT) \'BASELINE OUTPUT BUFFER AND CHECKSUMS VERIFIED.\'','IF (GMODE.EQ.1) WRITE(CRT,FTXT) \'BASELINE BUFFER VERIFIED.\'').replace('ALL OUTPUT WORDS MATCH BASELINE EXACTLY.','ALL WORDS MATCH BASELINE EXACTLY.').replace('X/Z/NEAR EXACT; LUT ERROR STATISTICS VERIFIED.','X/Z/NEAR EXACT; LUT ERRORS VERIFIED.')
out=out.replace('VPS=NOPS*10/ELAP\nFPS100=NFRM*1000/ELAP\nSPD100=TBAS*100/ELAP\nYLDMS=ELAP*100/YCOUNT','VPS=NOPS*10\nVPS=VPS/ELAP\nFPS100=NFRM*1000\nFPS100=FPS100/ELAP\nSPD100=TBAS*100\nSPD100=SPD100/ELAP\nYLDMS=ELAP*100\nYLDMS=YLDMS/YCOUNT')
assert max(map(len,out.splitlines()))<=72
Path('geoint/ZGEOINT.CPL').write_text(out,encoding='ascii')
print('Wrote',len(out),'bytes;',len(out.splitlines()),'lines; max card length',max(map(len,out.splitlines())))
