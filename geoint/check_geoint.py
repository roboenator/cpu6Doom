from pathlib import Path
import re,collections
p=Path('geoint/ZGEOINT.CPL'); s=p.read_text()
geo=Path('geoopt/ZGEOOPT.CPL').read_text(); proj=Path('projtst/ZPROJ.CPL').read_text()

def arr(src,start,end):
 out=[]
 for line in src.split(start+' EQU *\n')[1].split(end+' EQU *\n')[0].splitlines():
  m=re.search(r"DW\s+X'([0-9A-F]+)'",line)
  if m:out.append(int(m[1],16))
  else:
   m=re.search(r'DB\s+0,(\d+)',line);assert m,line;out.extend([0]*(int(m[1])//2))
 return out

def sig(x):return x-65536 if x>=32768 else x

def quot(n,d):return (1 if n>=0 else -1)*(abs(n)//d)

v=arr(s,'VERTS','RCTAB'); t=arr(s,'TRIGTAB','VERTS'); lut=arr(s,'RCTAB','VOUT')
assert v==arr(geo,'VERTS','VOUT') and t==arr(geo,'TRIGTAB','VERTS') and lut==arr(proj,'RCTAB','VOUT')
assert len(v)==256 and len(t)==32 and len(lut)==512 and lut[543//8]==19418
for a,b in [('VOUT','VGUARD'),('VREF','RFGUAR')]:
 raw=s.split(a+' EQU *\n')[1].split(b+' EQU *\n')[0]
 assert sum(map(int,re.findall(r'DB\s+0,(\d+)',raw)))==1024
labels=re.findall(r'^([A-Z][A-Z0-9]*)(?::| EQU \*)$',s,re.M)
assert not [x for x,n in collections.Counter(labels).items() if n!=1]
symbols=set(labels)
for x in re.findall(r'\bGO TO ([A-Z][A-Z0-9]*)|^\s+(?:BGZ|BNZ|BZ|JMP/)\s+([A-Z][A-Z0-9]*)',s,re.M):
 assert next(y for y in x if y) in symbols,x
for block in re.findall(r'^DIRECT\n(.*?)^CPL$',s,re.M|re.S):
 if 'STK' in block:
  assert block.count('STK     X,6')==block.count('POP     X,6')==1
 else:
  assert block.strip()=='SVC     7' or 'TRIGTAB EQU *' in block
assert max(map(len,s.splitlines()))<=72
assert s.count('DIRECT\n')==s.count('\nCPL\n')

# Model all emitted vertex instructions using big-endian signed math operands,
# and memory addressing/register behavior of the already tested kernels.
# This is a source-level model, not a target assembler or emulator.
variables=[]
for line in s.splitlines():
 if line.startswith('INTEGER '):variables+=line[8:].split(',')
constants={k:int(z) for k,z in re.findall(r'^SET (\w+):(-?\d+)',s,re.M)}
mem=bytearray(65536)
addresses={k:0x100+i*4 for i,k in enumerate(variables+list(constants))}
addresses.update(VERTS=0x1000,VOUT=0x2000,RCTAB=0x3000,VREF=0x4000)
def write(addr,n,val):mem[addr:addr+n]=(val%(1<<(n*8))).to_bytes(n,'big')
def read(addr,n):return int.from_bytes(mem[addr:addr+n],'big',signed=True)
def unsigned(addr,n):return int.from_bytes(mem[addr:addr+n],'big')
for k,z in constants.items():write(addresses[k],4,z)
for i,z in enumerate(v):write(addresses['VERTS']+2*i,2,z)
for i,z in enumerate(lut):write(addresses['RCTAB']+2*i,2,z)

def adr(x):
 name,_,off=x.partition('+');return addresses[name]+int(off or '0')
def oper(x):
 m=re.fullmatch(r'/([A-Z0-9]+(?:\+\d+)?)\((\d+)\)',x); assert m,x
 return adr(m[1]),int(m[2])
def get(x):return read(*oper(x))
def setop(x,val):write(*oper(x),val)
def regval(x):return r[x]

def run(mode,n,c,si):
 global r,flag
 for k,z in dict(COSV=c,SINV=si,CSUM=c+si,SDIF=si-c,IPTR=addresses['VERTS'],OPTR=addresses['VOUT'],SSTEP=n,COEF=0,VIS=0).items():write(addresses[k],4,z)
 r={'A':0,'B':0,'X':0x4444,'Y':0x5555,'Z':0x6666}; saved=None; flag=0
 name=['BASBAT','TRIBAT','D24BAT','LUTBAT'][mode-1]
 code=s.split(name+':\nDIRECT\n')[1].split('\nCPL\n')[0].splitlines()
 lab={x.split()[0]:i for i,x in enumerate(code) if ' EQU *' in x}
 ip=0; steps=0
 while ip<len(code):
  steps+=1; assert steps<100000
  a=code[ip].strip().split(maxsplit=1); ip+=1
  op=a[0]; arg=a[1] if len(a)>1 else ''
  if 'EQU *' in arg:continue
  if op=='STK': assert arg=='X,6';saved=[r[x] for x in 'XYZ']
  elif op=='POP':
   assert arg=='X,6';r.update(zip('XYZ',saved));saved=None
  elif op=='LDA=' or op=='LDB=':
   z=int(arg) if arg.isdigit() else adr(arg);r[op[2]]=z;flag=sig(z%65536)
  elif op in ('LDA/','LDB/'):
   r[op[2]]=unsigned(adr(arg),2);flag=sig(r[op[2]])
  elif op=='STA/':write(adr(arg),2,r['A'])
  elif op in ('LDA+','STA+'):
   reg=arg[0];assert arg[1:]=='+';addr=r[reg]
   if op=='LDA+':r['A']=unsigned(addr,2);flag=sig(r['A'])
   else:write(addr,2,r['A'])
   r[reg]+=2
  elif op=='XAY':r['Y']=r['A']
  elif op=='XAZ':r['Z']=r['A']
  elif op=='XFR':a,b=arg.split(',');r[b]=r[a]
  elif op=='CLA':r['A']=0;flag=0
  elif op=='DCA':r['A']=(r['A']-1)%65536;flag=sig(r['A'])
  elif op=='AAB':r['B']=(r['A']+r['B'])%65536;flag=sig(r['B'])
  elif op=='SRA':r['A']=(sig(r['A'])>>1)%65536;flag=sig(r['A'])
  elif op=='SLA':r['A']=(r['A']<<1)%65536;flag=sig(r['A'])
  elif op in ('A','S','M','D','ZAD','C'):
   a,b=arg.split(',');x,y=get(a),get(b)
   if op=='C':flag=y-x
   else:
    val={'A':lambda:y+x,'S':lambda:y-x,'M':lambda:y*x,'D':lambda:quot(y,x),'ZAD':lambda:x}[op]();setop(b,val);flag=val
  elif op in ('BGZ','BZ','JMP/'):
   if op=='JMP/' or (op=='BGZ' and flag>0) or (op=='BZ' and flag==0):ip=lab[arg]
  else:raise AssertionError((op,arg))
 assert saved is None and [r[x] for x in 'XYZ']==[0x4444,0x5555,0x6666]
 assert read(addresses['IPTR'],4)==addresses['VERTS']+n*4
 assert read(addresses['OPTR'],4)==addresses['VOUT']+n*8
 return [tuple(read(addresses['VOUT']+i*8+j*2,2) for j in range(4)) for i in range(n)]

for ang,c,si in [(1,181,181),(2,237,98)]:
 for n in (8,32,64,128):
  vexpect=[];ap=[]
  for i in range(n):
   dx,dz=sig(v[i*2])-256,sig(v[i*2+1])-512
   x=(dx*c-dz*si)//256;z=(dx*si+dz*c)//256;vis=int(z>256)
   px=quot(x*160,z)+160 if vis else 0
   approx=(quot(x*lut[z//8],65536)+160 if z<=4095 else px) if vis else 0
   assert -(1<<23)<=x*160<(1<<23)
   vexpect.append((x,z,px,vis));ap.append((x,z,approx,vis))
  for mode in range(1,5):
   result=run(mode,n,c,si)
   assert result==(ap if mode==4 else vexpect),(ang,n,mode,next((a,b) for a,b in zip(result,ap if mode==4 else vexpect) if a!=b))
  err=[abs(a[2]-b[2]) for a,b in zip(ap,vexpect)]
  expected=dict(zip(['EXX','EXZ','EXSPX','EXV'],map(sum,zip(*vexpect))))
  expected.update(APSUM=sum(x[2] for x in ap),EMAX=max(err),ESUM=sum(err),ECNT=sum(e!=0 for e in err))
  source=dict((k,int(z)) for k,z in re.findall(r'^([A-Z]+)=(-?\d+)$',s.split(f'E{ang}N{n}:\n')[1].split('GO TO VRESULT')[0],re.M))
  assert expected==source,(ang,n,expected,source)
  print(f'angle={ang} count={n}: all 4 kernels match expected words; checksums and LUT error statistics verified')
print('Source-level kernel model and structural checks passed.')
