"""Collect factual fields from the public wiki and retain the evidence locations."""

import argparse
import json
import re
from pathlib import Path
from urllib.parse import quote, urljoin

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://wiki.biligame.com"
PAGES = {
    "character": "角色一览（货币）",
    "bond": "羁绊一览",
    "equipment": "装备一览",
    "environment": "投资环境一览",
    "rival": "竞争对手一览",
    "season": "货币战争•入画奇航",
    "start": "货币战争",
    "mission": "货币战争•入画奇航（任务）",
}
POSITION = {"前": "前台", "后": "后台", "前后": "前后台"}
STAT = re.compile(r"([\u4e00-\u9fff/]+)\s*([+−-]?\d+(?:\.\d+)?%?)")
NUMBER = re.compile(r"(?<![a-zA-Z])\d+(?:\.\d+)?%?")
UNITS = (
    "伤害增幅", "伤害减免", "前/后台强度", "前台强度", "后台强度", "生命增幅", "速度增幅",
    "幸运一击率", "幸运一击伤害", "能量", "金币", "攻击力", "经验", "难度", "节点",
    "装备", "刷新", "小队生命值", "首领", "战技点", "星徽", "团队规模",
)


def clean(node):
    return " ".join(node.stripped_strings).replace("\xa0", " ").strip() if node else ""


def csv(value):
    return [item.strip() for item in value.split(",") if item.strip()]


def link_names(node, prefix=""):
    return list(dict.fromkeys(
        a["title"] for a in node.select("a[title]") if a["title"].startswith(prefix)
        and "（页面不存在）" not in a["title"]
    ))


def cells(row):
    return row.find_all(["td", "th"], recursive=False)


def evidence_values(value):
    """Keep numeric tokens and mechanical keywords as source anchors."""
    return {
        "数值摘录": list(dict.fromkeys(NUMBER.findall(value))),
        "机制关键词": [term for term in UNITS if term in value],
    }


def wiki_url(title):
    return BASE + "/sr/" + quote(title, safe="/")


def stable_id(category, name):
    return f"s2:{category}:{name}"


class Collection:
    def __init__(self):
        self.entries = {}
        self.sources = {}

    def source(self, key, title, url, kind="community", revision=None):
        self.sources[key] = dict(id=key, title=title, url=url, kind=kind, revision=revision)
        return key

    def wiki_source(self, key, title, node):
        revision = node.select_one('a[href*="oldid="]')
        match = re.search(r"oldid=(\d+)", revision["href"]) if revision else None
        return self.source(key, "BWIKI · " + title, wiki_url(title),
                           revision=match[1] if match else None)

    def add(self, category, name, source, locator="", *,
            properties=None, summary=None, verification="community", aliases=None, key=None):
        identifier = stable_id(category, key or name)
        if identifier not in self.entries:
            self.entries[identifier] = dict(
                id=identifier, seasonId="s2", categoryId=category, name=name,
                summary=summary, verification=verification, gameVersion="4.7", aliases=aliases or [],
                properties={}, sources=[], facts=[], relations=[],
            )
        entry = self.entries[identifier]
        entry["properties"].update(properties or {})
        citation = dict(sourceId=source, locator=locator)
        if citation not in entry["sources"]:
            entry["sources"].append(citation)
        if summary:
            entry["summary"] = summary
        return entry

    def fact(self, entry, label, value, source, locator=""):
        if value is not None and value != "" and value != [] and value != {}:
            entry["facts"].append(dict(label=label, value=value, sourceId=source, locator=locator))

    def relate(self, entry, category, names, relation_type):
        for name in names:
            target = stable_id(category, name)
            relation = dict(targetId=target, type=relation_type)
            if relation not in entry["relations"]:
                entry["relations"].append(relation)

    def export(self):
        for entry in self.entries.values():
            entry["relations"] = [item for item in entry["relations"] if item["targetId"] in self.entries]
        return {"sources": list(self.sources.values()), "entries": list(self.entries.values())}


def load_page(key, refresh):
    path = ROOT / ".cache" / f"{key}.html"
    if refresh or not path.is_file():
        response = requests.get(wiki_url(PAGES[key]), timeout=25)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, "html.parser", from_encoding="utf-8")
        if not soup.select_one(".mw-parser-output"):
            raise ValueError(f"{key}: expected MediaWiki article")
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(response.content)
        return soup
    return BeautifulSoup(path.read_bytes(), "html.parser", from_encoding="utf-8")


def season_panels(soup, season_name="入画奇航"):
    for tabs in soup.select(".resp-tabs"):
        labels = tabs.select(":scope > .resp-tabs-list > li")
        panels = tabs.select(":scope > .resp-tabs-container > .resp-tab-content")
        for label, panel in zip(labels, panels, strict=True):
            if clean(label) == season_name:
                yield panel


def wiki_detail(book, anchor, name, category):
    key = f"bw-{category}-{name}"
    url = urljoin(BASE, anchor["href"])
    base, _, locator = url.partition("#")
    book.source(key, f"BWIKI · {name}", base)
    return key, locator


