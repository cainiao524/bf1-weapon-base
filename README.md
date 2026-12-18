# bf1 weapon base

《战地 1》离线版新增武器的 Frosty 前置插件与制作技能。插件在应用 Mod 时合并兼容武器的动画、装备清单、菜单和本地化数据。每把枪可以单独启用。

**[下载 BF1WeaponBase.dll](https://github.com/cainiao524/bf1-weapon-base/releases/download/0.1beta/BF1WeaponBase.dll)** · [插件与制作技能合并包](https://github.com/cainiao524/bf1-weapon-base/releases/download/0.1beta/bf1-weapon-base-0.1beta-with-skill.zip) · [0.1beta 发行说明](https://github.com/cainiao524/bf1-weapon-base/releases/tag/0.1beta) · [SHA-256](https://github.com/cainiao524/bf1-weapon-base/releases/download/0.1beta/SHA256SUMS.txt)

适用于 Frosty Mod Manager 1.0.6.3，已核对 BF1Offline 数据版本 1386013。只玩游戏时下载 DLL 即可。武器包需另行取得。

## 玩家安装

1. 关闭游戏和 Frosty。如果装过 BF1 Weapon Link，将旧的 `BF1WeaponLink.dll` 移出 Frosty 的 `Plugins` 文件夹。请保留 `FsLocalizationPlugin.dll`。
2. 将 `BF1WeaponBase.dll` 放入 `Plugins`。使用合并包时，文件在 `1-Plugin` 里。
3. 重新打开 Frosty，进入 **Installed Plugins**。核对下表，并确认右侧显示勾号。
4. 在 **Available Mods** 中使用 **Import Mod** 导入兼容的 `.fbmod`，应用后启动离线游戏。一次只启用同一把枪的一个版本。

| Name | Author | Version |
| --- | --- | --- |
| bf1 weapon base | cainiao524 | 0.1beta |

新旧 DLL 会注册同一组处理器，不能同时启用。已有的 Weapon Link 0.4.0 格式武器包可继续使用。[冲突与回退](plugin/BF1WeaponBase/README.md#冲突与回退)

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

要使用最新制作经验，请下载[主分支源码](https://github.com/cainiao524/bf1-weapon-base/archive/refs/heads/main.zip)。0.1beta 合并包内的技能保留发布时的内容。解压后，在包含 `skills` 的目录打开 PowerShell，执行以下命令。已有同名目录时脚本会停下，请先比对本地改动。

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

本仓库和发布包不含游戏文件、武器包、模型、贴图、动画、录音或 Frosty 本体。请使用自己拥有或获准使用的素材。
