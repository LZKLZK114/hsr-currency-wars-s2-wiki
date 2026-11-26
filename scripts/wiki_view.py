"""Project imported evidence into player-facing Wiki records."""

import re


CODE_FIELDS = {
    "客户端编号", "配置编号", "客户端费用字段", "客户端图鉴标记", "简中文本编号",
    "技能编号", "前台技能编号", "后台技能编号", "后台技能参数", "改动技能",
    "触发", "参数", "效果参数", "各级参数", "参数槽", "客户端节点类型",
    "优先适配员工编号", "奇遇配置编号", "事件编号", "奇遇编号", "选项编号",
    "图鉴组", "名称来源", "待核字段", "来源范围", "来源标注的初次实装版本",
}
FIELD_NAMES = {
    "客户端类型": "装备类别", "客户端基础属性": "装备属性", "客户端激活方式": "激活方式",
    "MinionProgressValue": "普通敌人进度", "EliteProgressValue": "精英敌人进度",
    "BossProgressValue": "首领进度", "TotalTurn": "战斗轮数",
    "ThresholdPosition": "通关进度门槛", "ThresholdFailGlobalHPLose": "未达标时扣除小队生命",
    "ThresholdPassBasicGlobalHPLose": "达到基础门槛时扣除小队生命",
    "AvatarReviveDelayLose": "复活延后比例", "Quality": "档位品质",
    "Progress": "段内进度", "DivisionLevel": "职级等级", "DivisionName": "职级名称",
    "LevelBaseHPMultiRatio": "敌方生命倍率", "LevelBaseAttackMultiRatio": "敌方攻击倍率",
    "WeeklyScoreModify": "周期积分倍率", "ExpModify": "晋升点倍率",
    "Score": "所需积分", "WeeklyScore": "周期积分", "Exp": "晋升点",
}
GAME_VALUES = {
    "GreaterEqualThan": "达到所需人数即可激活", "Equal": "必须恰好达到所需人数",
    "EqualTo": "必须恰好达到所需人数", "Always": "满足专属条件时激活",
    "Bronze": "青铜", "Silver": "白银", "Gold": "黄金", "Colorful": "棱彩",
    "Red": "红色", "Prismatic": "棱彩", "Rainbow": "棱彩",
}
ATTRIBUTE_NAMES = {
    "ExtraAllDamageTypeAddedRatio4": "角色伤害补正", "ExtraHPAddedRatio2": "生命增幅",
    "ExtraSpeedAddedRatio2": "速度增幅", "ExtraInitSP": "初始能量", "ExtraComboRate": "连击率",
    "ExtraFrontPowerAddedRatio1": "前台强度", "ExtraBackPowerAddedRatio1": "后台强度",
    "ExtraSpeedAddedRatio1": "速度增幅", "ExtraHPAddedRatio1": "生命增幅",
    "ExtraAllDamageTypeAddedRatio1": "伤害增幅", "ExtraLuckChance": "幸运一击率",
    "ExtraLuckDamage": "幸运一击伤害", "ExtraHealingAddedRatio": "治疗强度",
    "ExtraShieldAddedRatio": "护盾强度", "ExtraAttackAddedRatio1": "攻击力增幅",
}
SOURCE_NAMES = {
    "RoleBasicInfo": "员工名册", "RoleStar": "升星规则", "RoleSkillDisplay": "赋能名称",
    "FrontSkill": "前台技能", "BackBESkillConfig": "后台技能", "BackRoleRank": "星魂",
    "TraitBasicInfo": "羁绊规则", "TraitLayer": "羁绊档位", "SeasonItem": "装备与道具名册",
    "Equipment": "装备效果", "CraftConfig": "装备合成", "Augment": "投资策略",
    "SeasonAugment": "赛季投资策略名单", "PortalBuff": "投资环境", "SeasonPortal": "赛季投资环境名单",
    "SpotLight": "主角光环", "PetPal": "奇遇伙伴", "PetPalEff": "奇遇效果",
    "PetPalEffHandBook": "奇遇图鉴", "BonfireEvent": "幕后茶歇", "CampSeason": "竞争对手",
    "AffixConfig": "敌人词缀", "Talent": "常驻优势", "SeasonTalent": "赛季优势",
    "LevelV2": "商店等级", "Stage": "战斗规则", "NodeTypeShow": "局内节点",
    "DivisionInfo": "职级分段", "DivisionStage": "职级关卡", "ScoreReward": "周期积分",
    "HandBookReward": "图鉴奖励", "SeasonGuideQuest": "赛季引导",
}
PERCENT_FIELDS = {
    "前台强度", "后台强度", "生命增幅", "速度增幅", "伤害增幅", "连击率", "攻击力增幅",
    "幸运一击率", "幸运一击伤害", "治疗强度", "护盾强度", "弱点击破效率", "伤害减免",
    "通关进度门槛", "复活延后比例", "角色伤害补正",
}
DROP_FACTS = {
    "赛季敌人编号", "结算资源编号", "图鉴组织", "装备效果参数", "效果数据",
    "数值摘录", "配置中的数值", "S2 客户端羁绊", "赋能／技能名",
}
CODE_LOCATOR = re.compile(r"^配置 ID\s")
STAR_LABEL = re.compile(r"^(\d+) 星 · (\d+)$")
HAS_HAN = re.compile(r"[\u3400-\u9fff]")