def import_characters(book, soup, source):
    for row in next(season_panels(soup)).select("tr.divsort"):
        columns = cells(row)
        name = clean(columns[1])
        anchor = columns[1].select_one("a[href]")
        detail, locator = wiki_detail(book, anchor, name, "character")
        props = {
            "站位": POSITION.get(row["data-param2"], row["data-param2"]),
            "费用": [int(i) for i in csv(row["data-param6"]) if i.isdecimal()],
            "定位": csv(row["data-param1"]),
        }
        bonds = csv(row["data-param3"])
        entry = book.add("character", name, source, "入画奇航", properties=props)
        book.add("character", name, detail, locator)
        book.fact(entry, "羁绊", bonds, source, "入画奇航")
        book.relate(entry, "bond", bonds, "羁绊")
        for category, field in (("empowerment", "角色赋能"), ("star", "星级与星魂")):
            child = book.add(category, name, detail, locator, verification="pending",
                             properties={"待核字段": field}, key=name)
            book.relate(entry, category, [name], field)
            book.relate(child, "character", [name], "角色")


def import_bonds(book, soup, source):
    for card in next(season_panels(soup)).select(".divsort"):
        name = clean(card)
        anchor = card.select_one('a[href*="#入画奇航"]')
        detail, locator = wiki_detail(book, anchor, name, "bond")
        limits = [int(card[k]) for k in ("data-param2", "data-param3") if card.get(k, "").isdecimal()]
        props = {"类型": card["data-param1"], "触发人数范围": limits}
        book.add("bond", name, source, "入画奇航", properties=props)
        book.add("bond", name, detail, locator)


def import_equipment(book, soup, source):
    for row in (r for panel in season_panels(soup) for r in panel.select("tr.divsort")):
        columns = cells(row)
        name = clean(columns[1])
        detail, locator = wiki_detail(book, columns[1].select_one("a[href]"), name, "equipment")
        parts = [a["title"] for a in columns[6].select("a[title]") if a.select_one("img")]
        stats = {label: value for label, value in STAT.findall(clean(columns[4]))}
        effect = clean(columns[5])
        props = {"类型": clean(columns[2]), "标签": csv(row["data-param3"]), "基础属性": stats}
        if "唯一装备" in effect:
            props["唯一装备"] = True
        if parts:
            props["来源道具"] = parts
        entry = book.add("equipment", name, source, "入画奇航", properties=props)
        book.add("equipment", name, detail, locator)
        for label, value in evidence_values(effect).items():
            book.fact(entry, label, value, source, "入画奇航")
        recommended = link_names(columns[8])
        book.relate(entry, "equipment", parts, "来源道具")
        book.relate(entry, "character", recommended, "适配角色")
        for char in recommended:
            if member := book.entries.get(stable_id("character", char)):
                book.relate(member, "equipment", [name], "推荐装备")


def import_environments(book, soup, source):
    bond_names = {e["name"] for e in book.entries.values() if e["categoryId"] == "bond"}
    for row in soup.select("tr.divsort"):
        columns = cells(row)
        name = clean(columns[1])
        effect = clean(columns[2])
        linked_bond = next((b for b in sorted(bond_names) if name == b + "邀请"), None)
        explicit_s2 = linked_bond or name in {"光环采购", "提前登场", "青梅牛马"}
        if not explicit_s2 and any(
            name == old + suffix
            for old in ("贝洛伯格", "银河学者", "列车同行", "狼狩", "昼之半神", "夜之半神", "仙舟",
                        "战技点", "盛会之星", "量子同频", "命运圣杯", "减益", "燃血")
            for suffix in ("邀请", "概念股", "契约")
        ):
            continue
        detail, locator = wiki_detail(book, columns[1].select_one("a[href]"), name, "environment")
        check = "community" if explicit_s2 else "pending"
        props = {"类型": "羁绊邀请" if linked_bond else "环境", "赛季归属": "S2 线索" if explicit_s2 else "混季索引，待核"}
        entry = book.add("environment", name, source, properties=props, verification=check)
        book.add("environment", name, detail, locator)
        for label, value in evidence_values(effect).items():
            book.fact(entry, label, value, source)
        if linked_bond:
            book.relate(entry, "bond", [linked_bond], "开局羁绊")
        book.relate(entry, "equipment", link_names(columns[4]), "开局装备")
        book.relate(entry, "character", [n.split("/")[-1] for n in link_names(columns[3])], "开局员工")


