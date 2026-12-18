# 武器包登记格式

[插件说明](README.md) · [制作技能](../../skills/bf1-weapon-mod/SKILL.md)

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

下面的字段表展示登记结构。制作时请移除行尾解释，并用自己的 32 位十六进制键替换占位符。

```
format=4
name=MY_GUN                                  唯一名称
template=BerettaM1918                        套用哪把原版枪的动作结构
root=<32 位十六进制>                          武器蓝图使用的第一人称入口键
clip.ReloadClipFull=<32 位十六进制>,206       片段键，播放长度（每秒 60 刻）
alt.ReloadClipFull=<32 位十六进制>           同一动作的 RAW 替代片段
```

- 播放长度为 2 ×（帧数 − 1）。写 0 表示沿用模板。
- 没列出的动作沿用模板的原版动画。**默认只登记换弹片段**，其余交给模板，也不写 `mute.`。100 把原版武器的动作名称、长度和选择器见 [templates.json](templates.json)。
- MP_Giant、MP_Alps、MP_Blitz、MP_London不支持全部片段格式。非 RAW 片段请提供 `alt.`，插件只在需要时使用。[tools/raw_standins.py](tools/raw_standins.py) 可以生成，依赖 numpy。
- 武器自己的 `AntStateAsset` 改指向 72 字节空流，`ChunkSize` 写 72，与没有独立流的原版武器一致。

可选字段：

| 字段 | 作用 |
| --- | --- |
| `use.<选择器>=<武器>` | 这个动作位置改用另一把原版武器的结构 |
| `loop.<片段>=开始,循环起点,循环终点` | 循环节点的时间点。**循环起点不能用来跳过前段**，实测会整段重播 |
| `warp.<片段>=旧:新,旧:新` | 时间标记的对应关系。不写时按长度等比例调整 |
| `tag.<片段>/<信号>=开始,长度` | 单独指定一个时间标记 |
| `class=<武器>` | 改用另一把原版武器的动画类型 |
| `mute.<动画层>/<格位>=1` | 这把枪不套用某个共用的叠加层，其他武器不变。默认不写，涉水抬枪保留原版 |
| `preview=<武器>` | 主菜单预览使用的模板，默认与 `template` 相同 |

### 共用表（EBX 处理器）

文字格式，每行一条指令，说明见 [src/Ebx.cs](src/Ebx.cs) 开头：

- `refs=` 在外部引用数组末尾追加项目，用于兵种清单和网络登记表
- `row=` 追加一条普通结构，用于库存表
- `item=` 追加一个对象，用于菜单

### 文字

沿用 Frosty 本地化处理器的格式。插件逐个语言处理，避免并行写入时随机失败。
