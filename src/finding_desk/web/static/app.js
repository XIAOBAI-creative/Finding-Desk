"use strict";
const $ = (id) => document.getElementById(id),
  token = document.querySelector('meta[name="csrf-token"]').content;
const paths = {
  grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  book: "M12 6Q8 3 2 5v15q6-2 10 1 4-3 10-1V5q-6-2-10 1v15",
  upload: "M12 16V3m-5 5 5-5 5 5M3 14v5a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-5",
  refresh: "M20 10A8 8 0 0 0 6 6L3 9m0-6v6h6m-5 5a8 8 0 0 0 14 4l3-3m0 6v-6h-6",
  layers: "m12 2 10 5-10 5L2 7zM2 12l10 5 10-5M2 17l10 5 10-5",
  activity: "M2 12h5l3-9 4 18 3-9h5",
  alert: "M10.2 4q1.8-3 3.6 0l8.1 14q1.6 3-2 3H4q-3.5 0-2-3ZM12 9v5m0 3v.1",
  check: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M8 12l3 3 5-6",
  table: "M3 4h18v16H3zM3 9h18M3 14h18M10 9v11",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0m-2 5 6 6",
  team: "M15 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M3 20v-1c0-6 15-6 15 0v1m0-16c4 1 4 7 0 8m2 3q3 1 2 5",
  right: "m9 6 6 6-6 6",
  left: "m15 6-6 6 6 6",
  x: "m6 6 12 12M6 18 18 6",
  plus: "M4 12h16M12 4v16",
};
function el(tag, cls = "", txt = "") {
  const n = document.createElement(tag);
  n.className = cls;
  n.textContent = txt;
  return n;
}
function svg(tag, attrs, txt = "") {
  const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  n.textContent = txt;
  return n;
}
function icon(name) {
  const n = svg("svg", {
    viewBox: "0 0 24 24",
    class: "icon",
    fill: "none",
    stroke: "currentColor",
    "stroke-width": 1.85,
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
    "aria-hidden": "true",
  });
  n.append(svg("path", { d: paths[name] }));
  return n;
}
document
  .querySelectorAll("[data-icon]")
  .forEach((n) => n.replaceWith(icon(n.dataset.icon)));
document
  .querySelectorAll(".close")
  .forEach((b) => (b.onclick = () => b.closest("dialog").close()));
const openGuide = () => $("guideBox").showModal();
$("guide").onclick = $("sample").onclick = openGuide;
const rules = [
  "Access review",
  "Version review",
  "Missing logs",
  "Backup check",
  "Policy drift",
  "Dependency review",
  "Configuration review",
  "Ownership check",
];
const rule = (r) => rules[Number(r.rule_id.slice(-2)) - 1];
const title = (s) =>
  s[0].toUpperCase() + s.slice(1).toLowerCase().replaceAll("_", " ");
