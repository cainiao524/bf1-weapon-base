# BF1 Weapon Link

《战地 1》**离线版**新增武器 Mod 的前置外挂，供 Frosty Mod Manager 1.0.6.3 使用。每把新枪做成独立的 `.fbmod`，只带自己的内容。套用时由外挂分配动画栏位，并把多把枪合并进 32 张地图的动画库、前端动画库、装备清单、库存表、菜单和 13 种语言。

没有这个前置时，每个新增武器的 Mod 都要自带整份地图动画库和菜单，体积大，而且会互相覆盖。

> 仅供离线游玩。只针对数据版本 1386013 做过核对。

## 安装

1. 关闭游戏和 Frosty Mod Manager。
2. 从 Releases 下载压缩包，把 `BF1WeaponLink.dll` 复制到 Frosty 的 `Plugins` 文件夹。原有的 `FsLocalizationPlugin.dll` 必须保留。
3. 启动 Frosty，再用 Import Mod 导入武器包，然后套用。

DLL 是外挂，**不能用 Import Mod 导入**，否则会显示「File is not a valid Frosty Mod」。更新外挂时直接覆盖旧文件，并重新套用。

移除时先停用所有依赖它的武器包并重新套用，再删除 DLL。没有外挂时不要启用这些武器包。

### 冲突

外挂会接管下列资源，不能与直接覆盖它们的 Mod 同时使用：

- 各地图和前端的 `*_win32_antstate`
- `Persistence/Inventory/Inventory`、`UI/MetaData/UIWeaponMetaData`
- 兵种装备清单 `gameplay/kits/*` 和两份武器网络登记表

只改人物、地图外观或语音的 Mod 通常不受影响。套用时内存峰值约 7–10 GB。

## 验证状态

| 项目 | 结果 |
| --- | --- |
| 32 张地图与前端动画库的合并、结构检查 | 通过 |
| 五把枪加人物包、语音包的 Frosty 隔离合并与回读 | 通过 |
| 进入游戏，新枪第一人称动画正常，Bot 可使用 | 用户实测（亚眠等图） |
| `MP_Giant`、`MP_Alps`、`MP_Blitz`、`MP_London` 进图 | 仅文件检查 |
| 0.4.0 的 `mute.` 字段 | 仅文件检查 |
| 多把新枪同时使用、换图与重生 | 仅文件检查 |

## 给武器作者

共三种登记，都放在武器包对应资源的自定义处理器记录里。套用时按 `name` 排序合并，彼此不覆盖。

### 动画（RES 处理器 `0x51A3C853`）

32 份地图动画库和 1 份前端动画库各放一条记录，内容相同，可共用同一份载荷。载荷由三段组成：

```
UTF-8 文字登记 + 一个 0 字节 + deflate 压缩的片段流
```

片段流沿用原版武器独立动画包的格式（`GD.STRMb`）。用 [tools/registration.py](tools/registration.py) 生成和检查：

```powershell
python -B .\tools\registration.py pack .\my_gun.txt .\my_gun.ant .\my_gun.bin
python -B .\tools\registration.py show .\my_gun.bin
```

文字部分示例：

```
format=4
name=MY_GUN                                  唯一名称
template=BerettaM1918                        套用哪把原版枪的动作结构
root=<32 位十六进制>                          武器蓝图使用的第一人称入口键
clip.ReloadClipFull=<32 位十六进制>,206       片段键，播放长度（每秒 60 刻）
alt.FireLoop_WeaponParts=<32 位十六进制>      同一动作的 RAW 替代片段
```

- 播放长度为 2 ×（帧数 − 1）。写 0 表示沿用模板。
- 没列出的动作沿用模板的原版动画。**默认只登记换弹片段**，其余交给模板，也不写 `mute.`。100 把原版武器的动作名称、长度和选择器见 [templates.json](templates.json)。
- 上面四张特殊地图不支持全部片段格式。非 RAW 片段请提供 `alt.`，外挂只在需要时使用。[tools/raw_standins.py](tools/raw_standins.py) 可以生成，依赖 numpy。
- 武器自己的 `AntStateAsset` 改指向 72 字节空流，`ChunkSize` 写 72，与没有独立流的原版武器一致。

可选字段：

| 字段 | 作用 |
| --- | --- |
| `use.<选择器>=<武器>` | 这个动作位置改用另一把原版武器的结构 |
| `loop.<片段>=开始,循环起点,循环终点` | 循环节点的时间点。**循环起点不能用来跳过前段**，实测会整段重播 |
| `warp.<片段>=旧:新,旧:新` | 时间标记的对应关系。不写时按长度等比例调整 |
| `tag.<片段>/<信号>=开始,长度` | 单独指定一个时间标记 |
| `class=<武器>` | 改用另一把原版武器的动画类型 |
| `mute.<动画层>/<格位>=1` | 这把枪不套用某个共用的叠加层，其他武器不变（0.4.0）。默认不写，涉水抬枪保留原版 |
| `preview=<武器>` | 主菜单预览使用的模板，默认与 `template` 相同 |

### 共用表（EBX 处理器）

文字格式，每行一条指令，说明见 [src/Ebx.cs](src/Ebx.cs) 开头：

- `refs=` 在外部引用数组末尾追加项目，用于兵种清单和网络登记表
- `row=` 追加一条普通结构，用于库存表
- `item=` 追加一个对象，用于菜单

### 文字

沿用 Frosty 本地化处理器的格式。外挂逐个语言处理，避免并行写入时随机失败。

## 编译

需要 Windows 自带的 .NET Framework 4 编译器和一份 Frosty Mod Manager。仓库不附带 Frosty 的文件。

```powershell
.\build.ps1 -Frosty 'D:\FrostyModManager' -Tools
```

`-Tools` 另外生成 `AntTool.exe`，可以在不启动 Frosty 的情况下合并单份动画库：

```powershell
.\bin\AntTool.exe .\stock_antstate.bin .\merged.bin 0 .\gun_a.bin .\gun_b.bin
```

第三个参数 0 表示地图，1 表示前端。

## 不包含的内容

仓库和发布包只有外挂与工具，不含任何游戏档案、武器模型、贴图、动作或声音。武器包需由作者使用有权使用的素材自行制作。
