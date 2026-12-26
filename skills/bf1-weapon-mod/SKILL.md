---
name: bf1-weapon-mod
description: "制作、移植、修复和验收战地 1（BF1Offline）Frosty 武器 Mod。用于 BF1 Weapon Base 新枪、原枪替换、从《绝地潜兵 2》（HD2）等游戏移植、爆炸弹、动作与瞄具、枪声与换弹、菜单限枪、多包共存，以及核对 fbmod、ZIP、前置和实际加载版本。"
---

# BF1 离线武器 Mod

先确认目标枪、变体、保留项和用户要求的终点。分析、制作本地包、隔离合并、部署、进游戏和发布分别处理。只读任务不建表、不写报告文件。使用用户提供或指定的本地素材。技能仓库不收录游戏数据、凭据或成品包。

## 先走这条路

**检查用来说明成品质量，不是拒绝制作的理由。** 用户要成品，就做出文件并附上问题清单。缺工具、缺母包、类型较难或某项没查成时，用能走的办法继续，把缺口写清楚。

**没做过这类任务，或没把握时，直接按[照做流程](references/step-by-step.md)逐关做。** 某一关没过，先修；修不了就记下来，能继续的部分照做。[坑表](references/pitfalls.md)收齐了已经踩过的问题，任何出包、修包都要跑一次：

```powershell
python -B -X utf8 .\scripts\audit_gate.py $pack --manager $manager
```

「失败」只留给会闪退、装不进去或弄坏其他内容的问题，先修再装。「缺陷」不挡交付，标成测试版并写进已知问题。「复核」写判断，工具看不懂的结构也归在这里。「人工」没看过的写待确认。技能目录里有 `local.md` 时先读，里面是本机的工具位置和隔离合并指令。

## 按任务开始

