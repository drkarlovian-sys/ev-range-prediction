// Side-view driving simulator (car.js is loaded ahead of this file). Python sends the road and
// the model's prediction; this sends back the features measured over the last 10 minutes.
function draw(canvas, s, road) {
  const c = canvas.getContext("2d"), W = canvas.width, H = canvas.height;
  c.clearRect(0, 0, W, H);
  const sky = c.createLinearGradient(0, 0, 0, H);
  sky.addColorStop(0, "#14233a"); sky.addColorStop(1, "#3d6a80");
  c.fillStyle = sky; c.fillRect(0, 0, W, H);

  // 1 km of road around the car, hills exaggerated so they can be seen
  const here = altitudeAt(road, s.km), carX = W * 0.3, perKm = W;
  const roadY = (x) => H * 0.62 - (altitudeAt(road, Math.max(0, s.km + (x - carX) / perKm)) - here) * 1.6;
  c.beginPath(); c.moveTo(0, H);
  for (let x = 0; x <= W; x += 10) c.lineTo(x, roadY(x));
  c.lineTo(W, H); c.fillStyle = "#2f5d46"; c.fill();
  c.beginPath();
  for (let x = 0; x <= W; x += 10) c.lineTo(x, roadY(x));
  c.strokeStyle = "#2b3138"; c.lineWidth = 14; c.stroke();
  c.setLineDash([22, 20]); c.lineDashOffset = (s.km * 1000 * W / 1000) % 42;
  c.strokeStyle = "#d9dde0"; c.lineWidth = 2; c.stroke(); c.setLineDash([]);

  // posts every 50 m give the sense of speed
  c.fillStyle = "#fff";
  for (let m = 50 - (s.km * 1000 % 50); m < 1000; m += 50) {
    const x = (m / 1000) * perKm;
    c.fillRect(x, roadY(x) - 22, 4, 16);
  }

  const slope = Math.atan2(roadY(carX + 30) - roadY(carX - 30), 60);
  c.save(); c.translate(carX, roadY(carX) - 6); c.rotate(slope);
  c.fillStyle = "#d63b3b";
  c.beginPath(); c.roundRect(-45, -30, 90, 22, 8); c.fill();
  c.beginPath(); c.roundRect(-22, -48, 46, 22, 10); c.fill();
  c.fillStyle = "#dff3ff"; c.fillRect(-14, -43, 15, 13); c.fillRect(4, -43, 14, 13);
  c.fillStyle = s.brake > 0 ? "#ffdd00" : "#7a1f1f"; c.fillRect(-45, -26, 5, 8);
  for (const wx of [-27, 27]) {
    c.save(); c.translate(wx, -6); c.rotate(s.km * 1000 / 0.3);
    c.fillStyle = "#222"; c.beginPath(); c.arc(0, 0, 11, 0, 7); c.fill();
    c.fillStyle = "#ccc"; c.fillRect(-7, -1.5, 14, 3);
    c.restore();
  }
  c.restore();

  // dashboard readouts
  c.fillStyle = "#f2f6f9"; c.font = "bold 34px sans-serif";
  c.fillText(`${Math.round(s.speed * 3.6)} km/h`, 20, 42);
  c.font = "16px sans-serif";
  c.fillText(`pedal ${Math.round(s.pedal)}%   brake ${Math.round(s.brake)}%   slope ${(gradeAt(road, s.km) * 100).toFixed(1)}%`, 20, 66);
  c.strokeStyle = "#f2f6f9"; c.lineWidth = 2; c.strokeRect(W - 220, 18, 190, 30);
  c.fillStyle = s.battery > 20 ? "#2e9e4f" : "#d63b3b";
  c.fillRect(W - 218, 20, 186 * s.battery / 100, 26);
  c.fillStyle = "#f2f6f9"; c.fillText(`Battery ${s.battery.toFixed(1)}%`, W - 180, 68);

  // whole route with the car's position
  const min = Math.min(...road.altitude), span = Math.max(...road.altitude) - min || 1;
  const mapY = (a) => H - 8 - (a - min) / span * 40;
  c.fillStyle = "rgba(14,19,24,0.85)"; c.fillRect(0, H - 54, W, 54);
  c.beginPath();
  road.altitude.forEach((a, i) => c.lineTo(i / (road.altitude.length - 1) * W, mapY(a)));
  c.strokeStyle = "#8fa3b3"; c.stroke();
  c.fillStyle = "#d63b3b"; c.beginPath();
  c.arc((s.km % road.length_km) / road.length_km * W, mapY(here), 6, 0, 7); c.fill();
}

