const byId = id => document.getElementById(id);
const form = byId("route-form");
const results = byId("results");
const fields = ["line", "direction", "origin", "destination", "next_line", "next_direction"];
const dependentFields = [
  ["direction", "directions"],
  ["origin", "origins"],
  ["destination", "destinations"],
  ["next_line", "next_lines"],
  ["next_direction", "next_directions"],
];
const fieldInputs = Object.fromEntries(fields.map(field => [field, byId(field)]));
const placeholderLabels = Object.fromEntries(fields.map(field => [field, fieldInputs[field].options[0].text]));
const lineColors = new Map();
const pending = new Map();
const doorButtons = new Map();
let worker;
let requestCount = 0;
let optionsVersion = 0;
let resultVersion = 0;
let updatingOptions = false;
let calculating = false;
let example;

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text != null) element.textContent = text;
  return element;
}

function request(action, query) {
  return new Promise((resolve, reject) => {
    const id = ++requestCount;
    const timeout = setTimeout(() => {
      pending.delete(id);
      reject(new Error("응답이 지연되었습니다. 다시 시도해 주세요."));
    }, 45000);
    pending.set(id, { resolve, reject, timeout });
    worker.postMessage({ id, action, query });
  });
}

function startWorker() {
  worker?.terminate();
  worker = new Worker(new URL("./worker.js", document.baseURI));
  worker.addEventListener("message", ({ data: { id, result, error } }) => {
    const call = pending.get(id);
    if (!call) return;
    pending.delete(id);
    clearTimeout(call.timeout);
    if (error || result?.error) call.reject(new Error(error || result.error));
    else call.resolve(result);
  });
  worker.addEventListener("error", () => {
    for (const call of pending.values()) {
      clearTimeout(call.timeout);
      call.reject(new Error("브라우저에서 계산 엔진을 시작하지 못했습니다."));
    }
    pending.clear();
  });
}

function readQuery() {
  const query = Object.fromEntries(fields.map(field => [field, fieldInputs[field].value]));
  query.hour = form.querySelector('input[name="hour"]:checked')?.value || "";
  query.preference = Number(byId("preference").value);
  const scenario = byId("scenario").value;
  if (scenario !== "") query.scenario = Number(scenario);
  return query;
}

function complete(query) {
  return Boolean(query.hour) && fields.every(field => Boolean(query[field]));
}

function updateSubmit() {
  byId("submit-route").disabled = updatingOptions || calculating || !complete(readQuery());
}

function chooseHour(hour) {
  const input = Array.from(form.querySelectorAll('input[name="hour"]')).find(item => item.value === hour);
  if (input) input.checked = true;
}

function renderHours(hours, selected) {
  const choices = hours.map(hour => {
    const label = node("label", "hour");
    const input = node("input");
    input.type = "radio";
    input.name = "hour";
    input.value = hour;
    input.checked = hour === selected;
    label.append(input, node("span", null, `${Number(hour)}시대`));
    return label;
  });
  byId("hours").replaceChildren(...choices);
}

function setOptions(field, values, selected, placeholder = placeholderLabels[field]) {
  const select = fieldInputs[field];
  const optionNodes = values.map(value => new Option(value, value));
  select.replaceChildren(new Option(placeholder, ""), ...optionNodes);
  select.value = values.includes(selected) ? selected : "";
  select.disabled = values.length === 0;
}

function preferenceValue() {
  const input = byId("preference");
  byId("preference-value").textContent = `${input.value}%`;
  input.setAttribute("aria-valuetext", `${input.value}% 빠른 환승 선호`);
}

function setStatus(title, description, { busy = false, retry = false } = {}) {
  byId("result-body").hidden = true;
  byId("result-hour").hidden = true;
  byId("result-status").hidden = false;
  byId("result-status").classList.toggle("is-busy", busy);
  byId("status-title").textContent = title;
  byId("status-description").textContent = description;
  byId("retry-load").hidden = !retry;
  results.setAttribute("aria-busy", String(busy));
}

function invalidateResult() {
  resultVersion += 1;
  calculating = false;
  setStatus("새 조건의 탑승 위치", "경로와 조건을 고른 뒤 탑승 위치 계산을 눌러 주세요.");
}

async function updateOptions(query, { preserveEmpty = "" } = {}) {
  const version = ++optionsVersion;
  updatingOptions = true;
  byId("form-notice").textContent = "";
  updateSubmit();
  const desired = { ...query };
  try {
    let available;
    // An available single choice may fill an upstream field and unlock later choices.
    for (let attempt = 0; attempt <= dependentFields.length; attempt += 1) {
      available = await request("options", desired);
      if (version !== optionsVersion) return false;
      let changed = false;
      let upstream = Boolean(desired.line && desired.hour);
      for (const [field, key] of dependentFields) {
        const values = upstream ? (available[key] || []) : [];
        const selected = values.includes(desired[field])
          ? desired[field]
          : (values.length === 1 && field !== preserveEmpty ? values[0] : "");
        setOptions(field, values, selected, upstream && !values.length ? "선택 가능한 항목 없음" : undefined);
        if (selected !== desired[field]) {
          desired[field] = selected;
          changed = true;
          break;
        }
        upstream = upstream && Boolean(selected);
      }
      if (!changed) break;
    }

    if (desired.origin && !available.destinations?.length) {
      byId("form-notice").textContent = "이 조건에서 선택할 수 있는 환승역이 없습니다.";
    }
    return true;
  } catch (error) {
    if (version !== optionsVersion) return false;
    byId("form-notice").textContent = error.message;
    return false;
  } finally {
    if (version === optionsVersion) {
      updatingOptions = false;
      updateSubmit();
    }
  }
}

