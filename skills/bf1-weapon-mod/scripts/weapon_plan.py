"""Acceptance criteria for one finished BF1 weapon. Conditions are per project and per variant."""
from __future__ import annotations

from dataclasses import dataclass

LEVELS = ("files", "merge", "install", "game")
LEVEL_NAMES = dict(zip(LEVELS, ("成品", "合并", "部署", "对局")))
FEATURES = {
    "bayonet": "刺刀、冲锋与拆装",
    "per_round": "逐发装填、补弹与中断",
    "aux": "K 弹、副武器或第二射击模式",
    "bipod": "脚架和架设",
    "zoom": "多倍率、切换或可变瞄准",
    "limit": "限枪、兵种限制及 AI",
    "independent": "独立逻辑、动作入口和音效",
    "public_base": "指定公测版前置",
    "compat": "指定其他模组组合",
    "fast": "多种装填速度",
}
SPECIAL = {
    "bayonet": ("刺刀有独立解锁和模型，冲锋动作、伤害、禁用条件和卸下状态对应。", "有无刺刀各部署一次，冲锋、打断、死亡和拾取后均能恢复。"),
    "per_round": ("逐发装填有首发、循环、尾发、计数和音效，打断后不会凭空多一发。", "空仓、半仓各补多发，中途射击和切枪，检查余弹、影子与尾音。"),
    "aux": ("逐分支列出弹种、初始/最大弹量、消耗、切换、UI、持枪和音效，验证耗尽返回。", "从主模式往返、打空副模式、补给、切枪和复活，检查影子与弹药。"),
    "bipod": ("核对脚架挂点、架起条件、动画、瞄线、撤收和叠加层。", "卧姿与掩体各架设、移动撤收，检查可开火与瞄准。"),
    "zoom": ("各倍率逐项对照 FOV、灵敏度、分划、中心、时间和过渡控制器。", "在持续瞄准、射击、换弹和换枪后切换全部倍率。"),
    "limit": ("列出 kit、阵营、兵种、载具、AI 池与不受限项目，保留原有其他选择。", "目标与非目标各实测，分别记录玩家可选结果和 AI 实际用枪。"),
    "independent": ("从入口跟到独立逻辑、控制器和声音，列明保留的原生共用节点与回退。", "本枪和供体同局交替开火、切换、换弹，确认互不覆盖。"),
}


@dataclass(frozen=True)
class Gate:
    key: str
    level: str
    subject: str
    text: str
    optional: bool = False


