# why.py: of the failed tests those that did not fail for want of a graphics card, with their words
import re,sys
t=sys.stdin.read(); b=re.split(r'^---- (.*?) stdout ----$',t,flags=re.M); card=0
for name,said in zip(b[1::2],b[2::2]):
    said=said.split('\nfailures:')[0].strip()
    if re.search(r'wgpu-\d|no (?:suitable )?(?:GPU|graphics)|adapter',said): card+=1; continue
    print('FAILED',name); print('   '+'\n   '.join(l[:900] for l in said.split('\n')[:14] if 'RUST_BACKTRACE' not in l))
if card: print('and',card,'that need a graphics card')
