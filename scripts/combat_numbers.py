"""Build player-facing combat numbers from the release data and Chinese templates."""

import argparse
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from html import unescape
import json
from pathlib import Path
import re

from client import ClientData, COMMIT, DIRECTORY, MIRROR, flatten
from ingest import ROOT, stable_id


SLOT = re.compile(r"#(\d+)(?:\[([if]\d*)\])?(%)?")
PROPERTY_TAG = re.compile(r"<property\s+type=[\"']?([A-Za-z0-9_]+)[^>]*>", re.I)
NUMBER = re.compile(r"\d|[一二两三四五六七八九十][倍点次层星费段名个回件轮秒帧]")
SLOT_GROUP = re.compile(r"(?:#\d+(?:\[[if]\d*\])?[/／])+#\d+(?:\[[if]\d*\])?%")
POSITIONS = {"Front": "前台", "Back": "后台"}
AHACOST = {151112: 4, 151122: 5, 151132: 7}
UNITS_WITH_NUMBER = {"初始能量", "初始战技点", "基础速度", "生命值", "攻击力", "防御力"}
PROP_NAME = {
    "ExtraAllDamageTypeAddedRatio4": "角色伤害补正", "ExtraAllDamageTypeAddedRatio5": "独立伤害增幅",
    "ExtraDOTDamageAddedRatio1": "持续伤害增幅", "ExtraElementDamageAddedRatio1": "击破伤害增幅",
    "ExtraUltraDamageAddedRatio1": "终结技伤害增幅", "ExtraSkillDamageAddedRatio1": "战技伤害增幅",
    "ExtraNormalDamageAddedRatio1": "普攻伤害增幅", "ExtraInsertDamageAddedRatio1": "追击伤害增幅",
    "ExtraAllDamageReduce": "伤害减免", "ExtraHealAddedRatio": "治疗强度",
    "ExtraShieldAddedRatio": "护盾强度", "BreakDamageAddedRatioBase": "击破特攻",
    "StanceBreakAddedRatio": "弱点击破效率", "ExtraComboRate": "连击率",
}
SOURCE_LABELS = {
    "RoleStar": "角色分星属性", "FrontSkill": "前台技能数值", "BackBESkillConfig": "后台技能数值",
    "BackRoleRank": "星魂数值", "RolePropertyConfig": "战斗属性说明", "Equipment": "装备数值",
    "EquipMazebuff": "装备特殊效果", "TraitLayer": "羁绊档位数值",
    "TraitBasicInfo": "羁绊基础数值", "TraitMazebuff": "羁绊特殊效果",
    "Consumables": "消耗品数值", "TraitAstropolis": "千星商会三星档位",
    "SubTraitBasicInfo": "幻月游戏规则",
    "SeasonTalent": "赛季优势效果", "Talent": "常驻优势效果",
    "SpotLight": "主角光环效果", "Augment": "投资策略效果",
}


def format_number(value, percent=False, style=None):
    number = Decimal(str(value)) * (100 if percent else 1)
    precision = int(style[1:] or 0) if style else 6
    number = number.quantize(Decimal(1).scaleb(-precision), rounding=ROUND_HALF_UP)
    result = format(number, "f")
    if "." in result:
        result = result.rstrip("0").rstrip(".")
    return result + ("%" if percent else "")


def render_slots(template, raw_values):
    values = flatten(raw_values or [])
    template = SLOT_GROUP.sub(lambda m: re.sub(r"([/／])", r"%\1", m[0]), template)

    def convert(match):
        index = int(match[1]) - 1
        if index not in range(len(values)) or type(values[index]) not in (int, float):
            return "〔该数值待核〕"
        return format_number(values[index], bool(match[3]), match[2])

    return SLOT.sub(convert, template)


