using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;

namespace WeaponLink {
/// <summary>One weapon's animation registration. Text so that mod authors can read and diff it.</summary>
public sealed class AntEntry {
    public string Name, Template, Preview; public byte[] Root;
    // clip label -> (stream key, ticks at 60 per second; 0 keeps the template's timing)
    public Dictionary<string,KeyValuePair<byte[],int>> Clips=new Dictionary<string,KeyValuePair<byte[],int>>();
    // format 2: take one selector from another stock weapon; reuse that weapon's class; loop points; time map and single time tags of a clip
    public HashSet<string> Mute=new HashSet<string>(); public string Class; public Dictionary<string,byte[]> Alt=new Dictionary<string,byte[]>(); public Dictionary<string,string> Use=new Dictionary<string,string>(); public Dictionary<string,float[]> Loops=new Dictionary<string,float[]>(); public Dictionary<string,SortedDictionary<float,float>> Warps=new Dictionary<string,SortedDictionary<float,float>>(); public Dictionary<string,Dictionary<string,float[]>> Tags=new Dictionary<string,Dictionary<string,float[]>>();
    static float F(string s){return float.Parse(s,System.Globalization.CultureInfo.InvariantCulture);}
    byte[] packed;
    /// The weapon's clips, in the same record form as a stock weapon stream. The registration carries them compressed behind its text.
    public List<byte[]> Records(){
        Bin.Need(packed!=null,Name+" is an older package without its own clips. Use the version made for BF1 Weapon Link 0.3.0 or later");
        byte[] d;using(var i=new MemoryStream(packed))using(var z=new System.IO.Compression.DeflateStream(i,System.IO.Compression.CompressionMode.Decompress))using(var o=new MemoryStream()){z.CopyTo(o);d=o.ToArray();}
        Bin.Need(d.Length>60&&Encoding.ASCII.GetString(d,28,8)=="GD.STRMb"&&Encoding.ASCII.GetString(d,44,8)=="GD.REFLb"&&Bin.U(d,36)==d.Length-28,"clip stream of "+Name);
        var l=new List<byte[]>();int p=44+(int)Bin.U(d,52);while(p<d.Length){int n=(int)Bin.U(d,p+8);Bin.Need(n>48&&p+n<=d.Length,"clip record of "+Name);var r=new byte[n];Buffer.BlockCopy(d,p,r,0,n);l.Add(r);p+=n;}
        return l;
    }
    public bool Retimed(string clip){return Warps.ContainsKey(clip)||Tags.ContainsKey(clip);}
    public static AntEntry Parse(byte[] raw){
        var e=new AntEntry(); int cut=Array.IndexOf(raw,(byte)0); // text, one zero byte, clips
        if(cut>=0){e.packed=raw.Skip(cut+1).ToArray();raw=raw.Take(cut).ToArray();}
        foreach(var line in Encoding.UTF8.GetString(raw).Split('\n')){
            int i=line.IndexOf('='); if(i<0||line[0]=='#')continue;
            string k=line.Substring(0,i).Trim(), v=line.Substring(i+1).Trim();
            if(k=="name")e.Name=v; else if(k=="template")e.Template=v; else if(k=="preview")e.Preview=v; else if(k=="root")e.Root=Bin.Hex(v);
            else if(k.StartsWith("clip.")){var p=v.Split(',');e.Clips.Add(k.Substring(5),new KeyValuePair<byte[],int>(Bin.Hex(p[0]),p.Length>1?int.Parse(p[1]):0));}
            else if(k=="class")e.Class=v;
            else if(k.StartsWith("mute."))e.Mute.Add(k.Substring(5)); // mute.<layer>/<slot>: this weapon gets no movement from that slot
            else if(k.StartsWith("alt."))e.Alt.Add(k.Substring(4),Bin.Hex(v)); // RAW stand-in for levels that do not define the clip's own type
            else if(k.StartsWith("use."))e.Use.Add(k.Substring(4),v);
            else if(k.StartsWith("loop."))e.Loops.Add(k.Substring(5),v.Split(',').Select(F).ToArray());
            else if(k.StartsWith("warp.")){var m=new SortedDictionary<float,float>();foreach(var q in v.Split(',')){var p=q.Split(':');m.Add(F(p[0]),F(p[1]));}e.Warps.Add(k.Substring(5),m);}
            else if(k.StartsWith("tag.")){var t=k.Substring(4);int j=t.IndexOf('/');Bin.Need(j>0,"tag needs clip/signal: "+k);Dictionary<string,float[]> d;if(!e.Tags.TryGetValue(t.Substring(0,j),out d))e.Tags[t.Substring(0,j)]=d=new Dictionary<string,float[]>();d.Add(t.Substring(j+1),v.Split(',').Select(F).ToArray());}
            else if(k!="format")throw new InvalidDataException("bf1 weapon base: unknown field "+k);
        }
        Bin.Need(!string.IsNullOrEmpty(e.Name)&&!string.IsNullOrEmpty(e.Template)&&e.Root!=null&&e.Root.Length==16,"incomplete weapon registration");
        if(e.Preview==null)e.Preview=e.Template;
        return e;
    }
}
public static class Bin {
    public static void Need(bool ok,string s){if(!ok)throw new InvalidDataException("bf1 weapon base: "+s);}
    public static byte[] Hex(string s){var o=new byte[s.Length/2];for(int i=0;i<o.Length;i++)o[i]=Convert.ToByte(s.Substring(2*i,2),16);return o;}
    public static uint U(byte[] b,int p){return (uint)(b[p]<<24|b[p+1]<<16|b[p+2]<<8|b[p+3]);}
    public static void P(byte[] b,int p,uint v){b[p]=(byte)(v>>24);b[p+1]=(byte)(v>>16);b[p+2]=(byte)(v>>8);b[p+3]=(byte)v;}
    public sealed class KeyEq:IEqualityComparer<byte[]>{
        public bool Equals(byte[] a,byte[] b){if(a.Length!=b.Length)return false;for(int i=0;i<a.Length;i++)if(a[i]!=b[i])return false;return true;}
        public int GetHashCode(byte[] a){return BitConverter.ToInt32(a,0)^BitConverter.ToInt32(a,4);}}
    public sealed class SignedOrder:IComparer<byte[]>{public int Compare(byte[] a,byte[] b){for(int i=0;i<16;i++){int c=((sbyte)a[i]).CompareTo((sbyte)b[i]);if(c!=0)return c;}return 0;}}
}
/// <summary>Field offsets from the type table that every bank carries.</summary>
public sealed class Schema{
    readonly Dictionary<uint,Dictionary<string,int>> at=new Dictionary<uint,Dictionary<string,int>>();
    public Schema(byte[] d,int rf){int n=(int)Bin.U(d,rf+20);for(int k=0;k<n;k++){int o=rf+16+(int)Bin.U(d,rf+28+8*k),z=(int)Bin.U(d,o+16),st=o+z;var f=new Dictionary<string,int>();for(int j=0;j<(z-32)/32;j++){int p=o+32+32*j,q=st+(int)Bin.U(d,p+12),e=q;while(d[e]!=0)e++;f[Encoding.ASCII.GetString(d,q,e-q)]=(int)Bin.U(d,p+8);}at[Bin.U(d,o+28)]=f;}}
    public bool Has(uint type){return at.ContainsKey(type);}
    /// Offset of a field in a record, following the inherited parts. -1 if the type does not have it.
    public int Find(byte[] r,string name){int off=0;while(true){Dictionary<string,int> f;int v;if(!at.TryGetValue(Bin.U(r,off+36),out f))return -1;if(f.TryGetValue(name,out v))return off+48+v;if(!f.TryGetValue("__base",out v))return -1;int next=(int)Bin.U(r,off+48+v+4);if(next<=off)return -1;off=next;}}
    public uint Ref(byte[] r,string name){int o=Find(r,name);return o<0?0:Bin.U(r,o);}
    public uint[] Refs(byte[] r,string name){int o=Find(r,name);if(o<0)return new uint[0];int n=(int)Bin.U(r,o),q=16+(int)Bin.U(r,o+12);var v=new uint[n];for(int i=0;i<n;i++)v[i]=Bin.U(r,q+16*i);return v;}
    public string Name(byte[] r){int o=Find(r,"__name"),n=(int)Bin.U(r,o),q=16+(int)Bin.U(r,o+12);return n<1?"":Encoding.ASCII.GetString(r,q,n-1);}
}
/// <summary>Adds weapons to a level's main ANT bank. Every stock record keeps its id and bytes; only the weapon enum and its selectors grow.</summary>
public static class AntBank {
    const uint F=0x80002, ROOT=0x562f166c, ATTR=0x17061ca5, CHOOSE=0x0b2447bd, CTRL=0xc6094710, PLAYER=0x00030172, ENUM=0x29b176c, MEMBER=0x49fa6dbf, LOOP=0xf4bf21f0, LAYERS=0x3d544878;
    // Records that are referenced from animation nodes but never lead to a clip that belongs to one weapon.
    static readonly HashSet<uint> Stop=new HashSet<uint>{ROOT,ATTR,ENUM,MEMBER,0x122713f1,0x6339241e,0xb6669a18,0xc3ff937f,0xc1c51e53,0x73c6d935,0xbd0ef73c,0xe614683a,0x13fc15f6,0xf8ff03e3,0xf7754a75,0x5554e672,0x9ef0b474,0xc9955f48};
    static uint U(byte[] b,int p){return Bin.U(b,p);} static void P(byte[] b,int p,uint v){Bin.P(b,p,v);} static void Need(bool ok,string s){Bin.Need(ok,s);}
    static int Ptr(byte[] b,int p){return 16+(int)U(b,p+4);}
    static float Fl(byte[] b,int p){return BitConverter.ToSingle(BitConverter.GetBytes(U(b,p)),0);}
    static void PF(byte[] b,int p,float v){P(b,p,BitConverter.ToUInt32(BitConverter.GetBytes(v),0));}
    static uint[] Vec(byte[] r){int n=(int)U(r,48);var o=new uint[n];if(n==0)return o;int q=Ptr(r,56);Need(q+16*n<=U(r,12),"vector bounds");for(int i=0;i<n;i++)o[i]=U(r,q+16*i);return o;}
    static string Text(byte[] r,int f){int n=(int)U(r,f),q=Ptr(r,f+8);Need(n>0&&q+n<=U(r,12),"name bounds");return Encoding.ASCII.GetString(r,q,n-1);}
    static void Name(byte[] r,int f,string s){int n=(int)U(r,f),q=Ptr(r,f+8);if(s.Length+1>n)s=s.Substring(0,n-1);
        for(int i=0;i<n;i++)r[q+i]=i<s.Length?(byte)s[i]:(byte)0;P(r,f,(uint)s.Length+1);P(r,f+4,(uint)s.Length+1);}
    /// Replace the id vector at +48. In place when it already ends the data, else moved behind the data.
    static byte[] SetVec(byte[] r,uint[] v){
        int n=(int)U(r,48),rel=(int)U(r,12),q=n>0?Ptr(r,56):rel; byte[] o; int start;
        if(v.Length==0){ // like a stock weapon without streamed clips: no array, no pointer to it
            if(n==0)return r; int keep=q+16*n==rel?q:rel,k=(int)U(r,rel); var f=new List<uint>(); for(int i=0;i<k;i++)if(U(r,rel+4+4*i)!=40)f.Add(U(r,rel+4+4*i)); Need(f.Count==k-1,"relocation"); int body=keep; keep=(keep+7)/8*8;
            o=new byte[keep+4+4*f.Count]; Buffer.BlockCopy(r,0,o,0,body); for(int i=48;i<64;i++)o[i]=0; P(o,keep,(uint)f.Count); for(int i=0;i<f.Count;i++)P(o,keep+4+4*i,f[i]); P(o,12,(uint)keep); P(o,8,(uint)o.Length); return o; }
        bool inPlace=n>0&&q+16*n==rel; start=inPlace?q:rel; int end=start+16*v.Length, nrel=(int)U(r,rel); bool add=n==0;
        o=new byte[end+4+4*(nrel+(add?1:0))]; Buffer.BlockCopy(r,0,o,0,start); for(int i=0;i<v.Length;i++)P(o,start+16*i,v[i]);
        var fix=new List<uint>(); for(int i=0;i<nrel;i++)fix.Add(U(r,rel+4+4*i)); if(add){Need(!fix.Contains(40),"relocation");fix.Add(40);fix.Sort();}
        P(o,end,(uint)fix.Count); for(int i=0;i<fix.Count;i++)P(o,end+4+4*i,fix[i]);
        P(o,48,(uint)v.Length);P(o,52,(uint)v.Length);P(o,56,0);P(o,60,(uint)(start-16));P(o,12,(uint)end);P(o,8,(uint)o.Length); return o;
    }
    static int SelfField(uint ty){return ty==ATTR||ty==MEMBER?72:ty==PLAYER?104:88;}
    // Clip types: offset of the record's own id. The eight bytes before it point to the part that names the channel list.
    static readonly Dictionary<uint,int> ClipId=new Dictionary<uint,int>{{0xe614683a,152},{0x13fc15f6,88},{0xf8ff03e3,200},{0x5554e672,184}};
    static byte[] Key(byte[] r,int p){var g=new byte[16];for(int i=0;i<4;i++)g[i]=r[p+3-i];g[4]=r[p+5];g[5]=r[p+4];g[6]=r[p+7];g[7]=r[p+6];Buffer.BlockCopy(r,p+8,g,8,8);return g;}
    /// A stream names clips and channel lists by key. Inside a bank both are record ids.
    static byte[] Embed(byte[] source,uint id,string title,Dictionary<byte[],uint> keys){
        var r=(byte[])source.Clone();int at=ClipId[U(r,36)],d=Ptr(r,at-8);Need(d+104==U(r,12)&&U(r,d+20)==0x709efcca,"clip layout "+title);
        uint channels;Need(keys.TryGetValue(Key(r,d+72),out channels)&&channels>=F,"this level has no channel list for "+title);
        for(int i=0;i<16;i++)r[at+i]=r[d+72+i]=0;P(r,at,id);P(r,d+72,channels);
        using(var h=System.Security.Cryptography.SHA256.Create())Buffer.BlockCopy(h.ComputeHash(Encoding.UTF8.GetBytes("BF1-WeaponLink/"+title)),0,r,d+92,4);
        return r;
    }
    public sealed class Report{public string Weapon;public int Column,Cells,Clones,Clips,Tags;public List<string> Unused=new List<string>();public List<string> Notes=new List<string>();}

