"""RAW stand-ins for clips stored in another form. MP_Giant, Alps, Blitz and London define no other clip type that every weapon needs."""
import struct,uuid,hashlib
import numpy as np
RAW,FRAM,DCT,CURV=0xe614683a,0x13fc15f6,0xf8ff03e3,0x5554e672; GID={RAW:152,FRAM:88,DCT:200,CURV:184}
u=lambda b,o:struct.unpack_from('>I',b,o)[0]; ptr=lambda b,o:16+struct.unpack_from('>Q',b,o)[0]
def split(s):
    p=44+u(s,52); head=bytes(s[:p]); out=[]
    while p<len(s): n=u(s,p+8); out.append(bytes(s[p:p+n])); p+=n
    return head,out
def join(head,recs):
    b=bytearray(head+b''.join(recs)); struct.pack_into('>I',b,36,len(b)-28); return bytes(b)
def desc(r): return ptr(r,GID[u(r,36)]-8)
def name(r):
    f={RAW:128,FRAM:64,DCT:176,CURV:128}[u(r,36)]; q=ptr(r,f+8); return r[q:q+u(r,f)-1].decode()
def write(template,old,key,title,y,nq):
    """One RAW record: y is frames x channels x 4, rotations first."""
    n,ch,_=y.shape; r=bytearray(template[:185]); r[152:168]=uuid.UUID(bytes=key).bytes_le; struct.pack_into('>I6HB',r,168,n,0,ch-nq,nq,0,0,0,0)
    def arr(f,c,buf,al): r.extend(bytes(-len(r)%al)); struct.pack_into('>IIQ',r,f,c,c,len(r)-16); r.extend(buf)
    t=title.encode()+b'\0'; arr(128,len(t),t,1); arr(48,n,np.arange(n,dtype='>u2').tobytes(),2); o=np.arange(ch,dtype='>u2').tobytes(); arr(64,ch,o,2); arr(80,ch,o,2); arr(96,y.size,y.astype('>f4').tobytes(),4); r[112:128]=bytes(16); r.extend(bytes(-len(r)%8)); struct.pack_into('>Q',r,144,len(r)-16)
    i=desc(old); d=bytearray(old[i:i+104]); d[88:92]=b'RAW '; struct.pack_into('>H',d,100,n-1); r.extend(d); struct.pack_into('>I',r,12,len(r)); r.extend(struct.pack('>7I',6,40,56,72,88,120,128)); struct.pack_into('>I',r,8,len(r)); assert np.isfinite(y).all() and np.abs(np.linalg.norm(y[:,:nq].astype('f8'),axis=-1)-1).max()<1e-4; return bytes(r)
def pose(r): return np.frombuffer(r,'>f4',640,ptr(r,56) if u(r,36)==FRAM else ptr(r,104)).reshape(1,160,4).astype('f4')
def curve(r):
    """Components are xyz per channel; rotations are radians about x, y and z."""
    nrow,ncol=u(r,48),u(r,80); i=desc(r); end=struct.unpack_from('>H',r,i+100)[0]; cols=ncol; k=np.frombuffer(r,'>u2',nrow,ptr(r,56)).astype(int); t=np.frombuffer(r,'>u2',cols,ptr(r,88)).astype(int); v=np.frombuffer(r,'>f4',nrow*cols,ptr(r,104)).reshape(nrow,cols).astype('f8'); ch=cols//3; assert sorted(t)==[4*a+b for a in range(ch) for b in range(3)]
    nq=struct.unpack_from('>H',r,204)[0]; nv=struct.unpack_from('>H',r,206)[0]; assert nq+nv==ch,(nq,nv,ch); x=np.zeros((end+1,ch,4)); f=np.arange(end+1)
    for c in range(cols): x[:,t[c]//4,t[c]%4]=np.interp(f,k,v[:,c])
    a=x[:,:nq,:3]; th=np.linalg.norm(a,axis=-1,keepdims=True); assert (np.count_nonzero(np.abs(a)>1e-6,axis=-1)<=1).all(); q=np.concatenate([a/2*np.sinc(th/2/np.pi),np.cos(th/2)],-1); x[:,:nq]=q; return x.astype('f4'),nq
def alternates(stream,tok):
    """Returns the stream with stand-ins behind it and {clip: key of its stand-in}."""
    head,recs=split(stream); tm=next(r for r in recs if u(r,36)==RAW and u(r,48)>1 and u(r,64)==160); out=[]; keys={}; by={name(r):r for r in recs}; idle=next(n for n in by if n.endswith('_IdlePose') and not n.startswith('FG')); report={}; assert len(by)==len(recs) and all(by)
    for n,r in by.items():
        k=u(r,36)
        if k==RAW: continue
        key=tok('alt/'+n); end=struct.unpack_from('>H',r,desc(r)+100)[0]
        if k==FRAM: y,nq=np.repeat(pose(r),2,0),98; how='pose'
        elif k==CURV: y,nq=curve(r); how='curve'
        elif r[desc(r)+72:desc(r)+76].hex()=='331c5de1': y,nq=np.repeat(pose(by['ZoomPose' if n.startswith('Zoom') else idle]),end+1,0),98; how='held pose'
        else:
            nq,nt=96,60; y=np.zeros((end+1,nq+nt,4),'f4'); y[:,:nq,3]=1; how='no movement'
        out.append(write(tm,r,key,n,y,nq)); keys[n]=key; report[n]=how
    print('   stand-ins',report); return join(head,recs+out),keys
