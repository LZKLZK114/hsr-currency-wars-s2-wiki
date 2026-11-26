# 货币战争 S2 · 入画奇航 Wiki

本地 Wiki 使用简体中文，资料日期为 2026-11-26。赛季从 4.7 更新后开始，赛季结束时间保留为空。网页可按名称和关键词检索，也可按栏目、分类和核对状态筛选。条目页保留来源位置和相关员工、羁绊、装备的双向跳转。

## 打开方式

- 双击 `dist/index.html` 可离线浏览，整个 `dist` 目录一起移动即可。
- `data/currency-wars.sqlite3` 可用 SQLite 客户端直接查询。
- `dist/api/v1/snapshot.json` 是包含赛季、条目、字段来源、关系列表和覆盖状态的完整 JSON 快照。
- 在项目目录运行 `python scripts/serve.py`，浏览器访问 `http://127.0.0.1:8765/`，同时启用下列查询接口。
- 网页顶部的「收录进度」含逐栏目的「已完成」与「TODO 清单」。

## API v1

| 路径 | 用途 |
| --- | --- |
| `/api/v1/catalog` | 数据版本、赛季标识、栏目和收录进度 |
| `/api/v1/entries?season=s2&category=equipment&q=星航&limit=50&offset=0` | 条目分页检索，可加 `verification=pending` |
| `/api/v1/entries/{id}` | 条目详情、字段出处和关系。路径参数按 UTF-8 URL 编码 |
| `/api/v1/sources` | 来源类型、原链接与修订号 |
| `/api/v1/coverage` | 逐栏目的已完成项 `done`、待办 `todo` 及收录状态 |
| `/api/v1/snapshot.json` | 可供独立前端、脚本或数据工具读取的快照 |

接口仅监听本机。静态部署可直接提供 Wiki 和 JSON 快照，其余查询接口由本地 Python 服务提供。

## 来源与覆盖

先用 HoYoLAB 官方公开 JSON 和国服公告确认赛季、入口、重制范围和奖励口径，再按客户端配置的赛季 ID=2 关联策略、环境、物品、配方、角色与羁绊，最后用社区图鉴补充说明。客户端配置来自 Dimbreath 的公开镜像修订 `25cf028e97`。Wiki 保留各来源的编号、链接与版本。B 站 Wiki 整理内容适用其标注的 CC BY-NC-SA 4.0，游戏资源和原文本权利归其权利人。 [HoYoLAB 赛季公告](https://www.hoyolab.com/article/47271769) · [客户端镜像修订](https://git.yuuki.me/Backup/StarRail_Data/commit/25cf028e97b54a640c674bd8ce0c8a4d65805c8d) · [BWIKI 赛季页](https://wiki.biligame.com/sr/货币战争•入画奇航) · [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/deed.zh-hans)

统计包含索引条目和待核记录。客户端角色表将阿哈的多档配置拆成三行，Wiki 合并为一项。官方的 60 名员工、29 个羁绊与图鉴的 61 项角色（含帕姆王）、34 项羁绊（含 5 项特殊羁绊）使用各自口径。配置参数的原单位可能是倍率，如 `0.12` 可能表示 12%。效果条件还需结合对应的客户端文本和脚本，尤其是赛季权重、动态结算、共用词缀与图鉴可见性。混季候选、积分重置周期分歧和逐项缺口见网页的「收录进度」。

## 如何继续填充

1. 在 `data/catalog.json` 添加赛季或栏目信息。现有 ID 用 `赛季:栏目:条目标识`，条目改名时保留旧 ID，可追加别名。
2. 在 `data/editorial.json` 增加手工核对的数据。条目、数值和关系示例都在该文件，新证据用来源 ID 关联。可用同一 ID 补充或订正导入条目。仅改属性时无需重复录入全部字段。
   员工的中文机制说明及关联羁绊、装备释义集中在 `data/role-notes.json`。角色说明的顺序为专属加强、实战联动、可选的前台赋能和后台赋能。关联关系沿用图鉴导入结果，释义修改后会同时更新角色页及对应羁绊、装备页。
   分星技能、装备和羁绊的数值存于 `data/combat-numbers.json`。刷新客户端表后可运行 `python scripts/combat_numbers.py` 更新，接着重新构建。前台普攻默认取行迹 6 级，其余多级技能默认取 10 级，页面标出实际取值等级。
   优势布局的节点效果与数值也由同一脚本生成。构建器将节点间的关联配置转为可点击的布局连线。图鉴序号用于识别同名节点，依照配置排序。逐栏目的进度维护在 `data/editorial.json` 的 `coverage` 中，分别更新 `done` 和 `todo`。
3. `data/imported.json` 保存公开 Wiki 表的结构化快照，`data/reference-index.json` 保存策略与光环的社区补充，`data/client.json` 保存可独立重建的客户端关联结果。离线重建运行 `python scripts/build.py`，无需安装第三方库。
4. 更新采集先运行 `python -m pip install -r requirements.txt`。运行 `python scripts/official.py` 核对公告，运行 `python scripts/client.py --refresh` 下载并导入固定修订。已有数据表目录时，可用 `python scripts/client.py --input 路径` 离线导入。社区 Wiki 表可用 `python scripts/ingest.py --refresh` 更新，最后执行 `python scripts/build.py`。采集失败时保留已生成的结构化快照。赛季或客户端版本改变时先更新赛季选择与修订号，再检查导入字段和条目覆盖。

SQLite 的 `entries` 保存稳定 ID、赛季和类型字段。可扩展属性保存在 JSON 列，`facts` 记录需要逐项溯源的参数，`relations` 用外键连接员工、装备和羁绊。存在差异的证据可以保留在同一条目下，并以 `mixed` 标记。构建器会校验重复 ID、引用和 SQLite 完整性。

查询示例

```sql
SELECT name, json_extract(properties, '$.费用') AS cost
FROM entries
WHERE season_id = 's2' AND category_id = 'character'
ORDER BY name;
```