const stamp = (s) =>
  new Date(s).toLocaleString("en-US", {
    timeZone: "UTC",
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
function badge(value) {
  const n = el("span", "badge " + value, title(value));
  const level = ["LOW", "MEDIUM", "HIGH", "CRITICAL"].indexOf(value) + 1;
  if (level) {
    const bars = el("span", "bars");
    for (let i = 0; i < level; i++) bars.append(el("b"));
    n.prepend(bars);
  }
  return n;
}
function button(text, fn, cls = "") {
  const b = el("button", cls, text);
  b.onclick = fn;
  return b;
}
async function api(path, method = "GET", body, timeout = 15000) {
  const res = await fetch("/api/v1/" + path, {
    method,
    body,
    headers: { "X-CSRF-Token": token, "Content-Type": "application/json" },
    signal: AbortSignal.timeout(timeout),
  });
  const data = await res.json();
  if (!res.ok) {
    const e = data.error || {};
    throw Object.assign(
      new Error(
        [e.code, e.message, e.field, e.row ? "Row " + e.row : ""]
          .filter(Boolean)
          .join(" · ") || "Request failed",
      ),
      { status: res.status },
    );
  }
  return { data, status: res.status };
}
let board = null,
  page = 1,
  selected = null,
  cursor = null,
  readSeq = 0,
  detailSeq = 0;
function alertText(e) {
  return e.status
    ? e.message
    : "Unable to reach the service. Check the connection and refresh.";
}
async function refresh() {
  const seq = ++readSeq;
  try {
    const { data } = await api("dashboard");
    if (seq !== readSeq) return false;
    board = data;
    $("updated").textContent =
      "Updated " +
      new Date().toLocaleTimeString("en-US", {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      });
    $("warning").hidden = true;
    for (const [k, v] of Object.entries(board.summary)) $(k).textContent = v;
    render();
    chart();
    return true;
  } catch (e) {
    if (seq === readSeq) {
      $("warning").hidden = false;
      $("warning").textContent = alertText(e) + " " + $("updated").textContent;
    }
    return false;
  }
}
$("refresh").onclick = refresh;
function chart() {
  if (!board) return;
  const t = board.trend,
    n = t.length,
    w = $("plot").clientWidth,
    h = 160;
  $("numbers").disabled = !n;
  $("range").textContent = n ? (n === 1 ? "1 revision" : n + " revisions") : "";
  $("plot").replaceChildren();
  if (!n) {
    $("plot").append(
      el("div", "blank", "The trend starts with your first report."),
    );
    return;
  }
  const s = svg("svg", {
    viewBox: [0, 0, w, h].join(" "),
    role: "img",
    "aria-label":
      "Active and high or critical findings by revision. Use View trend data for values.",
  });
  const max = Math.max(...t.map((p) => p.active), 1),
    delta = Math.ceil(max / 5),
    top = Math.max(2, Math.ceil(max / delta)) * delta;
  const x = (i) => (n === 1 ? w / 2 : 32 + ((w - 64) * i) / (n - 1)),
    y = (v) => h - 31 - ((h - 43) * v) / top;
  for (let v = 0; v <= top; v += delta) {
    s.append(
      svg("line", {
        x1: 32,
        x2: w - 20,
        y1: y(v),
        y2: y(v),
        stroke: "#e3e9f2",
        "stroke-dasharray": v ? "4 4" : "0",
      }),
      svg("text", { x: 10, y: y(v) + 4 }, v),
    );
  }
  const defs = svg("defs", {});
  s.append(defs);
  for (const [key, color] of [
    ["active", "#3865f7"],
    ["urgent", "#ec6956"],
  ]) {
    const grad = svg("linearGradient", {
      id: key + "-fade",
      x1: "0%",
      x2: "0%",
      y1: "0%",
      y2: "100%",
    });
    grad.append(
      svg("stop", { offset: "0%", "stop-color": color, "stop-opacity": 0.13 }),
      svg("stop", {
        offset: "100%",
        "stop-color": color,
        "stop-opacity": 0.01,
      }),
    );
    defs.append(grad);
    const points = t.map((p, i) => x(i) + "," + y(p[key])).join(" ");
    s.append(
      svg("polygon", {
        points: x(0) + "," + y(0) + " " + points + " " + x(n - 1) + "," + y(0),
        fill: "url(#" + key + "-fade)",
      }),
      svg("polyline", {
        points,
        fill: "none",
        stroke: color,
        "stroke-width": 2.6,
        "stroke-linejoin": "round",
      }),
    );
    t.forEach((p, i) => {
      const dot = svg("circle", {
        cx: x(i),
        cy: y(p[key]),
        r: n > 14 ? 3 : 4.6,
        stroke: "white",
        "stroke-width": 1.8,
        fill: color,
      });
      dot.append(
        svg(
          "title",
          {},
          "Rev " +
            p.rev +
            " · " +
            p.active +
            " active · " +
            p.urgent +
            " high or critical",
        ),
      );
      s.append(dot);
    });
  }
  const step = Math.ceil((n * 62) / w);
  t.forEach((p, i) => {
    if (i === n - 1 || (i % step === 0 && i <= n - 1 - step))
      s.append(
        svg(
          "text",
          { x: x(i), y: h - 9, "text-anchor": "middle" },
          "Rev " + p.rev,
        ),
      );
  });
  $("plot").append(s);
}
new ResizeObserver(chart).observe($("plot"));
$("numbers").onclick = () => {
  $("values").replaceChildren(
    ...board.trend.map((t) =>
      el(
        "p",
        "",
        "Rev " +
          t.rev +
          " · " +
          t.active +
          " active · " +
          t.urgent +
          " high or critical · " +
          t.at,
      ),
    ),
  );
  $("dataBox").showModal();
};
const filters = ["query", "severity", "status", "owner"];
function reset() {
  filters.forEach((k) => ($(k).value = ""));
  page = 1;
  render();
}
function render() {
  if (!board) return;
  const q = $("query").value.trim().toLowerCase();
  const rows = board.items.filter(
    (r) =>
      filters.slice(1).every((k) => !$(k).value || r[k] === $(k).value) &&
      [r.id, r.asset_name, r.rule_name, rule(r)].some((v) =>
        v.toLowerCase().includes(q),
      ),
  );
  const pages = Math.max(1, Math.ceil(rows.length / 10));
  page = Math.min(page, pages);
  $("clear").hidden = !filters.some((k) => $(k).value);
  $("matches").textContent = rows.length;
  $("rows").replaceChildren();
  for (const r of rows.slice((page - 1) * 10, page * 10)) {
    const tr = el("tr"),
      b = button(rule(r), () => openDetail(r.id));
    b.id = "row-" + r.id;
    b.append(el("small", "", r.id));
    tr.onclick = (e) => {
      if (!b.contains(e.target)) b.click();
    };
    const owner = el("span", "owner " + r.owner, r.owner);
    owner.prepend(icon("team"));
    for (const node of [
      b,
      r.asset_name,
      badge(r.severity),
      badge(r.status),
      owner,
      stamp(r.last_seen),
      icon("right"),
    ]) {
      const td = el("td");
      td.append(node);
      tr.append(td);
    }
    $("rows").append(tr);
  }
  $("empty").hidden = !!rows.length;
  const first = !board.items.length;
  $("empty").replaceChildren(
    el("b", "", first ? "No findings yet" : "No findings match these filters"),
    first
      ? button("Get started with sample reports", openGuide)
      : button("Clear filters", reset),
  );
  $("page").textContent = rows.length
    ? "Showing " +
      ((page - 1) * 10 + 1) +
      "–" +
      Math.min(page * 10, rows.length) +
      " of " +
      rows.length +
      " findings"
    : "0 findings";
  $("position").textContent = page + " / " + pages;
  $("prev").disabled = page === 1;
  $("next").disabled = page >= pages;
}
filters.forEach(
  (k) =>
    ($(k).oninput = () => {
      page = 1;
      render();
    }),
);
$("clear").onclick = reset;
$("prev").onclick = () => {
  page--;
  render();
};
$("next").onclick = () => {
  page++;
  render();
};
const detail = $("detail"),
  box = $("importBox");
function link(id, short = false) {
  return button(short ? "Batch " + id.slice(0, 12) + "…" : id, () =>
    inspect(id),
  );
}
function openDetail(id) {
  selected = id;
  $("editMsg").textContent = "";
  $("history").replaceChildren();
  if (!detail.open) detail.showModal();
  populate();
  historyPage(true);
}
detail.onclose = () => {
  detailSeq++;
  ($("row-" + selected) || $("query")).focus();
};
function populate() {
  const r = board.items.find((r) => r.id === selected);
  $("detailTitle").textContent = rule(r);
  const tags = el("div", "tags");
  tags.append(badge(r.severity), badge(r.status));
  const list = el("dl");
  for (const [label, v] of [
    ["Application", r.asset_name + " · " + r.asset_id],
    ["Owner", r.owner],
    ["Rule", r.rule_id + " · " + r.rule_name],
    ["First seen", r.first_seen],
    ["Last seen", r.last_seen],
    ["Resolved", r.resolved_at],
    ["Source batch", link(r.last_import_id)],
  ]) {
    if (!v) continue;
    const val = el("dd");
    val.append(v);
    list.append(el("dt", "", label), val);
  }
  $("info").replaceChildren(
    el("span", "mono", r.id + " · Version " + r.version),
    tags,
    list,
  );
  $("edit").replaceChildren();
  if (r.status !== "RESOLVED") {
    const done = r.status === "IN_PROGRESS";
    $("edit").append(
      button(
        done ? "Mark resolved" : "Start work",
        async (e) => {
          if (
            done &&
            !confirm(
              "Mark this finding as resolved? A later observation may reopen it.",
            )
          )
            return;
          e.currentTarget.disabled = true;
          const id = r.id;
          let message = "";
          try {
            await api(
              "findings/" + id,
              "PATCH",
              JSON.stringify({
                status: done ? "RESOLVED" : "IN_PROGRESS",
                expected_version: r.version,
              }),
            );
          } catch (e) {
            message = alertText(e);
          }
          const ok = await refresh();
          if (detail.open && selected === id) {
            if (ok) {
              populate();
              await historyPage(true);
            }
            $("editMsg").textContent = ok
              ? message
              : [
                  message,
                  "Close details and refresh before editing again.",
                ].join(" ");
          }
        },
        "primary",
      ),
    );
  }
}
async function historyPage(first) {
  const seq = ++detailSeq;
  $("more").disabled = true;
  try {
    const { data } = await api(
      "findings/" + selected + "/events" + (first ? "" : "?before=" + cursor),
    );
    if (seq !== detailSeq) return;
    if (first) $("history").replaceChildren();
    for (const e of data.events) {
      const event = el("div", "event"),
        line = el("div", "line");
      const tile = el(
        "span",
        "tile " +
          ({ RESOLVED: "green", REOPENED: "coral", STARTED: "purple" }[
            e.kind
          ] || ""),
      );
      tile.append(
        icon(
          { RESOLVED: "check", CREATED: "plus", STARTED: "activity" }[e.kind] ||
            "refresh",
        ),
      );
      line.append(
        el("b", "", title(e.kind) + " · v" + e.version),
        el("time", "", e.at.replace("T", " ").replace("Z", " UTC")),
      );
      const state = (x) => title(x.status) + " / " + title(x.severity);
      event.append(
        tile,
        line,
        el("p", "", (e.before ? state(e.before) + " → " : "") + state(e.after)),
        el("small", "", title(e.actor)),
      );
      if (e.import_id) event.append(link(e.import_id, true));
      $("history").append(event);
    }
    cursor = data.next_before;
    $("more").hidden = !cursor;
  } catch (e) {
    if (seq === detailSeq) $("editMsg").textContent = alertText(e);
  } finally {
    if (seq === detailSeq) $("more").disabled = false;
  }
}
$("more").onclick = () => historyPage(false);
let file = null,
  busy = false,
  ticket = null;
function result(header, kind = "", body = "") {
  const pane = el("div", "receipt " + kind),
    h = el("h3", "", header);
  h.prepend(
    icon(
      kind === "error" ? "alert" : kind === "success" ? "check" : "activity",
    ),
  );
  pane.append(h);
  if (body) pane.append(el("p", "", body));
  $("result").replaceChildren(pane);
  return pane;
}
const pendingKey =
  "finding-desk.pending." + document.querySelector(".mode").textContent.trim();
function storePending(id) {
  try {
    if (id) sessionStorage.setItem(pendingKey, id);
    else sessionStorage.removeItem(pendingKey);
  } catch {
    /* Storage may be disabled. Keep the visible receipt. */
  }
}
function receipt(r, again) {
  if (sessionTicket() === r.id) storePending(null);
  const rejected = r.state === "REJECTED";
  const pane = result(
    again
      ? "Already processed"
      : rejected
        ? "Report rejected"
        : "Import complete",
    rejected ? "error" : "success",
    again ? "Original receipt · No changes made." : "",
  );
  if (rejected) {
    for (const e of r.errors)
      pane.append(
        el(
          "p",
          "",
          [e.code, e.row ? "Row " + e.row : "", e.message]
            .filter(Boolean)
            .join(" · "),
        ),
      );
  } else {
    const counts = el("div", "counts");
    for (const [k, v] of Object.entries(r.counts)) {
      const cell = el("span", "", title(k));
      cell.prepend(el("b", "", v));
      counts.append(cell);
    }
    pane.append(counts);
  }
  pane.append(
    el("b", "", "Alert · " + title(r.alert.state) + " (" + r.alert.count + ")"),
  );
  if (r.alert.ids.length) pane.append(el("div", "", r.alert.ids.join(" · ")));
  pane.append(el("p", "", "Batch ID"), el("span", "mono", r.id));
}
function pending(text, id, allow) {
  storePending(id);
  const pane = result(text);
  pane.append(el("span", "mono", id));
  if (allow) pane.append(button("Refresh status", () => poll(id, false)));
}
function lock(value) {
  busy = value;
  $("file").disabled = value;
  $("submit").disabled = value || !file || !!ticket;
}
async function poll(id, auto) {
  lock(true);
  ticket = id;
  const started = performance.now();
  try {
    for (let i = 1; i <= (auto ? 30 : 1); i++) {
      if (auto) {
        const wait = Math.max(0, i * 2000 - (performance.now() - started));
        await new Promise((resolve) => setTimeout(resolve, wait));
      }
      const remaining = Math.floor(60000 - (performance.now() - started));
      if (auto && remaining <= 0) break;
      const { data } = await api(
        "imports/" + id,
        "GET",
        undefined,
        auto ? Math.min(15000, remaining) : 15000,
      );
      if (data.state !== "PENDING") {
        receipt(data, false);
        await refresh();
        return;
      }
    }
    pending("Still processing", id, true);
  } catch (e) {
    pending(
      auto && performance.now() - started >= 59990
        ? "Still processing"
        : alertText(e),
      id,
      true,
    );
  } finally {
    lock(false);
  }
}
function clearImport() {
  $("file").value = "";
  file = null;
  ticket = null;
  $("filename").textContent = "Choose a JSON file";
  $("size").textContent = "or drop it here";
  $("result").replaceChildren();
  lock(false);
}
async function inspect(id) {
  if (busy) {
    box.showModal();
    return;
  }
  clearImport();
  box.showModal();
  pending("Loading receipt", id, false);
  await poll(id, false);
}
$("import").onclick = () => {
  if (!busy && !$("result").querySelector(".receipt button")) clearImport();
  box.showModal();
};
$("file").onchange = () => {
  if (busy) return;
  const files = $("file").files;
  ticket = null;
  file = files[0];
  $("result").replaceChildren();
  if (file) {
    $("filename").textContent = file.name;
    $("size").textContent = file.size.toLocaleString("en-US") + " bytes";
    if (
      files.length !== 1 ||
      file.size > 65536 ||
      !file.size ||
      !file.name.toLowerCase().endsWith(".json")
    ) {
      result(
        "Invalid report",
        "error",
        "Choose one non-empty .json file, up to 64 KiB.",
      );
      file = null;
    }
  } else clearImport();
  lock(false);
};
$("submit").onclick = async () => {
  if (!file || busy || ticket) return;
  lock(true);
  result("Uploading report");
  try {
    const raw = await file.arrayBuffer();
    const { data, status } = await api("imports", "POST", raw);
    ticket = data.id;
    if (status === 200) {
      receipt(data, true);
      await refresh();
    } else {
      pending("Processing report", ticket, false);
      await poll(ticket, true);
    }
  } catch (e) {
    result("Upload error", "error", alertText(e));
  } finally {
    lock(false);
  }
};
refresh();

function sessionTicket() {
  try {
    return sessionStorage.getItem(pendingKey);
  } catch {
    return null;
  }
}
const saved = sessionTicket();
if (saved && /^[a-f0-9]{64}$/.test(saved)) {
  ticket = saved;
  pending("Check previous import", saved, true);
}
