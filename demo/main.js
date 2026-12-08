"use strict";

const data = window.SHIFT;
const byId = id => document.getElementById(id);
const method = byId("method");
const regime = byId("regime");
const floor = byId("floor");
const ctx = floor.getContext("2d");
const mapPolicy = byId("map-policy");
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
const mapColors = {primary: "#c7b3ff", backup: "#89e5c7", closed: "#ff9f9b"};
const statusText = {primary: "Primary dispatched", backup: "Backup dispatched", failed: "Delivery blocked"};
const point = name => [66 + 55 * data.rooms[name][0], 10 + 67 * data.rooms[name][1]];
let closed = 3;
let showBaseline = false;
let animation = 0;

for (const [key, label] of Object.entries(data.methods)) {
  if (key !== "joint") method.add(new Option(label, key));
}
method.value = "independent";

const shutterButtons = {};
for (const [name, bit] of Object.entries(data.shutters)) {
  const row = document.createElement("div");
  row.className = "shutter";
  row.append(data.lanes[name]);
  const button = document.createElement("button");
  button.type = "button";
  button.setAttribute("aria-label", `Toggle ${data.lanes[name]} shutter`);
  button.addEventListener("click", () => { closed ^= bit; renderDispatch(); });
  shutterButtons[name] = button;
  row.append(button);
  byId("shutters").append(row);
}

const presets = [...document.querySelectorAll("[data-mask]")];
for (const button of presets) {
  button.addEventListener("click", () => { closed = Number(button.dataset.mask); renderDispatch(); });
}

function routeName(route) {
  return Object.keys(data.shutters).filter(name => route.shutters & data.shutters[name])
    .map(name => data.lanes[name]).join(" / ");
}

function summary(key) {
  const plan = data.plans[key];
  const result = data.outcomes[key][closed];
  const card = document.createElement("article");
  const header = document.createElement("div");
  header.className = "dispatch-head";
  const title = document.createElement("h2");
  title.textContent = data.methods[key];
  const status = document.createElement("span");
  status.className = result.status;
  status.textContent = statusText[result.status];
  header.append(title, status);
  const routes = document.createElement("p");
  routes.textContent = `Primary: ${routeName(plan.primary)} (${plan.primary.minutes} min).`;
  if (plan.backup) routes.textContent += ` Backup: ${routeName(plan.backup)} (${plan.backup.minutes} min).`;
  const loss = document.createElement("p");
  loss.textContent = result.status === "backup" ? `Loss ${result.cost} (${result.minutes} min + 2 switch penalty).`
    : result.status === "failed" ? `Loss ${result.cost} (missed delivery).` : `Loss ${result.cost} (travel minutes).`;
  card.append(header, routes, loss);
  return card;
}

function renderDispatch() {
  for (const [name, button] of Object.entries(shutterButtons)) {
    const active = Boolean(closed & data.shutters[name]);
    button.setAttribute("aria-pressed", String(active));
    button.textContent = active ? "Closed" : "Open";
  }
  for (const button of presets) button.setAttribute("aria-pressed", String(Number(button.dataset.mask) === closed));
  byId("dispatch").replaceChildren(summary(method.value), summary("joint"));
  renderMap();
}

function renderBenchmark() {
  const rows = Object.entries(data.benchmark[regime.value].metrics).map(([key, metrics]) => {
    const row = document.createElement("tr");
    const planner = document.createElement("th");
    planner.scope = "row";
    planner.textContent = data.methods[key];
    row.append(planner);
    for (const value of [`${metrics.failure_pct.toFixed(2)}%`, metrics.mean_cost.toFixed(2), metrics.tail_cost.toFixed(2)]) {
      const cell = row.insertCell();
      cell.textContent = value;
    }
    return row;
  });
  byId("metrics").replaceChildren(...rows);
}

function line(points, color, width, dash = []) {
  ctx.beginPath();
  ctx.moveTo(...points[0]);
  for (const pos of points.slice(1)) ctx.lineTo(...pos);
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.setLineDash(dash);
  ctx.stroke();
  ctx.setLineDash([]);
}