class CombatNumbers:
    def __init__(self, directory):
        self.data = ClientData(directory)
        self.rows = self.data.rows
        self.sources = {}
        self.entries = defaultdict(list)
        self.property_names = dict(PROP_NAME)
        for row in self.rows("RolePropertyConfig"):
            label = self.data.translation(row.get("PanelPropertyName") or row.get("PropertyName"))
            if label:
                self.property_names.setdefault(row["PropertyType"], label)
        self.item_names = {row["ID"]: self.data.translation(row.get("ItemName")) for row in self.rows("Items")}
        avatars = {row["AvatarID"]: self.data.translation(row.get("AvatarName")) for row in self.data.read("AvatarConfig")}
        alternatives = {1224: "三月七•巡猎", 6042: "帕姆王", 8009: "开拓者•欢愉"}
        self.role_names = {aid: alternatives.get(aid, name) for aid, name in avatars.items() if alternatives.get(aid, name)}
        self.role_names.update(alternatives)
        client = json.loads((ROOT / "data/client.json").read_bytes())
        self.identity = defaultdict(dict)
        for item in client["entries"]:
            codes = item["properties"].get("客户端编号", [])
            for code in codes if isinstance(codes, list) else [codes]:
                self.identity[item["categoryId"]][code] = item["id"]

    def source(self, table):
        key = "client-" + table
        self.sources[key] = dict(id=key, kind="client", revision=COMMIT[:10],
            title="4.7 游戏数据 · " + SOURCE_LABELS[table],
            url=f"{MIRROR}/src/commit/{COMMIT}/ExcelOutput/GridFight{table}.json")
        return key

    def add(self, entry_id, label, value, table):
        if entry_id and value:
            self.entries[entry_id].append({"label": label, "value": value, "sourceId": self.source(table), "locator": ""})

    def _resolve_inline(self, match):
        attrs = dict(re.findall(r"(\w+)=([^\s>]+)", match[1]))
        kind = attrs.get("type")
        if kind == "item":
            return self.item_names.get(int(attrs["id"]), "")
        if kind == "role":
            return self.role_names.get(int(attrs["id"]), "")
        return ""

    def text(self, value):
        if isinstance(value, dict):
            value = self.data.texts.get(str(value.get("Hash")), "")
        if not isinstance(value, str):
            return ""
        value = unescape(value).replace("\\n", "\n")
        value = re.sub(r"<gridfightinfo\s+([^>]+)>", self._resolve_inline, value)
        value = PROPERTY_TAG.sub(lambda m: self.property_names.get(m[1], ""), value)
        return re.sub(r"<[^>]*>", "", value)

    def rules(self, template, values):
        text = render_slots(self.text(template), values)
        lines = []
        for line in re.split(r"[。；\n]+", text):
            line = line.strip(" ，、")
            numeric_text = re.sub(r"(?i)LV\.?\d+", "", line)
            if "〔该数值待核〕" in line or not NUMBER.search(numeric_text):
                continue
            if line.startswith(("「", "※")) and line.endswith("」"):
                continue
            line = (line.replace("指定敌方单体", "选定敌人").replace("敌方目标", "敌人")
                    .replace("施放后立即", "施放后").replace("等同于", "相当于")
                    .replace("受到的伤害提高", "承伤增加").replace("生命值百分比", "生命比例")
                    .replace("获得相当于", "获得").replace("持续至战斗结束", "持续本场"))
            line = re.sub(r"([\u4e00-\u9fff]{2,12})【\1】", r"【\1】", line)
            if line and line not in lines:
                lines.append(line)
        return lines

    def attributes(self, properties):
        result = {}
        for prop in properties:
            key = prop.get("PropertyType")
            label = self.property_names.get(key, "")
            value = flatten(prop.get("Value", 0))
            if label and type(value) in (int, float) and value != 0:
                result[label] = format_number(value, label not in UNITS_WITH_NUMBER)
        return result


def equipment(numbers):
    configured = {row["ID"]: row for row in numbers.rows("Equipment")}
    consumables = {row["ID"]: row for row in numbers.rows("Consumables")}
    item_names = {row["ID"]: numbers.data.translation(row["ItemName"]) for row in numbers.rows("Items")}
    equipment_buffs = defaultdict(list)
    for row in numbers.rows("EquipMazebuff"):
        matched = re.search(r"_(\d+)$", row.get("InBattleBindingKey", ""))
        if matched:
            equipment_buffs[int(matched[1])].append(row)
    community_alias = {"翻飞之币": "翻飞之币（装备）", "奇巧零食": "奇巧零食（装备）"}
    for row in numbers.data.season_rows("SeasonItem"):
        code = row["ItemID"]
        config = configured.get(row["ConfigID"], {})
        consumable = consumables.get(row["ConfigID"], {})
        if not config and not consumable:
            continue
        identity = numbers.identity["equipment"].get(code)
        identities = [identity]
        if alias := community_alias.get(item_names.get(code)):
            identities.append(stable_id("equipment", alias))
        attributes = numbers.attributes(config.get("GeneralPropertyList", []))
        rules = numbers.rules(config.get("EquipDesc"), config.get("EffectParamList", []))
        if not rules:
            rules = numbers.rules(config.get("EquipDesc"), config.get("ParamList", []))
        for entry_id in identities:
            numbers.add(entry_id, "面板属性", attributes, "Equipment")
            numbers.add(entry_id, "触发效果数值", rules, "Equipment")
            if consumable:
                numbers.add(entry_id, "使用数量与限制",
                            numbers.rules(consumable.get("ConsumableDesc"), consumable.get("ConsumableParamList")),
                            "Consumables")
            for buff in equipment_buffs[row["ConfigID"]]:
                numbers.add(entry_id, "特殊效果数值", numbers.rules(buff.get("BuffDesc"), buff.get("ParamList")), "EquipMazebuff")


