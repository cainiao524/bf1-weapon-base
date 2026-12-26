using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Threading.Tasks;
using Frosty.Core;
using Frosty.Core.Attributes;
using Frosty.Core.IO;
using Frosty.Core.Mod;
using FrostySdk;
using FrostySdk.Managers;

[assembly: System.Reflection.AssemblyTitle("bf1 weapon base")]
[assembly: System.Reflection.AssemblyProduct("bf1 weapon base")]
[assembly: System.Reflection.AssemblyCompany("cainiao524")]
[assembly: System.Reflection.AssemblyVersion("0.3.0.3")]
[assembly: System.Reflection.AssemblyFileVersion("0.3.0.3")]
[assembly: System.Reflection.AssemblyInformationalVersion("0.3-lab3")]
[assembly: PluginDisplayName("bf1 weapon base")]
[assembly: PluginAuthor("cainiao524")]
[assembly: PluginVersion("0.3-lab3")]
[assembly: RegisterCustomHandler(CustomHandlerType.Res, typeof(WeaponLink.AntHandler), (ResourceType)0x51A3C853, "")]
[assembly: RegisterCustomHandler(CustomHandlerType.Ebx, typeof(WeaponLink.TableHandler), ResourceType.Invalid, "InventoryData")]
[assembly: RegisterCustomHandler(CustomHandlerType.Ebx, typeof(WeaponLink.TextHandler), ResourceType.Invalid, "UIItemDescriptionAsset")]

namespace WeaponLink {
static class Out {
    /// zlib in 64 KB blocks, the same container the game and Frosty already read. Parallel, because a level bank is ~150 MB.
    public static byte[] Pack(byte[] d){
        int n=(d.Length+65535)/65536; var parts=new byte[n][];
        Parallel.For(0,n,new ParallelOptions{MaxDegreeOfParallelism=Math.Max(1,Environment.ProcessorCount-1)},i=>{
            int at=i*65536,len=Math.Min(65536,d.Length-at); byte[] body; int kind=2;
            using(var m=new MemoryStream()){m.WriteByte(0x78);m.WriteByte(0x9C);using(var z=new DeflateStream(m,CompressionLevel.Optimal,true))z.Write(d,at,len);
                uint a=1,b=0;for(int k=0;k<len;k++){a=(a+d[at+k])%65521;b=(b+a)%65521;}m.WriteByte((byte)(b>>8));m.WriteByte((byte)b);m.WriteByte((byte)(a>>8));m.WriteByte((byte)a);body=m.ToArray();}
            if(body.Length>=len){body=new byte[len];Buffer.BlockCopy(d,at,body,0,len);kind=0;}
            var o=new byte[8+body.Length];Bin.P(o,0,(uint)len);o[4]=(byte)kind;o[5]=(byte)(0x70|body.Length>>16);o[6]=(byte)(body.Length>>8);o[7]=(byte)body.Length;Buffer.BlockCopy(body,0,o,8,body.Length);parts[i]=o;});
        var r=new byte[parts.Sum(x=>(long)x.Length)]; int p=0; foreach(var x in parts){Buffer.BlockCopy(x,0,r,p,x.Length);p+=x.Length;} return r;
    }
    public static byte[] Read(Stream s){using(s)using(var m=new MemoryStream()){s.CopyTo(m);return m.ToArray();}}
    public static void Finish(AssetEntry e,byte[] raw,out byte[] packed){packed=Pack(raw);e.Sha1=Utils.GenerateSha1(packed);e.Size=packed.Length;e.OriginalSize=raw.Length;}
    public static void Log(string s){if(App.Logger!=null)App.Logger.Log("{0}","[bf1 weapon base] "+s);}
}
public sealed class AntHandler:ICustomActionHandler {
    static readonly object Gate=new object(); // Frosty calls this for many levels at once; each needs several copies of a ~150 MB bank
    public HandlerUsage Usage{get{return HandlerUsage.Merge;}}
    public void SaveToMod(FrostyModWriter w,AssetEntry e){throw new NotSupportedException("Use the bf1 weapon base registration tool to build packages");}
    public IEnumerable<string> GetResourceActions(string name,byte[] data){return new[]{name+";Ant;Merge"};}
    public object Load(object existing,byte[] d){var l=(List<AntEntry>)existing??new List<AntEntry>();l.Add(AntEntry.Parse(d));return l;}
    public void Modify(AssetEntry e,AssetManager am,RuntimeResources rt,object data,out byte[] outData){
        lock(Gate){
        var w=((List<AntEntry>)data).OrderBy(x=>x.Name,StringComparer.Ordinal).ToList(); var stock=am.GetResEntry(e.Name); Bin.Need(stock!=null,"level animation bank not found: "+e.Name);
        var rep=new List<AntBank.Report>(); var raw=AntBank.Merge(Out.Read(am.GetRes(stock)),w,e.Name.EndsWith("/frontend_win32_antstate",StringComparison.OrdinalIgnoreCase),rep);
        Out.Finish(e,raw,out outData); foreach(var r in rep)foreach(var u in r.Unused)Out.Log("warning: "+r.Weapon+" has clip "+u+" that its template does not use");
        Out.Log(e.Name.Split('/').Last()+": "+w.Count+" weapon(s)"); raw=null;
        System.Runtime.GCSettings.LargeObjectHeapCompactionMode=System.Runtime.GCLargeObjectHeapCompactionMode.CompactOnce; GC.Collect();}
    }
}
public sealed class TableHandler:ICustomActionHandler {
    public HandlerUsage Usage{get{return HandlerUsage.Merge;}}
    public void SaveToMod(FrostyModWriter w,AssetEntry e){throw new NotSupportedException("Use the bf1 weapon base registration tool to build packages");}
    public IEnumerable<string> GetResourceActions(string name,byte[] data){return new[]{name+";Ebx;Merge"};}
    public object Load(object existing,byte[] d){var l=(List<EbxEntry>)existing??new List<EbxEntry>();l.Add(EbxEntry.Parse(d));return l;}
    public void Modify(AssetEntry e,AssetManager am,RuntimeResources rt,object data,out byte[] outData){
        var stock=am.GetEbxEntry(e.Name); Bin.Need(stock!=null,"table not found: "+e.Name);
        Out.Finish(e,EbxTable.Merge(Out.Read(am.GetEbxStream(stock)),((List<EbxEntry>)data).OrderBy(x=>x.Name,StringComparer.Ordinal)),out outData);
    }
}
/// Same data as Frosty's own localization handler, one language at a time. Frosty runs handlers in parallel, but the list
/// that handler adds its new text chunks to is not thread safe, so 13 languages at once can fail at random.
public sealed class TextHandler:ICustomActionHandler {
    const uint Localization=3738170132; static readonly object Gate=new object(); readonly ICustomActionHandler inner;
    public TextHandler(){inner=App.PluginManager.GetCustomHandler(Localization);Bin.Need(inner!=null,"FsLocalizationPlugin.dll is missing from Frosty's Plugins folder");}
    public HandlerUsage Usage{get{return HandlerUsage.Merge;}}
    public void SaveToMod(FrostyModWriter w,AssetEntry e){throw new NotSupportedException("Use the bf1 weapon base registration tool to build packages");}
    public IEnumerable<string> GetResourceActions(string name,byte[] data){return inner.GetResourceActions(name,data);}
    public object Load(object existing,byte[] d){return inner.Load(existing,d);}
    public void Modify(AssetEntry e,AssetManager am,RuntimeResources rt,object data,out byte[] outData){lock(Gate)inner.Modify(e,am,rt,data,out outData);}
}
}
