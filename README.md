# BF1 Weapon Link 前置插件与武器 Mod 制作技能

本项目面向《战地 1》离线版，提供 Frosty Mod Manager 1.0.6.3 插件和 Codex 制作技能。已核对的数据版本为 1386013。下载包不含武器 Mod、游戏素材或 Frosty 本体。

**[下载插件与技能合并包](https://github.com/cainiao524/bf1-weapon-mod-skill/releases/download/weapon-link-v0.4.0/BF1-Weapon-Link-0.4.0-with-Skill.zip)** · [只下载插件](https://github.com/cainiao524/bf1-weapon-mod-skill/releases/download/weapon-link-v0.4.0/BF1-Weapon-Link-0.4.0.zip) · [0.4.0 预发布说明与校验值](https://github.com/cainiao524/bf1-weapon-mod-skill/releases/tag/weapon-link-v0.4.0)

## 安装前置插件

1. 关闭游戏和 Frosty，解压下载包。
2. 将 `BF1WeaponLink.dll` 复制到 Frosty 的 `Plugins` 文件夹。合并包中的 DLL 位于 `1-Plugin`。保留原有的 `FsLocalizationPlugin.dll`。
3. 启动 Frosty，用 Import Mod 导入另行取得的兼容武器 `.fbmod` 并套用。DLL 不能用 Import Mod 导入。

只玩游戏无需安装 Codex 技能。[BF1 Weapon Link](plugin/BF1WeaponLink/README.md) 在套用时为每个兼容武器包分配动画栏位并合并菜单。使用前请查看[冲突说明](plugin/BF1WeaponLink/README.md#冲突)。0.4.0 仍在预发布阶段，涉水动作、四张特殊地图和多把新枪共存还需要实机验证。

## 制作武器 Mod

`$bf1-weapon-mod` 涵盖模型、材质、动画、声音与打包验证。参考案例包括 Kastov 1.1.2 与 BF4 人物 2.7.6 配套包。新增武器默认只换换弹动作，其余沿用 BF1 原版动画，并保留涉水抬枪，详见[默认动作](skills/bf1-weapon-mod/SKILL.md#新增武器的默认动作)。查看[制作技能](skills/bf1-weapon-mod/SKILL.md)、[新增武器规则](skills/bf1-weapon-mod/references/weapon-link.md)和[项目待办与验收条件](skills/bf1-weapon-mod/references/todo.md)。

### 安装 Codex 技能

解压合并包，或[下载仓库源码](https://github.com/cainiao524/bf1-weapon-mod-skill/archive/refs/heads/main.zip)后解压。在包含 `skills` 文件夹的目录中打开 PowerShell，执行以下命令。若已安装，请先比对版本并备份本地改动。

```powershell
$base = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$skills = Join-Path $base 'skills'
$target = Join-Path $skills 'bf1-weapon-mod'
if (Test-Path -LiteralPath $target) { throw "已存在 $target" }
New-Item -ItemType Directory -Path $skills -Force | Out-Null
Copy-Item -LiteralPath '.\skills\bf1-weapon-mod' -Destination $target -Recurse
```

重新启动 Codex 或打开能识别新技能的会话。在相应项目目录下给出素材路径、目标变体、期望保留项和交付范围。例如

> $bf1-weapon-mod 检查这两份 fbmod 和同名 ZIP，确认会不会覆盖自订页、有没有打包地图动画。只读检查，不部署。

> $bf1-weapon-mod 用本地提供的素材替换指定变体。先追踪第一人称控制器和独立动画流，保留原版第三人称。输出一个测试包，列出需要进游戏验证的项目。

## 内容

| 入口 | 用途 |
| --- | --- |
| [SKILL.md](skills/bf1-weapon-mod/SKILL.md) | 任务选择、构建顺序、验收依据 |
| [模型、贴图与声音](skills/bf1-weapon-mod/references/assets.md) | 骨架绑定、LOD、图集、音频事件与回读 |
| [独立动画](skills/bf1-weapon-mod/references/animation.md) | 主库与外部流、控制器、时序和第三人称 |
| [自订菜单](skills/bf1-weapon-mod/references/menu.md) | 合并前端数据库、离线清单、人物兼容 |
| [新增武器与前置外挂](skills/bf1-weapon-mod/references/weapon-link.md) | 新增入口、动画叠加、菜单与声音的已知规则 |
| [生成、部署与排查](skills/bf1-weapon-mod/references/release.md) | 旧地图版与独立版、验证命令、故障定位、回退 |
| [audit_fbmod.py](skills/bf1-weapon-mod/scripts/audit_fbmod.py) | 只读检查 BF1 Frosty v5 包、直接重叠、地图 ANT、ZIP 与组合清单 |
| [audit_ant.py](skills/bf1-weapon-mod/scripts/audit_ant.py) | 只读检查已解压的独立动画流，可与基线和逐图 CSV 对照 |

检查脚本仅需 Python 3.10 以上版本及标准库。完整制作仍需本地原始项目、获准使用的素材、匹配的构建工具和 Frosty 环境。仓库不附带游戏数据、成品武器 Mod、SDK 或原工程的构建器。文档中的 `_build/` 和 `outputs/` 均指用户的本地工程。

## 本地检查

```powershell
python -B -m unittest discover -s tests -v
python -B .\skills\bf1-weapon-mod\scripts\audit_fbmod.py --help
python -B .\skills\bf1-weapon-mod\scripts\audit_ant.py --help
```

测试在临时目录内生成合成数据。检查通过只能证明覆盖的结构与散列符合预期。合并后的资源、菜单和实际对局需分阶段验收。