function dot(x, y, radius, color) {
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, 2 * Math.PI);
  ctx.fill();
}

function label(value, x, y, color, size = 13) {
  ctx.fillStyle = color;
  const readableSize = Math.max(size, 6800 / floor.clientWidth);
  ctx.font = `600 ${readableSize}px system-ui, sans-serif`;
  ctx.textAlign = "center";
  ctx.fillText(value, x, y);
}

function drawMap(plan, result, progress) {
  ctx.setTransform(floor.width / 680, 0, 0, floor.height / 395, 0, 0);
  ctx.clearRect(0, 0, 680, 395);
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  for (let x = 24; x < 680; x += 18) {
    for (let y = 14; y < 395; y += 18) dot(x, y, 0.85, "#34354d");
  }
  for (const edge of data.corridors) line([point(edge.start), point(edge.end)], "#505269", 3);
  line(plan.primary.rooms.map(point), mapColors.primary, 6);
  if (plan.backup) line(plan.backup.rooms.map(point), mapColors.backup, 4, [8, 8]);
  for (const [name, bit] of Object.entries(data.shutters)) {
    const edge = data.corridors.find(corridor => corridor.shutter === name);
    const [x1, y] = point(edge.start);
    const [x2] = point(edge.end);
    const x = (x1 + x2) / 2;
    const blocked = Boolean(closed & bit);
    if (blocked) {
      dot(x, y, 9, "#191a2b");
      line([[x - 5, y - 6], [x + 5, y + 6]], mapColors.closed, 2.5);
      line([[x - 5, y + 6], [x + 5, y - 6]], mapColors.closed, 2.5);
    }
    label(data.lanes[name], x, y - 16, blocked ? mapColors.closed : "#e7e1f2");
  }
  for (const [name, title] of [["receiving", "Receiving"], ["vault", "Vault"]]) {
    const [x, y] = point(name);
    dot(x, y, 6, "#eee8da");
    label(title, x, y + 30, "#eee8da");
  }

  const route = result.status === "failed" ? null : plan[result.status];
  if (route) {
    const points = route.rooms.map(point);
    const position = progress * (points.length - 1);
    const edge = Math.min(points.length - 2, Math.floor(position));
    const [x, y] = points[edge];
    const [nx, ny] = points[edge + 1];
    const fraction = position - edge;
    dot(x + (nx - x) * fraction, y + (ny - y) * fraction, 7, "#191a2b");
    dot(x + (nx - x) * fraction, y + (ny - y) * fraction, 4, "#f9efba");
  }
}

function renderMap(animate = true) {
  cancelAnimationFrame(animation);
  const key = showBaseline ? method.value : "joint";
  const plan = data.plans[key];
  const result = data.outcomes[key][closed];
  const ratio = Math.min(devicePixelRatio || 1, 3);
  floor.width = Math.max(1, Math.round(floor.clientWidth * ratio));
  floor.height = Math.max(1, Math.round(floor.clientHeight * ratio));
  floor.setAttribute("aria-label", `${data.methods[key]} map. ${statusText[result.status]}. `
    + `Primary via ${routeName(plan.primary)}${plan.backup ? `, backup via ${routeName(plan.backup)}` : ""}.`);
  if (!animate || reducedMotion.matches || result.status === "failed") {
    drawMap(plan, result, 1);
    return;
  }
  const start = performance.now();
  function frame(now) {
    const progress = Math.min(1, Math.max(0, (now - start) / 1100));
    drawMap(plan, result, progress);
    if (progress < 1) animation = requestAnimationFrame(frame);
  }
  animation = requestAnimationFrame(frame);
}

method.addEventListener("change", renderDispatch);
regime.addEventListener("change", renderBenchmark);
mapPolicy.addEventListener("click", () => {
  showBaseline = !showBaseline;
  mapPolicy.textContent = showBaseline ? "Map shows comparison" : "Map shows joint planner";
  mapPolicy.setAttribute("aria-pressed", String(showBaseline));
  renderMap();
});
window.addEventListener("resize", () => renderMap(false));
renderBenchmark();
renderDispatch();
