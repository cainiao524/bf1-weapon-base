# 从需求到交付

目标是让接手者一次列全工作、在交付前自己查漏。技能包含核对程序和制作步骤，网格转换、动作编码、音频封装和 Frosty 导出仍用本地工程。缺一类素材时把具体缺口和可行替代分开写，先完成其他能验证的部分。

## 先选路线

- 用户只要排查时从现有包、日志和配置只读入手。`inspect` 不加 `--report` 时只写标准输出。未获对应授权不启动游戏、不改 Frosty、不上传。
- 修旧枪先找最新一次**实际使用**的包和能复现的构建脚本。用最后一次更正作为当前复现条件。记录故障组和正常对照。改完分别回归，别用全套重建覆盖无关改动。
- 新增武器用 `base` 和已有的 [BF1 Weapon Base](weapon-link.md)。替换原枪用 `replace`，先明确槽位和受影响变体。换名或改 GUID 无法证明逻辑、动作和声音独立。依照用户要求说明每个借用入口。
- 完整项目按本页建立工作表。每处理完一项，填写结果和指向实际文件的路径。修复或只读任务可直接使用专项脚本，避免为了走完整流程修改用户没要求的部分。

## 先跑起来

在技能根目录执行，使用 Python 3.11 以上版本。以下 PowerShell 示例从现有项目读包。`$project` 是实际工程根目录。新枪可在包生成前指定预期输出路径。文件路径参数以当前终端目录为起点。JSON 和 CSV 中手填的相对路径以任务目录为起点。

```powershell
$tool = '.\scripts\weapon_job.py'
$dir = Join-Path $project 'outputs\Rabbit31-BF1-0.2.9'
$fast = Join-Path $dir 'Rabbit31-fast-0.2.9.fbmod'
$std = Join-Path $dir 'Rabbit31-standard-0.2.9.fbmod'
python -B -X utf8 $tool inspect $fast $std
```

直接检查后看是否有错误、共享项和未能自动核实的内容。示例里的 0.2.9 早于声音登记修正，会报漏登 `chunks`，实际使用 0.2.11。需要验 ZIP 时加 `--zip 路径`，压缩包内所有 fbmod 都应与列出的文件一致。`--manifest` 要求列出完整组合，严格比较每一个文件名、标题、版本和顺序。人物等混合包不适用专用武器检查，整组用 [audit_fbmod.py](release.md)，再对武器子集单独 `inspect`。

新建一次任务。示例从已核实的逐镜清单生成每个镜的检查行，机械瞄具也占一个位置。新项目应从需求表建立列表，不能用可能漏项的成品反推需求。

```powershell
$job = Join-Path $project '_build\review-r31-029'
$sights = @()
Import-Csv (Join-Path $dir 'alignment.csv') | Where-Object version -eq 'standard' | ForEach-Object {
    $sights += @('--sight', $_.sight)
}
python -B -X utf8 $tool init $job --name RABBIT-31 --version 0.2.9 --variant 快手 --variant 普通 --package $fast --package $std --feature fast --feature compat --feature public_base @sights
```

新任务用新目录。一个包单列一个 `--variant` 和一个 `--package`。模型配件默认在改造页，避免同一枪按每个镜拆包。特殊功能按实际约定选 `--feature`，支持 `bayonet`、`per_round`、`aux`、`bipod`、`zoom`、`independent`、`limit`、`fast`、`public_base`、`compat`。只有个别变体具备的前七项写入该变体的 `features`。不擅自给新枪增加功能。

### 填目标值

核对 `project.json`，保留生成的结构。把各版 `expected` 从空对象改为经确认的目标。以下为普通版示意，动作名称必须匹配实际控制器，增加其他承诺动作。尚无依据的数值先留空缺，后续查源数据，空对象仅检结构和总版本。

```json
{
  "title": "RABBIT-31",
  "muzzle": "left",
  "lods": 3,
  "world_textures": true,
  "firing": [71, 71, 71],
  "closed_bolt": [0, 0, 0],
  "unlock_ammo": [71],
  "unlock_count": 17,
  "map_count": 33,
  "reload": "magazine5",
  "actions": ["Deploy", "Undeploy", "zoomIn", "ZoomOut", "ZoomPose", "FireLoop_WeaponParts", "FireEndSingleShot_WeaponParts", "ReloadClipFull", "ReloadClipEmpty"]
}
```