def bonds(numbers):
    layers = defaultdict(list)
    for layer in numbers.rows("TraitLayer"):
        layers[layer["TraitID"]].append(layer)
    buffs = {row["ID"]: row for row in numbers.rows("TraitMazebuff")}
    branches = defaultdict(list)
    for row in numbers.rows("SubTraitBasicInfo"):
        branches[row["FatherTraitID"]].append(row)
    for trait in numbers.data.season_rows("TraitBasicInfo"):
        code = trait["ID"]
        identity = numbers.identity["bond"].get(code)
        numbers.add(identity, "基础效果数值",
                    numbers.rules(trait.get("TraitBaseDesc"), trait.get("BaseDescParamList")), "TraitBasicInfo")
        for row in layers[code]:
            title = f"{row['Layer']} 人档"
            if trait["ID"] == 100602:
                continue
            values = {}
            for key, label in (("TraitMemberPropertyList", "羁绊成员"), ("AllMemberPropertyList", "全小队"),
                               ("OverrideBEPropertyList", "召唤机制")):
                attrs = numbers.attributes(row.get(key, []))
                if attrs:
                    values[label] = attrs
            effects = numbers.rules(row.get("PropertyDesc"), row.get("PropertyParamList"))
            if effects and not values:
                values["额外效果"] = effects
            elif trait["ID"] == 200602:
                values["召唤力"] = flatten(row["PropertyParamList"])[3]
            numbers.add(identity, title + "数值", values, "TraitLayer")
            if buff := buffs.get(row.get("MazebuffID")):
                desc = buff.get("BuffDesc")
                effects = numbers.rules(desc, buff.get("ParamList"))
                if not effects and not SLOT.search(numbers.text(desc)):
                    effects = numbers.text(desc).strip("。")
                if trait["ID"] == 200902:
                    bonus = format_number(flatten(buff["ParamList"])[1], True)
                    count = {2: "2 名能量成员", 4: "全部能量成员", 6: "全体队员"}[row["Layer"]]
                    effects = f"首次蓄满 5 点后，立即激活{count}的终结技。能量成员额外获得 {bonus} 伤害增幅。"
                numbers.add(identity, title + "特殊效果", effects, "TraitMazebuff")
        if trait["ID"] == 100602:
            for row in numbers.rows("TraitAstropolis"):
                count = row["ThreeStarNum"]
                rules = numbers.rules(row.get("DetailDesc"), row.get("EffectParamList"))
                values = rules or numbers.text(row.get("DetailDesc")).strip("。")
                numbers.add(identity, f"{count} 名三星成员档", values, "TraitAstropolis")
        for branch in branches[code]:
            name = numbers.data.translation(branch.get("SubTraitName"))
            rules = numbers.rules(branch.get("TraitBaseDesc"), branch.get("BaseDescParamList"))
            numbers.add(identity, name, rules, "SubTraitBasicInfo")


