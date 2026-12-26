# bf1 weapon base

《战地 1》离线版新增武器的 Frosty 前置插件与制作技能。插件在应用 Mod 时合并兼容武器的动画、装备清单、菜单和本地化数据。每把枪可以单独启用。

**[下载 BF1WeaponBase.dll](https://github.com/cainiao524/bf1-weapon-base/releases/download/0.3-lab3/BF1WeaponBase.dll)** · [插件与制作技能合并包](https://github.com/cainiao524/bf1-weapon-base/releases/download/0.3-lab3/bf1-weapon-base-0.3-lab3-with-skill.zip) · [0.3-lab3 发行说明](https://github.com/cainiao524/bf1-weapon-base/releases/tag/0.3-lab3) · [SHA-256](https://github.com/cainiao524/bf1-weapon-base/releases/download/0.3-lab3/SHA256SUMS.txt)

适用于 Frosty Mod Manager 1.0.6.3，已核对 BF1Offline 数据版本 1386013。只玩游戏时下载 DLL 即可。武器包需另行取得。

## 玩家安装

1. 关闭游戏和 Frosty。如果装过 BF1 Weapon Link，将旧的 `BF1WeaponLink.dll` 移出 Frosty 的 `Plugins` 文件夹。请保留 `FsLocalizationPlugin.dll`。
2. 将 `BF1WeaponBase.dll` 放入 `Plugins`。使用合并包时，文件在 `1-Plugin` 里。
3. 重新打开 Frosty，进入 **Installed Plugins**。核对下表，并确认右侧显示勾号。
4. 在 **Available Mods** 中使用 **Add Mod(s)** 导入兼容的 `.fbmod`，应用后启动离线游戏。一次只启用同一把枪的一个版本。

| Name | Author | Version |
| --- | --- | --- |
| bf1 weapon base | cainiao524 | 0.3-lab3 |

枪上的弹药屏幕等零件可用 [ammo.](plugin/BF1WeaponBase/REGISTRATION.md#按余弹保持姿势) 随余弹变化，用了它的武器包需要 0.3-lab3。模组全开后图标空白或音乐停止，见[多模组扩容](skills/bf1-weapon-mod/references/capacity.md)。

新增近战武器可使用 [exempt=Knife](plugin/BF1WeaponBase/REGISTRATION.md#近战武器的排除条件) 同步原版刀的排除条件。旧版遇到这个字段会提示 `unknown field exempt`。

从 0.2beta 或更早的版本升级时，用新的 `BF1WeaponBase.dll` 覆盖旧文件，再重新应用 Mod。武器包不用更换。

`BF1WeaponLink.dll` 与新 DLL 会注册同一组处理器，不能同时启用。已有的 Weapon Link 0.4.0 格式武器包可继续使用。[冲突与回退](plugin/BF1WeaponBase/README.md#冲突与回退)

## 武器作者

| 任务 | 入口 |
| --- | --- |
| 了解插件、编译 DLL、核对验证范围 | [插件说明](plugin/BF1WeaponBase/README.md) |
| 制作新增武器包、指定动作与合并菜单 | [登记格式](plugin/BF1WeaponBase/REGISTRATION.md) · [动作模板](plugin/BF1WeaponBase/templates.json) |
| 检查模型、贴图、声音与独立动作 | [模型与声音](skills/bf1-weapon-mod/references/assets.md) · [动画](skills/bf1-weapon-mod/references/animation.md) |
| 排查 K 弹换匣、重复上弹、无声或影子扭曲 | [AK-50 的 K 弹与逐发装填](skills/bf1-weapon-mod/references/weapon-link.md#ak-50-的-k-弹与逐发装填) · [抛壳窗逐发装填](skills/bf1-weapon-mod/references/animation.md#抛壳窗逐发装填) |
| 检查自订菜单、部署与兼容性 | [菜单](skills/bf1-weapon-mod/references/menu.md) · [打包与排查](skills/bf1-weapon-mod/references/release.md) |
| 跟踪已知问题和验收条件 | [项目待办](skills/bf1-weapon-mod/references/todo.md) |

### 只读检查

在仓库根目录使用 Python 3.11 或更高版本。下面的命令不需要运行 Frosty。

```powershell
python -B -m unittest discover -s tests -v
python -B .\skills\bf1-weapon-mod\scripts\audit_fbmod.py --verify .\example.fbmod
python -B .\skills\bf1-weapon-mod\scripts\audit_ant.py --help
```

用实际武器包的路径替换 `example.fbmod`。文件检查、Frosty 隔离合并与游戏内测试分别验收。

## 安装 Codex 技能

要使用最新制作经验，请下载[主分支源码](https://github.com/cainiao524/bf1-weapon-base/archive/refs/heads/main.zip)。0.3-lab3 合并包内的技能保留发布时的内容。解压后，在包含 `skills` 的目录打开 PowerShell，执行以下命令。已有同名目录时脚本会停下，请先比对本地改动。

```powershell
$base = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$skills = Join-Path $base 'skills'
$target = Join-Path $skills 'bf1-weapon-mod'
if (Test-Path -LiteralPath $target) { throw "已存在 $target" }
New-Item -ItemType Directory -Path $skills -Force | Out-Null
Copy-Item -LiteralPath '.\skills\bf1-weapon-mod' -Destination $target -Recurse
```

重新打开 Codex 会话后可以这样使用。

> $bf1-weapon-mod 只读检查这两份 fbmod，列出菜单冲突、地图动画库和需要实测的项目。不要部署。

新增武器默认适配整套第一人称动作，包括持枪、移动、切枪、瞄准、射击和换弹。模板提供控制器结构，漏登的动作仍可能播放原版片段。详见[默认动作](skills/bf1-weapon-mod/SKILL.md#新增武器的默认动作)和[新增武器规则](skills/bf1-weapon-mod/references/weapon-link.md)。

## 第一次做完整武器

直接复制[任务卡](skills/bf1-weapon-mod/references/task-card.md)，让执行者按[完整制作步骤](skills/bf1-weapon-mod/references/complete-build.md)为每个包、瞄具和特殊功能建表。`weapon_job.py` 的 `inspect` 可以直接读现有成品。`init`、`seal` 和 `check` 用于登记和核对结果。报告按成品、合并、部署、对局区分，保留未知项。包、目标、证据变动会使相关记录失效。

`audit_reload.py` 适用于已知五槽换弹图。`audit_motion.py` 对照同一版式的旧包和新包，检查刚性顶点权重与动作轨道变化。`weapon_job.py plugin` 按文件哈希识别 0.3-lab3、0.2beta、0.2、0.1beta 和旧的本机测试构建。遇到只在部分换弹中无声或枪栓漏件，先读[声音与联动](skills/bf1-weapon-mod/references/reload-and-parts.md)。

## 查现用版本或修复旧枪

先按[文件位置与版本核对](skills/bf1-weapon-mod/references/release.md#文件位置与版本核对)比较交付件、导入件、Frosty 保存的启用顺序和实际缓存。多目录交付可用 `--extra-output-dir` 与 `--require-output` 查漏。第一人称还在播放原声时，先查[武器和声音图两层引用](skills/bf1-weapon-mod/references/assets.md#第一人称开火仍是原声)。

完整任务可按[地图与公测前置](skills/bf1-weapon-mod/references/complete-build.md#核对地图名称与公测前置)设置 `expected.map_names` 和 `public_base`，核对逐图登记和动作字段兼容性。

[项目待办与验收条件](skills/bf1-weapon-mod/references/todo.md) 涵盖换弹卡笋动画、BF1 与 COD 枪声差异、玩家刺刀冲锋叫声消失、外部模型的狙击镜显示验证，以及完全独立添加新枪的目标。

## 内容

| 入口 | 用途 |
| --- | --- |
| [SKILL.md](skills/bf1-weapon-mod/SKILL.md) | 任务选择、构建顺序、验收依据 |
| [模型、贴图与声音](skills/bf1-weapon-mod/references/assets.md) | 骨架绑定、LOD、图集、音频事件与回读 |
| [独立动画](skills/bf1-weapon-mod/references/animation.md) | 主库与外部流、控制器、时序和第三人称 |
| [自订菜单](skills/bf1-weapon-mod/references/menu.md) | 合并前端数据库、离线清单、人物兼容 |
| [新增武器和前置](skills/bf1-weapon-mod/references/weapon-link.md) | bf1 weapon base、独立登记、K 弹切换与逐发装填 |
| [AK-50 与 JAK-12](skills/bf1-weapon-mod/references/ak50-jak12.md) | 实测组合、世界模型、预览闪退、独立刺刀、弹鼓、冲刺与双枪限定 |
| [从《绝地潜兵 2》移植](skills/bf1-weapon-mod/references/hd2-weapon.md) | 读取素材、材质还原、第一人称动作、腰射和开镜位置、爆炸弹 |
| [多模组扩容](skills/bf1-weapon-mod/references/capacity.md) | 图标空白、音乐停止、炮管变方时，音频缓存和画质怎么调 |
| [第三人称枪声](skills/bf1-weapon-mod/references/third-person-audio.md) | 远端开火事件、立体声通路、距离层、去掉 BF1 混响 |
| [locate_fbmods.py](skills/bf1-weapon-mod/scripts/locate_fbmods.py) | 只读列出现用包的输出和导入路径，核对清单顺序与 SHA-256 |
| [生成、部署与排查](skills/bf1-weapon-mod/references/release.md) | 旧地图版与独立版、验证命令、故障定位、回退 |
| [照做流程](skills/bf1-weapon-mod/references/step-by-step.md)、[坑表](skills/bf1-weapon-mod/references/pitfalls.md) | 逐关制作，每关有过关条件。坑表列出已踩过的问题和确认方法 |
| [audit_gate.py](skills/bf1-weapon-mod/scripts/audit_gate.py) | 一次查完成品和本机前置，按坑表编号报告，并列出要人工看的项目 |
| [audit_engine.py](skills/bf1-weapon-mod/scripts/audit_engine.py) | `audit_gate.py` 用到的引擎规则：物件排序、材质表分包、贴图载入级数、混响连线、数组长度 |
| [audit_fbmod.py](skills/bf1-weapon-mod/scripts/audit_fbmod.py) | 只读检查 BF1 Frosty v5 包、直接重叠、地图 ANT、ZIP 与组合清单 |
| [audit_world.py](skills/bf1-weapon-mod/scripts/audit_world.py) | [以 AK-50 为基准验收私有武器包](skills/bf1-weapon-mod/references/world-qa.md)，检查图标、世界模型、各档索引、材质槽顺序、配件在库存和两张注册表中的对应关系、声音引用和弹容量 |
| [audit_ant.py](skills/bf1-weapon-mod/scripts/audit_ant.py) | 只读检查已解压的独立动画流，可与基线和逐图 CSV 对照 |

检查脚本仅需 Python 3.11 以上版本及标准库。完整制作仍需本地原始项目、获准使用的素材、匹配的构建工具和 Frosty 环境。仓库不附带游戏数据、成品 Mod、SDK 或原工程的构建器。文档中的 `_build/` 和 `outputs/` 均指用户的本地工程。

## 本地检查

```powershell
python -B -m unittest discover -s tests -v
python -B -X utf8 .\skills\bf1-weapon-mod\scripts\weapon_job.py init --help
python -B -X utf8 .\skills\bf1-weapon-mod\scripts\audit_motion.py --help
python -B -X utf8 .\skills\bf1-weapon-mod\scripts\audit_reload.py --help
python -B .\skills\bf1-weapon-mod\scripts\locate_fbmods.py --help
python -B .\skills\bf1-weapon-mod\scripts\audit_fbmod.py --help
python -B .\skills\bf1-weapon-mod\scripts\audit_world.py --help
python -B .\skills\bf1-weapon-mod\scripts\audit_ant.py --help
```

测试在临时目录内生成合成数据。检查通过只能证明覆盖的结构与散列符合预期。合并后的资源、菜单和实际对局需分阶段验收。

本仓库和发布包不含游戏文件、武器包、模型、贴图、动画、录音或 Frosty 本体。请使用自己拥有或获准使用的素材。