def percent(value):
    return f"{value * 100:.8g}%" if type(value) in (int, float) else value


def visible(value):
    return value is not None and value != "" and value != [] and value != {}


def clean_value(value, field=""):
    if isinstance(value, dict):
        if "PropertyType" in value:
            key = ATTRIBUTE_NAMES.get(value["PropertyType"], value["PropertyType"])
            if HAS_HAN.search(key):
                return {key: clean_value(value.get("Value", 0), key)}
            return {}
        result = {}
        for key, item in value.items():
            if key in CODE_FIELDS:
                continue
            label = FIELD_NAMES.get(key, key)
            if HAS_HAN.search(label) or label.isdecimal():
                cleaned = clean_value(item, label)
                if visible(cleaned):
                    result[label] = cleaned
        return result
    if isinstance(value, list):
        return [item for raw in value if visible(item := clean_value(raw, field))]
    if isinstance(value, str):
        return GAME_VALUES.get(value, value if HAS_HAN.search(value) or not value.isascii()
                               or re.fullmatch(r"[+\d%.× /-]+", value) else None)
    return percent(value) if field in PERCENT_FIELDS else value


def add_fact(entry, label, value, source_id):
    if visible(value):
        entry["facts"].append(dict(label=label, value=value, sourceId=source_id, locator=""))


def keep_build_entry(entry):
    return not (
        entry["name"].startswith("战斗规则 · ")
        or entry["name"] in {"S2 赛季模块", "图鉴任务配置", "赛季引导任务配置"}
    )


def clean_entry(entry):
    old_props = entry["properties"]
    props = clean_value(old_props)
    if "客户端" in props.get("赛季归属", ""):
        props["赛季归属"] = props["赛季归属"].replace("4.7 客户端", "4.7").replace("客户端", "")
    entry["properties"] = props
    for citation in entry["sources"]:
        if CODE_LOCATOR.match(citation.get("locator", "")):
            citation["locator"] = ""
    facts = []
    drop_raw_params = entry["categoryId"] in ("aura", "strategy")
    for fact in entry["facts"]:
        label = fact["label"]
        if label.startswith("S1") or label in DROP_FACTS or (drop_raw_params and label == "效果参数与关键词"):
            continue
        value = clean_value(fact["value"])
        if not visible(value):
            continue
        if matched := STAR_LABEL.fullmatch(label):
            number, variant = matched.groups()
            cost = {"151112": "4", "151122": "5", "151132": "7"}.get(variant)
            if cost in ("4", "5") and number != "1":
                continue
            label = f"{cost} 费形态 · {number} 星" if cost else f"{number} 星"
        elif label.endswith(" · 客户端配置"):
            label = label.removesuffix(" · 客户端配置")
        if CODE_LOCATOR.match(fact.get("locator", "")):
            fact["locator"] = ""
        cleaned = {**fact, "label": label, "value": value}
        if cleaned not in facts:
            facts.append(cleaned)
    entry["facts"] = facts


