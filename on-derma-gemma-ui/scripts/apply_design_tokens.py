import re,sys,colorsys,collections,os
DRY = sys.argv[1]=='dry'
SRC = sys.argv[2]
files=['App.module.css','AuthPage.module.css','SkinTypeTest.module.css','base.css']
def hsl(h):
  h=h[1:]
  if len(h) in(3,4): h=''.join(c*2 for c in h[:3])
  r,g,b=[int(h[i:i+2],16)/255 for i in(0,2,4)]
  H,L,S=colorsys.rgb_to_hls(r,g,b); return H*360,S*100,L*100
KEEP={'#fee500','#03a94d'}  # 외부 브랜드
def reddish(H,S,h=None):
  return (H<45 or H>330) and chroma(h)>0.04
def chroma(h):
  h=h[1:]
  if len(h) in(3,4): h=''.join(c*2 for c in h[:3])
  v=[int(h[i:i+2],16)/255 for i in(0,2,4)]; return max(v)-min(v)
def tok_color(prop,h):
  hl=h.lower()
  if hl in KEEP: return None
  if len(hl) in(5,9): return None      # 반투명값(그림자·딤)은 유지
  H,S,L=hsl(hl)
  if prop=='color' or prop=='fill' or prop=='accent-color':
    if reddish(H,S,hl): return '--color-danger'
    if L>=90: return '--color-text-inverse'
    if L<24: return '--color-text'
    if L<33: return '--color-primary-text' if S>25 else '--color-text'
    if L<46: return '--color-text-secondary'
    if L<62: return '--color-text-muted'
    return '--color-text-disabled'
  if 'background' in prop:
    if reddish(H,S,hl) and L>85: return '--color-danger-soft'
    if reddish(H,S,hl): return '--color-danger'
    if hl in('#fff','#ffffff'): return '--color-surface-raised'
    if L>=97: return '--color-surface'
    if L>=95.5 and S<20: return '--color-bg'
    if L>=93: return '--color-primary-softer'
    if L>=85: return '--color-primary-soft'
    if L>=60: return '--color-line-strong'
    if L>=40: return '--color-accent'
    if L>=25: return '--color-primary'
    return '--color-primary-hover'
  if prop.startswith('border') or prop.startswith('outline'):
    if reddish(H,S,hl): return '--color-danger-line'
    if L>=95: return '--color-surface'
    if L>=82: return '--color-line'
    if L>=60: return '--color-line-strong'
    return '--color-accent'
  return None
FS={**{n:'--font-size-xs' for n in range(1,13)},13:'--font-size-sm',14:'--font-size-base',15:'--font-size-base',
    16:'--font-size-md',17:'--font-size-md',18:'--font-size-lg',19:'--font-size-lg',20:'--font-size-lg',
    21:'--font-size-xl',22:'--font-size-xl',23:'--font-size-xl',24:'--font-size-xl',
    25:'--font-size-2xl',26:'--font-size-2xl',27:'--font-size-2xl',28:'--font-size-2xl',29:'--font-size-2xl'}
RAD={**{n:'--radius-sm' for n in range(4,10)},10:'--radius-md',11:'--radius-md',12:'--radius-md',13:'--radius-md',14:'--radius-md',
     15:'--radius-lg',16:'--radius-lg',17:'--radius-lg',18:'--radius-lg',19:'--radius-lg',20:'--radius-lg',21:'--radius-lg',22:'--radius-lg',24:'--radius-lg'}
FW={'300':'--font-weight-regular','400':'--font-weight-regular','500':'--font-weight-medium','600':'--font-weight-semibold','700':'--font-weight-bold','800':'--font-weight-bold'}
stats=collections.Counter(); left=collections.Counter()
decl_re=re.compile(r'(?<![\w-])([a-z-]+)(\s*:\s*)([^;{}]+)')
def fix_decl(m):
  prop,sep,val=m.group(1),m.group(2),m.group(3)
  if prop.startswith('--'): return m.group(0)
  orig=val
  def hx(mm):
    t=tok_color(prop,mm.group(0))
    if t: stats['color']+=1; return f'var({t})'
    left['color '+mm.group(0).lower()]+=1; return mm.group(0)
  val=re.sub(r'#[0-9a-fA-F]{3,8}\b',hx,val)
  if prop=='font-size':
    mm=re.fullmatch(r'\s*(\d+)px(\s*!important)?\s*',val)
    if mm and int(mm.group(1)) in FS: val=f'var({FS[int(mm.group(1))]}){mm.group(2) or ""}'; stats['font-size']+=1
    elif 'var(' not in val: left['font-size '+val.strip()]+=1
  if prop=='font-weight' and val.strip() in FW: val=f'var({FW[val.strip()]})'; stats['font-weight']+=1
  if prop=='border-radius':
    def rr(mm):
      n=int(mm.group(1))
      if n in RAD: stats['radius']+=1; return f'var({RAD[n]})'
      if n>=99: stats['radius']+=1; return 'var(--radius-full)'
      left[f'radius {n}px']+=1; return mm.group(0)
    val=re.sub(r'(?<![\d.])(\d+)px',rr,val)
  return prop+sep+val
for f in files:
  p=os.path.join(SRC,f); s=open(p).read()
  if f=='base.css':
    body_before=s
  out=decl_re.sub(fix_decl,s)
  if f=='base.css' and '@import' in out and "tokens.css" not in out:
    out="@import './tokens.css';\n"+out
  if not DRY: open(p,'w').write(out)
print('replaced',dict(stats))
print('left as-is',sum(left.values())); print(left.most_common(25))