| 用户要做什么 | 从哪里开始 | 交付依据 |
| --- | --- | --- |
| 找包、查现用版本、判断是否装对 | [核对文件与配置](references/release.md#文件位置与版本核对)，用 `locate_fbmods.py` 比较交付件、导入件、配置与缓存 | 按顺序给实际路径和差异。运行时另查本次进程的 `-dataPath` |
| 修已有枪、继续上次工作 | 查[项目待办](references/todo.md)、最新反馈和实际使用的版本。保留故障组与正常对照，先检查旧包 | 同一变体改前、改后逐项比较。给出回归证据和简短复测步骤 |
| 新增一把枪 | 读[完整制作步骤](references/complete-build.md)，用 `weapon_job.py init` 建表。按[前置登记](references/weapon-link.md)走 `base` | 每包、每镜、每个特殊分支分别验收。独立条目、独立逻辑、动画入口、声音图和免地图包分开判定 |
| 从《绝地潜兵 2》（HD2）移植武器 | 先读 [HD2 专页](references/hd2-weapon.md)的「先避开这几件事」和制作顺序，再走新增一把枪的流程 | 源游戏第一人称动作与成品并排、同角度截图对比、用户选定的腰射和开镜位置，推测的部分单独列出 |
| 替换原版某个变体 | 追踪[槽位和共用资源](references/assets.md)，用 `--route replace`，按[独立动画](references/animation.md)核对供体 | 明确受影响变体，列出保持原样的引用。替换路线需人工核对逻辑、模型、声音和动作 |
| 验收 ZIP 或多包组合、部署或回退 | 读[打包与验证](references/release.md)。混合组合先查整份清单，再对武器子集跑 `inspect` | 分开报告成品、隔离合并、导入和启用、实际缓存、启动与对局。给出版本、路径、SHA-256、依赖、顺序及回退方法 |
| 交给另一个执行者 | 复制[任务卡](references/task-card.md)，替换首行目标 | 任务表由执行者维护，缺口与已通过项分列。收到成品后自己回读和渲染，见坑表 K7 |

## 新增武器的默认动作

1. **列出状态。** 为持枪与待机、取出与收起、腰射与开镜、起跑与持续奔跑、战术与空仓换弹适配源动作或自制动作。按功能补齐拉栓、逐发装填、附件切换和中断恢复。保留用户指定动作。
2. **核对实际选择。** 选与握持、供弹、射击方式相近的控制器。逐状态记录选择器、主片段、备用片段、计时和退出条件。漏登可能沿用原版动作。第三人称、人物投影和菜单预览单独验收。
3. **登记声音。** 包内每个 `SoundWaveAsset` 引用的自带数据块，除武器 bundle 外还要列入 Frosty 的 `chunks`（`0x5c4c462d`）。漏掉时枪声仍正常，音乐和语音会无声。出包后用 `inspect` 核对。
4. **世界模型按需载入。** `mesh3p` 的 LOD0、LOD1 只列进 `chunks`，LOD2 常驻。放错时枪看着正常，坦克和树却会停在低精度模型。出包后看 `audit_gate.py` 的 B10。
5. **分场景复测。** 低头冲刺和浅水抬枪分开看。默认保留涉水层。若自定义跑姿叠加后露出手臂断面，可参考 JAK-12 的按枪设置 `mute.1P_SprintInWaterLayer/2=1`，先确认本枪复现。

## 按现象查证

- 刀命中后切错动作、中文名称缺字、前置拒绝 `exempt` 或格式 5 报 `world` 时，查[近战条件与独立动作图](references/weapon-link.md#近战条件与独立动作图)。先核对管理器与隔离工具两份 DLL。
- 拉栓不抛壳、换弹露出空壳或部署画面枪栓悬空时，查[拉栓抛壳与第三人称散件](references/reload-and-parts.md#拉栓抛壳与第三人称散件)。预览应叠加实际动作层并抽查帧间插值。

| 现象或目标 | 优先检查 |
| --- | --- |
| 模型、贴图、手部、LOD、图标或掉枪异常 | [素材转换](references/assets.md)与[按 AK-50 基准验收](references/world-qa.md)。镜壳透面或碎边查[绕序、镜片与量化](references/world-qa.md#瞄具镜壳与镜片) |
| 坦克炮管、树等原版物件停在低精度模型 | [低精度模型](references/assets.md#装武器包后坦克和树变成低精度模型)。先查 B10 和常驻网格总量，再查人物包有没有低模档 |
| 按部署闪退、退回菜单 | 先跑 `audit_gate.py` 看 I8、I9，再[查第一人称分包及材质表](references/world-qa.md#按部署后闪退)，[进程存活却退图查配装解锁注册](references/world-qa.md#部署后退出地图) |
| 枪声带 BF1 混响、太响，或第三人称和第一人称听起来不同 | [去掉 BF1 混响](references/third-person-audio.md#去掉-bf1-混响)，对应坑表 F13、F14 |
| 枪声仍像原版、远端无声或重复 | 自己开火先查[第一人称声音图](references/assets.md#第一人称开火仍是原声)，其他士兵开火查[第三人称与远近层](references/third-person-audio.md) |
| 模组全开后图标空白、音乐停止、炮管变方 | [多模组扩容](references/capacity.md)。先查音频缓存，再看画质设置 |
| 音乐、刺刀冲锋喊声、行动模式营间语音消失，枪声正常 | [声音未登记](references/assets.md#装武器包后音乐和语音消失)。先查包内声音数据块是否列入 `chunks`，再查语音包和人物包 |
| 改造页双弹匣、备用弹鼓穿模、主弹匣悬空 | [改造页只显示一个弹匣](references/reload-and-parts.md#改造页只显示一个弹匣)。逐枪核对静态预览，再对照有余弹、空仓和打断恢复 |
| 有余弹或空仓换弹无声，枪栓、保险件、卡扣漏动 | [换弹与运动件](references/reload-and-parts.md)。按变体、余弹、视角分别对比事件与轨道，保留正常分支 |
| 动作错位、换图失效、去掉地图库 | [ANT 主库与外部流](references/animation.md)。核对登记资源集合、合并后的地图选择器、片段键和时间标记 |
| 快手换弹做成改件、新增换弹无声、弹鼓或枪机跳位 | [把快手换弹做成改件](references/reload-and-parts.md#把快手换弹做成改件)。先看 F12 和 D18 |
| 换弹不像 HD2、零件偏小、贴图糊、一侧字样相反、换完弹枪又回到中间 | [HD2 专页](references/hd2-weapon.md)，对应坑表 A7、B11、B12、D19 |
| 做爆炸弹，或担心某张地图没有爆炸画面 | [爆炸弹和其他投射物](references/hd2-weapon.md#爆炸弹和其他投射物)，对应坑表 E6 |
| K 弹、逐发、末发动作、分段恢复 | [K 弹切换](references/weapon-link.md#ak-50-的-k-弹与逐发装填)、[抛壳窗装填](references/animation.md#抛壳窗逐发装填)及[前置版本的功能差异](references/weapon-link.md#核对前置版本) |
| 改造页、兵种、人物兼容、双枪限定、刺刀或弹鼓 | [菜单合并](references/menu.md)和[AK-50 与 JAK-12 案例](references/ak50-jak12.md)。区分 kit 静态可选和 AI 实际选枪 |

## 直接运行只读检查

从技能目录运行，使用 Python 3.11+ 标准库。变量替换为已核实的路径。以下命令仅向终端输出。

```powershell
python -B -X utf8 .\scripts\weapon_job.py plugin $dll
python -B -X utf8 .\scripts\weapon_job.py inspect --plugin $dll $pack
python -B -X utf8 .\scripts\weapon_job.py inspect --route replace $replacement
python -B -X utf8 .\scripts\audit_reload.py $pack
python -B -X utf8 .\scripts\audit_motion.py $pack --baseline $old
python -B -X utf8 .\scripts\audit_world.py --indices --face-orientation --material-slots --unlock-registry $pack
python -B -X utf8 .\scripts\audit_fbmod.py --verify --zip $zip $first $second
python -B -X utf8 .\scripts\audit_ant.py $chunk --baseline $stock --routes $routes --expect-maps 32
```

- `inspect` 适用于本工程的私有武器包，也会查声音数据块是否登记。插件登记需要合并回读，别套用旧版零重叠检查。`audit_fbmod.py` 支持 BF1 Frosty v5。独立流工具 `audit_ant.py` 只接收已解压的独立流，地图数按目标版本填写。
- 五槽换弹图、刚性权重与 RAW 轨道、私有世界模型均有适用范围。遇到未识别布局，转查真实资源链。脚本不能判断画质、听感或对局表现。
- 制作需要匹配的本地构建工程。先检查脚本路径、版本断言、导入副作用和写入位置。完整任务从最终包回读，把证据写入 `checks.csv`，用 `seal` 登记、`check` 查漏。详见[登记与查漏](references/complete-build.md#登记与查漏)。
