# 用 bf1 weapon base 新增武器

适用于**新增**一把枪而不占用原版槽位。前置插件 bf1 weapon base 的源码、安装方法和登记格式见仓库的 [plugin/BF1WeaponBase](https://github.com/cainiao524/bf1-weapon-base/blob/main/plugin/BF1WeaponBase/README.md)。下列数字来自 BF1 离线数据版本 1386013。标「实测」的项目有用户进游戏的反馈，其余为原版资料比对或隔离合并的结果。

## 何时选这条路线

| 需求 | 建议 |
| --- | --- |
| 替换一个原版变体，不想装外挂 | 用 [独立动画包](animation.md) 的旧路线 |
| 新增武器，且要和其他武器包共存 | 用前置外挂，一把枪一个包 |
| 已有整份地图动画库的大包 | 两者不能同时启用 |

## 核对前置版本

新武器用 0.3-lab3，它兼容旧武器包。读实际启动的管理器下的 `Plugins/BF1WeaponBase.dll`，再读隔离合并用的副本，两者可能不同。旧的本机测试构建也显示 `0.1beta`，要按哈希识别。

| 构建 | 文件字节数 | SHA-256 |
| --- | ---: | --- |
| 0.3-lab3，支持余弹姿势 | 89,600 | `8ab0e1791b809b566478ca8bbd1cfa1c481bf3d0902ad6e8ea9f68bdc3db0d8b` |
| [公开版 0.2beta](https://github.com/cainiao524/bf1-weapon-base/releases/tag/0.2beta) | 76,800 | `5f7e40930ee480f4d7e9db8248e19824980a6239b9239b5f4f86fbf45add20c7` |
| 测试构建 0.3-lab1，支持短刀排除条件 | 76,800 | `675070ad3a04fef9bce419fca3bcb202acfafa6a14c3354af8e6e7cec5d5f588` |
| 原公开版 0.2 | 72,704 | `1f5ecc7bb025c74d332a04d79e255fec753772f4cf878b8203de0dbc85aec9b4` |
| [公开版 0.1beta](https://github.com/cainiao524/bf1-weapon-base/releases/tag/0.1beta) | 43,520 | `3e9562d0b1f1ae780e0f50634ef2894006c599ad6cb3eaa4136a8f48a4e2d263` |
| 旧的本机测试构建 | 68,608 | `2fe7ac36840b12f6febb18e17ccdb7895139b789cf06a4ec568459bfdf37180e` |

在本技能目录下，`$dll` 指实际文件，`$pack` 指成品 fbmod。只读检查无需加载 DLL。

```powershell
python -B -X utf8 .\scripts\weapon_job.py plugin $dll
python -B -X utf8 .\scripts\weapon_job.py inspect --plugin $dll $pack
```

0.1beta 已支持片段、时间标记、循环、指定控制器和地图备用记录等常用登记。0.2 增加下列动作选择写法，完整语法见[登记格式](https://github.com/cainiao524/bf1-weapon-base/blob/main/plugin/BF1WeaponBase/REGISTRATION.md)。

| 扩展写法 | 实际用途 | 要核对的限制 |
| --- | --- | --- |
| `copy.<新名>=<模板片段>` | 克隆独立播放器，可另设片段、时长和时间标记。可用 `武器/片段` 指向其他原版武器。 | 选择只有一个片段的播放器，并登记同名 `clip.<新名>`。 |
| `rounds=4:A,3:B,2:C,1:D,0:E` | 以枪内剩余发数选择换弹动作。`low:片段` 可另接备弹不足一整匣的情况。 | 字母仅示意。含 0，覆盖实际可能余量。适合小容量武器，先核对表格上限。 |
| `pick.<选择器>/<片段>` | 按剩弹、末发、模式、开镜、姿态、奔跑、架设等状态选择换弹、拉栓等动作。 | 依赖实际模板信号。逗号表示同时满足，竖线表示任选其一。检查冲突、遗漏、特殊弹分支及组合总数。 |
| `ammo.bones=`、`ammo.0=` 至 `ammo.N=` | 按枪内剩余发数，让指定的武器骨头一直保持某个姿势，例如枪上的弹药屏幕、可见的余弹。 | 需 0.3-lab3。从 0 连续写到满弹，每个值对应一个 1 刻的片段。第一人称图层，前端不处理。 |
| `stage.<片段>` | 设置换弹中断后的分段续接点。 | 模板要有对应数量的阶段标记，时间递增。另核对音效、弹量结算和部件显隐。 |

**交付判断**　除 `ammo.` 外，上述扩展和格式 5 可用 0.2 或更新。`exempt=Knife` 需要 0.2beta 或更新，`ammo.` 需要 0.3-lab3。只用常用登记时，仍应以同一组包分别合并并回读目标动作。未知哈希应按实际源码和合并结果判断。前置本身不附带武器、瞄具、贴图或新录音，也不会自动修复某把枪的声音时间点。

RABBIT-31 0.2.9 的普通与快手均未用这些扩展。在相同五包顺序下，两份前置的该枪 514 项私有资源与 33 个动画库回读结果相同。此结论限该版本及该次组合，不能代替实机听感或证明其他包兼容。

## 动画

- **先列本枪的动作表。** 依照[默认动作](../SKILL.md#新增武器的默认动作)，把持枪、切换、移动、瞄准、开火和装填逐项对应到控制器、选中的片段和时间标记。`template`、`class` 和 `use.` 决定结构与分支，仍需给每个目标状态登记并验证本枪的动作。
- **片段要放进地图动画库。** 新增入口搭配武器自己的独立流，实测会让骨架炸开。改为地图库内的记录后恢复正常。武器自己的流换成 72 字节空流。
- 四张特殊图的单条记录缓冲为 185,160 字节，其余图为 623,600 或更大。需要的值为 (最大记录 + 128) × 10 ÷ 9。`MP_Giant` 缺少 FRAM、DCT 格式，`MP_Alps`、`MP_Blitz`、`MP_London` 还缺 CURV，RAW 四图都支持。
- **叠加层的算法**：旋转为「底姿势 × 差量」，位置直接相加。用原版前握把片段验证，手部误差 0.9 mm、0 度，反过来相乘会偏 168 度。
- `LoopStartTime` 无法跳过拼在循环前的起跑段，实测会从头重播。将起跑放在 `Rifle_RunToSprint` 叠加层，奔跑格位只放循环。按武器的实际步伐和混合时长调整[起跑与持续奔跑](animation.md#起跑与持续奔跑)。
- 浅水奔跑会进入 `1P_SprintInWaterLayer`，其中第 2 格把双臂抬高。JAK-12 的自订跑姿叠加后曾露出手臂断面。复现时可为该枪设置 `mute.1P_SprintInWaterLayer/2=1`，另查普通奔跑和其他武器。
- 原版开火片段会转动 `Wep_Mag_Ammo`。若这根骨头另作他用，要清掉该通道。
- 骨架的绑定位置相对父骨。`Wep_Mag_Ammo` 挂在 `Wep_Mag` 下，直接当成绝对位置会让零件悬空（实测）。

## 菜单与配装

- `UIWeaponDescription.IsDeepCustomizable` 决定武器旁是否显示编辑按钮。新增条目若为 0，玩家无法编辑。
- 击杀画面的图片和名称来自武器外观。沿用模板的自订清单时，Bot 会随机装上原版枪的外观，画面就显示原版枪（实测）。只保留默认外观。
- 先确认是否需要额外膛内一发。该模板的 30+1 使用 `MagazineCapacity=31`。要求空仓和战术换弹均为 30 时，同时检查 `ClosedBolt`、各供弹分支、解锁和 UI，见 [JAK-12 弹鼓](ak50-jak12.md#弹鼓与冲刺)。

## 声音

第一人称听感通过后，另测其他士兵开火。[第三人称枪声](third-person-audio.md)说明远端入口、近距定位、连发释放和距离过渡。0.4.6 的确认只作为 JAK-12 第一人称参考。

- `Weapon_SourcePatch_SMG_LMG_OpenBolt` 以「配置中的 `ROF` ÷ 500」为速度播放开火声。每发的节奏由 `ShotFired` 事件触发，不看这个值。射速 300 时声音会变成 0.6 倍速。
- COD 的一发由同一入口串联的多组声音叠成。只取第一组会丢失高频爆音、低频和机械声。安装档案中没有找到各组的音量。
- 原版换弹声峰值约为 1.0，最响的 50 毫秒约为 0.28。峰值只有 0.47 时，用户反馈明显偏小，提高后恢复正常（实测）。
- 自带的声音数据块都要列入 `chunks`，否则音乐和语音会消失，见[声音未登记](assets.md#装武器包后音乐和语音消失)。
- 立体声数据要同步把 `SoundWaveAsset.ChannelCount` 写成 2。换弹声这样做正常（实测）。
- 以下组合实测**没有开火声**：`ROF` 设 500、噪音层设 0、主声与近场低频改为双声道。三项同时更改，尚未分离原因。排查时一次只改一项。

### JAK-12 0.4.6 的开火声做法（用户实测确认，2026-12-18）

0.4.0–0.4.1 有声但低沉、像慢放，0.4.2–0.4.3 出现截断，录音中仍能明显听到原版共用噪音层。0.4.6 由用户确认「音效现在完美了」，以下作为同类全自动武器的参照。数字只适用于射速 300 的 JAK-12。

- **专用声音图。** 复制一份声音图给这把枪，开火事件改接专用图。不要直接改原版共用的 `Weapon_SourcePatch_SMG_LMG_OpenBolt` 或 `Noise_C_12`，保留引擎的起音、逐发推进、释放事件和距离、环境分支。
- **原音高。** 专用播放器的 `Pitch` 固定为 1，样本不预先加速。`ROF` 配置值不等于实际射速，别用它调音高。
- **首发、循环、收尾分开。** 每组 12 段：首发 1 段，循环 10 段，各长一发间隔（200 ms，即 9,600 帧 @ 48 kHz），收尾 1 段。循环段预先叠入前几发尚未衰减完的尾音，交界做 4 ms 过渡。松开扳机时接收尾。只用整段录音会让连射在下一发前提早衰减。
- **立体声要改全路由。** `ChannelCount=2` 之外，专用图中每个外挂输出的声道数和每条读取路径的起始声道都要同步改。只改音档时，0.4.5 录到右声道周期性杂音和偶发停顿，0.4.6 改全后消失。
- 外挂目前不生成声音图，专用开火声仍需在武器包内手工建立。

从成品包解码做等响度对照，再在相同场景录制单发与连发。离线模拟不能代替实际混音，也不能用它确定 COD 原始各层音量。

## 分划和拉柄的离线检查

- 瞄准镜的普通模型要有镜片。放大时让目镜边框与分划各自只渲染一次。切换分划时，核对 `ID_P_CAT_OPTIC`、解锁标识、第一人称分包、`Used1pZoom`、材质和网格之间的引用。分别测试每种分划和每档倍率，确认没有叠影。检查近距离刻线时也要看该武器的景深设置。
- 对比 `AnimatedFireType`、动画类型和选择器。完整开火动作应分别核对腰射、架枪与开镜入口，避免叠加自动武器的零件动作。检查下一发允许触发时是否已回位。
- 换弹时若拉柄按关键帧看似静止，却在播放时跳动，应对每两帧间取样并计算相对枪身的位姿。用换手弹匣的子骨骼驱动拉柄会引入插值偏差。可改绑到枪身的独立子骨骼，同步修改各区段骨骼表、顶点绑定和动作通道。常规与空仓换弹要分开复核。

## AK-50 的 K 弹与逐发装填

以 AK-50 0.3.2 至 0.3.6 为例。先确认实际部署的版本、模组顺序和文件散列。录像里同一个 `1/4` 只能说明 HUD 当时显示一发在膛、四发备用。要判断问题在哪一层，还要看手、弹匣、声音、备弹数和角色投影。

| 现象 | 先查哪里 |
| --- | --- |
| 能扣弹、补弹，手上仍在换整匣 | [K 弹修饰器和实际选中的第一人称片段](#解锁和动画选路) |
| 只卸一次匣，却拉栓、送弹两三次 | [切入片段是否内含完整装填，跑步出口是否提前](#拆开切换和装填) |
| 起跑结束后枪停一下才开始晃 | [起跑叠加和步伐的交接](animation.md#起跑与持续奔跑) |
| 普通弹换匣有声，K 弹拉栓、送弹无声 | [播放节点实际输出的计时曲线](assets.md#换弹有动作却无声) |
| 弹量归零还能切进去，或打完一直留在 K 弹 | [配对返回与空槽限制](#配对返回与空槽限制) |
| 部署后没有图标、镜内缺分划或子弹贴错图 | [分别检查三个显示通道](#三项显示检查) |
| 普通弹正常，一切到 K 弹影子就扭曲，装好后仍持续 | [第三人称附件选择器](#第三人称影子扭曲) |

### 解锁和动画选路

1. 沿主解锁的 `UnlockUserData` 找到 `SoldierWeaponMultiUnlock`。在本枪的 `basepackage` 组合里，`First` 指向配件包，`Second` 指向原版 `U_KBullet`，`Result` 指向专用解锁 `u_a50_kb`。两种弹共用本枪的 `NonStreamedBlueprint`。用结果解锁的**实例 GUID** 匹配 `WeaponModifierData`，避免误用文件 GUID。
2. 主武器配件行的 `SharedWeaponIdHash` 与 K 弹行的 `SharedWithWeaponIdHash` 取同一个值，给每对武器分配独立的值。K 弹行核对 `WeaponFiringDataModifier`、`SharedWeaponModifier`、`WeaponSwitchToPrimaryWhenOutOfAmmoModifier` 和 `WeaponAnimTypeModifier` 四项。
3. 给 K 弹独立的射击数据。本例为 `rtSingleBullet`、一发加四发备用，启用 `AlwaysAutoReload` 和 `HoldOffReloadUntilZoomRelease`。仅在 K 弹行设置 `WeaponAnimType=4`。0.3.2 已能补弹，却仍播放换匣，说明射击数据和动画要分别追踪。
4. 由实际入口和枚举值追到地图里的选择器、播放节点、片段键和计时标记。本例 `template=BerettaM1918`、`class=mausersl1916`，`1P_SP4_A50` 最终走 `WeaponType_SniperRifle`。部分 Springfield 条件还会检查原枪的类型编号，仅借用选择器不能保证通过条件。

`M320` 和 `RGL` 是图里的附件分支名。需要按状态核对下表，尤其是名字里没有 `M320` 的分支。

| 状态 | 本例核对点 |
| --- | --- |
| 待机、瞄准、冲刺 | 同时查 `Wep_AttachmentIdlePoseNoAddonChooser`、`Wep_AttachmentIdlePoseM320Chooser`、`Wep_ZoomPoseM320Chooser` 与 `Wep_SprintPoseChooser`。普通弹有匣，K 弹无匣 |
| 切入、切回、直接取枪 | 逐项跟踪 `Wep_Attachment_M320_to_M320Chooser`、`Wep_Attachment_M320_to_MainChooser` 和两个取枪分支。从手枪直切时按目标模式显示弹匣，另测游戏的“上一把武器”记忆 |
| 射后单发 | `Wep_Attachment_M320_ReloadChooser` 借用 MartiniHenry 的计时节点，`Reload` 播放本枪的单发动作。另查 `Wep_Attachment_ReloadClip_SingleLoop_ReloadChooser` 和 Springfield 的 `KBullet_ReloadSingle`、`KBullet_ReloadSingle_NoMagCutoff` 备用路径 |

### 拆开切换和装填

**实测现象。** 0.3.4 刚部署首次切入和未开枪就切回再切入都会重复拉栓、送弹。一直按住奔跑会出现三轮，第二轮 HUD 已显示装好，第三轮没有再次卸匣。排查时分别数卸匣、拉栓、送弹和实际扣弹的次数。

**定位。** 旧切入片段已包含 `mag_out_all`、12 个过渡样本和整段 `ammo_in`，后续独立的 `Reload` 又能播放同一轮装填。先消除已确认的片段重叠，再检查游戏实际发出了几次 `Game.Weapon.Reload`。仅凭 HUD 更新时点推不出事件次数。

**0.3.5 起的分工**（每秒 30 个样本、60 刻，数值只适用于这套动作）

| 阶段 | 动作和时长 | 事件与出口 |
| --- | --- | --- |
| 普通弹切入 K 弹 | `KBullet_AltDeploy_Switch_SwitchToKBullet` 只卸匣并交接手势。54 个样本、106 刻，`AltDeployTime=53/30` 秒 | 第 36 刻卸匣声。`1P_TopNodeStateFlow` 的 Early、Extra、End 窗口统一为 104–106 刻，动作保护到 106 刻 |
| 装第一发或射后补一发 | `Reload` 负责唯一一轮拉栓、送弹、合栓。139 个样本、276 刻 | `1P_SniperHandlingStateFlow` 的 `RifleGrenade_Reload` 保护到 264 刻，三个出口均为 264–276 刻。两条备用路径的 Extra、End 为 268–276 刻 |
| 切回普通弹 | `mag_in` 接上膛，276 刻。弹匣在样本索引 51 到位后保持 | 检查普通弹有余量、空仓和切换中断三种情况，观察是否又进入普通换匣 |

切入末帧和单发首帧相同。去掉重合帧，`54 + 139 − 1 = 192` 个样本，160 个通道逐值匹配原先预期的一轮动作。装填结算约 3.63 秒，完整单发动画 4.60 秒。声音、弹量和允许退出这三个时间点要分别核对。保留射后自动补弹，避免为消除重播而删掉正常的 `Reload`。

这里的 AK-50 从**空弹匣井下方**送入一发，交接时保持原有枪身与镜头轨迹。要从抛壳窗逐发装填，请按[另一套分段方式](animation.md#抛壳窗逐发装填)处理。

### 配对返回与空槽限制

0.3.5 对照原版 Martini-Henry 普通版和瞄具版。两个层级都有 `SwitchToPrimaryWhenOutOfAmmo`，作用范围不同。只改本枪的 K 弹条目。

| 所在位置 | 读回的设置 |
| --- | --- |
| K 弹的 `WeaponSwitchToPrimaryWhenOutOfAmmoModifier` | `SwitchToCloneWhenOutOfAmmo=1`、`AllowSwitchingToWeaponOutOfAmmo=0`、`SwitchToPrimaryWhenOutOfAmmo=0` |
| K 弹解锁的 `WeaponData` | `SwitchToPrimaryWhenOutOfAmmo=1` |

实机分别验证第五发打完是否回到配对主武器、`0/0` 是否禁止重新选择及播放空装填、补给后能否再选。把手枪直切和按键返回上一把武器分开测，保留游戏原有的记忆逻辑。

### 三项显示检查

- **部署后的图标。** 在 `ui/metadata/uiweaponaccessorymetadata` 保留原版 ID，追加该 K 弹解锁的唯一标识。核对名称 `ID_P_INAME_KBULLET` 和三个指向 `UI/Textures/Persistence/Gadgets/Lineart/GadgetKBullets` 的图标字段。再看部署后的 HUD。
- **镜内分划。** 保留主武器选项的匹配键，同时检查 K 弹解锁、第一人称分包、`Used1pZoom` 与镜片材质。本例离线比对五套分划。0.3.2 用户确认镜内分划正常，同时报告部署后缺少 K 弹图标。
- **弹头和贴图。** 本例保留 `Wep_Scope1`、`Wep_Extra1` 原用途，单发模型挂到空闲的 `Wep_Extra3`。先查每层贴图的 UV 是否采到枪身零件，再用独立区域区分黄铜壳银灰尖头 K 弹与红套普通 SLAP。换枪后重新核对空闲骨骼。

### 第三人称影子扭曲

**判断范围。** 0.3.5 只有 K 弹投影异常，装填完成后仍持续。先查持续生效的持枪姿势、手部 IK 和武器组装，再查瞬时换弹。`WeaponAnimType=4` 也会选到第三人称 M320 分支。

本次组合中，私有入口 `1P_SP4_A50` 对应第 114 栏，世界模型 `3P_Rifle_FedorovAvtomat` 对应第 89 栏。后者已有姿势，前者有八处 `ReferenceIsMissingFromChooser`。由选择器和枚举名解析本次合并的实际栏号，避免把 114 或 89 写死。仅凭地面投影还无法确认运行时使用了哪一栏。

0.3.6 只在 AK-50 的私有登记中补下列八条。前五条取同一地图中与普通弹世界模型相符的定位。后三条选用 MartiniHenry 和 SpringfieldM1903 共用的中性叠加片段，避免套上榴弹换弹。有效的一刻中性片段与缺失引用要分开判断。

```text
use.3P_Wep_IK_StandPose_M320_Chooser=XP2_FedorovAutomat
use.3P_Wep_IK_CrouchPose_M320_Chooser=XP2_FedorovAutomat
use.3P_Wep_IK_PronePose_M320_Chooser=XP2_FedorovAutomat
use.3P_Wep_IK_CrawlPose_M320_Chooser=XP2_FedorovAutomat
use.3P_Wep_WeaponAssembler_M320_Chooser=XP2_FedorovAutomat
use.3P_Wep_Reload_M320_Stand_Chooser=MartiniHenry
use.3P_Wep_Reload_M320_Crouch_Chooser=MartiniHenry
use.3P_Wep_Reload_M320_Prone_Chooser=MartiniHenry
```

**离线验证。** 单包和搭配 JAK-12 0.4.7 各核对 32 张图，每图八处。在内存中仅还原这八处，整库散列逐图与 0.3.5 相同，前端未变。四张特殊图还要跟到配套子库，核对姿势通道和首两帧的根、双手目标。人物与双武器隔离合并后，33 个库与独立输出匹配，两次 SDK 读回各通过 168 项。38 段第一人称片段数据和 140 个读回资源与旧版一致。

**实机范围。** 0.3.6 收到初步改善反馈。第三人称仍可能显示弹匣，尚未制作第三人称手填单发动作。外部视角、各姿势和各地图仍需分别确认。

### 最短复测顺序

1. 刚部署站立切 K 弹，等到 `1/4` 后再等两秒。同角度对比普通弹和 K 弹的影子，再测蹲、趴、爬行及旁观视角。
2. 不开枪就切回再切入，然后按住奔跑全程不松重试。记下卸匣、拉栓、送弹次数和首次显示一发的时点。
3. 开镜射击，保持瞄准后松开。对照单发声音和备弹变化，再测补弹中断、手枪直切和切回普通弹。
4. 打完最后一发，测试空槽再选、补给、重生和换图。记录实际回到哪把武器，并复查普通弹和同包其他武器。

## 检查顺序

1. 登记：`registration.py show` 没有缺片段或缺替代片段的提示。
2. 合并 32 图与前端，确认原版记录逐字节不变，新武器的选择器没有任何分支还在等待外部片段。
3. 用全新组合做 Frosty 隔离合并并回读。隔离目录若用目录联接指向游戏，清理时先解除联接再删除。
4. 进游戏按待机、开镜、开火、换弹、奔跑十秒、涉水、切枪、重生、换图的次序测试，逐项记录。

## 近战条件与独立动作图

1. 遇到 `unknown field exempt`，分别算管理器和隔离工具内 DLL 的 SHA-256。优先给隔离工具显式指定对应版本的副本。检查登记中 `template=Knife`、`class=Knife` 与可选的 `exempt=Knife`。更换 DLL 后重新应用，再对照实际缓存。
2. 新刀逐图核对 `EntryConditionsRequiredFalse`、`ConditionsRequiredFalse` 和 `AllTransitionConditions` 里的新武器条件。同步检查 `FlattenedTransitions.FalseConditionIndices` 指向同一条目。数据版本 1386013 的示例有四处，覆盖游泳切换、开火衔接、快速命中和处决准备。单独核对前端模板。只补负条件表可能留下旧的转换缓存。
3. 近战装备读 `UIKitItemMetaData` 的名称和说明，按 `MeleeWeaponData` 和 `SoldierWeaponBlueprint` 确认蓝图。检查 SoundRemotePlayer 为空的原因，和原版同类武器比较并保留检查记录。分别验证持刀、主武器直接按 F、连击、命中、处决、翻越、游泳与旁观音效。武器表有音源并不能证明快速近战排程已触发。冲刺保留原生动作时，检查肩肘和手掌在拔刀、待机、冲刺之间的连续性。
4. 中文名称先读回实际合并的本地化表。原文“海豹短刀”的“豹”在该版中文编码表中缺失，合并后只剩“海短刀”。字串已缺字时先换可编码用字并重查，字串完整但仍不显示时再查字形。检查名称和说明两处。
5. 格式 5 独立图需要不同的 `root` 和 `world`，不填 `template`。技能会查 `member`、`first`、`third`、共享符号、节点、片段键、重定位和选择器引用。匿名信号的类型后可能只有竖线。静态检查不能解析实际地图的信号或证明动作选中，须在最终合并的前端和地图逐一核对。
