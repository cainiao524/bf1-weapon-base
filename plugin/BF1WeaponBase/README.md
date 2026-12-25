# bf1 weapon base · 0.2

[返回项目首页](../../README.md) · [下载与安装](../../README.md#玩家安装) · [武器包登记格式](REGISTRATION.md) · [更新记录](CHANGELOG.md)

插件供 BF1Offline 和 Frosty Mod Manager 1.0.6.3 使用。它在 Frosty 应用 Mod 时处理武器包的登记记录。当前核对的数据版本为 1386013。

| 输入 | 插件行为 |
| --- | --- |
| 地图和前端的动作登记 | 为各武器追加独立动画入口，在 32 张地图及前端合并可用片段。可按剩余弹数、开镜、奔跑等状态选动作。 |
| 装备、库存和菜单登记 | 按武器键排序，将新增项目合并到共用表。 |
| 本地化 | 通过 Frosty 本地化插件处理 13 种语言的名称与说明。 |

## 升级

从 0.1beta 升级时，关闭游戏和 Frosty，用新 DLL 覆盖 `Plugins` 里的旧文件，再重新应用。武器包不用更换。

从 Weapon Link 升级时，先关闭游戏和 Frosty，把旧的 `BF1WeaponLink.dll` 移出 `Plugins`，再放入 `BF1WeaponBase.dll`。保留 `FsLocalizationPlugin.dll`。启动后在 **Installed Plugins** 核对 `bf1 weapon base`、`cainiao524` 和 `0.2`，重新应用现有武器包。DLL 应直接放入插件目录，**Import Mod** 只用于导入武器包。

## 冲突与回退

- 新旧插件会争用同一组处理器，插件目录中只能保留一份。
- 直接覆盖整份 `*_win32_antstate`、`Persistence/Inventory/Inventory`、`UI/MetaData/UIWeaponMetaData`、兵种清单或武器网络登记表的其他 Mod 可能造成冲突。逐个停用冲突包并重新应用。
- 用了 0.2 新字段的武器包不能搭配 0.1beta，合并会报未知字段。回退前先停用这些包。
- 回退时关闭游戏与 Frosty，将新 DLL 移出插件目录，恢复[原版 Weapon Link 0.4.0](https://github.com/cainiao524/bf1-weapon-base/releases/tag/weapon-link-v0.4.0) 的 DLL，再重新应用。彻底移除前应停用依赖插件的所有武器包。

## 验证范围

0.2 沿用原有登记格式和三个处理器，新增[按状态选动作](REGISTRATION.md#按状态选动作02)。DLL 显示版本为 `0.2`，Windows 数字文件版本为 `0.2.0.0`，SHA-256 为 `1f5ecc7bb025c74d332a04d79e255fec753772f4cf878b8203de0dbc85aec9b4`。

- **旧包兼容。** AK-50、JAK-12 和两个 RABBIT-31 的登记数据，分别用 0.1beta 和 0.2 合并到两份地图动画库及前端动画库，输出逐字节相同。
- **与测试构建一致。** 0.2 与发布前的本机测试构建只差版本信息。同样的登记数据，包括使用 `copy.`、`pick.` 的霰弹枪和格式 5 的步枪，两者输出逐字节相同。
- **游戏内。** 发布前的测试构建已与上述武器及霰弹枪、电锯一起进过游戏。0.2 这份 DLL 本身还没有进游戏。
- **仍待验证。** `rounds=`、`stage.` 和格式 5 只做过离线合并。特殊地图 `MP_Giant`、`MP_Alps`、`MP_Blitz` 和 `MP_London` 仍需逐张进图。

## 编译与测试

在这个目录下打开 Windows PowerShell。使用 Windows 自带的 .NET Framework 4 编译器和本地 Frosty 1.0.6.3 文件。

```powershell
.\build.ps1 -Frosty 'D:\FrostyModManager' -Tools
```

默认输出为 `bin\BF1WeaponBase.dll`。可用 `-Out` 指定构建目录。`-Tools` 会另外生成用于单份动画库验证的 `AntTool.exe`。

```powershell
.\bin\AntTool.exe .\stock_antstate.bin .\merged.bin 0 .\gun_a.bin .\gun_b.bin
```

第三个参数为 `0` 时处理地图，为 `1` 时处理前端。登记生成器和检查方法见[格式文档](REGISTRATION.md)。从仓库根目录执行 `python -B -m unittest discover -s tests -v` 即可运行合成数据测试。

在仓库根目录执行以下命令，可将已编译的 DLL 与技能整理到一个新目录。脚本只生成本地文件，不上传。

```powershell
python -B .\plugin\BF1WeaponBase\tools\package_release.py .\plugin\BF1WeaponBase\bin\BF1WeaponBase.dll .\dist\0.2
```
