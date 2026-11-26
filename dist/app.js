(() => {
  "use strict";

  const dataset = window.CURRENCY_WARS_DATA;
  const view = document.getElementById("view");
  if (!dataset) {
    view.textContent = "数据文件未加载。请确认 data.js 与网页位于同一目录。";
    return;
  }
  const categories = new Map(dataset.categories.map(category => [category.id, category]));
  const season = dataset.seasons.find(item => item.id === dataset.activeSeason);
  const rows = dataset.entries.filter(entry => entry.seasonId === season.id);
  const entries = new Map(rows.map(entry => [entry.id, entry]));
  const sources = new Map(dataset.sources.map(source => [source.id, source]));
  const indexed = new Map();
  const reverse = new Map();
  const status = { official: "官方资料", community: "社区图鉴", pending: "待核对", mixed: "来源有分歧", client: "游戏数据" };
  const coverageLabels = { indexed: "索引已建", partial: "部分收录", pending: "待补全" };
  const groups = ["阵容图鉴", "经营与构筑", "赛季机制", "规则与进度"];
  const collator = new Intl.Collator("zh-Hans", { numeric: true });
  const hero = document.getElementById("hero");
  const input = document.getElementById("query");
  const navigation = document.getElementById("categories");
  const pageSize = 35;
  let page = 1;
  let filterType = "";
  let filterStatus = "";

  for (const entry of rows) {
    const relationNames = entry.relations.map(relation => entries.get(relation.targetId)?.name || "");
    const lookup = [entry.name, entry.summary, entry.aliases, entry.properties, entry.facts.map(fact => fact.value), relationNames];
    indexed.set(entry.id, JSON.stringify(lookup).toLocaleLowerCase());
    for (const relation of entry.relations) {
      if (!reverse.has(relation.targetId)) reverse.set(relation.targetId, []);
      reverse.get(relation.targetId).push({ targetId: entry.id, type: relation.type });
    }
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function link(text, href, className) {
    const node = el("a", className, text);
    node.href = href;
    return node;
  }

  function route(target, value) {
    return "#" + target + (value ? "/" + encodeURIComponent(value) : "");
  }

  function sectionHead(title, note) {
    const head = el("div", "section-head");
    head.append(el("h2", "", title));
    if (note) head.append(el("span", "count", note));
    return head;
  }

  function card(title, description, href, meta, featured = false) {
    const node = link(undefined, href, "card" + (featured ? " feature" : ""));
    const top = el("div", "card-top");
    top.append(el("h3", "", title));
    node.append(top, el("p", "", description), el("span", "card-meta", meta));
    return node;
  }

  function count(category) {
    return rows.filter(entry => entry.categoryId === category).length;
  }

  function renderNav(active) {
    const content = document.createDocumentFragment();
    for (const group of groups) {
      content.append(el("p", "nav-group", group));
      for (const category of dataset.categories.filter(item => item.group === group)) {
        const item = link(category.name, route("category", category.id));
        item.dataset.category = category.id;
        if (category.id === active) item.setAttribute("aria-current", "page");
        item.append(el("span", "count", count(category.id)));
        content.append(item);
      }
    }
    navigation.replaceChildren(content);
  }

  function renderHome() {
    view.append(sectionHead("赛季机制"));
    const featured = el("div", "card-grid");
    featured.append(
      card("奇遇伙伴", "开局抽取伙伴，在对局中触发装备、经济或节点效果。", route("category", "companion"), "新赛季玩法", true),
      card("主角光环", "前两位面首领战前指定主角，获取局内强化。", route("category", "aura"), count("aura") + " 条图鉴", true),
      card("优势布局", "查看幻乐晶球、常驻优势以及赛季能力。", route("category", "talent"), "进度与天赋", true),
    );
    view.append(featured, sectionHead("图鉴目录", dataset.categories.length + " 个栏目"));
    const grid = el("div", "card-grid");
    const featureCategories = new Set(["companion", "aura", "talent"]);
    for (const category of dataset.categories.filter(item => !featureCategories.has(item.id))) {
      const confirmed = rows.filter(entry => entry.categoryId === category.id && entry.verification !== "pending").length;
      const total = count(category.id);
      const note = confirmed === total ? total + " 条" : confirmed + " 条已录 · " + (total - confirmed) + " 条待核";
      grid.append(card(category.name, category.description, route("category", category.id), note));
    }
    view.append(grid);
  }

  function selectFilter(label, options, current, onChange) {
    const container = el("label", "", label);
    const select = el("select");
    for (const [value, name] of options) {
      const option = el("option", "", name);
      option.value = value;
      select.append(option);
    }
    select.value = current;
    select.addEventListener("change", () => onChange(select.value));
    container.append(select);
    return container;
  }

  function rowType(entry) {
    const props = entry.properties;
    return props["稀有度"] || props["类型"] || props["客户端类型"] || props["站位"] || "";
  }

  function rowMeta(entry) {
    const fields = [];
    if (entry.properties["费用"]?.length) fields.push(entry.properties["费用"].join("/") + " 费");
    const type = rowType(entry);
    if (type) fields.push(type);
    if (entry.properties["图鉴序号"]) fields.push(entry.properties["图鉴序号"]);
    if (entry.properties["出现位面"]?.length) fields.push("位面 " + entry.properties["出现位面"].join("、"));
    const groups = entry.facts.find(fact => fact.label === "羁绊")?.value;
    if (groups?.length) fields.push(groups.join(" · "));
    return fields.join("　") || entry.summary || categories.get(entry.categoryId).name;
  }

  function renderList(categoryId, query, focusLabel) {
    view.replaceChildren();
    const category = categories.get(categoryId);
    const terms = query.toLocaleLowerCase().split(/\s+/).filter(Boolean);
    const pool = rows.filter(entry => (!category || entry.categoryId === category.id) &&
      terms.every(term => indexed.get(entry.id).includes(term)));
    const types = [...new Set(pool.map(rowType).filter(Boolean))].sort(collator.compare);
    const results = pool.filter(entry => (!filterType || rowType(entry) === filterType) &&
      (!filterStatus || entry.verification === filterStatus));
    results.sort((a, b) => {
      const q = query.toLocaleLowerCase();
      if (q) {
        const rank = item => item.name.toLocaleLowerCase() === q ? 2 : Number(item.name.toLocaleLowerCase().includes(q));
        const priority = rank(b) - rank(a);
        if (priority) return priority;
      }
      return Number(a.verification === "pending") - Number(b.verification === "pending") ||
        collator.compare(a.name, b.name);
    });

    const title = category ? category.name : query ? "搜索结果 · " + query : "全部条目";
    view.append(sectionHead(title, results.length + " 条"));
    if (category) view.append(el("p", "section-note", category.description));
    if (categoryId === "talent") {
      const layouts = el("div", "relations");
      for (const name of ["赛季优势布局", "常驻优势布局"]) {
        layouts.append(link(name, route("entry", "s2:talent:" + name), "chip"));
      }
      view.append(layouts);
    }
    const toolbar = el("div", "toolbar");
    const statusFilter = selectFilter("核对状态", [["", "全部状态"], ...Object.entries(status)], filterStatus, value => {
      filterStatus = value;
      page = 1;
      renderList(categoryId, query, "核对状态");
    });
    toolbar.append(statusFilter);
    if (types.length && category) {
      toolbar.append(selectFilter("条目分类", [["", "全部分类"], ...types.map(type => [type, type])], filterType, value => {
        filterType = value;
        page = 1;
        renderList(categoryId, query, "条目分类");
      }));
    }
    view.append(toolbar);
    const pages = Math.max(1, Math.ceil(results.length / pageSize));
    page = Math.min(page, pages);
    if (results.length) {
      const list = el("div", "results");
      for (const entry of results.slice((page - 1) * pageSize, page * pageSize)) {
        const row = link(undefined, route("entry", entry.id), "result-row");
        const badge = el("span", "badge " + entry.verification, status[entry.verification]);
        row.append(el("span", "row-name", entry.name), el("span", "row-meta", rowMeta(entry)), badge);
        list.append(row);
      }
      view.append(list);
    } else {
      view.append(el("p", "banner", "当前筛选没有找到条目。可切换分类或使用较短的关键词。"));
    }
    if (pages > 1) {
      const pager = el("div", "pager");
      for (const [direction, label] of [[-1, "上一页"], [1, "下一页"]]) {
        const action = el("button", "", label);
        action.disabled = page + direction < 1 || page + direction > pages;
        action.addEventListener("click", () => {
          page += direction;
          renderList(categoryId, query, label);
          document.getElementById("search").scrollIntoView({ block: "start" });
        });
        if (direction === 1) pager.append(el("span", "count", "第 " + page + " / " + pages + " 页"));
        pager.append(action);
      }
      view.append(pager);
    }
    if (focusLabel) {
      const control = [...view.querySelectorAll("button, select")].find(node =>
        node.textContent === focusLabel || node.parentElement.firstChild.textContent === focusLabel);
      if (control) control.focus({ preventScroll: true });
    }
  }

  function sourceLink(citation, text, className) {
    const source = sources.get(citation.sourceId);
    const url = new URL(source.url);
    if (citation.locator && !/^(表行|专题|配置)/.test(citation.locator)) url.hash = citation.locator;
    const anchor = link(text || source.title, url, className);
    anchor.target = "_blank";
    anchor.rel = "noopener noreferrer";
    if (citation.locator) anchor.title = citation.locator;
    return anchor;
  }

  function format(value) {
    if (Array.isArray(value)) return value.map(format).join(" ／ ");
    if (value && typeof value === "object") {
      if (value["物品"] && value["数量"] !== undefined) return value["物品"] + " × " + value["数量"];
      return Object.entries(value).map(([k, v]) => k + " " + format(v)).join("，");
    }
    if (typeof value === "boolean") return value ? "是" : "否";
    return String(value ?? "");
  }

  function renderMechanics(article, entry, category, title) {
    const ids = new Set(entry.relations.map(relation => relation.targetId));
    const related = [...ids].map(id => entries.get(id)).filter(item => item?.categoryId === category);
    if (!related.length) return;
    const items = el("dl", "mechanics-list detail-list");
    for (const item of related) {
      const name = el("dt");
      name.append(link(item.name, route("entry", item.id)));
      items.append(name, el("dd", "", item.summary || "查看条目中的触发条件与数值。"));
    }
    article.append(el("h3", "", title), items);
  }

  function renderSkillNumbers(article, facts) {
    const skills = facts.filter(fact => fact.value?.["分星效果"]);
    if (!skills.length) return;
    article.append(el("h3", "", "技能数值"));
    article.append(el("p", "number-note", "按星级与站位查数值。前台技能有行迹等级差异时，表中注明所用等级。"));
    for (const skill of skills) {
      const detail = el("details", "skill-numbers");
      detail.append(el("summary", "", skill.label));
      const table = el("dl", "detail-list");
      for (const [tier, lines] of Object.entries(skill.value["分星效果"])) {
        const body = el("dd");
        const list = el("ul", "numeric-list");
        for (const line of lines) list.append(el("li", "", line));
        body.append(list);
        table.append(el("dt", "", tier), body);
      }
      detail.append(table, sourceLink(skill, "数值出处", "fact-source"));
      article.append(detail);
    }
  }

  function renderStarNumbers(article, facts) {
    const stats = facts.filter(fact => fact.sourceId === "client-RoleStar" && /^(?:\d+ 费 · )?\d+ 星$/.test(fact.label));
    if (!stats.length) return;
    const content = el("dl", "detail-list");
    for (const row of stats) {
      const value = el("dd", "", format(row.value));
      value.append(sourceLink(row, "出处", "fact-source"));
      content.append(el("dt", "", row.label), value);
    }
    article.append(el("h3", "", "分星基础面板"), content);
  }

  function renderDamageCalculator(article) {
    const panel = el("section", "damage-calculator");
    panel.append(el("h3", "", "单段伤害试算"));
    panel.append(el("p", "number-note", "原伤害应已经结算常规战斗乘区。若输入最终面板强度，强度提高填 0%。"));
    const form = el("form", "damage-form");
    const inputs = new Map();
    const fields = [
      ["base", "单段原伤害", 10000, 0],
      ["power", "对应站位基础强度", 200, 0],
      ["powerGain", "对应强度提高（%）", 20, -100],
      ["gain", "适用伤害增幅（%）", 30, -100],
      ["independent", "独立伤害增幅（%）", 10, -100],
      ["chance", "幸运一击率（%）", 50, 0],
      ["bonus", "幸运一击伤害（%）", 120, 0],
      ["ratio", "按原伤害比例（%）", 100, 0],
      ["correction", "未计入的角色与星魂补正（%）", 0, -100],
    ];
    for (const [id, label, initial, minimum] of fields) {
      const field = el("label", "", label);
      const input = el("input");
      input.type = "number";
      input.value = initial;
      input.min = minimum;
      input.step = "any";
      inputs.set(id, input);
      field.append(input);
      form.append(field);
    }
    const toggleLabel = el("label", "damage-toggle");
    const toggle = el("input");
    toggle.type = "checkbox";
    toggle.checked = true;
    toggleLabel.append(toggle, document.createTextNode("本段可触发幸运一击"));
    form.append(toggleLabel);
    const result = el("dl", "damage-result");
    result.setAttribute("aria-live", "polite");
    const outputs = new Map();
    for (const [id, title] of [["panel", "结算使用的强度"], ["normal", "未触发时"], ["lucky", "触发时"], ["mean", "平均伤害"]]) {
      const metric = el("div");
      const output = el("dd");
      outputs.set(id, output);
      metric.append(el("dt", "", title), output);
      result.append(metric);
    }
    const display = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
    function calculate() {
      const get = key => {
        const input = inputs.get(key);
        return Math.max(Number(input.min), Number(input.value) || 0);
      };
      const panelStrength = get("power") * (1 + get("powerGain") / 100);
      const ordinary = get("base") * panelStrength / 100 * (1 + get("gain") / 100) *
        (1 + get("independent") / 100) * get("ratio") / 100 * (1 + get("correction") / 100);
      const probability = toggle.checked ? Math.min(get("chance"), 100) / 100 : 0;
      const extra = get("bonus") / 100;
      outputs.get("panel").textContent = display.format(panelStrength);
      outputs.get("normal").textContent = display.format(ordinary);
      outputs.get("lucky").textContent = toggle.checked ? display.format(ordinary * (1 + extra)) : "不判定";
      outputs.get("mean").textContent = display.format(ordinary * (1 + probability * extra));
    }
    form.addEventListener("input", calculate);
    form.addEventListener("submit", event => event.preventDefault());
    calculate();
    panel.append(form, result);
    article.append(panel);
  }

  function renderDetail(id) {
    const entry = entries.get(id);
    if (!entry) {
      view.append(el("p", "banner", "该条目不在当前快照中。"), link("回到总览", "#home"));
      return;
    }
    const article = el("article", "detail");
    const isCharacter = entry.categoryId === "character";
    const isDamageGuide = entry.id === "s2:mechanic:伤害计算";
    article.append(link(categories.get(entry.categoryId).name, route("category", entry.categoryId)),
      el("h2", "", entry.name), el("span", "badge " + entry.verification, status[entry.verification]));
    if (entry.summary) {
      if (isCharacter) article.append(el("h3", "", "货币战争专属加强"));
      article.append(el("p", "", entry.summary));
    }
    if (entry.verification === "pending") {
      article.append(el("p", "banner", "该条目仍有资料或赛季归属待确认。"));
    }
    if (isDamageGuide) renderDamageCalculator(article);
    const data = el("dl", "detail-list");
    for (const [label, value] of Object.entries(entry.properties)) {
      if (format(value)) data.append(el("dt", "", label), el("dd", "", format(value)));
    }
    for (const fact of entry.facts) {
      if (isCharacter && fact.label === "羁绊") continue;
      if (fact.value?.["分星效果"]) continue;
      if (isCharacter && fact.sourceId === "client-RoleStar" && /^(?:\d+ 费 · )?\d+ 星$/.test(fact.label)) continue;
      const item = el("dd", "", format(fact.value));
      item.append(sourceLink(fact, "出处", "fact-source"));
      data.append(el("dt", "", fact.label), item);
    }
    if (data.childElementCount) article.append(el("h3", "", isCharacter ? "站位与实战联动" : "规则与数值"), data);
    if (isCharacter) {
      renderStarNumbers(article, entry.facts);
      renderMechanics(article, entry, "bond", "关联羁绊");
      renderMechanics(article, entry, "equipment", "关联装备与效果");
      const empowerment = entry.relations.map(relation => entries.get(relation.targetId))
        .find(item => item?.categoryId === "empowerment");
      if (empowerment) renderSkillNumbers(article, empowerment.facts);
    }
    if (entry.categoryId === "empowerment") renderSkillNumbers(article, entry.facts);
    const relations = new Map();
    for (const relation of [...entry.relations, ...(reverse.get(id) || [])]) {
      const target = entries.get(relation.targetId);
      if (isCharacter && target && ["bond", "equipment"].includes(target.categoryId)) continue;
      if (target && !relations.has(relation.targetId)) {
        relations.set(relation.targetId, relation);
      }
    }
    if (relations.size) {
      const chips = el("div", "relations");
      for (const relation of relations.values()) {
        const target = entries.get(relation.targetId);
        const category = categories.get(target.categoryId);
        const node = target.properties["图鉴序号"];
        const label = node && relation.type === "布局连线" ? target.name + " · " + node :
          target.name === entry.name ? category.name : target.name;
        const chip = link(label, route("entry", target.id), "chip");
        chip.title = category.name + " · " + relation.type;
        chips.append(chip);
      }
      article.append(el("h3", "", "关联条目"), chips);
    }
    const citations = el("ul", "source-list");
    for (const citation of entry.sources) {
      const item = el("li");
      item.append(sourceLink(citation));
      if (citation.locator) item.append(document.createTextNode(" · " + citation.locator));
      if (!isCharacter && sources.get(citation.sourceId).revision) {
        item.append(document.createTextNode(" · 修订 " + sources.get(citation.sourceId).revision));
      }
      citations.append(item);
    }
    article.append(el("h3", "", "资料来源"), citations);
    view.append(article);
  }

  function renderCoverage() {
    const panel = el("section", "detail");
    panel.append(sectionHead("收录进度"));
    const coverage = dataset.coverage.filter(item => item.seasonId === season.id);
    for (const [field, title] of [["done", "已完成"], ["todo", "TODO 清单"]]) {
      const section = el("section");
      section.append(el("h3", "", title));
      for (const item of coverage.filter(item => item[field])) {
        const row = el("div", "coverage-row");
        const category = categories.get(item.categoryId);
        const head = el("div");
        head.append(link(category.name, route("category", category.id)));
        if (field === "done") head.append(el("div", "count", coverageLabels[item.state]));
        row.append(head, el("div", "", item[field]));
        section.append(row);
      }
      panel.append(section);
    }
    view.append(panel);
  }

  function renderSources() {
    const panel = el("section", "detail");
    panel.append(sectionHead("资料来源", dataset.sources.length + " 个来源"));
    const official = el("ul", "source-list");
    const client = el("ul", "source-list");
    const community = el("ul", "source-list");
    for (const source of dataset.sources) {
      const row = el("li");
      row.append(sourceLink({ sourceId: source.id }));
      if (source.revision) row.append(document.createTextNode(" · 修订 " + source.revision));
      ({ official, client, community }[source.kind] || community).append(row);
    }
    panel.append(el("h3", "", "官方公告与接口"), official, el("h3", "", "4.7 客户端配置镜像"), client,
      el("h3", "", "社区与图鉴"), community);
    view.append(panel);
  }

  function render() {
    const [target, ...segments] = location.hash.slice(1).split("/");
    let argument = "";
    try { argument = decodeURIComponent(segments.join("/")); } catch { argument = segments.join("/"); }
    page = 1;
    filterType = "";
    filterStatus = "";
    hero.hidden = Boolean(target && target !== "home");
    input.value = target === "search" ? argument : "";
    renderNav(target === "category" ? argument : entries.get(argument)?.categoryId);
    for (const navLink of document.querySelectorAll(".top-inner nav a")) {
      if (navLink.hash === "#" + (target || "home")) navLink.setAttribute("aria-current", "page");
      else navLink.removeAttribute("aria-current");
    }
    view.replaceChildren();
    if (target === "category" && categories.has(argument)) renderList(argument, "");
    else if (target === "entry") renderDetail(argument);
    else if (target === "search") renderList("", argument);
    else if (target === "coverage") renderCoverage();
    else if (target === "sources") renderSources();
    else renderHome();
    const title = view.querySelector("h2");
    document.title = hero.hidden && title ? title.textContent + " · 入画奇航 Wiki" : "入画奇航 · 货币战争 Wiki";
  }

  document.getElementById("version").textContent = "版本 " + season.gameVersion + " · " + season.startDate + " 开放";
  document.getElementById("snapshot").textContent = "资料快照 " + dataset.snapshot;
  document.getElementById("search").addEventListener("submit", event => {
    event.preventDefault();
    location.hash = route("search", input.value.trim());
  });
  window.addEventListener("hashchange", () => {
    if (location.hash !== "#content") {
      render();
      window.scrollTo(0, 0);
    }
  });
  render();
})();