def role_numbers(numbers):
    stars = defaultdict(list)
    for row in numbers.rows("RoleStar"):
        stars[row["ID"]].append(row)
    front = defaultdict(list)
    for row in numbers.rows("FrontSkill"):
        front[row["SkillID"]].append(row)
    back = {row["SkillID"]: row for row in numbers.rows("BackBESkillConfig")}
    ranks = {row["RankID"]: row for row in numbers.rows("BackRoleRank")}
    values = defaultdict(dict)
    sheets = defaultdict(dict)
    for role in numbers.data.season_rows("RoleBasicInfo"):
        code = role["ID"]
        if code not in numbers.identity["character"]:
            continue
        position = role.get("FrontBackType")
        role_id = numbers.identity["character"][code]
        star_id = numbers.identity["star"][code]
        for grade in sorted(stars[code], key=lambda row: row["Star"]):
            star = grade["Star"]
            cost = AHACOST.get(code)
            if cost in (4, 5) and star != 1:
                continue
            condition = f"{cost} 费 · {star} 星" if cost else f"{star} 星"
            stats = {label: flatten(grade[field]) for field, label in (
                ("FrontPowerBase", "基础前台强度"), ("BackPowerBase", "基础后台强度"),
                ("BackMaxSP", "后台能量上限"), ("BackInitialSP", "后台初始能量"),
                ("ExtraHealBase", "基础治疗强度"), ("ExtraShieldBase", "基础护盾强度")
            ) if grade.get(field) and flatten(grade[field]) != 0}
            for field, label in (("LuckChance", "基础幸运一击率"), ("LuckDamage", "基础幸运一击伤害")):
                if field in grade:
                    stats[label] = format_number(flatten(grade[field]), True)
            extras = numbers.attributes(grade.get("GeneralPropertyModifyList", []))
            if extras:
                stats["其他基础增幅"] = extras
            if stats:
                sheets[role_id][condition] = stats
            for mode, table, skill_ids in (
                ("Front", "FrontSkill", grade.get("FrontShowSkillIDList", [])),
                ("Back", "BackBESkillConfig", grade.get("BackShowSkillIDList", []) + grade.get("BESkillIDList", [])),
            ):
                if position in POSITIONS and position != mode:
                    continue
                for skill_id in dict.fromkeys(skill_ids):
                    if mode == "Front" and front.get(skill_id):
                        versions = front[skill_id]
                        typical = 6 if numbers.data.translation(versions[0].get("SkillTypeDesc")) == "普攻" else 10
                        skill = next((r for r in versions if r.get("Level") == typical), versions[0])
                        level = f" · 行迹等级 {skill['Level']}" if len(versions) > 1 else ""
                    elif mode == "Back" and skill_id in back:
                        skill = back[skill_id]
                        level = ""
                    else:
                        continue
                    name = numbers.data.translation(skill.get("SkillName"))
                    rules = numbers.rules(skill.get("SkillDesc"), skill.get("ParamList"))
                    if not rules:
                        rules = numbers.rules(skill.get("SimpleSkillDesc"), skill.get("SimpleParamList"))
                    if not rules and name in ("五月雨", "紫电断空") and skill.get("ParamList"):
                        rate = format_number(flatten(skill["ParamList"])[0], True)
                        rules = [f"终结技的对应伤害段有 {rate} 概率追加等于敌人当前生命值的固定伤害。"] if name == "五月雨" else [
                            f"基础前台强度提高 {rate}，奈落计数包含后台虚无员工。"]
                    if name and rules:
                        key = (POSITIONS[mode], name, table)
                        by_tier = values[role_id].setdefault(key, {})
                        record = by_tier.setdefault(condition + level, [])
                        record.extend(rule for rule in rules if rule not in record)
        for rank_id in role.get("BackendRankList", []):
            rank = ranks.get(rank_id)
            if rank:
                name = numbers.data.translation(rank.get("Name"))
                rules = numbers.rules(rank.get("Desc"), rank.get("DescParamList"))
                numbers.add(star_id, f"星魂 {rank['Rank']} · {name}", rules, "BackRoleRank")
    for role_id, stats in sheets.items():
        for condition, value in stats.items():
            numbers.add(role_id, condition, value, "RoleStar")
    for role_id, skills in values.items():
        child_id = role_id.replace(":character:", ":empowerment:", 1)
        for (position, name, table), tiers in skills.items():
            numbers.add(child_id, f"{position} · {name}", {"分星效果": tiers}, table)


TALENT_RULES = {
    "战前压制": "开战时增加 {0} 点战技点。奖励节点开战时，敌人受到相当于其生命上限 {1} 的伤害，特殊投资环境除外。",
    "主角重选": "进入第二位面时可重选 {0} 次主角光环。",
    "风险对冲": "遭遇节点会出现难度为 {0} 级的敌人。",
    "全盘刷新": "投资环境、遭遇节点的分支和补给阶段的选项都可以重抽 {0} 次。",
    "大胜表彰": "前 {0} 次刷新主角光环不会抽到重复选项。击败最终首领时若至少剩 {1} 轮，回复 {2} 点小队生命。幸运一击伤害 +{3}。",
    "钻石闪耀": "补给阶段可能刷出钻石装备。具体概率待核。",
    "理赔业务": "小队生命首次低于 {0} 时获得 {1} 金币。连胜数为 0 时也可领取 {2} 金币的连胜奖励。",
    "光环优选": "选择主角光环时，可以多用 {1} 次单次花费 {0} 金币的刷新。",
    "保险机制": "首次即将耗尽小队生命时保留 1 点，使对局继续。承伤降低 {1}，治疗和护盾强度各提高 {2}。",
    "行动复苏": "角色受到致命攻击时，行动值惩罚减少 {0} 点。",
    "幸运奇遇": "解锁更幸运的奇遇事件。具体事件池和概率待核。",
    "合金大师": "进入第二位面时同时获得冶金炉和拆装扳手。",
    "神奇动物": "部分战斗可能出现扑满，击败后可得到随机奖励。伤害增幅 +{0}，连胜达到 {1} 场时奖励升至 {2} 金币。扑满概率与奖励权重待核。",
    "战前动员": "开战时触发前台员工的秘技。遇到互斥的秘技时，由站位靠前的员工优先触发。",
    "金币赐福": "上一局若通关了第一位面，下一局每个位面开始时发放 {0} 金币。",
    "简易武装": "击败第一、第二位面的首领后，各随机获得一件简易装备。",
    "额外补给": "补给阶段增加一个可选奖励。",
    "策略刷新": "挑选投资策略时，可把每个候选策略各刷新一次。",
    "长线作战": "开局额外发放 {1} 件简易装备。每次节点战斗后回复 {2} 点小队生命。",
}