def plan(project):
    """Sequential ids in an immutable scope. A change of scope invalidates prior sign-off."""
    out = []
    def add(key, text, level="files", optional=False):
        out.append(Gate(prefix+key, level, subject, text, optional))
    prefix, subject = "", "全项目"
    flags = set(project["features"])
    add("scope", "明确新增或替换、交付阶段、包数、功能、排除项、授权范围和保留项。写清特殊功能取舍。")
    add("baseline", "记录原工程、素材来源与署名、旧成品和配置的路径与哈希。查清能复现的构建命令和版本。")
    add("matrix", "转成逐版目标表，给出供弹、闭锁、动作、音效、瞄具、模式、世界模型、语言和兼容组合。")
    if project["route"] == "base":
        add("base", "核对实际 BF1WeaponBase.dll、Frosty 版本、处理器及新增项，记录哈希和共享表写入者。")
    else:
        add("replacement", "列出原版槽位、共用资源、私有副本、明确允许修改的基线差异和供体保留范围。")
    for i, var in enumerate(project["variants"], 1):
        prefix, subject = f"v{i}.", var["name"]
        add("identity", "核对蓝图、解锁、库存、BPB、bundle、网络双注册、命名和 GUID/RID/片段键，排除错链和漏项。")
        add("logic", "逐项比 UI、解锁、主副射击分支、备弹、膛内加一、开闭膛、射速、模式、伤害、弹道、后坐和散布。")
        add("model", "对照一人称源网格和成品，查独立件齐全、坐标、比例、单面绕序、法线、UV、接缝与透明排序。")
        add("material", "查各材质槽、色图、法线、粗糙度/高光通道、mip、徽章正反与明暗场景实图，核实引用而非仅文件名。")
        add("world", "逐级回读第三人称 LOD、距离、索引与材质，分别渲染手持、掉落、影子、菜单和远景，列出简化项。")
        add("hands", "检查实装手骨、握把、托枪、拇指、关节、袖口和相机。至少对照待机、开火、瞄准和装填的极值帧。")
        add("mechanism", "逐件追溯源父子骨、顶点、主/深度/阴影流和导出骨表，回放枪栓、保险、拉柄、扳机、卡扣及复位。")
        add("actions", "记录选择器到实际片段。覆盖持枪、取出、收起、起跑、持续跑、停跑、涉水、瞄入/出、腰射、连发、末发及打断。")
        add("reload_full", "有余弹的装填单独逐帧查拆卸、交接、插回、可开火时点、手和弹量；不可战术装填时给出原因。", optional=True)
        add("reload_empty", "空仓逐帧查补弹、闭锁/拉栓时机、可开火时点、手和弹量，确认未套用战术路径。")
        add("fire_audio", "本地核对首发、循环、尾音、室内/外、空击、切枪和机械音，对照消音状态和并发，检查静音及削波。")
        add("mag_out", "单独追战术卸匣至触发器、采样器、波形和动作帧，列出各变体时点、试听与中断风险。无此动作须说明。", optional=True)
        add("empty_audio", "独立追空仓的卸匣/装填、插回、枪栓和收尾。与有余弹路径对照，确认正常项未被误改。")
        add("remote", "第三人称枪声和换弹另查，跟踪远近声、听者、空间通道、事件、节点、选样及与本地重复风险。")
        add("fx", "对照枪口焰、烟、弹壳、弹迹、命中、挂点方向与消音状态，包含一人称和世界模型。")
        add("menu", "检查枪口朝向、轮廓、裁剪、名称、描述、改造分组、图标路径、默认选择及目标语言回退。")
        for k, sight in enumerate(var["sights"], 1):
            add(f"sight.{k:02}", f"{sight}。检查挂点、壳/镜片、镜心、准星、倍率、遮挡、开镜时间、图标和装配路径。")
        for feature in sorted(set(var.get("features", [])) | flags):
            if feature in SPECIAL:
                add(feature, SPECIAL[feature][0])
        add("merged", "回读合并后私有资源、注册、材质、库存、改造项和语言，对照本版文件及原版供体保留项。", "merge")
        add("maps", "对照地图清单及前端，读回实际控制器、动作样本、声画计时、备用格式、缓冲区与其他枪的回退。", "merge")
        add("spawn", "实测菜单、切换改件、部署、复活、换枪、供体与队友，区分崩溃和退回菜单。记录地图及配装。", "game")
        add("motion", "实测站蹲趴、低头跑、浅水、腰射/瞄射连发、末发、枪栓和回正。检查双手、袖口、后坐与特效。", "game")
        add("tactical_live", "留有余弹连续换弹，单独记录卸匣声、装回声、卡扣、打断恢复及弹数。", "game", True)
        add("empty_live", "打空换弹反复测试，单独记录卸匣、插回、枪栓、声音、恢复开火和弹数。", "game")
        add("world_live", "第三方视角或 AI 实测队友开火/换弹、远近声、掉落拾取、影子与远近 LOD。", "game")
        for k, sight in enumerate(var["sights"], 1):
            add(f"sight_live.{k:02}", f"{sight}。保存改件、进局部署、开镜射击，对照准星和弹着，切枪复活后复查。", "game")
        for feature in sorted(set(var.get("features", [])) | flags):
            if feature in SPECIAL:
                add(feature+"_live", SPECIAL[feature][1], "game")
    prefix, subject = "", "全项目"
    if "fast" in flags:
        add("speed", "对照所有装填速度的实装动作、装弹事件、射击逻辑、可打断时点与声音，列出共用和差异。")
    add("delta", "逐条处置错误和警告。比较旧包与新包的增删改，保存未改资源、特殊分支和其他变体的回归证据。")
    add("release", "核对一版一名、依赖、顺序、绝对路径、哈希、清单与说明，列明实测缺口、备份和回退办法。")
    add("clean", "用临时空组合加必要前置合并，记录处理器、输出清单和 SDK 读回。独立包分别测，依赖包按最小组合测。", "merge")
    if len(project["variants"]) > 1 or "compat" in flags:
        add("combo", "按目标全顺序合并，逐条核实所有共享写入的最终内容，检查其他武器、人物、语音和原版回归。", "merge")
    if "public_base" in flags:
        add("public", "对指定公测 DLL 单独记录哈希、隔离环境和合并读回结果，区分安装版。", "merge")
    add("selected", "有本次部署授权、备份和回滚方案。核对导入哈希、管理器配置、启用状态、顺序和未改其他包。", "install")
    add("live", "核对本次进程、实际 -dataPath、mods.json、CAS/SDK 回读、地图和日志。用户自测时标清证据来源。", "game")
    add("fallback", "不同地图复测普通与备用格式，检查一把原版枪和指定共存组合。保留用户反馈和未复现项。", "game")
    return sorted(out, key=lambda g: LEVELS.index(g.level))

