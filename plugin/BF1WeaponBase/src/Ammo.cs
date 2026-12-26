using System;
using System.Collections.Generic;
using System.Linq;

namespace WeaponLink {
public static partial class AntBank {
    static readonly string[] Hosts={"Soldier_1P_Layer","Vehicle_Passenger_1P_Layer","1P_SwimIdleLayer","1P_MasterUndeployLayer","1P_ParachuteLayer"};
    static readonly string[] Vectors={"ControllerAssets","EnabledValueAssets","BlendMaskControllers","SignalAssets",
        "UpdateModes","UpdateRates","BlendModes","BranchInModes","LodDistancesNear","LodDistancesFar"};

    // Each layer vector already has a relocation slot, including vectors of null GUIDs.
    static byte[] AddLayer(byte[] r,Schema s,uint ctrl,uint gate,uint mask){
        uint[] values={ctrl,gate,mask,0,2,0,0,0,0,0};
        var offsets=Vectors.Select(k=>s.Find(r,k)).ToArray();
        Need(offsets.All(f=>f>=48)&&offsets.Distinct().Count()==10,"ammo: missing layer fields");
        uint n=U(r,offsets[0]);
        Need(n>0&&offsets.All(f=>U(r,f)==n),"ammo: unequal layer vectors on "+s.Name(r));
        for(int j=0;j<offsets.Length;j++)r=AppendVector(r,offsets[j],j<4?16:4,values[j]);
        return r;
    }

    // The stock two-pose BlendArray contains an array of *pointers* to embedded
    // BlendArrayItems, with a nested controller base between the pointers and the items.
    static byte[] PoseArray(byte[] src,uint id,List<uint> clips){
        int n=clips.Count, table=Ptr(src,72),parent=Ptr(src,80),item=Ptr(src,table),rel=(int)U(src,12);
        Need(U(src,36)==0x9dc42886&&U(src,64)==2&&U(src,68)==2&&U(src,104)==2&&U(src,108)==0&&
            table==136&&parent==table+16&&item==parent+88&&U(src,item+20)==0x34d356cb&&
            Ptr(src,table+8)==item+72&&rel==item+144&&U(src,rel)==5&&
            Enumerable.Range(0,5).Select(j=>U(src,rel+4+j*4)).SequenceEqual(new uint[]{40,56,64,120,128}),
            "ammo: unsupported BlendArray layout");
        int b=table+8*n,start=b+88,end=start+72*n;
        byte[] r=new byte[end+4*(4+n)];
        Buffer.BlockCopy(src,0,r,0,table);
        Buffer.BlockCopy(src,parent,r,b,88);
        P(r,8,(uint)r.Length);P(r,12,(uint)end);P(r,64,(uint)n);P(r,68,(uint)n);
        P(r,84,(uint)b-16);P(r,88,id);P(r,104,(uint)n);PF(r,112,0);PF(r,116,n-1);
        P(r,end,(uint)n+3);Buffer.BlockCopy(src,rel+4,r,end+4,12);
        for(int j=0;j<n;j++){
            int at=start+72*j;
            P(r,table+8*j+4,(uint)at-16);
            P(r,end+16+4*j,(uint)(table+8*j-16));
            Buffer.BlockCopy(src,item,r,at,72);
            P(r,at+32,clips[j]);PF(r,at+64,j);PF(r,at+68,1);
        }
        return r;
    }

    static byte[] PoseMask(Schema s,byte[] mask,byte[] layout,string[] bones){
        int f=s.Find(layout,"Slots"),g=s.Find(mask,"Values");
        Need(s.Name(layout)=="WeaponParts"&&f>=48&&g>=48&&U(layout,f)==68&&U(mask,g)==68,"ammo: WeaponParts layout");
        var selected=new HashSet<string>(bones.SelectMany(x=>new[]{x+".q",x+".t"}),StringComparer.Ordinal);
        for(int j=0;j<68;j++){
            string slot=Text(layout,Ptr(layout,f+8)+24*j);
            PF(mask,Ptr(mask,g+8)+4*j,selected.Remove(slot)?1:0);
        }
        Need(selected.Count==0,"ammo.bones: unknown WeaponParts channels "+string.Join(", ",selected));
        return mask;
    }