def talent_numbers(numbers):
    for table, rows in (("SeasonTalent", numbers.data.season_rows("SeasonTalent")),
                        ("Talent", numbers.rows("Talent"))):
        for row in rows:
            entry_id = numbers.identity["talent"][row["ID"]]
            title = numbers.text(row["EffectTitle"])
            raw = numbers.text(row["EffectDesc"])
            params = row["EffectParamList"]
            rendered = render_slots(raw, params)
            if not rendered or "〔该数值待核〕" in rendered:
                raise ValueError(f"Missing advantage effect for {title}")
            if title in TALENT_RULES:
                values = flatten(params)
                formats = {int(slot[1]) - 1: (bool(slot[3]), slot[2]) for slot in SLOT.finditer(raw)}
                arguments = [format_number(value, *formats.get(index, (False, None)))
                             for index, value in enumerate(values)]
                rendered = TALENT_RULES[title].format(*arguments)
            else:
                rendered = rendered.strip().removesuffix("。")
            numbers.add(entry_id, "节点效果", rendered, table)


def render_description(numbers, template, params):
    rendered = render_slots(numbers.text(template), params or [])
    if not rendered or "〔该数值待核〕" in rendered:
        return ""
    lines = [line.strip() for line in rendered.splitlines() if line.strip()]
    joined = ""
    for line in lines:
        if not joined:
            joined = line
        elif joined[-1] in "。！？：；":
            joined += line
        else:
            joined += " " + line
    return joined.strip()


def auras(numbers):
    for row in numbers.rows("SpotLight"):
        entry_id = numbers.identity["aura"].get(row["ID"])
        rendered = render_description(numbers, row.get("Desc"), row.get("EffectParamList"))
        if rendered:
            numbers.add(entry_id, "光环效果", rendered, "SpotLight")


def strategies(numbers):
    s2_ids = {row["AugmentID"] for row in numbers.data.season_rows("SeasonAugment")}
    for row in numbers.rows("Augment"):
        if row["ID"] not in s2_ids:
            continue
        entry_id = numbers.identity["strategy"].get(row["ID"])
        rendered = render_description(numbers, row.get("HexDesc"), row.get("EffectParamList"))
        if rendered:
            numbers.add(entry_id, "策略效果", rendered, "Augment")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default=DIRECTORY, type=Path)
    args = parser.parse_args()
    numbers = CombatNumbers(args.input)
    required = ("RoleBasicInfo", "RoleStar", "FrontSkill", "BackBESkillConfig", "RolePropertyConfig",
                "SeasonItem", "Equipment", "Consumables", "TraitBasicInfo", "TraitLayer", "TraitMazebuff",
                "SeasonTalent", "Talent", "SpotLight", "Augment", "SeasonAugment")
    missing = [name for name in required if not numbers.rows(name)]
    if missing or not numbers.data.texts:
        parser.error(f"Missing combat tables or localization: {missing}")
    for handler in (equipment, bonds, role_numbers, talent_numbers, auras, strategies):
        handler(numbers)
    for category in ("character", "empowerment", "bond", "talent", "aura", "strategy"):
        members = set(numbers.identity[category].values())
        if not members.issubset(numbers.entries):
            raise ValueError(f"Missing {category} numerical records: {sorted(members - numbers.entries.keys())}")
    path = ROOT / "data/combat-numbers.json"
    staged = path.with_suffix(".json.tmp")
    staged.write_text(json.dumps({"sources": list(numbers.sources.values()), "entries": numbers.entries},
                                 ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    staged.replace(path)
    for category in ("character", "empowerment", "star", "equipment", "bond", "talent", "aura", "strategy"):
        rows = [values for key, values in numbers.entries.items() if key.split(":")[1] == category]
        print(f"{category}: {len(rows)} entries, {sum(map(len, rows))} effect or numerical facts")


if __name__ == "__main__":
    main()