- `version` 默认取项目版本，可在每版覆盖。`title` 比对包头文字，游戏里的本地化另查。`replace` 只自动验包结构、版本、标题和包间资源键，其余逐项对照被替换槽位。
- `firing` 和 `closed_bolt` 按回读的各射击分支顺序填。`unlock_ammo` 按解锁数据填。K 弹、副模式和菜单占位值单独说明。`world_textures` 仅用于本工程 wcol/wnrm 独立图集约定。`lods` 检查主世界模型，配件精度另看。
- `map_count` 含前端。数量相同也要比地图名集合。`actions` 为每份登记都要有的实际键名。`reload` 用 `magazine5` 强制已确认的五路换弹图，用 `auto` 探测其他布局，或用 `manual` 另做逐事件路径。自动未识别会提示复核，不能凭这个提示认定无声。
- 如需 ZIP，把 `archive` 改为交付 ZIP 路径。改了变体、瞄具或功能开关后执行 `python -B -X utf8 $tool form $job --sheet checks-v2.csv`。只改目标数值不需要重建表。变更目标会使已有证据失效。

### 核对地图名称与公测前置

在每版 `expected` 中可加 `map_names` 数组，填目标版本逐图导出的完整 ANT 资源名，含前端和扩展包目录。用正斜杠，忽略大小写和顺序。若同时填 `map_count`，两者数量必须相符。只填数量仍按旧方式检查，无法发现漏一张又多一张的情况。

有经核实、覆盖范围相同的基准包时，可从它的 `inspect --report` 结果取名单。在 PowerShell 中查看后再填入新任务，不要从待验包生成自己的预期值。

```powershell
$base = Get-Content -LiteralPath $baselineJson -Raw -Encoding UTF8 | ConvertFrom-Json
if ($base.errors.Count -or $base.packages.Count -ne 1) { throw '需要已核实的单包基线' }
$mapNames = @($base.packages[0].animation.maps.PSObject.Properties.Name | Sort-Object)
if (-not $mapNames.Count) { throw '未找到地图登记' }
ConvertTo-Json -InputObject $mapNames
```

`check` 会指出缺少与多出的资源。仍要回读合并后的选择器。以 RABBIT-31 0.2.9 为例，登记检查覆盖 32 张地图及前端。另查 `reload-128.csv` 中 32 张地图 × 两个变体 × 有余弹和空仓两种状态的唯一组合，逐行验证选择器、片段、计时器、复位和播放速度。不要把前端计入对局样本。

