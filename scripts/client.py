"""Normalize the S2 release configuration from a public client-data mirror."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from html import unescape
import json
from pathlib import Path
import re
from urllib.request import ProxyHandler, build_opener

from ingest import Collection, ROOT, stable_id

COMMIT = "25cf028e97b54a640c674bd8ce0c8a4d65805c8d"
MIRROR = "https://git.yuuki.me/Backup/StarRail_Data"
SEASON = 2
DIRECTORY = ROOT / ".cache" / "client"
PROPERTY = {
    "ExtraFrontPowerAddedRatio1": "前台强度", "ExtraBackPowerAddedRatio1": "后台强度",
    "ExtraSpeedAddedRatio1": "速度增幅", "ExtraHPAddedRatio1": "生命增幅",
    "ExtraAllDamageTypeAddedRatio1": "伤害增幅", "ExtraLuckChance": "幸运一击率",
    "ExtraLuckDamage": "幸运一击伤害", "ExtraInitSP": "初始能量",
}
QUALITY = {"Silver": "银色", "Gold": "金色", "Colorful": "棱彩", "Prismatic": "棱彩",
           "Rainbow": "棱彩", "Bronze": "青铜"}
TYPES = {"Basic": "简易装备", "Craftable": "进阶装备", "Radiant": "特权装备",
         "Emblem": "羁绊星徽", "Hack": "骇客改件", "Food": "餐品改件",
         "Trailblaze": "列车改件", "SpotLightEquip": "主角光环改件", "Material": "合成材料",
         "Intrinsic": "固有装备", "Crown": "冠冕", "Trash": "废弃道具", "GoldTrash": "黄金废弃道具",
         "Other": "其他装备"}
LEXICON = ("战斗开始", "回合开始", "击破", "追击", "反击", "连击", "普攻", "终结技", "群攻",
           "受到攻击", "伤害增幅", "伤害减免", "速度增幅", "幸运一击", "能量", "战技点",
           "持续伤害", "经验", "金币", "小队生命", "完美通关", "节点", "刷新", "首领",
           "装备", "星徽", "羁绊", "主角", "免伤", "虚弱", "护盾", "治疗", "升星",
           "战斗失败", "完胜", "免费刷新", "投影仪", "伙伴", "溢出", "利息", "倒计时")

TABLES = (
    "AffixConfig", "Augment", "BackBESkillConfig", "BackRoleExRank", "BackRoleRank",
    "BonfireEvent", "BonfireEventOption", "Camp", "CampSeason", "Consumables", "CraftConfig",
    "DivisionInfo", "DivisionStage", "Equipment", "EquipMazebuff", "FrontSkill", "HandBookReward", "Items",
    "LevelV2", "NodeTemplate", "NodeTypeShow", "PetPal", "PetPalEff", "PetPalEffHandBook",
    "PlayerLevel", "PortalBuff", "RoleBasicInfo", "RolePropertyConfig", "RoleRecomSpotLight",
    "RoleSkillDisplay", "RoleStar", "ScoreReward",
    "SeasonAugment", "SeasonCraft", "SeasonExpScore", "SeasonGuideQuest", "SeasonItem",
    "SeasonModule", "SeasonPortal", "SeasonTalent", "SpotLight", "SpotLightTag", "Stage", "StageRoute",
    "SubTraitBasicInfo", "Talent", "TraitAstropolis", "TraitBasicInfo", "TraitLayer", "TraitMazebuff",
)


def flatten(value):
    if isinstance(value, dict):
        if set(value) == {"Value"}:
            return value["Value"]
        return {PROPERTY.get(k, k): flatten(v) for k, v in value.items()}
    if isinstance(value, list):
        return [flatten(v) for v in value]
    return value


def markup(value):
    return re.sub(r"<[^>]+>", "", unescape(value or "")).replace("\\n", " ").strip()


def norm(value):
    return re.sub(r"[\s•·・]", "", value).replace("＆", "&").casefold()


def download(directory):
    directory.mkdir(parents=True, exist_ok=True)
    paths = ["ExcelOutput/AvatarConfig.json", "TextMap/TextMapCHS.json"]
    paths += [f"ExcelOutput/GridFight{table}.json" for table in TABLES]
    opener = build_opener(ProxyHandler({}))

    def fetch(path):
        target = directory / path.rsplit("/", 1)[-1]
        url = f"{MIRROR}/raw/commit/{COMMIT}/{path}"
        with opener.open(url, timeout=45) as response:
            payload = response.read()
        json.loads(payload)
        stage = target.with_suffix(".download")
        stage.write_bytes(payload)
        stage.replace(target)

    with ThreadPoolExecutor(max_workers=5) as workers:
        list(workers.map(fetch, paths))


class ClientData:
    def __init__(self, directory):
        self.directory = directory
        self.records = {}
        self.book = Collection()
        self.texts = self.read("TextMapCHS")
        index = {}
        for file in ("imported.json", "reference-index.json", "editorial.json"):
            raw = json.loads((ROOT / "data" / file).read_bytes())
            for entry in raw["entries"] if isinstance(raw, dict) else raw:
                name = entry.get("name")
                if name:
                    category = entry["id"].split(":")[1]
                    index[(category, norm(name))] = entry["id"]
        self.existing = index

    def read(self, table):
        if table not in self.records:
            file = self.directory / f"{table}.json"
            self.records[table] = json.loads(file.read_bytes()) if file.exists() else []
        return self.records[table]

    def rows(self, table):
        value = self.read("GridFight" + table)
        return list(value.values()) if isinstance(value, dict) else value

    def translation(self, value):
        if isinstance(value, dict):
            value = self.texts.get(str(value.get("Hash")), "")
        return markup(value)

    def season_rows(self, table):
        return [row for row in self.rows(table) if row.get("SeasonID") == SEASON]

    def source(self, table):
        return self.book.source("client-" + table, "4.7 客户端镜像 · " + table,
                                f"{MIRROR}/src/commit/{COMMIT}/ExcelOutput/GridFight{table}.json",
                                "client", revision=COMMIT[:10])

    def entry(self, category, name, table, row_id, props, disambiguate=False):
        lookup = category, norm(name)
        identifier = self.existing.get(lookup, stable_id(category, name))
        if disambiguate and identifier in self.book.entries:
            identifier = stable_id(category, f"{name}/{row_id}")
        key = identifier.split(":", 2)[-1]
        if lookup in self.existing and not disambiguate:
            name = key if "/" not in key else name
        return self.book.add(category, name, self.source(table), f"配置 ID {row_id}",
                             properties=props, verification="client", key=key)

    def note(self, entry, label, value, table, row_id):
        self.book.fact(entry, label, flatten(value), self.source(table), f"配置 ID {row_id}")

    def effect(self, entry, row, table, description, params="EffectParamList"):
        raw = row.get(description)
        text = self.translation(raw)
        values = flatten(row.get(params, []))
        config_id = row.get("ID", row.get("SkillID", row.get("RankID")))
        details = {}
        if values:
            details["参数槽"] = values
        if isinstance(raw, dict) and "Hash" in raw:
            details["简中文本编号"] = str(raw["Hash"])
        terms = [word for word in LEXICON if word in text]
        terms += [name for name in re.findall(r"[【〖]([^】〗]{1,18})[】〗]", text) if "#" not in name]
        if terms:
            details["机制关键词"] = list(dict.fromkeys(terms))
        literals = re.findall(r"(?<![#\d])\d+(?:\.\d+)?(?:%|费|星|回合|金币|点|次|层|级|件|节点)", text)
        if literals:
            details["固定数值"] = list(dict.fromkeys(literals))
        self.note(entry, "效果参数与关键词", details, table, config_id)

    def add_relations(self, entry, category, names, relation_type):
        for name in dict.fromkeys(names):
            target = self.existing.get((category, norm(name)), stable_id(category, name))
            relation = {"targetId": target, "type": relation_type}
            if relation not in entry["relations"]:
                entry["relations"].append(relation)


def role_name_map(data):
    avatars = {r["AvatarID"]: data.translation(r["AvatarName"]) for r in data.read("AvatarConfig")}
    alternatives = {1224: "三月七•巡猎", 6042: "帕姆王", 8009: "开拓者•欢愉"}
    by_avatar = {aid: alternatives.get(aid, name) for aid, name in avatars.items() if alternatives.get(aid, name)}
    by_avatar.update(alternatives)
    by_role = {}
    for row in data.rows("RoleBasicInfo"):
        name = alternatives.get(row["AvatarID"], avatars.get(row["AvatarID"]))
        if name:
            by_role[row["ID"]] = name
    return by_role, by_avatar


def add_inline_relations(data, entry, raw_desc, item_names, by_avatar):
    raw = data.texts.get(str((raw_desc or {}).get("Hash")), "")
    if not raw:
        return
    item_refs, role_refs = [], []
    for match in re.finditer(r"<gridfightinfo\s+([^>]+)>", raw):
        attrs = dict(re.findall(r"(\w+)=([^\s>]+)", match[1]))
        if attrs.get("type") == "item" and (name := item_names.get(int(attrs["id"]))):
            item_refs.append(name)
        elif attrs.get("type") == "role" and (name := by_avatar.get(int(attrs["id"]))):
            role_refs.append(name)
    if item_refs:
        data.add_relations(entry, "equipment", item_refs, "相关装备")
    if role_refs:
        data.add_relations(entry, "character", role_refs, "相关员工")


def catalogs(data):
    item_names = {r["ID"]: data.translation(r.get("ItemName")) for r in data.rows("Items")}
    trait_names = {r["ID"]: data.translation(r.get("TraitName")) for r in data.season_rows("TraitBasicInfo")}
    spotlight_tags = {r["ID"]: data.translation(r.get("Name")) for r in data.rows("SpotLightTag")}
    by_role, by_avatar = role_name_map(data)
    specs = (
        ("strategy", "Augment", "SeasonAugment", "AugmentID", "HexName", "HexDesc"),
        ("environment", "PortalBuff", "SeasonPortal", "PortalID", "PortalBuffTitle", "PortalBuffDesc"),
        ("aura", "SpotLight", None, None, "Name", "Desc"),
        ("rival", "AffixConfig", None, None, "AffixName", "AffixDesc"),
    )
    for category, table, index, id_key, title, desc in specs:
        allowed = {row[id_key] for row in data.season_rows(index)} if index else None
        for row in data.rows(table):
            code = row["ID"]
            if allowed is not None and code not in allowed:
                continue
            name = data.translation(row.get(title))
            if not name:
                continue
            props = {"客户端编号": code, "超频可用": bool(row.get("IsOCEffective", False))}
            if category == "strategy":
                quality = row.get("Quality", "")
                props |= {"稀有度": QUALITY.get(quality, quality), "出现位面": row.get("ChapterLimitList", []),
                          "赛季归属": "S2 策略表"}
                props["来源范围"] = "按客户端赛季 ID=2"
                ref_traits = [trait_names[t] for t in row.get("AugmentGameRefTrait", []) if t in trait_names]
                if ref_traits:
                    props["关联羁绊"] = ref_traits
            elif category == "environment":
                props |= {"收录图鉴": bool(row.get("IfInBook")), "赛季归属": "S2 环境表"}
            elif category == "aura":
                tags = [spotlight_tags[t] for t in row.get("Tag", []) if spotlight_tags.get(t)]
                suitable = [by_role[r] for r in row.get("SuitableAvatarList", []) if r in by_role]
                props |= {"类型": "主角光环"}
                if tags:
                    props["光环标签"] = list(dict.fromkeys(tags))
                if suitable:
                    props["优先适配员工"] = list(dict.fromkeys(suitable))
                if row.get("EnemyDiffLvAdd"):
                    props["敌人难度提升"] = f"+{row['EnemyDiffLvAdd']} 级"
                if row.get("TraitID") in trait_names:
                    props["赋予羁绊"] = trait_names[row["TraitID"]]
            else:
                props = {"客户端编号": code, "类型": "敌人词缀", "赛季归属": "客户端共用词缀表，出现范围待核"}
            entry = data.entry(category, name, table, code, props, disambiguate=True)
            if category == "rival":
                entry["verification"] = "pending"
            if category == "strategy":
                ref_traits = [trait_names[t] for t in row.get("AugmentGameRefTrait", []) if t in trait_names]
                if ref_traits:
                    data.add_relations(entry, "bond", ref_traits, "联动羁绊")
                add_inline_relations(data, entry, row.get(desc), item_names, by_avatar)
            elif category == "aura":
                suitable = [by_role[r] for r in row.get("SuitableAvatarList", []) if r in by_role]
                if suitable:
                    data.add_relations(entry, "character", suitable, "优先适配员工")
                if row.get("TraitID") in trait_names:
                    data.add_relations(entry, "bond", [trait_names[row["TraitID"]]], "赋予羁绊")
                add_inline_relations(data, entry, row.get(desc), item_names, by_avatar)
            if index:
                data.book.add(category, entry["name"], data.source(index), f"配置 ID {code}", key=entry["id"].split(":", 2)[-1])
            data.effect(entry, row, table, desc)


def companions(data):
    effects = {row["ID"]: row for row in data.rows("PetPalEff")}
    handbook = data.rows("PetPalEffHandBook")
    breaks = defaultdict(list)
    for event in data.rows("BonfireEvent"):
        breaks[event["PetPalID"]].append(event)
    options = defaultdict(list)
    for option in data.rows("BonfireEventOption"):
        options[option["EventID"]].append(option)
    for row in data.rows("PetPal"):
        code = row["ID"]
        name = data.translation(row["Name"])
        if not name:
            continue
        events = row["EffIDList"]
        entry = data.entry("companion", name, "PetPal", code, {"类型": "奇遇伙伴", "客户端编号": code,
                            "赛季奇遇效果数": len(events), "奇遇配置编号": events})
        for event_id in events:
            if event := effects.get(event_id):
                title = data.translation(event["Desc"])
                effect = data.translation(event.get("SwitchDesc") or event.get("SimpleDesc"))
                phases = [index for index, phase in enumerate(("第一位面", "第二位面", "第三位面"), 1) if phase in effect]
                terms = [word for word in LEXICON if word in effect]
                data.note(entry, title or "奇遇", {"奇遇编号": event_id, "位面": phases,
                                                  "超频可用": bool(event.get("IsOCEffective")),
                                                  "参数": event.get("EffectParamList", []),
                                                  "关键词": terms}, "PetPalEff", event_id)
        groups = [{"图鉴组": h["GroupID"], "奇遇编号": h["PetPalEffList"]} for h in handbook if h["PetPalID"] == code]
        data.note(entry, "图鉴组织", groups, "PetPalEffHandBook", code)
        for event in breaks[code]:
            event_id = event["ID"]
            name = data.translation(event.get("EventCardTitle")) or f"茶歇 {event_id}"
            selections = [{"选项": data.translation(o.get("Title")), "选项编号": o["OptionID"],
                           "效果参数": o.get("EffectParamList", [])} for o in options[event_id]]
            data.note(entry, "幕后茶歇 · " + name, {"事件编号": event_id, "选项": selections}, "BonfireEvent", event_id)


def equipment(data):
    items = {r["ID"]: data.translation(r.get("ItemName")) for r in data.rows("Items")}
    config = {r["ID"]: r for r in data.rows("Equipment")}
    craft_ids = {r["CraftID"] for r in data.season_rows("SeasonCraft")}
    recipes = defaultdict(list)
    for row in data.rows("CraftConfig"):
        if row["CraftID"] in craft_ids:
            recipes[row["CraftEquipID"]].append(row)
    for row in data.season_rows("SeasonItem"):
        code = row["ItemID"]
        config_id = row["ConfigID"]
        name = items.get(code) or items.get(config_id)
        if not name:
            continue
        attributes = config.get(config_id, {})
        kind = attributes.get("EquipCategory", "")
        stats = {PROPERTY.get(item["PropertyType"], item["PropertyType"]): flatten(item.get("Value", 0))
                 for item in attributes.get("GeneralPropertyList", [])}
        entry = data.entry("equipment", name, "SeasonItem", code, {"客户端编号": code, "配置编号": config_id,
                           "客户端类型": TYPES.get(kind, kind), "客户端基础属性": stats}, disambiguate=True)
        if not kind and not stats:
            entry["properties"]["客户端用途"] = "赛季道具，独立效果以其对应机制为准"
        data.note(entry, "装备效果参数", attributes.get("EffectParamList", []), "Equipment", config_id)
        for recipe in recipes.get(config_id, []):
            ingredients = [items.get(i) or str(i) for i in recipe["CostEquipList"]]
            data.note(entry, "S2 合成配方", ingredients, "CraftConfig", recipe["CraftID"])
            data.add_relations(entry, "equipment", ingredients, "合成材料")


def roles_and_traits(data):
    names = {}
    tiers = defaultdict(list)
    for grade in data.rows("TraitLayer"):
        tiers[grade["TraitID"]].append(grade)
    for row in data.season_rows("TraitBasicInfo"):
        code = row["ID"]
        name = data.translation(row.get("TraitName"))
        if not name:
            continue
        names[code] = name
        levels = sorted(tiers[code], key=lambda item: item["Layer"])
        props = {"客户端编号": code, "分档人数": [r["Layer"] for r in levels],
                 "客户端激活方式": row.get("ActivationType")}
        entry = data.entry("bond", name, "TraitBasicInfo", code, props)
        data.effect(entry, row, "TraitBasicInfo", "TraitBaseDesc", "BaseDescParamList")
        for level in levels:
            values = {k: level[k] for k in ("Quality", "PropertyBindType", "TraitMemberPropertyList",
                       "AllMemberPropertyList", "PropertyParamList", "MazebuffID") if level.get(k)}
            data.note(entry, f"{level['Layer']} 人档 · 客户端配置", values, "TraitLayer", code)
    avatars = {r["AvatarID"]: data.translation(r["AvatarName"]) for r in data.read("AvatarConfig")}
    stars = defaultdict(list)
    for row in data.rows("RoleStar"):
        stars[row["ID"]].append(row)
    skills = defaultdict(list)
    for skill in data.rows("RoleSkillDisplay"):
        skills[skill["RoleID"]].append(data.translation(skill["Name"]))
    ranks = {row["RankID"]: row for row in data.rows("BackRoleRank")}
    skill_groups = {}
    for table in ("FrontSkill", "BackBESkillConfig"):
        by_id = defaultdict(list)
        for skill in data.rows(table):
            by_id[skill["SkillID"]].append(skill)
        skill_groups[table] = by_id
    alternatives = {1224: "三月七•巡猎", 6042: "帕姆王", 8009: "开拓者•欢愉"}
    fields = {"FrontPowerBase": "前台基础强度", "BackPowerBase": "后台基础强度",
              "LuckChance": "幸运一击率", "LuckDamage": "幸运一击伤害",
              "ExtraHealBase": "治疗基础值", "ExtraShieldBase": "护盾基础值",
              "GeneralPropertyModifyList": "额外属性", "FrontShowSkillIDList": "前台技能编号",
              "BackShowSkillIDList": "后台技能编号", "BackParamList": "后台技能参数"}
    grouped = defaultdict(list)
    for row in data.season_rows("RoleBasicInfo"):
        name = alternatives.get(row["AvatarID"], avatars.get(row["AvatarID"]))
        if name:
            grouped[name].append(row)
    spotlight_names = {r["ID"]: data.translation(r.get("Name")) for r in data.rows("SpotLight")}
    recom_auras = defaultdict(lambda: ([], []))
    for rec in data.rows("RoleRecomSpotLight"):
        first, second = recom_auras[rec["RoleID"]]
        first.extend(spotlight_names[i] for i in rec.get("FirstRecommendSpotLightList", []) if spotlight_names.get(i))
        second.extend(spotlight_names[i] for i in rec.get("SecondRecommendSpotLightList", []) if spotlight_names.get(i))
    for name, variants in grouped.items():
        ids = [v["ID"] for v in variants]
        primary = variants[0]
        role = data.entry("character", name, "RoleBasicInfo", ids[0],
                         {"客户端编号": ids, "客户端费用字段": [v["Rarity"] for v in variants],
                          "客户端图鉴标记": bool(primary.get("IsInBook"))})
        members = [names[i] for i in primary.get("TraitList", []) if i in names]
        data.note(role, "S2 客户端羁绊", members, "RoleBasicInfo", ids[0])
        data.add_relations(role, "bond", members, "客户端羁绊")
        for code in ids:
            first, second = recom_auras.get(code, ([], []))
            if first:
                data.add_relations(role, "aura", first, "首选推荐光环")
            if second:
                data.add_relations(role, "aura", [a for a in second if a not in first], "备选推荐光环")
        empowerment = data.entry("empowerment", name, "RoleBasicInfo", ids[0], {"客户端编号": ids})
        star = data.entry("star", name, "RoleStar", ids[0], {"客户端编号": ids})
        for child, category, relation in ((empowerment, "empowerment", "角色赋能"), (star, "star", "星级与星魂")):
            data.add_relations(child, "character", [name], "角色")
            data.add_relations(role, category, [name], relation)
        for code in ids:
            data.note(empowerment, "赋能／技能名", list(dict.fromkeys(filter(None, skills[code]))), "RoleSkillDisplay", code)
            seen_skills = set()
            for grade in sorted(stars[code], key=lambda v: v["Star"]):
                stats = {label: grade[key] for key, label in fields.items() if grade.get(key)}
                data.note(star, f"{grade['Star']} 星 · {code}", stats, "RoleStar", code)
                for table, list_key in (("FrontSkill", "FrontShowSkillIDList"), ("BackBESkillConfig", "BackShowSkillIDList"),
                                        ("BackBESkillConfig", "BESkillIDList")):
                    for skill_id in grade.get(list_key, []):
                        if (table, skill_id) in seen_skills:
                            continue
                        seen_skills.add((table, skill_id))
                        skill_levels = skill_groups[table].get(skill_id, [])
                        if not skill_levels:
                            continue
                        first = skill_levels[0]
                        title = data.translation(first.get("SkillName")) or f"技能 {skill_id}"
                        data.note(empowerment, title, {"技能编号": skill_id,
                                  "技能类型": data.translation(first.get("SkillTypeDesc")),
                                  "各级参数": [{"等级": v.get("Level", 1), "参数": v.get("ParamList", [])}
                                               for v in skill_levels]}, table, skill_id)
            for rank_id in next(v for v in variants if v["ID"] == code).get("BackendRankList", []):
                if rank := ranks.get(rank_id):
                    data.note(star, f"星魂 {rank['Rank']} · {data.translation(rank.get('Name'))}",
                              {"参数": rank.get("DescParamList", []), "触发": rank.get("Trigger"),
                               "改动技能": rank.get("ModifySkillList", []),
                               "角色加成": rank.get("OwnerGeneralPropertyList", []),
                               "队伍加成": rank.get("AllMemberGeneralPropertyList", [])}, "BackRoleRank", rank_id)


def progression(data):
    for table, entries, kind in (("SeasonTalent", data.season_rows("SeasonTalent"), "赛季天赋"),
                                  ("Talent", data.rows("Talent"), "常驻天赋")):
        for row in entries:
            code = row["ID"]
            name = data.translation(row.get("EffectTitle"))
            if not name:
                continue
            entry = data.entry("talent", name, table, code,
                               {"类型": kind, "客户端编号": code, "解锁成本": row.get("Cost"), "前置节点": row.get("PreTalentIDList", []),
                                "后续节点": row.get("NextTalentIDList", []), "超频可用": bool(row.get("IsOCEffective"))},
                               disambiguate=True)
            data.effect(entry, row, table, "EffectDesc")
    levels = data.rows("LevelV2") or data.rows("PlayerLevel")
    entry = data.entry("mechanic", "商店刷新概率", "LevelV2" if data.rows("LevelV2") else "PlayerLevel", "商店",
                       {"赛季归属": "4.7 客户端商店等级表", "字段说明": "权重与额外补正分开解释"})
    for level in levels:
        number = level.get("GridFightLevel", level.get("PlayerLevel"))
        data.note(entry, f"{number} 级 · 客户端",
                  {"升级经验": level.get("LevelUpExp"), "基础人口": level.get("AvatarMaxNumber"),
                   "刷新权重": {str(i) + "费": level.get(f"Rarity{i}Weight", 0) for i in range(1, 6)}},
                  "LevelV2" if data.rows("LevelV2") else "PlayerLevel", number)
    camps = {r["ID"]: r for r in data.rows("Camp")}
    for row in data.season_rows("CampSeason"):
        code = row["CampID"]
        if code not in camps:
            continue
        name = data.translation(camps[code].get("CampName"))
        if name:
            e = data.entry("rival", name, "CampSeason", code, {"类型": "竞争对手编队", "客户端编号": code, "赛季归属": "S2 编队表"})
            data.note(e, "赛季敌人编号", row.get("MonsterList", []), "CampSeason", code)
    for table, name, rows in (
        ("ScoreReward", "周期积分配置", data.rows("ScoreReward")),
        ("SeasonExpScore", "赛季晋升计分配置", [r for r in data.rows("SeasonExpScore")
                                               if r["DivisionID"] in {x["ID"] for x in data.season_rows("DivisionInfo")}]),
        ("HandBookReward", "图鉴任务配置", data.rows("HandBookReward")),
        ("SeasonGuideQuest", "赛季引导任务配置", data.season_rows("SeasonGuideQuest")),
        ("DivisionInfo", "职级分段配置", data.season_rows("DivisionInfo")),
        ("DivisionStage", "职级关卡配置", [r for r in data.rows("DivisionStage")
                                          if r["DivisionID"] in {x["ID"] for x in data.season_rows("DivisionInfo")}]),
        ("SeasonModule", "S2 赛季模块", data.season_rows("SeasonModule")),
    ):
        if not rows:
            continue
        category = {"DivisionInfo": "rank", "DivisionStage": "rank", "SeasonModule": "patch"}.get(table, "reward")
        e = data.entry(category, name, table, table, {"类型": "客户端配置", "配置行数": len(rows)})
        for i, row in enumerate(rows, 1):
            public = {k: v for k, v in row.items() if not any(word in k for word in ("Icon", "Image", "Pic", "Path"))}
            data.note(e, f"配置行 {i}", public, table, row.get("ID", i))
    for row in data.rows("NodeTypeShow"):
        node_type = row["NodeType"]
        name = data.translation(row.get("NodeName"))
        if not name:
            continue
        entry = data.entry("mechanic", name, "NodeTypeShow", node_type,
                           {"类型": "局内节点", "客户端节点类型": node_type})
        detail_name = data.translation(row.get("NodeDetailName"))
        if detail_name and detail_name != name:
            entry["aliases"].append(detail_name)
        data.effect(entry, row, "NodeTypeShow", "NodeDesc")
    for row in data.rows("Stage"):
        code = row["StageID"]
        entry = data.entry("mechanic", f"战斗规则 · {code}", "Stage", code,
                           {"类型": "战斗规则模板", "客户端编号": code, "适用数据": "客户端共用表"})
        for label, keys in (
            ("击败计分", ("MinionProgressValue", "EliteProgressValue", "BossProgressValue")),
            ("损失阈值", ("ThresholdPosition", "ThresholdFailGlobalHPLose", "ThresholdPassBasicGlobalHPLose")),
            ("回合与复活", ("TotalTurn", "AvatarReviveDelayLose")),
            ("结算资源编号", ("VictoryBonusList", "ThresholdBonusList")),
        ):
            data.note(entry, label, {k: row[k] for k in keys if k in row}, "Stage", code)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DIRECTORY)
    parser.add_argument("--refresh", action="store_true", help="Fetch the pinned release tables into the input directory.")
    args = parser.parse_args()
    if args.refresh:
        download(args.input)
    data = ClientData(args.input)
    mandatory = ("SeasonAugment", "Augment", "SeasonPortal", "PortalBuff", "SeasonItem", "CraftConfig",
                 "Items", "PetPal", "PetPalEff", "RoleBasicInfo", "RoleStar", "TraitBasicInfo", "TraitLayer",
                 "SpotLight", "SeasonTalent")
    if not data.texts or any(not data.rows(table) for table in mandatory) or not data.read("AvatarConfig"):
        missing = [table for table in mandatory if not data.rows(table)]
        parser.error(f"Missing release tables or translations: {missing}.")
    for handler in (catalogs, companions, equipment, roles_and_traits, progression):
        handler(data)
    exported = {"sources": list(data.book.sources.values()), "entries": list(data.book.entries.values())}
    output = ROOT / "data" / "client.json"
    stage = output.with_suffix(".json.tmp")
    stage.write_text(json.dumps(exported, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    stage.replace(output)
    print("Client entries:", dict(Counter(entry["categoryId"] for entry in exported["entries"])))


if __name__ == "__main__":
    main()
