using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;

namespace WeaponLink {
/// <summary>
/// One weapon's addition to a shared EBX table. Text, one instruction per line:
///   name=...                       sort key shared by all records of the weapon
///   refs=array,stockCount,hex...   append external references (64 hex digits each: file guid + object guid)
///   row=array,size,hex[,at:text]   append one plain struct; at:text writes a string offset into it
///   item=array,first,base,size,hex[,at:text][;at/type/size/hex]   append one internal object and list it
/// </summary>
public sealed class EbxEntry {
    public string Name; public List<string[]> Ops=new List<string[]>();
    public static EbxEntry Parse(byte[] raw){var e=new EbxEntry();
        foreach(var l in Encoding.UTF8.GetString(raw).Split('\n')){int i=l.IndexOf('=');if(i<0||l[0]=='#')continue;string k=l.Substring(0,i).Trim(),v=l.Substring(i+1).TrimEnd('\r');
            if(k=="name")e.Name=v;else if(k=="refs"||k=="row"||k=="item")e.Ops.Add(new[]{k,v});else if(k!="format")throw new InvalidDataException("bf1 weapon base: unknown field "+k);}
        Bin.Need(!string.IsNullOrEmpty(e.Name)&&e.Ops.Count>0,"empty table registration");return e;}
}
/// <summary>Byte-level editor for BF1's compiled EBX. Type descriptors and every stock value stay as shipped.</summary>
public sealed class EbxTable {
    struct Arr{public uint Off,Count,Type;}
    readonly byte[] head; List<byte[]> imports=new List<byte[]>(); byte[] des; List<Arr> arr=new List<Arr>(); List<byte> str,obj; byte[] body;
    readonly int classAt,instAt,instCount; readonly HashSet<string> have=new HashSet<string>();
    static uint R(byte[] b,int p){return BitConverter.ToUInt32(b,p);} static ushort R2(byte[] b,int p){return BitConverter.ToUInt16(b,p);}
    static byte[] L(uint v){return BitConverter.GetBytes(v);}
    static void W(byte[] b,int p,uint v){Buffer.BlockCopy(L(v),0,b,p,4);}
    static byte[] Sub(byte[] b,int p,int n){var o=new byte[n];Buffer.BlockCopy(b,p,o,0,n);return o;}
    static int Pad(int n){return (n+15)&~15;}
    public EbxTable(byte[] x){
        Bin.Need(R(x,0)==0x0fb2d1ce,"EBX version"); int start=(int)R(x,4),n=(int)R(x,12),rep=R2(x,16),nc=R2(x,22),nf=R2(x,24),ns=R2(x,26),nst=(int)R(x,28),na=(int)R(x,32),nb=(int)R(x,36);
        Bin.Need(start+R(x,8)==x.Length,"EBX size"); head=Sub(x,0,64); for(int i=0;i<n;i++){imports.Add(Sub(x,64+32*i,32));have.Add(Convert.ToBase64String(imports[i]));}
        int d0=64+32*n; classAt=ns+16*nf; instAt=classAt+16*nc; instCount=rep; int at=(d0+instAt+4*rep+15)&~15; des=Sub(x,d0,at-d0);
        for(int i=0;i<na;i++)arr.Add(new Arr{Off=R(x,at+12*i),Count=R(x,at+12*i+4),Type=R(x,at+12*i+8)});
        str=Sub(x,start,nst).ToList(); obj=Sub(x,start+nst,nb).ToList(); body=Sub(x,start+nst+nb,x.Length-start-nst-nb);
        for(int i=0;i<na;i++)if(arr[i].Off!=0)Bin.Need(R(body,(int)arr[i].Off-4)==arr[i].Count,"array header");
    }
    uint Str(string s){uint p=(uint)str.Count;str.AddRange(Encoding.ASCII.GetBytes(s));str.Add(0);return p;}
    void Insert(int index,byte[] rows,int size){
        var a=arr[index]; Bin.Need(a.Off!=0&&rows.Length%size==0,"array "+index); int end=(int)a.Off+(int)a.Count*size, used=0;
        bool last=true; foreach(var z in arr)if(z.Off>a.Off)last=false; int room=0;
        if(!last){int nextOff=int.MaxValue;foreach(var z in arr)if(z.Off>a.Off&&z.Off<nextOff)nextOff=(int)z.Off; room=nextOff-4-end; Bin.Need(room>=0,"array overlap");}
        else room=body.Length-end;
        // spend existing zero padding first, then grow in 16-byte steps so later arrays keep their alignment
        for(int i=end;i<end+room;i++)Bin.Need(body[i]==0,"array padding"); used=Math.Min(room,rows.Length); int grow=Pad(rows.Length-used);
        var o=new byte[body.Length+grow]; Buffer.BlockCopy(body,0,o,0,end); Buffer.BlockCopy(rows,0,o,end,rows.Length); Buffer.BlockCopy(body,end+room,o,end+room+grow,body.Length-end-room);
        a.Count+=(uint)(rows.Length/size); W(o,(int)a.Off-4,a.Count);
        for(int i=0;i<arr.Count;i++){var z=arr[i];if(i==index)z.Count=a.Count;else if(z.Off>a.Off)z.Off+=(uint)grow;arr[i]=z;} body=o;
    }
    uint NewArray(uint type,byte[] data,int size){ // behind everything else
        int end=0; foreach(var z in arr)end=Math.Max(end,(int)z.Off+(int)z.Count*(z.Type==type?size:KnownSize(z)));
        int at=end; var o=new List<byte>(body.Take(at)); o.AddRange(L((uint)(data.Length/size))); o.AddRange(data); while(o.Count%16!=0)o.Add(0);
        arr.Add(new Arr{Off=(uint)at+4,Count=(uint)(data.Length/size),Type=type}); body=o.ToArray(); return (uint)arr.Count-1;
    }
    readonly Dictionary<uint,int> sizes=new Dictionary<uint,int>();
    int KnownSize(Arr z){int s;if(z.Count==0)return 0;Bin.Need(sizes.TryGetValue(z.Type,out s)||z.Off<LastOff(),"unknown element size for array type "+z.Type);return sizes.TryGetValue(z.Type,out s)?s:0;}
    uint LastOff(){uint m=0;foreach(var z in arr)m=Math.Max(m,z.Off);return m;}
    public void Apply(EbxEntry e){foreach(var op in e.Ops){var v=op[1];
        if(op[0]=="refs"){var p=v.Split(',');int ix=int.Parse(p[0]);var rows=new List<byte>();
            for(int i=2;i<p.Length;i++){var im=Bin.Hex(p[i]);Bin.Need(im.Length==32&&have.Add(Convert.ToBase64String(im)),"weapon listed twice: "+e.Name);rows.AddRange(L(0x80000000u+(uint)imports.Count));imports.Add(im);}
            Bin.Need(arr[ix].Count>=uint.Parse(p[1]),"table differs from the stock game: "+e.Name);Insert(ix,rows.ToArray(),4);}
        else if(op[0]=="row"){var p=v.Split(',');int ix=int.Parse(p[0]),size=int.Parse(p[1]);var row=Bin.Hex(p[2]);Bin.Need(row.Length==size,"row size");Texts(row,p.Skip(3));Insert(ix,row,size);}
        else{ var half=v.Split(';');var p=half[0].Split(',');int ix=int.Parse(p[0]),cls=int.Parse(p[1]),bas=int.Parse(p[2]),size=int.Parse(p[3]);var row=Bin.Hex(p[4]);Bin.Need(row.Length==size,"item size");Texts(row,p.Skip(5));
            foreach(var s in half.Skip(1)){var q=s.Split('/');sizes[uint.Parse(q[1])]=int.Parse(q[2]);}
            foreach(var s in half.Skip(1)){var q=s.Split('/');W(row,int.Parse(q[0]),NewArray(uint.Parse(q[1]),Bin.Hex(q[3]),int.Parse(q[2])));}
            int cnt=R2(des,instAt+4*cls+2),id=1;for(int i=0;i<instCount;i++)id+=i<instCount?R2(des,instAt+4*i+2):0; Bin.Need(cls==instCount-1,"object class must be last");
            int used=bas+cnt*size; Bin.Need(obj.Count>=used&&obj.Skip(used).All(b=>b==0),"object padding"); obj.RemoveRange(used,obj.Count-used); obj.AddRange(row); while(obj.Count%16!=0)obj.Add(0);
            Buffer.BlockCopy(BitConverter.GetBytes((ushort)(cnt+1)),0,des,instAt+4*cls+2,2); Insert(ix,L((uint)id),4);}
    }}
    void Texts(byte[] row,IEnumerable<string> t){foreach(var s in t){int i=s.IndexOf(':');W(row,int.Parse(s.Substring(0,i)),Str(s.Substring(i+1)));}}
    public byte[] Save(){
        while(str.Count%16!=0)str.Add(0); var h=new List<byte>(head); foreach(var i in imports)h.AddRange(i); h.AddRange(des); foreach(var z in arr){h.AddRange(L(z.Off));h.AddRange(L(z.Count));h.AddRange(L(z.Type));} while(h.Count%16!=0)h.Add(0);
        var bo=body.ToList(); while(bo.Count%16!=0)bo.Add(0); var o=h.ToArray(); W(o,4,(uint)o.Length);W(o,8,(uint)(str.Count+obj.Count+bo.Count));W(o,12,(uint)imports.Count);W(o,28,(uint)str.Count);W(o,32,(uint)arr.Count);W(o,36,(uint)obj.Count);
        return o.Concat(str).Concat(obj).Concat(bo).ToArray();
    }
    public static byte[] Merge(byte[] stock,IEnumerable<EbxEntry> entries){var t=new EbxTable(stock);foreach(var e in entries)t.Apply(e);return t.Save();}
}
}