def import_rivals(book, soup, source):
    teams, affixes = soup.select(".mw-parser-output table")[:2]
    for row in teams.select("tr")[1:]:
        columns = cells(row)
        entry = book.add("rival", clean(columns[0]), source, "竞争对手图鉴",
                         properties={"类型": "竞争对手编队", "赛季归属": "混季索引，待核"},
                         verification="pending")
        for label, column in zip(("首领", "精英敌人", "普通敌人"), columns[1:]):
            book.fact(entry, label, link_names(column), source, "竞争对手图鉴")
    for row in affixes.select("tr")[1:]:
        columns = cells(row)
        if len(columns) < 3:
            continue
        name = clean(columns[1])
        if not name:
            continue
        entry = book.add("rival", name, source, "敌人标签", key=f"敌人词缀/{name}",
                         properties={"类型": "敌人词缀", "赛季归属": "混季索引，待核"},
                         verification="pending")
        for label, value in evidence_values(clean(columns[2])).items():
            book.fact(entry, label, value, source, "敌人标签")


def item_counts(cell):
    counts = []
    for obj in re.split(r"[、，,]", clean(cell)):
        suffix = re.fullmatch(r"\s*(.*?)\s*[×xX*]\s*(\d+)\s*", obj)
        prefix = re.fullmatch(r"\s*(\d+)\s+(.+?)\s*", obj)
        if suffix:
            counts.append({"物品": suffix[1], "数量": int(suffix[2])})
        elif prefix:
            counts.append({"物品": prefix[2], "数量": int(prefix[1])})
    return counts


def import_rewards(book, soup, source):
    root = soup.select_one(".mw-parser-output")
    first = root.select_one("table.wikitable")
    header, values = [cells(row) for row in first.select("tr")[:2]]
    for threshold, reward in zip(header, values, strict=True):
        points = int(clean(threshold))
        entry = book.add("reward", f"{points:,} 积分档", source, "积分奖励", properties={"类型": "积分奖励", "积分": points})
        book.fact(entry, "奖励", item_counts(reward), source, "积分奖励")
    for panels, group in zip(root.select(".main-line-wrap"), ("羁绊链路", "创业指南")):
        for index, panel in enumerate(panels.select(".resp-tab-content"), 1):
            for i, table in enumerate(panel.select("table"), 1):
                heading = table.find_previous(["h3", "h4"])
                label = clean(heading) if group == "羁绊链路" else group
                for j, row in enumerate(table.select("tr")[1:], 1):
                    columns = cells(row)
                    if len(columns) < 2:
                        continue
                    goal = clean(columns[0])
                    if not goal:
                        continue
                    anchor = label if group == "羁绊链路" else group
                    props = {"类型": group}
                    key = f"{group}/{index}/{i}/{j}"
                    if group == "创业指南":
                        props["章节"] = index
                        props["目标关键词"] = evidence_values(goal)["机制关键词"]
                        props["次数"] = evidence_values(goal)["数值摘录"]
                        name = f"创业指南 第{index}章 · 目标 {j}" if i == 1 else f"创业指南 第{index}章 · 章节奖励"
                    else:
                        match = re.search(r"激活(\d+)", goal)
                        if not match:
                            continue
                        count = int(match[1])
                        name = f"{label} · {count} 人"
                        props["人数"] = count
                        if "投资大师" in goal:
                            props["最低职级"] = "投资大师"
                            name += "（职级挑战）"
                        if len(columns) > 2 and "标准博弈" in clean(columns[2]):
                            props["模式"] = "标准博弈"
                        key = name
                    entry = book.add("reward", name, source, anchor, key=key, properties=props)
                    book.fact(entry, "奖励", item_counts(columns[1]), source, anchor)
                    if group == "羁绊链路":
                        book.relate(entry, "bond", [label], "挑战羁绊")


def import_shop(book, soup, source):
    for table in soup.select(".mw-parser-output table"):
        rows = table.select("tr")
        headers = [clean(c) for c in cells(rows[0])]
        if headers[:2] == ["等级", "1费角色"]:
            entry = book.add("mechanic", "商店刷新概率", source, "刷新概率", verification="pending",
                             properties={"赛季归属": "常驻玩法资料，S2 概率待核"})
            for row in rows[1:]:
                values = [clean(c) for c in cells(row)]
                if len(values) == len(headers):
                    book.fact(entry, f"{values[0]} 级", dict(zip(headers[1:], values[1:])), source, "刷新概率")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    book = Collection()
    handlers = {
        "character": import_characters, "bond": import_bonds, "equipment": import_equipment,
        "environment": import_environments, "rival": import_rivals,
        "season": import_rewards, "start": import_shop,
    }
    for key, handler in handlers.items():
        soup = load_page(key, args.refresh)
        if not soup.select_one(".mw-parser-output"):
            raise ValueError(f"{key}: invalid cached article")
        book.wiki_source(f"bw-{key}", PAGES[key], soup)
        handler(book, soup, f"bw-{key}")
    payload = book.export()
    for key in ("character", "bond", "equipment"):
        if not any(entry["categoryId"] == key for entry in payload["entries"]):
            raise ValueError(f"Empty S2 tab for {key}")
    target = ROOT / "data" / "imported.json"
    stage = target.with_suffix(".json.tmp")
    stage.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    stage.replace(target)
    print(f"Imported {len(payload['entries'])} public wiki entries")


if __name__ == "__main__":
    main()
