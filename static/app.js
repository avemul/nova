(() => {
  const $ = id => document.getElementById(id);
  const colors = {"Supernova-like": "#de9a66", "AGN-like": "#7aa8c9",
                  "Insufficient observations": "#939393"};
  const featureNames = {
    observations: "Band observations", span_days: "Span (days)",
    brightness_range: "Brightness range", brightness_std: "Brightness variation",
    typical_change: "Typical change", brightest_magnitude: "Brightest magnitude",
    rise_rate: "Rise rate", fade_rate: "Fade rate", peak_position: "Peak position"
  };
  let objects = [];
  let selected = null;
  let requestNumber = 0;
  let metrics = null;

  const percent = value => Number.isFinite(value) ? (value * 100).toFixed(1) + "%" : "—";
  const number = value => Number.isFinite(value) ? value.toLocaleString() : "—";
  const decimal = value => Number.isFinite(value) ? value.toFixed(2) : "—";
  const date = value => value ? new Date(value).toLocaleString() : "—";

  async function api(url) {
    const response = await fetch(url, {cache: "no-store", signal: typeof AbortSignal.timeout === "function" ? AbortSignal.timeout(90000) : undefined});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Request failed");
    return data;
  }

  function displayRows(container, rows) {
    container.replaceChildren();
    for (const [label, value] of rows) {
      const entry = document.createElement("div");
      const name = document.createElement("dt");
      const text = document.createElement("dd");
      name.textContent = label;
      text.textContent = value;
      entry.append(name, text);
      container.append(entry);
    }
  }

  function filteredObjects() {
    return objects.filter(item => $("filter").value === "all" ||
                         item.classification === $("filter").value);
  }

  function renderList() {
    const list = $("objects");
    list.replaceChildren();
    for (const object of filteredObjects()) {
      const option = document.createElement("option");
      option.value = object.oid;
      option.textContent = object.oid + " — " + object.classification;
      option.selected = object === selected;
      list.append(option);
    }
    list.disabled = !list.options.length;
    if (list.disabled) list.add(new Option("No matching objects", ""));
  }

  $("objects").onchange = () => {
    selected = filteredObjects().find(object => object.oid === $("objects").value) || null;
    renderSelection();
  };

  function canvasBase(canvas) {
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#171717";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.font = "11px Arial";
    ctx.lineWidth = 1;
    return ctx;
  }

  function skyPoint(object) {
    return [38 + object.ra / 360 * 482, 16 + (90 - object.dec) / 180 * 302];
  }

  function drawSky() {
    const ctx = canvasBase($("sky"));
    ctx.strokeStyle = "#303030";
    ctx.fillStyle = "#999";
    for (let ra = 0; ra <= 360; ra += 90) {
      const x = skyPoint({ra, dec: 0})[0];
      ctx.beginPath(); ctx.moveTo(x, 16); ctx.lineTo(x, 318); ctx.stroke();
      ctx.fillText(ra + "°", x - 9, 334);
    }
    for (let dec = -90; dec <= 90; dec += 45) {
      const y = skyPoint({ra: 0, dec})[1];
      ctx.beginPath(); ctx.moveTo(38, y); ctx.lineTo(520, y); ctx.stroke();
      ctx.fillText(dec + "°", 3, y + 4);
    }
    const visible = filteredObjects().filter(item => item !== selected);
    if (selected) visible.push(selected);
    for (const object of visible) {
      const [x, y] = skyPoint(object);
      ctx.fillStyle = colors[object.classification];
      ctx.beginPath(); ctx.arc(x, y, object === selected ? 6 : 4, 0, 2 * Math.PI); ctx.fill();
      if (object === selected) {
        ctx.strokeStyle = "#eee"; ctx.stroke();
        ctx.fillStyle = "#ddd";
        ctx.fillText(object.oid, Math.max(40, Math.min(x + 10, 440)), y - 9);
      }
    }
    ctx.fillStyle = "#aaa"; ctx.fillText("Right ascension", 225, 347);
  }

  function drawCurve() {
    const ctx = canvasBase($("curve"));
    if (!selected || selected.points.length === 0) {
      ctx.fillStyle = "#aaa";
      ctx.fillText("No usable measurements", 45, 40);
      return;
    }
    const points = selected.points;
    const start = Math.min(...points.map(point => point.mjd));
    const span = Math.max(1, Math.max(...points.map(point => point.mjd)) - start);
    const low = Math.floor(Math.min(...points.map(point => point.magnitude - point.error)));
    const high = Math.max(low + 1, Math.ceil(Math.max(...points.map(point => point.magnitude + point.error))));
    const x = time => 48 + (time - start) / span * 465;
    const y = magnitude => 16 + (magnitude - low) / (high - low) * 290;

    ctx.fillStyle = "#999";
    ctx.strokeStyle = "#303030";
    for (let i = 0; i <= 4; i++) {
      const magnitude = low + i * (high - low) / 4;
      ctx.beginPath(); ctx.moveTo(48, y(magnitude)); ctx.lineTo(513, y(magnitude)); ctx.stroke();
      ctx.fillText(magnitude.toFixed(1), 9, y(magnitude) + 4);
      const day = i * span / 4;
      ctx.fillText(day.toFixed(0), x(start + day) - 5, 323);
    }
    ctx.fillText("Days since first usable detection", 182, 345);
    for (const point of points) {
      const px = x(point.mjd), py = y(point.magnitude);
      const color = point.band === "g" ? "#83b48b" : "#d98080";
      ctx.strokeStyle = color;
      ctx.beginPath();
      ctx.moveTo(px, y(point.magnitude - point.error));
      ctx.lineTo(px, y(point.magnitude + point.error));
      ctx.stroke();
      ctx.fillStyle = color;
      ctx.beginPath(); ctx.arc(px, py, 3, 0, 2 * Math.PI); ctx.fill();
    }
  }

  function renderSelection() {
    renderList();
    drawSky();
    drawCurve();
    if (!selected) {
      $("objectName").textContent = "Select an object";
      $("sourceLink").hidden = true;
      $("details").replaceChildren();
      $("features").replaceChildren();
      return;
    }
    $("objectName").textContent = selected.oid;
    $("sourceLink").href = "https://alerce.online/object/" + encodeURIComponent(selected.oid);
    $("sourceLink").hidden = false;
    const rows = [
      ["Classification", selected.classification],
      ["Supernova model score", percent(selected.supernova_score)],
      ["Usable observations", number(selected.observations)],
      ["Right ascension", decimal(selected.ra) + "°"],
      ["Declination", decimal(selected.dec) + "°"],
      ["Latest observation", selected.last_seen || "—"]
    ];
    if (selected.label) rows.push(["Known catalog class", selected.original_class]);
    displayRows($("details"), rows);
    displayRows($("features"), selected.features ?
      Object.entries(selected.features).map(([key, value]) => [featureNames[key], decimal(value)]) : []);
    $("interpretation").textContent = selected.features
      ? "Model scores compare supernova-like and AGN-like behavior only. They are not calibrated probabilities of a confirmed supernova."
      : "At least six usable measurements in one filter spanning at least one day are needed.";
  }

  $("sky").onclick = event => {
    const rect = $("sky").getBoundingClientRect();
    const x = (event.clientX - rect.left) * 540 / rect.width;
    const y = (event.clientY - rect.top) * 350 / rect.height;
    let distance = 14;
    for (const object of filteredObjects()) {
      const [px, py] = skyPoint(object);
      const d = Math.hypot(px - x, py - y);
      if (d < distance) {
        distance = d;
        selected = object;
      }
    }
    renderSelection();
  };

  async function loadObservations(refresh = false) {
    const serial = ++requestNumber;
    const mode = $("source").value;
    $("refresh").disabled = true;
    $("status").textContent = "Loading...";
    $("notice").textContent = refresh ? "Requesting recent ZTF observations..." : "Loading observations...";
    try {
      const result = await api("/api/observations?mode=" + mode + "&refresh=" + (refresh ? 1 : 0));
      if (serial !== requestNumber) return;
      objects = result.objects;
      $("filter").value = "all";
      selected = objects.find(object => object.supernova_score !== null) || objects[0] || null;
      $("status").textContent = result.warning ? "Saved observations" : "Data available";
      const time = result.captured_at ? " · Retrieved " + date(result.captured_at) : "";
      $("notice").textContent = result.warning || result.mode + " · " + objects.length + " objects" + time;
      renderSelection();
    } catch (error) {
      if (serial !== requestNumber) return;
      $("status").textContent = "Data unavailable";
      $("notice").textContent = error.message;
    } finally {
      if (serial === requestNumber) $("refresh").disabled = mode === "historical";
    }
  }

  function row(table, values, header = false) {
    const tr = document.createElement("tr");
    for (const value of values) {
      const cell = document.createElement(header ? "th" : "td");
      cell.textContent = value;
      tr.append(cell);
    }
    table.append(tr);
  }

  function renderMetrics() {
    const m = metrics;
    $("trainingSummary").textContent = number(m.eligible_objects) + " eligible objects from " +
      number(m.sampled_objects) + " labeled candidates · " + number(m.raw_observations) +
      " retrieved photometry measurements.";
    const split = document.createElement("dl");
    displayRows(split, [["Training objects", number(m.split.training)],
      ["Validation objects", number(m.split.validation)], ["Test objects", number(m.split.test)],
      ["Supernova", number(m.class_counts.Supernova)], ["AGN", number(m.class_counts.AGN)]]);
    $("split").replaceChildren(split);
    $("comparison").replaceChildren();
    for (const [name, result] of Object.entries(m.models)) {
      const test = result.test;
      row($("comparison"), [name, percent(test.accuracy), percent(test.balanced_accuracy),
        percent(test.precision), percent(test.recall), percent(test.f1), percent(test.auc)]);
    }
    $("selectedModel").textContent = "Selected model: " + m.chosen_model + " · " +
      m.selection_metric + ": " + percent(m.models[m.chosen_model].validation.balanced_accuracy);
    const confusion = $("confusion");
    confusion.replaceChildren();
    const c = m.models[m.chosen_model].test.confusion;
    row(confusion, ["Actual / predicted", "AGN", "Supernova"], true);
    row(confusion, ["AGN", c[0][0], c[0][1]]);
    row(confusion, ["Supernova", c[1][0], c[1][1]]);
    $("importance").replaceChildren();
    for (const [key, value] of Object.entries(m.feature_importance).sort((a, b) => b[1] - a[1])) {
      const barRow = document.createElement("div");
      barRow.className = "bar-row";
      const name = document.createElement("span");
      name.textContent = featureNames[key];
      const track = document.createElement("div");
      track.className = "bar-track";
      const bar = document.createElement("div");
      bar.className = "bar";
      bar.style.width = (100 * value) + "%";
      const score = document.createElement("span");
      score.textContent = percent(value);
      track.append(bar);
      barRow.append(name, track, score);
      $("importance").append(barRow);
    }
  }

  async function showModels() {
    $("observations").hidden = true;
    $("models").hidden = false;
    $("observationsTab").classList.remove("active");
    $("modelsTab").classList.add("active");
    try {
      if (!metrics) metrics = await api("/api/metrics");
      renderMetrics();
    } catch (error) {
      $("trainingSummary").textContent = error.message;
    }
  }

  $("observationsTab").onclick = () => {
    $("observations").hidden = false;
    $("models").hidden = true;
    $("observationsTab").classList.add("active");
    $("modelsTab").classList.remove("active");
  };
  $("modelsTab").onclick = showModels;
  $("source").onchange = () => loadObservations();
  $("filter").onchange = () => {
    selected = filteredObjects()[0] || null;
    renderSelection();
  };
  $("refresh").onclick = () => loadObservations(true);
  drawSky();
  drawCurve();
  loadObservations();
})();