目标带 `public_base` 时，格式 5 及原有扩展需指定 0.2 或更新的版本。含 `exempt` 的包需 0.2beta 或更新，含 `ammo.` 的包需 0.3-lab3，否则 `check` 不会通过。未发现扩展仍需用目标公开版实际合并回读。见[前置版本](weapon-link.md#核对前置版本)。

## 制作顺序与返工点

| 步骤 | 具体动作与应留下的材料 | 失败先查 |
| --- | --- | --- |
| 1 锁定输入 | 盘点用户提供的源工程、原始模型、骨骼、动作、声音、参考图、字体、权限与署名。记录旧包、工具版本、前置哈希、实际组合、构建命令。复制到独立工作目录。 | 先查现有脚本的绝对路径和顶层写入。脚本名相同不代表版本匹配。 |
| 2 列逐版差异 | 按普通/快手、弹种、供弹、兵种和配件列目标表。记录初始/备弹、空仓与战术容量、膛内一发、射速、伤害距离、弹速、散布、后坐、开镜、切换、装填和解锁数。 | 区分菜单、主副射击函数、关闭枪机标记和持枪逻辑。按用户目标设值。 |
| 3 做最小可选项 | 追索解锁项→武器蓝图→士兵武器→一三人称资源和 bundle。分配唯一身份，登记库存、菜单、kit、战场与前端，保证原枪仍在。 | 找错 FileGuid、实例、RID、数据块、动画根、片段和数值 ID 互用的地方。[菜单](menu.md) |
| 4 放模型与材质 | 先定尺度、坐标和挂点，再做分件、材质槽、深度与影子、贴图和 mip。逐镜对最高精度源件，单面渲染实体、镜片和内圈。输出近中远、掉枪、菜单、图标和明暗环境。 | 先查负尺度、内外面、重复绕序、半精度、材质通道及表序。[成品验收](world-qa.md) |
| 5 做动作 | 写状态到控制器、选择器、主片段、备用片段、时间和退出条件的对照表。看手骨、指节、弹匣交换、枪栓及子件，待机至极值至复位都要回读。 | 动作有数据但未选中，骨有曲线但没有顶点，或复用原版叠加层。[动作](animation.md) |
| 6 逐个调镜 | 机械和光学分别对实装相机。核对镜心、安装接触、倍率、视野、遮挡、瞄入瞄出时间、分划与真实弹着。筛除用户明确排除的镜型。 | 避免只看一个镜或一帧。用单面渲染，排除镜片遮挡圆片和反面漏光。 |
| 7 对声音和特效 | 做动作时间表。射击和换弹分本地与第三人称，检查实际触发、变体、首尾、空间、重复层、电平和中断。同步看枪口焰、烟、弹迹、抛壳和击中。 | 声音数据块漏登 `chunks` 会让音乐和语音消失，见[声音未登记](assets.md#装武器包后音乐和语音消失)。有声文件仍可能没有事件。留一份时间线和试听。[换弹与联动](reload-and-parts.md) |
| 8 完成 UI | 对齐原版枪口朝向、透明边界、图标槽、名称、描述、配件分组、默认选择和本地化。检查玩家与 AI 的适用范围。 | kit 可选只证明菜单配置。AI 选择另测。旧存档改件要查解锁注册。 |
| 9 导出和回读 | 每次部署递增版本。用真正交付的文件跑检查。原件与新件列差异、SHA-256、保留项。验独立最小组合和指定组合，重新读每个受影响的最终资源。 | [共享写入和处理器](weapon-link.md)、[部署和回退](release.md)。地图整库和插件登记分开判断。 |
| 10 按授权交付 | 保留完整包及说明，确认 ZIP 内无旧版本。安装前备份并检查进程、配置、顺序和哈希。用户自己实测时停在已授权阶段，给短复现步骤。 | 导入、启用、生成缓存、实际加载、进局和稳定复现分别写。 |

## 登记与查漏

1. 给 `checks.csv` 最后三列填 `通过`、证据路径、实际结果。可以登记 `部分` 和 `未通过`，两者仍保留在缺口列表。允许写 `不适用` 的行也需要证据和原因。未做留空，同一份逐镜报告可供多项引用，说明里写对应镜号、行号或者时间点。证据文件应独立于表、包和 ZIP。可只提交保留表头的部分行。
2. `seal` 只登记填过的行。证据按文件哈希、目标与成品绑定，前期计划项可在出包前登记。换版后先核实差异，再更新本次说明。保留旧表和报告。若用了新表名，给 `seal` 加 `--sheet checks-v2.csv`。
3. `check` 始终重读包。阶段逐级累加。`files` 查成品，`merge` 加合并，`install` 加配置与导入，`game` 加实际加载和对局。只选择授权阶段，不为补齐报表擅自部署。报告目录需为新路径。
4. 检查结果在 `report.md` 和 `result.json`。返回码 0 表示规定结构未报错且目标阶段所需证据已登记，1 表示有错或未齐，2 表示调用或配置异常。`--strict` 将警告计入失败。`inspect` 没有证据阶段。任何脚本都不能替你听声音、判断画质或认定用户复测成功。

```powershell
python -B -X utf8 $tool seal $job
python -B -X utf8 $tool check $job --level merge --report (Join-Path $job 'review-01')
```

### 部分结果填写示例

假设已将 `audit_reload.py` 的输出保存到任务目录下的 `audio.json`。在 `v1.mag_out` 一行末尾三列填入 `部分`、`audio.json`、`第 4 槽在 16 刻，三条 SPS 已解码，尚缺实装选择器和触发验证`。这会留下当前结果并保留缺口。完成比对后改写说明，补上证据，再登记。只核对了离线触发时，`v1.tactical_live` 仍然空白。

用 `--plugin` 指向实际 DLL 可以校验当前包的扩展字段。`init` 指定后还会把该 DLL 的散列纳入证据，未知版本需另行确认。`inspect` 加 `--json` 会输出完整数据。原生 PowerShell 重定向需注意编码，优先用 `--report` 直接生成 UTF-8 文件。

交付说明用几句话交代修了什么、哪些不变、如何启用、如何回退、证据在哪和哪些仍待用户实测。遇到按部署闪退，优先核对一人称 BPB 和完整材质表。进程仍在却退回菜单，优先查当前改件的双注册与缓存组合。[两种故障的区分](world-qa.md#部署后退出地图)