    /// Give a retimed player its own time tags. The stock tags belong to the stock clip and are shared with the stock weapon.
    static int Retime(Schema s,Func<uint,byte[]> rec,byte[] player,AntEntry e,string clip,float was,float now,ref uint next,List<byte[]> late){
        uint set=s.Ref(player,"TagCollectionSet"); if(set==0)return 0;
        SortedDictionary<float,float> w; var pts=new SortedDictionary<float,float>(); if(e.Warps.TryGetValue(clip,out w))foreach(var p in w)pts[p.Key]=p.Value; if(!pts.ContainsKey(0))pts[0]=0; if(!pts.ContainsKey(was))pts[was]=now;
        var ks=pts.Keys.ToArray(); var vs=pts.Values.ToArray(); for(int i=1;i<vs.Length;i++)Need(vs[i]>=vs[i-1],"time map of "+clip+" runs backwards"); Need(vs[vs.Length-1]<=Math.Max(now,was)+.01f,"time map of "+clip+" passes the end");
        Func<float,float> W=t=>{if(t>=ks[ks.Length-1])return vs[vs.Length-1]+(t-ks[ks.Length-1]);int i=1;while(ks[i]<t)i++;return vs[i-1]+(vs[i]-vs[i-1])*(t-ks[i-1])/(ks[i]-ks[i-1]);};
        var ids=new List<uint>{set}; foreach(var c in s.Refs(rec(set),"TagCollectionKeys"))if(c!=0){ids.Add(c);foreach(var t in s.Refs(rec(c),"TagKeys"))if(t!=0)ids.Add(t);}
        ids=ids.Distinct().ToList(); var map=new Dictionary<uint,uint>(); foreach(var i in ids)map[i]=next++;
        var done=new HashSet<string>(); Dictionary<string,float[]> own; e.Tags.TryGetValue(clip,out own); int count=0;
        foreach(var i in ids){
            var r=rec(i); int rel=(int)U(r,12); bool seen=false; for(int o=48;o+4<=rel;o+=4){uint v=U(r,o),nv;if(v==i)seen=true;if(map.TryGetValue(v,out nv))P(r,o,nv);} Need(seen,"tag record without its own id");
            int a=s.Find(r,"StartLinkOffset"),b=s.Find(r,"EndLinkOffset");
            if(a>0&&b>0){float from=Fl(r,a),span=Fl(r,b),to=W(from),len=Math.Max(0,W(from+span)-to); uint sig=s.Ref(r,"BranchTypeAsset");if(sig==0)sig=s.Ref(r,"BranchType");if(sig==0)sig=s.Ref(r,"ValueAsset"); string name=sig!=0?s.Name(rec(sig)):s.Name(r); float[] v;
                if(own!=null&&own.TryGetValue(name,out v)){to=v[0];if(v.Length>1)len=v[1];done.Add(name);}
                Need(to>=0&&to+len<=Math.Max(now,was)+.51f,"tag "+name+" of "+clip+" passes the end"); PF(r,a,to);PF(r,b,len);count++;
                int f=s.Find(r,"Value"); if(sig!=0&&f>0&&s.Find(r,"SplineStorageFlags")>0&&Fl(r,f)==was)PF(r,f,now);}
            late.Add(r);
        }
        if(own!=null)foreach(var k in own.Keys)Need(done.Contains(k),"no tag "+k+" in "+clip);
        int at=s.Find(player,"TagCollectionSet");P(player,at,map[set]);return count;
    }
    public static byte[] Merge(byte[] d,IList<AntEntry> weapons,bool frontend,List<Report> reports){
        Need(U(d,0)==3&&U(d,8)==3,"not a level ANT bank"); int st=(int)U(d,4)+4; Need(U(d,st+8)==d.Length-st,"stream size");
        int tabEnd=60+(int)U(d,56);
        var keys=new Dictionary<byte[],uint>(new Bin.KeyEq());
        for(int p=60;p<tabEnd;p+=20){var k=new byte[16];Buffer.BlockCopy(d,p,k,0,16);keys.Add(k,BitConverter.ToUInt32(d,p+16));}
        var pos=new List<int>(); int rf=st+16; for(int p=rf+(int)U(d,rf+8);p<d.Length;p+=(int)U(d,p+8))pos.Add(p);
        Need(pos.Count+1==U(d,12),"record count"); uint end=F+(uint)pos.Count;
        Func<uint,byte[]> Rec=id=>{int p=pos[(int)(id-F)],z=(int)U(d,p+8);var r=new byte[z];Buffer.BlockCopy(d,p,r,0,z);return r;};
        Func<uint,int,uint> Field=(id,o)=>U(d,pos[(int)(id-F)]+o);
        Func<uint,uint> Typ=id=>Field(id,36);
        // the weapon enum, reached from any root
        uint anyRoot=0; for(int i=0;i<pos.Count&&anyRoot==0;i++)if(U(d,pos[i]+36)==ROOT)anyRoot=F+(uint)i;
        Need(anyRoot!=0,"no weapon roots"); uint state=Field(Field(anyRoot,104),88),en=Field(state,88);
        var enumRec=Rec(en); Need(Typ(en)==ENUM&&Text(enumRec,64)=="SpecificWeapon_Enumeration","weapon enum");
        var members=Vec(enumRec); int columns=members.Length; var byName=new Dictionary<string,int>(StringComparer.OrdinalIgnoreCase);
        var values=new HashSet<uint>(); foreach(var x in members){uint v=Field(x,104);Need(v<columns&&values.Add(v),"enum values");byName[Text(Rec(x),48)]=(int)v;} // array order differs from the value; selectors use the value
        var roots=new Dictionary<int,uint>(); var choosers=new List<uint>();
        for(int i=0;i<pos.Count;i++){uint ty=U(d,pos[i]+36),id=F+(uint)i;
            if(ty==CHOOSE&&U(d,pos[i]+104)==state)choosers.Add(id);
            else if(ty==ROOT){int c=(int)Field(Field(Field(id,104),104),104);if(!roots.ContainsKey(c)&&Text(Rec(id),64).StartsWith("1P_",StringComparison.OrdinalIgnoreCase))roots[c]=id;}}
        Func<string,int> Column=title=>{int c;Need(byName.TryGetValue(title,out c)&&roots.ContainsKey(c),"template "+title+" has no first-person root");return c;};
        var schema=new Schema(d,rf); var selector=choosers.ToDictionary(x=>x,x=>Text(Rec(x),64));
        var added=new List<byte[]>(); uint next=end; uint low=U(d,48);
        var newMembers=new List<uint>(); var cells=choosers.ToDictionary(x=>x,x=>new uint[weapons.Count]); var rows=choosers.ToDictionary(x=>x,x=>Vec(Rec(x)));
        foreach(var r in rows.Values)Need(r.Length==columns,"selector length");
        var kidsMemo=new Dictionary<uint,uint[]>();
        Func<uint,uint[]> Kids=id=>{uint[] k;if(kidsMemo.TryGetValue(id,out k))return k;int p=pos[(int)(id-F)],e=(int)U(d,p+12);var l=new List<uint>();
            for(int o=48;o+4<=e;o+=4){uint v=U(d,p+o);if(v<F||v>=end||v==id||l.Contains(v))continue;uint ty=Typ(v);if(Stop.Contains(ty)||(ty==CHOOSE&&Field(v,104)==state))continue;l.Add(v);}
            return kidsMemo[id]=l.ToArray();};
        for(int w=0;w<weapons.Count;w++){
            var e=weapons[w]; Need(!keys.ContainsKey(e.Root),"two weapons use the same root: "+e.Name);
            if(frontend){keys.Add(e.Root,roots[Column(e.Preview)]);if(reports!=null)reports.Add(new Report{Weapon=e.Name,Column=-1});continue;}
            var rep=new Report{Weapon=e.Name}; int donor=Column(e.Template); uint root=roots[donor],attr=Field(root,104);
            foreach(var u in e.Use){int c;Need(selector.ContainsValue(u.Key)&&byName.TryGetValue(u.Value,out c),"use."+u.Key+"="+u.Value);}
            Func<uint,int> Donor=c=>{string t;return e.Use.TryGetValue(selector[c],out t)?byName[t]:donor;};
            // Which nodes lead to a clip that this weapon replaces?
            var touch=new Dictionary<uint,bool>(); var label=new Dictionary<uint,string>();
            Func<uint,HashSet<uint>,bool> Walk=null; Walk=(id,busy)=>{
                bool t; if(touch.TryGetValue(id,out t))return t; uint ty=Typ(id); if(Stop.Contains(ty)||!busy.Add(id))return false;
                if(ty==CTRL){string s=Text(Rec(id),64);label[id]=s;t=e.Clips.ContainsKey(s);}
                else{t=false;foreach(var k in Kids(id))if(Walk(k,busy))t=true;}
                busy.Remove(id); return touch[id]=t;};
            foreach(var c in choosers)Walk(rows[c][Donor(c)],new HashSet<uint>());
            foreach(var c in Vec(Rec(root)))if(Typ(c)==CTRL)Walk(c,new HashSet<uint>()); // streamed clips a root lists without a selector
            uint mid=next++; newMembers.Add(mid); var m=Rec(members[columns-1]); P(m,72,mid);P(m,104,(uint)(columns+w));Name(m,48,"WL_"+e.Name);added.Add(m);
            var order=new List<uint>{attr,root}; order.AddRange(touch.Where(x=>x.Value).Select(x=>x.Key).OrderBy(x=>x)); Need(order.Distinct().Count()==order.Count,"clone set");
            var map=new Dictionary<uint,uint>(); foreach(var x in order)map[x]=next++; var late=new List<byte[]>();
            var ctrls=order.Where(x=>Typ(x)==CTRL).ToList(); Need(ctrls.Count>0,e.Name+": none of its clips exist in template "+e.Template);
            // The clips become records of this bank, the way stock weapons without a stream of their own work. Several controllers may play the same clip.
            var file=e.Records().ToDictionary(x=>Key(x,ClipId[U(x,36)]),new Bin.KeyEq());
            var handle=new Dictionary<string,uint>(); foreach(var c in ctrls){string s=label[c];if(handle.ContainsKey(s))continue;byte[] clip;Need(file.TryGetValue(e.Clips[s].Key,out clip),"clip data missing: "+e.Name+"/"+s);byte[] other;if(!schema.Has(U(clip,36)))Need(e.Alt.TryGetValue(s,out other)&&file.TryGetValue(other,out clip)&&schema.Has(U(clip,36)),"this level cannot hold clip "+e.Name+"/"+s);uint id=next++;handle[s]=id;late.Add(Embed(clip,id,e.Name+"/"+s,keys));}
            rep.Unused.AddRange(e.Clips.Keys.Where(x=>!handle.ContainsKey(x))); keys.Add(e.Root,map[root]);
            foreach(var old in order){
                var r=Rec(old); uint ty=U(r,36); int self=SelfField(ty), rel=(int)U(r,12); bool seen=false;
                if(ty==ATTR){Need(U(r,72)==old,"attribute id");P(r,72,map[old]);P(r,104,mid);Name(r,48,"WL_"+e.Name);added.Add(r);continue;}
                if(ty==ROOT){Need(U(r,88)==old,"root id");P(r,88,map[old]);P(r,104,map[attr]);Name(r,64,"1P_"+e.Name);if(e.Class!=null){var k=Rec(roots[Column(e.Class)]);foreach(var f in new[]{"WeaponClassEnum","WeaponClassSelectSignal"}){int o=schema.Find(r,f);Need(o>0&&o==schema.Find(k,f),f);P(r,o,U(k,o));}}added.Add(SetVec(r,new uint[0]));continue;}
                for(int o=48;o+4<=rel;o+=4){uint v=U(r,o),nv;if(v==old)seen=true;if(v>=F&&v<end&&map.TryGetValue(v,out nv))P(r,o,nv);}
                Need(seen,"node without its own id, type "+ty.ToString("x"));
                if(ty==CTRL){string s=label[old];var ids=Vec(r);Need(ids.Length==1,"controller with "+ids.Length+" clips: "+s);P(r,Ptr(r,56),handle[s]);int tk=e.Clips[s].Value;if(tk>0)PF(r,120,tk);}
                else if(ty==PLAYER){
                    var kids=Kids(old).Where(x=>Typ(x)==CTRL).ToList(); int L=r.Length, tk=kids.Count==1&&touch[kids[0]]?e.Clips[label[kids[0]]].Value:0;
                    string lab=kids.Count==1&&touch[kids[0]]?label[kids[0]]:null; float was=Fl(r,140);
                    if(tk>0){ // a player that cuts or stretches its clip stores the same span twice
                        int span=r[L-36]<<8|r[L-35];
                        float speed=Fl(r,L-44);
                        if(span>0&&Fl(r,140)==span&&speed>=0&&speed<10){PF(r,140,tk);r[L-36]=(byte)(tk>>8);r[L-35]=(byte)tk;PF(r,L-44,1f);}
                        else {rep.Notes.Add("player kept its stock span for "+label[kids[0]]+" (record "+L+" bytes)");Need(!e.Retimed(lab),"cannot retime "+lab);}}
                    float now=Fl(r,140);
                    if(lab!=null&&(now!=was||e.Retimed(lab)))rep.Tags+=Retime(schema,Rec,r,e,lab,was,now,ref next,late);}
                else if(ty==LOOP){
                    var lab=new HashSet<string>();var todo=new Stack<uint>();todo.Push(old);var seen2=new HashSet<uint>();while(todo.Count>0){var q=todo.Pop();if(!seen2.Add(q))continue;if(Typ(q)==CTRL)lab.Add(label.ContainsKey(q)?label[q]:"");else foreach(var k in Kids(q))todo.Push(k);}
                    if(lab.Count==1){float[] v;int tk=e.Clips[lab.First()].Value;if(e.Loops.TryGetValue(lab.First(),out v)){Need(v.Length==3&&v[0]<=v[1]&&v[1]<v[2],"loop points");for(int i=0;i<3;i++)PF(r,120+4*i,v[i]);}else if(tk>0){PF(r,120,0);PF(r,124,0);PF(r,128,tk);}}
                    else Need(!lab.Any(x=>e.Loops.ContainsKey(x)),"loop node with several clips");}
                added.Add(r);
            }
            added.AddRange(late); Need(end+(uint)added.Count==next,"record ids");
            foreach(var c in choosers){uint t=rows[c][Donor(c)],nv;cells[c][w]=map.TryGetValue(t,out nv)?nv:t;if(cells[c][w]!=t)rep.Cells++;}
            rep.Column=columns+w;rep.Clones=order.Count;rep.Clips=handle.Count;if(reports!=null)reports.Add(rep);
        }
        var edits=new SortedDictionary<uint,byte[]>();
        // A shared layer has no per-weapon choice. Put a weapon selector in front of the slot: stock weapons keep their movement, the weapons that ask for it get the stock "no movement" clip.
        if(!frontend)foreach(var spot in weapons.SelectMany(x=>x.Mute).Distinct().OrderBy(x=>x,StringComparer.Ordinal).ToList()){
            int cut=spot.LastIndexOf('/');int slot;Need(cut>0&&int.TryParse(spot.Substring(cut+1),out slot),"mute."+spot);slot=int.Parse(spot.Substring(cut+1));string layer=spot.Substring(0,cut);
            uint at0=0,still=0;for(int i=0;i<pos.Count;i++){uint ty=U(d,pos[i]+36);if(ty!=LAYERS&&ty!=CTRL)continue;string t=schema.Name(Rec(F+(uint)i));if(ty==LAYERS&&t==layer){Need(at0==0,"two layers named "+layer);at0=F+(uint)i;}else if(ty==CTRL&&t=="IdlePoseAdditative"){Need(still==0,"two neutral clips");still=F+(uint)i;}}
            Need(at0!=0&&still!=0,"layer not found: "+layer); var host=edits.ContainsKey(at0)?edits[at0]:Rec(at0); int f=schema.Find(host,"ControllerAssets");Need(f>0&&slot>=0&&slot<U(host,f),"layer slot "+spot);int cell=16+(int)U(host,f+12)+16*slot; uint child=U(host,cell);Need(child>=F&&child<end,"layer child "+spot);
            uint like=choosers.Single(c=>selector[c]=="Wep_SprintLoopChooser"); uint id=next++; var r=Rec(like); bool seen=false; int rel=(int)U(r,12); for(int o=48;o+4<=rel;o+=4)if(U(r,o)==like){P(r,o,id);seen=true;} Need(seen,"selector without its own id"); Name(r,64,"WL_"+layer);
            added.Add(SetVec(r,Enumerable.Repeat(child,columns).Concat(weapons.Select(w=>w.Mute.Contains(spot)?still:child)).ToArray())); P(host,cell,id); edits[at0]=host; Need(end+(uint)added.Count==next,"record ids");
        }
        if(!frontend){edits[en]=SetVec(enumRec,members.Concat(newMembers).ToArray()); foreach(var c in choosers)edits[c]=SetVec(Rec(c),rows[c].Concat(cells[c]).ToArray());}
        int addBytes=added.Sum(x=>x.Length),grow=edits.Sum(x=>x.Value.Length-(int)Field(x.Key,8)),n=added.Count;
        int links=0; foreach(var r in added){if(ClipId.ContainsKey(U(r,36))){links+=2;continue;}int e=(int)U(r,12);for(int o=48;o+4<=e;o+=4){uint v=U(r,o);if(v>=F&&v<next)links++;}}
        var sorted=keys.OrderBy(x=>x.Key,new Bin.SignedOrder()).ToList(); int cap=((int)low+1+63)/64*64;
        int headLen=60+20*sorted.Count+12*cap; var o2=new byte[headLen+(d.Length-st)+addBytes+grow]; Buffer.BlockCopy(d,0,o2,0,60);
        int at=60; foreach(var k in sorted){Buffer.BlockCopy(k.Key,0,o2,at,16);Buffer.BlockCopy(BitConverter.GetBytes(k.Value),0,o2,at+16,4);at+=20;}
        for(int j=0;j<cap;j++,at+=12){if(j==63||j>low){for(int i=0;i<12;i++)o2[at+i]=255;}else P(o2,at,(uint)(j+(j<63?1:0)));}
        P(o2,4,(uint)headLen-4);P(o2,12,U(d,12)+(uint)n);P(o2,16,U(d,16)+(uint)(links+n));P(o2,20,U(d,20)+(uint)(addBytes+grow+512*n));
        P(o2,28,low+1);P(o2,48,low);P(o2,52,(uint)cap);P(o2,56,20*(uint)sorted.Count);
        int from=st; foreach(var e in edits){int p=pos[(int)(e.Key-F)],len=(int)U(d,p+8);Buffer.BlockCopy(d,from,o2,at,p-from);at+=p-from;Buffer.BlockCopy(e.Value,0,o2,at,e.Value.Length);at+=e.Value.Length;from=p+len;}
        Buffer.BlockCopy(d,from,o2,at,d.Length-from);at+=d.Length-from; foreach(var r in added){Buffer.BlockCopy(r,0,o2,at,r.Length);at+=r.Length;}
        Need(at==o2.Length,"length"); P(o2,headLen+8,(uint)(o2.Length-headLen));
        int biggest=Math.Max(added.Count>0?added.Max(x=>x.Length):0,edits.Count>0?edits.Max(x=>x.Value.Length):0); uint room=(uint)((biggest+128L)*10/9); if(room>U(d,st+12))P(o2,headLen+12,room); // the buffer that loads one record at a time; MP_Giant, Alps, Blitz and London ship with a small one
        return o2;
    }
}
}