def link_advantage_nodes(entries):
    nodes = {entry["properties"]["客户端编号"]: entry for entry in entries.values()
             if entry["categoryId"] == "talent" and "客户端编号" in entry["properties"]}
    for kind, source in (("赛季天赋", "client-SeasonTalent"), ("常驻天赋", "client-Talent")):
        codes = sorted(code for code, entry in nodes.items() if entry["properties"]["类型"] == kind)
        if not codes:
            continue
        overview = entries[f"s2:talent:{kind[:2]}优势布局"]
        overview["relations"].append(dict(targetId=nodes[codes[0]]["id"], type="起始节点"))
        costs = [nodes[code]["properties"]["解锁成本"] for code in codes]
        add_fact(overview, "节点数", len(codes), source)
        add_fact(overview, "配置成本合计", sum(costs), source)
        add_fact(overview, "成本分布", {f"{cost}／节点": costs.count(cost) for cost in sorted(set(costs))}, source)
        for sequence, code in enumerate(codes, 1):
            entry = nodes[code]
            props = entry["properties"]
            props["图鉴序号"] = f"{kind[:2]} {sequence:02d}"
            neighbors = props.pop("前置节点", []) + props.pop("后续节点", [])
            for neighbor in dict.fromkeys(neighbors):
                entry["relations"].append(dict(targetId=nodes[neighbor]["id"], type="布局连线"))
            entry["facts"] = [fact for fact in entry["facts"] if fact["label"] != "效果参数与关键词"]


def project(entries, sources, notes):
    entries.pop("s2:rank:赛季初始职级", None)
    for key in list(entries):
        if not keep_build_entry(entries[key]):
            del entries[key]
    link_advantage_nodes(entries)
    for source in sources.values():
        if source["kind"] == "client":
            suffix = source["id"].removeprefix("client-")
            source["title"] = "4.7 游戏数据 · " + SOURCE_NAMES.get(suffix, "玩法资料")

    for entry in entries.values():
        entry["relations"] = [r for r in entry["relations"] if r["targetId"] in entries]
        clean_entry(entry)
        category = entry["categoryId"]
        name = entry["name"]
        if category in ("character", "empowerment") and name in notes["roles"]:
            overview, pairing, *positions = notes["roles"][name]
            entry["summary"] = overview
            entry["sources"].append({"sourceId": "client-RoleStar", "locator": ""})
            add_fact(entry, "羁绊与装备联动", pairing, "client-RoleStar")
            for position, mechanic in zip(("前台赋能", "后台赋能"), positions):
                add_fact(entry, position, mechanic, "client-RoleStar")
            if name == "星神★阿哈":
                add_fact(entry, "费用形态", "4 费、5 费、7 费", "bw-bond-幻乐之主")
        if category == "bond" and name in notes["bonds"]:
            entry["summary"] = notes["bonds"][name]
        if category == "equipment" and name in notes["equipment"]:
            entry["summary"] = notes["equipment"][name]
            entry["sources"].append({"sourceId": "client-Equipment", "locator": ""})

    names = {entry["name"] for entry in entries.values() if entry["categoryId"] == "character"}
    if names != set(notes["roles"]):
        raise ValueError(f"Character notes mismatch: {sorted(names ^ notes['roles'].keys())}")
    used_sources = {citation["sourceId"] for entry in entries.values() for citation in entry["sources"] + entry["facts"]}
    return {key: source for key, source in sources.items() if key in used_sources}