function lineChip(line, direction) {
  const chip = node("span", "line-chip", `${line} ${direction}`);
  const color = lineColors.get(line);
  if (color && /^#[\da-f]{3,8}$/i.test(color)) chip.style.setProperty("--line-color", color);
  return chip;
}

function duration(seconds) {
  if (!Number.isFinite(seconds)) return "자료 없음";
  const rounded = Math.max(0, Math.round(seconds));
  const minutes = Math.floor(rounded / 60);
  return minutes ? `${minutes}분 ${rounded % 60}초` : `${rounded}초`;
}

function seatWait(door, preference) {
  if (preference === 100) return "계산 생략";
  return door.seat_seconds == null ? "환승역까지 미착석" : duration(door.seat_seconds);
}

function doorLabel(door) {
  return `${door.car}호차 ${door.local}번 문`;
}

function selectDoor(door, result) {
  for (const [key, button] of doorButtons) {
    button.setAttribute("aria-pressed", String(key === door.door));
  }
  const roles = [];
  if (door.door === result.best) roles.push("추천");
  if (door.door === result.fast) roles.push(result.fast_is_estimate ? "빠른 환승 추정" : "빠른 환승");
  const title = roles.length ? `${doorLabel(door)} · ${roles.join(" · ")}` : doorLabel(door);
  const metrics = node("dl", "door-metrics");
  for (const [name, value] of [
    ["예상 환승 시간", duration(door.exit_seconds)],
    ["예상 착석 대기", seatWait(door, result.preference)],
    ["환승역까지 운행", duration(door.ride_seconds)],
  ]) {
    const group = node("div");
    group.append(node("dt", null, name), node("dd", null, value));
    metrics.append(group);
  }

  const notes = node("div", "door-notes");
  if (door.seat_number != null && result.preference !== 100) {
    notes.append(node("p", null, `착석 대기 위치 ${doorLabel(door)} 옆 ${door.seat_number}번 좌석 앞`));
  }
  if (door.route) notes.append(node("p", null, `이용 경로 ${door.route}`));
  byId("door-detail").replaceChildren(node("h4", null, title), metrics, notes);
}

function comparisonCard(door, result, isBest) {
  const label = isBest ? "추천 탑승 문" : (result.fast_is_estimate ? "빠른 환승 문 · 추정" : "빠른 환승 문");
  const card = node("button", `summary-card${isBest ? " best" : ""}`);
  card.type = "button";
  card.append(
    node("span", "summary-label", label),
    node("strong", "summary-door", door ? doorLabel(door) : "자료 없음"),
  );
  if (!door) {
    card.disabled = true;
    return card;
  }
  let caption = `환승 ${duration(door.exit_seconds)}`;
  if (result.preference !== 100) {
    const wait = seatWait(door, result.preference);
    caption += door.seat_seconds == null ? ` · ${wait}` : ` · 착석 대기 ${wait}`;
  }
  card.append(node("span", "summary-time", caption));
  card.addEventListener("click", () => {
    selectDoor(door, result);
    doorButtons.get(door.door)?.focus();
  });
  return card;
}

function buildTrain(doors, result) {
  doorButtons.clear();
  const cars = new Map();
  for (const door of doors) {
    if (!cars.has(door.car)) cars.set(door.car, []);
    cars.get(door.car).push(door);
  }
  const train = [...cars.entries()].map(([car, carDoors]) => {
    const container = node("div", "car");
    const positions = node("div", "car-doors");
    positions.style.setProperty("--doors-per-car", carDoors.length);
    for (const door of carDoors) {
      const button = node("button", "door", door.local);
      button.type = "button";
      const name = [doorLabel(door)];
      if (door.door === result.best) {
        button.classList.add("is-best");
        name.push("추천");
      }
      if (door.door === result.fast) {
        button.classList.add("is-fast");
        name.push(result.fast_is_estimate ? "빠른 환승 추정" : "빠른 환승");
      }
      button.setAttribute("aria-label", name.join(", "));
      button.setAttribute("aria-pressed", "false");
      button.addEventListener("click", () => selectDoor(door, result));
      doorButtons.set(door.door, button);
      positions.append(button);
    }
    container.append(node("strong", "car-title", `${car}호차`), positions);
    return container;
  });
  byId("train").replaceChildren(...train);
}

function fact(label, value) {
  const item = node("span", null, `${label} `);
  item.append(node("strong", null, value));
  return item;
}

function percentage(value) {
  return Number.isFinite(value) ? `${value.toLocaleString("ko-KR", { maximumFractionDigits: 1 })}%` : "자료 없음";
}

function renderResult(result, query) {
  const doors = [...result.doors].sort((a, b) => a.car - b.car || a.local - b.local);
  const best = doors.find(door => door.door === result.best);
  const fast = doors.find(door => door.door === result.fast);
  if (!best) throw new Error("이 조건에서 추천할 탑승 위치를 찾지 못했습니다.");

  const hour = byId("result-hour");
  hour.textContent = `평일 ${Number(result.hour)}시대`;
  hour.hidden = false;
  const arrow = node("span", "trip-arrow", "→");
  arrow.setAttribute("aria-hidden", "true");
  byId("trip-display").replaceChildren(
    lineChip(result.line, result.direction), node("span", "trip-stop", result.origin), arrow,
    node("span", "trip-stop", result.destination), lineChip(result.next_line, result.next_direction),
  );
  byId("comparison").replaceChildren(comparisonCard(best, result, true), comparisonCard(fast, result, false));

  const facts = [
    fact(query.scenario == null ? (result.congestion_is_estimate ? "추정 혼잡도" : "관측 혼잡도") : "가정 혼잡도",
      percentage(result.congestion)),
    fact("시간당 운행", Number.isFinite(result.trains) ? `${result.trains}회` : "자료 없음"),
    fact("빠른 환승 선호도", `${result.preference}%`),
  ];
  if (result.seating_fallback) {
    facts.push(fact("착석 불가로 적용한 환승 우선", `${result.effective_preference}%`));
  }
  if (query.scenario != null && Number.isFinite(result.observed_congestion)) {
    facts.push(fact(result.congestion_is_estimate ? "추정 기준 혼잡도" : "관측 기준 혼잡도",
      percentage(result.observed_congestion)));
  }
  byId("result-facts").replaceChildren(...facts);

  buildTrain(doors, result);
  selectDoor(best, result);
  const quality = [...new Set(result.quality || [])];
  byId("quality-list").replaceChildren(...quality.map(item => node("li", null, item)));
  byId("quality").hidden = !quality.length;
  byId("result-status").hidden = true;
  byId("result-body").hidden = false;
  results.setAttribute("aria-busy", "false");
}

async function calculate({ moveFocus = false } = {}) {
  const query = readQuery();
  if (!complete(query) || updatingOptions || calculating) return;
  const version = ++resultVersion;
  calculating = true;
  updateSubmit();
  setStatus("탑승 위치를 계산하는 중", "호차별 환승 시간과 착석 대기 시간을 비교하고 있습니다.", { busy: true });
  try {
    const result = await request("recommend", query);
    if (version !== resultVersion) return;
    renderResult(result, query);
    if (moveFocus) {
      byId("result-title").focus({ preventScroll: true });
      if (matchMedia("(max-width: 52rem)").matches) results.scrollIntoView({ block: "start" });
    }
  } catch (error) {
    if (version === resultVersion) setStatus("탑승 위치를 계산할 수 없습니다", error.message);
  } finally {
    if (version === resultVersion) {
      calculating = false;
      updateSubmit();
    }
  }
}

async function loadExample() {
  invalidateResult();
  chooseHour(example.hour);
  fieldInputs.line.value = example.line;
  byId("preference").value = example.preference ?? 50;
  byId("scenario").value = "";
  preferenceValue();
  const ready = await updateOptions(example);
  if (ready) await calculate();
}

async function initialize() {
  setStatus("노선 정보를 불러오는 중", "처음 열 때 계산 엔진과 데이터가 준비됩니다.", { busy: true });
  try {
    startWorker();
    const catalogue = await request("catalogue");
    example = catalogue.default;
    renderHours(catalogue.hours, example.hour);
    for (const { id, color } of catalogue.lines) lineColors.set(id, color);
    setOptions("line", catalogue.lines.map(line => line.id), example.line);
    for (const id of ["time-choices", "preference", "scenario", "reset-example"]) byId(id).disabled = false;
    await loadExample();
  } catch (error) {
    setStatus("노선 정보를 불러오지 못했습니다", error.message, { retry: true });
  }
}

form.addEventListener("change", ({ target }) => {
  const field = target.name;
  invalidateResult();
  if (field === "scenario" || field === "preference") {
    updateSubmit();
    return;
  }
  const query = readQuery();
  const changedAt = fields.indexOf(field);
  if (changedAt >= 0) {
    for (const dependent of fields.slice(changedAt + 1)) {
      query[dependent] = "";
      setOptions(dependent, [], "");
    }
  }
  void updateOptions(query, { preserveEmpty: field });
});

byId("preference").addEventListener("input", preferenceValue);
form.addEventListener("submit", event => {
  event.preventDefault();
  void calculate({ moveFocus: true });
});
byId("reset-example").addEventListener("click", () => void loadExample());
byId("retry-load").addEventListener("click", () => void initialize());
document.querySelector(".header-link").addEventListener("click", () => {
  document.querySelector("#sources details").open = true;
});

void initialize();