    static void ValidatePose(byte[] r,string label,bool raw){
        uint ty=U(r,36);
        Need(ty==0xe614683a||(!raw&&ty==0x13fc15f6),label+" needs a RAW pose or FRAM with RAW alt");
        int desc=Ptr(r,ClipId[ty]-8);
        Need(desc>=48&&desc+104==U(r,12)&&desc+104<=r.Length&&r[desc+100]==0&&r[desc+101]==0&&
            new Bin.KeyEq().Equals(Key(r,desc+72),Bin.Hex("e15d1c33478a5cf00000000000000000")),
            label+" needs a single-frame 1P pose (channel list e15d1c33...)");
        if(ty==0xe614683a){
            Need(U(r,48)==1&&U(r,64)==160&&U(r,80)==160&&U(r,96)==640&&U(r,168)==1&&
                U(r,172)==62&&U(r,176)==0x00620000,label+" requires 98 rotations and 62 translations (dense RAW)");
        }else Need(U(r,48)==640&&U(r,108)==62&&U(r,112)==98,label+" requires 98 rotations and 62 translations (FRAM)");
    }

    static int AddAmmo(IList<AntEntry> weapons,int columns,uint state,Schema s,Func<uint,byte[]> rec,
        Func<uint,uint> type,uint end,Dictionary<byte[],uint> keys,List<byte[]> added,
        SortedDictionary<uint,byte[]> edits,List<Report> reports){
        var need=new Dictionary<string,string>{
            {"FlameThrower","EnumBoolAsset"},{"Game.Weapon.NumberOfBulletsLeft","FloatAsset"},
            {"1P_TPose_Sneak_BlendArray","SignalBlendArrayControllerAsset"},
            {"1P_Chauchat_BulletPhase_BlendMask","BlendMaskListAsset"},{"MosinNagantM891_IdlePose","ClipControllerAsset"}};
        // Ridge has no passenger stack. Discover the actual stock routes in each schema.
        need.Add("1P_Generic_BulletPhase_Chooser","IndexChooserControllerAsset");
        need.Add("1P_Generic_BulletPhase_BlendMask_Chooser","BlendMaskChooserControllerAsset");
        var stackIds=new List<uint>();
        var nodes=new Dictionary<string,uint>();
        var kinds=new HashSet<string>(need.Values);
        for(uint i=F;i<end;i++){
            string kind=s.TypeName(type(i));
            if(kind=="LodLayersControllerAsset")stackIds.Add(i);
            if(!kinds.Contains(kind))continue;
            string name=s.Name(rec(i)),expected;
            if(!need.TryGetValue(name,out expected)||kind!=expected)continue;
            Need(!nodes.ContainsKey(name),"ammo: ambiguous "+name);nodes.Add(name,i);
        }
        Need(need.Count==nodes.Count,"ammo: missing "+string.Join(", ",need.Keys.Except(nodes.Keys)));
        Func<byte[],uint> emit=r=>{uint id=end+(uint)added.Count;int f=s.Find(r,"__guid");
            Need(f>=48,"ammo: missing node id");P(r,f,id);added.Add(r);return id;};
        var targets=new List<uint>();
        foreach(uint i in stackIds){
            var stack=rec(i);var kids=s.Refs(stack,"ControllerAssets");
            int slot=Array.IndexOf(kids,nodes["1P_Generic_BulletPhase_Chooser"]);
            bool expected=Hosts.Contains(s.Name(stack));
            Need(expected==(slot>=0),"ammo: unrecognized BulletPhase routing on "+s.Name(stack));
            if(!expected)continue;
            Need(Array.LastIndexOf(kids,kids[slot])==slot&&
                s.Refs(stack,"BlendMaskControllers")[slot]==nodes["1P_Generic_BulletPhase_BlendMask_Chooser"]&&
                s.Name(rec(s.Refs(stack,"EnabledValueAssets")[slot]))=="1P_Wep_isUsingBulletPhase",
                "ammo: unexpected stock BulletPhase row on "+s.Name(stack));
            targets.Add(i);
        }
        var names=targets.Select(i=>s.Name(rec(i))).ToList();
        Need(names.Distinct().Count()==names.Count&&Hosts.Where(h=>h!="Vehicle_Passenger_1P_Layer").All(names.Contains),
            "ammo: missing or duplicate 1P stack");
        int links=0;
        for(int w=0;w<weapons.Count;w++){
            var entry=weapons[w];if(entry.Ammo.Count==0)continue;
            uint col=(uint)(columns+w);
            byte[] gate=rec(nodes["FlameThrower"]);
            Need(s.Ref(gate,"Source")==state,"ammo: unexpected gate source");
            Name(gate,48,"Ammo"+col);P(gate,s.Find(gate,"Value"),col);
            uint enabled=emit(gate);
            var list=rec(nodes["1P_Chauchat_BulletPhase_BlendMask"]);
            var mask=rec(s.Refs(list,"MaskKeys").Single());
            uint layout=s.Ref(mask,"DofSetKey");
            Need(s.TypeName(type(layout))=="LayoutAsset"&&s.Name(rec(s.Ref(list,"DofSetListKey")))=="1P_Upperbody_DOF"&&
                Enumerable.Range(0,12).All(j=>U(list,Ptr(list,56)+4*j)==0)&&U(list,48)==12&&U(list,80)==12,"ammo: mask defaults");
            uint weight=emit(PoseMask(s,mask,rec(layout),entry.AmmoBones));
            P(list,Ptr(list,s.Find(list,"MaskKeys")+8),weight);
            Name(list,96,"AmmoMask"+col);uint masked=emit(list);
            var file=entry.Records().ToDictionary(r=>Key(r,ClipId[U(r,36)]),new Bin.KeyEq());
            var poses=new List<uint>();
            foreach(var pair in entry.Ammo){
                string label=pair.Value,where=entry.Name+"/ammo."+pair.Key+" "+label;
                byte[] r;
                Need(file.TryGetValue(entry.Clips[label].Key,out r),where+" missing clip record");
                ValidatePose(r,where,false);
                if(U(r,36)!=0xe614683a){
                    byte[] key,alt=null;
                    Need(entry.Alt.TryGetValue(label,out key)&&key.Length==16&&file.TryGetValue(key,out alt),where+" missing RAW alt."+label);
                    ValidatePose(alt,where+" alt",true);
                    if(!s.Has(U(r,36)))r=alt;
                }
                Need(s.Has(U(r,36)),where+" unsupported codec");
                uint data=end+(uint)added.Count;
                added.Add(Embed(r,data,entry.Name+"/ammo/"+pair.Key+"/"+label,keys));
                var player=rec(nodes["MosinNagantM891_IdlePose"]);
                Need(U(player,48)==1&&Fl(player,120)==1&&s.Ref(player,"Target")==s.Ref(list,"DofSetListKey")
                    &&s.Ref(player,"TagCollectionSet")==0&&player[141]==0,"ammo: static clip layout");
                P(player,Ptr(player,56),data);Name(player,64,"Ammo"+col+"_"+pair.Key);poses.Add(emit(player));
            }
            var ctrl=rec(nodes["1P_TPose_Sneak_BlendArray"]);
            Need(s.Ref(ctrl,"MasterController")==0&&s.Ref(ctrl,"TagCollectionSet")==0,"ammo: linked master controller");
            var arr=rec(s.Ref(ctrl,"BlendArray"));
            uint arrayId=end+(uint)added.Count;
            added.Add(PoseArray(arr,arrayId,poses));
            P(ctrl,s.Find(ctrl,"BlendArray"),arrayId);P(ctrl,s.Find(ctrl,"BlendSignal"),nodes["Game.Weapon.NumberOfBulletsLeft"]);
            foreach(var key in new[]{"ClampMax","PositiveDamping","NegativeDamping"})PF(ctrl,s.Find(ctrl,key),poses.Count-1);
            PF(ctrl,s.Find(ctrl,"ClampMin"),0);Name(ctrl,48,"AmmoCount"+col);
            uint driver=emit(ctrl);
            foreach(uint host in targets){
                byte[] r;if(!edits.TryGetValue(host,out r))r=rec(host);
                edits[host]=AddLayer(r,s,driver,enabled,masked);links+=3;
            }
            if(reports!=null){
                var rep=reports.Single(x=>x.Column==col);rep.Clips+=poses.Count;rep.Clones+=poses.Count+5;
                rep.Notes.Add("ammo: "+poses.Count+" poses, "+targets.Count+" layers");
            }
        }
        return links;
    }
}
}
