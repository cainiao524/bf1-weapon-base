# BF1 离线武器 Mod 制作技能

`$bf1-weapon-mod` 把 BF1Offline 项目中从选槽、模型材质、动作与音效到 Frosty 交付的流程整理成可按任务调用的 Codex 技能。参考案例为 Kastov 1.1.2 与 BF4 人物 2.7.6 配套包。文档区分通用步骤、案例参数和实机反馈。

## 新增武器的前置外挂

[BF1 Weapon Link](plugin/BF1WeaponLink/README.md) 是 Frosty Mod Manager 外挂，让每把新枪各自成为独立的小包并互相共存。编译好的 DLL 在 Releases，安装方法、登记格式和验证状态见该目录的说明。

## 项目待办

[项目待办与验收条件](skills/bf1-weapon-mod/references/todo.md) 涵盖换弹卡笋动画、BF1 与 COD 枪声差异、玩家刺刀冲锋叫声消失、外部模型的狙击镜显示验证，以及完全独立添加新枪的目标。

## 安装

有仓库访问权限的用户在已登录 GitHub 的环境克隆仓库。在仓库根目录用 PowerShell 执行以下命令。若已安装，先比对版本并备份本地改动。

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
