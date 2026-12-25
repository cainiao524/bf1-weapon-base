# Frosty 打包、部署、排查与回退

## 文件位置与版本核对

用户问「fbmod 在哪」时，先给可以直接导入的单文件路径，再给导入目录和可核实的顺序。BF1-SP 的目录说明、输出索引和旧验收报告都是当时的快照。目录里可能少了后来启用的配套包，也可能多出已停用的包。

| 位置 | 用法 |
| --- | --- |
| `<项目>\outputs\00-当前使用\` | 取顶层 `.fbmod`，可另附 ZIP。相同版本选其中一种导入 |
| `<项目>\outputs\00-输出索引.html`、`90-旧版留档\归档清单.csv` | 按名称或旧路径查找。保留链接的旧 ZIP 仍可能出现在根目录 |
| `<Frosty 实例>\Mods\bf1\` | 核对已导入的同名文件。导入目录可能同时有停用包 |
| `%LOCALAPPDATA%\Frosty\manager_config.json` | 核对本机实例的 `Games.bf1.Options.SelectedPack` 与 `Games.bf1.Packs` 保存的启用顺序。独立配置另找实际文件 |
| `<游戏>\ModData\<组合>\Patch\mods.json` | 确认上次生成该组合时的文件名、包名、版本与顺序。核实启动参数 `-dataPath` 和清单时间是否对应本次运行 |

从技能目录运行。把 `$project`、`$manager`、`$game` 设为核实过的根目录。仅找出包位置时只传 `--output-dir`。下面的示例比较已保存的当前组合与同名缓存。若启动参数指向其他组合，另查对应清单。

```powershell
$delivery = Join-Path $project 'outputs\00-当前使用'
$modsDir = Join-Path $manager 'Mods\bf1'
$config = Join-Path $env:LOCALAPPDATA 'Frosty\manager_config.json'
$profileName = (Get-Content -LiteralPath $config -Raw -Encoding UTF8 | ConvertFrom-Json).Games.bf1.Options.SelectedPack
if (-not $profileName -or $profileName -match '[\\/:]|^\.{1,2}$') { throw '请核实组合名和实际缓存目录' }
$manifest = Join-Path $game "ModData\$profileName\Patch\mods.json"
$result = python -B .\scripts\locate_fbmods.py --output-dir $delivery --mods-dir $modsDir --config $config --manifest $manifest --verify
$status = $LASTEXITCODE
if ($status -notin 0,1) { throw '文件或清单无法读取' }
$report = $result | ConvertFrom-Json
$report.profile
$report.files | ForEach-Object {
    [pscustomobject]@{Saved=$_.config_order; Cache=$_.order; File=$_.file; Output=$_.output.path; Imported=$_.imported.path; Issues=($_.issues -join ', ')}
} | Format-List
```

按缓存顺序列出，再补配置与交付目录其余项。仅扫描目录顶层，`--all-imports` 可加列其他导入件。比较完整文件 SHA-256，`--verify` 另验载荷。退出码 1 表示发现差异，2 表示读取或参数错误。未生成缓存时省略 `--manifest`。用 `--pack` 指定另一个已保存组合时同步更换清单，检查 `profile.pack` 和 `profile.selected_pack`。支持本工程的 `文件.fbmod:True|文件.fbmod:False` 布局。遇到其他布局或集合包要另核对实际配置。

| 字段或差异 | 判断 |
| --- | --- |
| `config_order`、`enabled` | 仅启用项计序。提供配置时 false 为明确停用，null 为未列入该组合 |
| `order` | 只表示所给缓存的顺序。没给清单时无法判断缓存 |
| `missing_from_manifest`、`not_enabled_in_config`、`order_differs` | 保存的配置和缓存不一致。先查组合、时间、最近一次生成日志及本次进程参数 |
| `missing_import`、`different_bytes`、`manifest_path_differs`、`manifest_metadata_differs` | 查缺件、同名异包、清单路径及包头。仅 `output=null` 表示指定交付目录没有同名文件，需另找来源 |

只查武器子集时，其他已启用包缺少交付副本默认不报错。验收整组交付时加 `--require-output`，缺少启用项或缓存项的交付副本会报 `missing_output`。按实际位置追加一个或多个 `--extra-output-dir`，目录之间有同名包时先消除输入歧义。不要递归混入归档。以下示例适用于同时启用行动配音的组合。

```powershell
$voices = Join-Path $project 'outputs\01-可选模组\02-行动配音'
python -B .\scripts\locate_fbmods.py --output-dir $delivery --extra-output-dir $voices --require-output --mods-dir $modsDir --config $config --manifest $manifest --verify
```

混合组合先按缓存顺序把全部导入路径传给 `audit_fbmod.py --verify --manifest`。再按同一顺序取出目标武器给 `weapon_job.py inspect --plugin`，此时不要传包含人物、语音等其他包的整份清单。两次检查都不能代替合并后资源回读。

## 建立可重复的构建

1. 为本次构建记录游戏版本、Frosty 版本、来源文件散列、目标变体、依赖、包版本及预计资源清单。优先查现有构建文件与部署清单，不要根据文件名或最新修改时间推断运行版本。
2. 从无修改基线导出依赖关系。列出 EBX 引用、RES 名称与 RID、chunk GUID、bundle 和加入方式。区分新增资源、替换载荷及仅把已有资源加入其他 bundle。新增资源要有唯一标识、正确的依赖及实际加载入口。
3. 用项目匹配的 Frosty 写入器生成新版本。用全新输出目录，保留已通过的版本。自写 v5 包时，先准备各记录和 CAS 载荷，再生成有效载荷表。区分逻辑大小、压缩后长度、块范围和文件偏移。记录 SHA-1 针对打包载荷。重排或去重后逐条回查索引，保留无载荷引用、标志、处理器及 bundle 关系。
4. 再用独立读取器打开包，解码修改项，检查末端边界、依赖、实际 SHA-1、条目数和新增的放置位置。对保留项逐项比较。不要用只读脚本的资源名检查代替 CAS 解码。
5. 如有原工程，`_build/cod19-port/ak/lite_test/` 内依次参考 `route_check.py`、`clip_bank.py`、`build_lite.py`、`merge_probe.ps1` 与 `verify_merge.py`。双包和单项解锁见 [菜单说明](menu.md)。路径、输入哈希和版本可能绑定到旧产物。先检查脚本是否会写游戏目录或启动程序，使用隔离目录和匹配的 SDK。

## 用附带脚本比较文件

在 PowerShell 中把 `$skill` 设为实际技能目录，`$pairFolder` 指向已解压的旧版零重叠组合。传入次序即期望加载次序。若文件名前缀不代表加载顺序，逐个指定文件。新版双枪见[插件登记版](#区分整库独立流和插件登记)。

```powershell
$skill = Join-Path $HOME '.codex\skills\bf1-weapon-mod'
$tool = Join-Path $skill 'scripts\audit_fbmod.py'
$dir = Resolve-Path -LiteralPath $pairFolder
$mods = @(Get-ChildItem -LiteralPath $dir -File -Filter '*.fbmod' |
    Sort-Object Name | ForEach-Object FullName)
