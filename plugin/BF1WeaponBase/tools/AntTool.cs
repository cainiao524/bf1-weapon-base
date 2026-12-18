using System;using System.Collections.Generic;using System.IO;using System.Linq;using WeaponLink;
static class AntTool{static int Main(string[] a){try{ // in out frontend(0/1) registration...
 var rep=new List<AntBank.Report>();var o=AntBank.Merge(File.ReadAllBytes(a[0]),a.Skip(3).Select(x=>AntEntry.Parse(File.ReadAllBytes(x))).OrderBy(x=>x.Name,StringComparer.Ordinal).ToList(),a[2]=="1",rep);File.WriteAllBytes(a[1],o);
 foreach(var r in rep)Console.WriteLine(r.Weapon+"\t"+r.Column+"\t"+r.Cells+"\t"+r.Clones+"\t"+r.Clips+"\t"+string.Join("|",r.Unused)+"\t"+string.Join("|",r.Notes.Distinct()));return 0;}catch(Exception e){Console.Error.WriteLine(e);return 1;}}}