function setUp(root, sim) {
  const $ = (id) => root.querySelector(`#${id}`);
  const ui = { mode: "manual", warp: 5, ac: false, eco: false,
               keys: { up: false, down: false, boost: false, cruise: null } };
  let s = newState(80);

  const refresh = () => {
    $("start").textContent = s.running ? "Pause" : "Start";
    $("km").textContent = `${s.km.toFixed(1)} km`;
    $("clock").textContent = `${Math.floor(s.time / 60)} min`;
    draw($("view"), s, sim.road);
  };

  const hold = (name, on) => {
    ui.keys[name] = on;
    if (on && name !== "boost") { ui.keys.cruise = null; s.running = true; }
  };
  const keyNames = { ArrowUp: "up", w: "up", ArrowDown: "down", s: "down", Shift: "boost" };
  const onKey = (on) => (e) => {
    const name = keyNames[e.key.length === 1 ? e.key.toLowerCase() : e.key];
    if (name) { e.preventDefault(); hold(name, on); }
    else if (on && e.key.toLowerCase() === "c") {
      ui.keys.cruise = ui.keys.cruise === null ? s.speed * 3.6 : null;
    }
  };
  const box = $("sim");
  box.addEventListener("keydown", onKey(true));
  box.addEventListener("keyup", onKey(false));
  box.addEventListener("focusout", () => Object.assign(ui.keys, { up: false, down: false, boost: false }));
  for (const [id, name] of [["gas", "up"], ["stop", "down"]]) {
    $(id).onpointerdown = () => hold(name, true);
    $(id).onpointerup = $(id).onpointerleave = () => { ui.keys[name] = false; };
  }
  $("start").onclick = () => { s.running = !s.running; box.focus(); };
  $("reset").onclick = () => { s = newState(Number($("battery").value)); sim.send(null); refresh(); };
  $("battery").oninput = (e) => {
    $("batteryLabel").textContent = `${e.target.value}%`;
    s = newState(Number(e.target.value)); sim.send(null); refresh();
  };
  $("mode").onchange = (e) => { ui.mode = e.target.value; ui.keys.cruise = null; box.focus(); };
  $("warp").onchange = (e) => { ui.warp = Number(e.target.value); box.focus(); };
  $("ac").onchange = (e) => { ui.ac = e.target.checked; };
  $("eco").onchange = (e) => { ui.eco = e.target.checked; };

  let previous = performance.now(), sinceSend = 0;
  const timer = setInterval(() => {
    if (!box.isConnected) { clearInterval(timer); return; }
    const now = performance.now(), real = Math.min((now - previous) / 1000, 0.2);
    previous = now;
    if (box.offsetParent === null) s.running = false; // another tab is open
    if (!s.running) { refresh(); return; }
    for (let left = real * ui.warp; left > 0; left -= 0.1) step(s, sim.road, ui, Math.min(left, 0.1));
    if (s.battery <= 0 && s.speed < 0.3) s.running = false;
    refresh();
    sinceSend += real;
    if (sinceSend >= 1) { sinceSend = 0; const f = features(s, ui); if (f) sim.send(f); }
  }, 50);
  refresh();
}

export default function ({ data, parentElement, setStateValue }) {
  const box = parentElement.querySelector("#sim");
  if (!box.sim) {
    box.sim = { road: data.road, send: null };
    box.sim.send = (value) => box.sim.push("telemetry", value);
    box.sim.push = setStateValue;
    setUp(parentElement, box.sim);
  }
  box.sim.push = setStateValue;
  const p = data.prediction;
  const show = (id, text) => { parentElement.querySelector(`#${id}`).textContent = text; };
  show("range", p ? `${p.range_km} km` : "–");
  show("left", p ? p.time : "–");
  show("style", p ? p.style : "–");
  show("physics", p && p.physics_km !== null ? `${p.physics_km >= 500 ? "500+" : p.physics_km} km` : "–");
}