python -B $tool --disjoint --no-map-ant --zip "$dir.zip" @mods
if ($LASTEXITCODE -ne 0) { throw '组合校验未通过' }
```

已部署时可用 `python -B $tool --verify --manifest "$profile\Patch\mods.json" @mods` 核对清单。`$profile` 必须指向这次要检查的实际组合。单包只查元数据和资源名时用 `python -B $tool --list-resources $mods[0]`。

| 输出 | 能证明什么 |
| --- | --- |
| `effective_records`、`payload_slots` | 前者是有载荷的非嵌入记录数。多个记录可共用载荷，引用项也可能没有载荷 |
| `frontend_db`、`inventory` | 存在对应 EBX 的载荷。是否正确合并、是否可选需另外检查 |
| `overlaps` | 按资源类型与忽略大小写的名称或 GUID 分组。异内容、同内容、仅共享引用分别报告。也会标出单包内部的重复键 |
| `--disjoint` | 任何重叠都会失败。预期有共享引用或有意覆盖时去掉参数，逐个判断。零重叠不能排除间接依赖、RID 冲突和内部动画键重复 |
| `--no-map-ant` | 拒绝包含路径有 `/levels/`、名称以 `_win32_antstate` 结尾且类型为 `0x51A3C853` 的地图 RES 载荷。不能证明其他地图相关文件都未修改 |
| `--verify`、`--zip` | 校验已引用载荷的 SHA-1 及整个文件 SHA-256。ZIP 检查隐含 verify，并比对包数量、文件名、大小和散列。其余成员需另查路径、安全性与正文 |
| `--manifest` | 精确比对组合列表中文件名、标题、版本和顺序。实际部署内容另从 ModData 回读 |

`audit_fbmod.py` 返回 0 表示所选条件通过，1 表示拒绝了重叠或地图资源，2 表示格式、文件、清单或散列错误。运行后立即保存 `$LASTEXITCODE`。ZIP 需另有原始包或先在安全隔离目录解压，若只拿 ZIP 内文件与自身比较，不能据此证明来源可信。

## 区分整库、独立流和插件登记

**插件登记版。** [双枪实测组合](ak50-jak12.md)依赖 bf1 weapon base 0.1beta。该构建里两枪各有 33 项地图及前端 ANT 资源，处理器 `0x51A3C853` 的登记数据由插件合并。先检查实际载荷、处理器、登记内容与合并结果，避免误判为整份地图库。直接使用 `--no-map-ant` 或 `--disjoint` 会把该组合的预期登记、共享解锁和其他合法重叠一并拒绝。仍须逐项审查异内容的共享键，回读所有受影响的库和选择表。

隔离时比对无武器基线、单枪、双枪及用户实际组合。更换测试包请递增版本，保留可回退版本。准备菜单前、读图时、点改造才闪退须[分阶段排查](ak50-jak12.md#按崩溃时点隔离)。转储名应跟随实际进程，如 `bf1_no_drm.exe.<PID>.dmp`。

**旧地图版。** Kastov 1.0.4 包体 3,014,460,408 字节，其中 32 份地图 ANT 占 2,847,549,123 字节，约 94.46%。四图的流容量修正已写在该版本包内。旧版配套工具 `export_pair/ak/tools/kastov_profile.py` 针对当时 Frosty 合并后的范围累加和共享动画索引元数据，作用不同。只对匹配版本先比较读取范围和共享块元数据，必要时备份该组合后处理。切勿在新组合直接套用历史修正。

**独立流版。** `BF1-Offline-Kastov112-BF4-276` 中 01 为 Kastov 1.1.2，59 条有效记录，提供 Inventory。02 为 BF4 人物 2.7.6，425 条有效记录，提供合并的前端表。两包零重叠，均不带地图 ANT，无需第三份菜单补丁、额外语音包、Python 或安装后地图修正。该组合按配套版验收，不能拆分承诺独立使用。

用空白组合模拟收件人导入，检查实际包列表。合并后按 EBX、RES、chunk 的真实定位回读 CAS，比对压缩与解压尺寸、SHA-1、元数据、流范围和依赖。双包中人物外观可以改变各地图其他记录，逐图比较原版与合并后的 ANT 条目和内容。只换启动参数而沿用旧缓存不能验证新包。

## 部署、实测与回退

- 仅在需要部署时写入新的版本化组合。核对游戏和管理器未在写入。让用户自行退出活动对局。先备份受影响的配置、组合记录与快捷方式。不要强退、清空其他组合或经链接写入原版文件。部署脚本若有组合名或版本白名单，同时核对脚本和执行器。
- 从 Frosty 导入目标包并按序启用。检查 `ModData\<组合>\Patch\mods.json`。若要启动，工作目录为游戏目录，目标为 `BF1OFFLINE.exe`，参数为 `-dataPath "<游戏目录>\ModData\<组合>"`。读回快捷方式和进程实际命令行。保留原入口，报告是否启动。
- 交付 ZIP 时只包含指定包和收件人所需说明或工具。写入临时文件，重开核对完整成员列表、相对路径、文本编码和包内散列后再定名。去掉开发者盘符、私人配置和中间工程。回退时退出游戏并启动原组合，恢复变动的快捷方式或设置。

| 验收阶段 | 最小测试 |
| --- | --- |
| 启动与菜单 | 对照本次 PID 的 `reports/runtime_<PID>.log`。检查前端、医疗兵、自订和改造页。切换兵种并返回 |
| 第一人称 | 在步兵图如 `MP_Amiens` 核对待机、移动、冲刺、瞄准过渡、常规和空仓换弹、声画事件与重新部署 |
| 第三人称 | 用另一视角检查站立、跑动、切换、换弹及胜负结算时的角色与手臂。不要只看静态预览 |
| 独立动画共存 | 同场启用原供体和目标，往返切换，重生并换图，排查内部键串用 |
| 历史四图 | `MP_Giant / Breakthrough0` 测加载与步兵。`MP_Alps`、`MP_Blitz`、`MP_London` 的 `AirAssault0` 只计加载 |
| 音频与回归 | 先确认武器声音已[登记](assets.md#装武器包后音乐和语音消失)。分开检查开场、音乐、刺刀冲锋喊声、营间语音、死亡部署、临近结束、军官胜利语音与下一图简报。对照原版、单包和指定组合 |

闪退先按时间和 PID 匹配日志及 `%LOCALAPPDATA%\CrashDumps\BF1OFFLINE.exe.<PID>.dmp`。前端失败先查共享表和字段布局，加载地图失败查对应流容量及 SB 范围，对局中异常按最后一次触发事件隔离资源。一次只改一个变量。进程存活、某一张图可玩或没有新转储，都不足以证明全图稳定。

历史反馈确认了独立动画测试版在对局中可用，后续配套版的自订页和改造页也已获用户确认。其余地图、不同机器和其他组合需按实际证据标注。
