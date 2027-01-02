// A small slippy map on a canvas (no map library) with a car replaying a recorded drive.
const COLOURS = { Calm: "#2e9e4f", Normal: "#2f6fde", Aggressive: "#d63b3b" };
const TILE = 256;

// Web Mercator: position in pixels on the whole-world map at a zoom level
function project([lat, lon], zoom) {
  const size = TILE * 2 ** zoom, s = Math.sin(lat * Math.PI / 180);
  return [(lon + 180) / 360 * size, (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * size];
}

function setUp(root, map) {
  const $ = (id) => root.querySelector(`#${id}`);
  const canvas = $("view"), ctx = canvas.getContext("2d");
  const W = canvas.width, H = canvas.height, tiles = new Map();
  const lats = map.route.map((p) => p[0]), lons = map.route.map((p) => p[1]);
  const middle = [(Math.min(...lats) + Math.max(...lats)) / 2, (Math.min(...lons) + Math.max(...lons)) / 2];
  let zoom = 15, driver = "1", clock = 0, playing = false, dirty = true;

  // the closest zoom at which the whole route fits
  const fits = () => {
    const xs = map.route.map((p) => project(p, zoom));
    const span = (i) => Math.max(...xs.map((v) => v[i])) - Math.min(...xs.map((v) => v[i]));
    return span(0) < W - 60 && span(1) < H - 60;
  };
  while (zoom > 3 && !fits()) zoom--;

  function tile(x, y) {
    const key = `${zoom}/${x}/${y}`;
    if (!tiles.has(key)) {
      const img = new Image();
      img.referrerPolicy = "origin"; // OpenStreetMap asks to know which site is asking
      img.onload = () => { dirty = true; };
      img.src = `https://tile.openstreetmap.org/${key}.png`;
      tiles.set(key, img);
    }
    return tiles.get(key);
  }

  function pointAt(km) {
    const d = map.distance;
    let lo = 0, hi = d.length - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (d[m] <= km) lo = m; else hi = m; }
    const f = d[hi] > d[lo] ? Math.min(1, Math.max(0, (km - d[lo]) / (d[hi] - d[lo]))) : 0;
    const a = map.route[lo], b = map.route[hi];
    return { at: [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f], next: b, previous: a, index: lo };
  }

  function draw() {
    const run = map.drivers[driver];
    let i = 0;
    while (i < run.t.length - 1 && run.t[i + 1] <= clock) i++;
    const j = Math.min(i + 1, run.t.length - 1);
    const f = run.t[j] > run.t[i] ? Math.min(1, (clock - run.t[i]) / (run.t[j] - run.t[i])) : 0;
    const km = run.km[i] + (run.km[j] - run.km[i]) * f;
    const car = pointAt(km);

    const centre = project($("follow").checked ? car.at : middle, zoom);
    const left = centre[0] - W / 2, top = centre[1] - H / 2;
    const screen = (p) => { const [x, y] = project(p, zoom); return [x - left, y - top]; };
    ctx.clearRect(0, 0, W, H);
    for (let x = Math.floor(left / TILE); x * TILE < left + W; x++) {
      for (let y = Math.floor(top / TILE); y * TILE < top + H; y++) {
        const img = tile(x, y);
        if (img.complete && img.naturalWidth) ctx.drawImage(img, x * TILE - left, y * TILE - top);
      }
    }

    ctx.lineJoin = ctx.lineCap = "round";
    const line = (points, colour, width) => {
      ctx.beginPath();
      points.forEach((p) => ctx.lineTo(...screen(p)));
      ctx.strokeStyle = colour; ctx.lineWidth = width; ctx.stroke();
    };
    line(map.route, "#55555599", 4);
    // the driven part, coloured by driving style (grey until the model has enough driving)
    let from = 0;
    for (let k = 1; k <= i; k++) {
      if (k === i || run.style[k] !== run.style[from]) {
        const a = pointAt(run.km[from]), b = pointAt(run.km[k]);
        line([a.at, ...map.route.slice(a.index + 1, b.index + 1), b.at], COLOURS[run.style[from]] || "#444", 6);
        from = k;
      }
    }

    for (const [p, label] of [[map.route[0], "Poços de Caldas"],
                              [map.route[Math.floor(map.route.length / 2)], "São João da Boa Vista"]]) {
      const [x, y] = screen(p);
      ctx.fillStyle = "#111"; ctx.beginPath(); ctx.arc(x, y, 6, 0, 7); ctx.fill();
      ctx.font = "bold 14px sans-serif"; ctx.lineWidth = 4; ctx.strokeStyle = "#fff";
      const tx = Math.min(x + 10, W - ctx.measureText(label).width - 8);
      ctx.strokeText(label, tx, y - 8); ctx.fillText(label, tx, y - 8);
    }

    const [x, y] = screen(car.at), [ax, ay] = screen(car.previous), [bx, by] = screen(car.next);
    ctx.save(); ctx.translate(x, y); ctx.rotate(Math.atan2(by - ay, bx - ax));
    ctx.fillStyle = "#222"; ctx.fillRect(-12, -10, 7, 20); ctx.fillRect(6, -10, 7, 20);
    ctx.fillStyle = "#ff3b30"; ctx.strokeStyle = "#fff"; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.roundRect(-16, -8, 32, 16, 6); ctx.fill(); ctx.stroke();
    ctx.fillStyle = "#dff3ff"; ctx.fillRect(2, -5, 6, 10);
    ctx.restore();

    $("speed").textContent = `${run.speed[i]} km/h`;
    $("battery").textContent = `${run.battery[i]}%`;
    $("car").textContent = `${run.car[i]} km`;
    $("model").textContent = run.model[i] === null ? "waiting…" : `${run.model[i]} km`;
    $("style").textContent = run.style[i] ?? "waiting…";
    $("scrub").value = Math.round(clock);
    $("play").textContent = playing ? "Pause" : "Play";
  }

  const duration = () => map.drivers[driver].t[map.drivers[driver].t.length - 1];
  const choose = (value) => { driver = value; clock = 0; playing = false; $("scrub").max = duration(); dirty = true; };
  for (const name of Object.keys(map.drivers)) $("driver").add(new Option(name, name));
  choose("1");
  $("driver").onchange = (e) => choose(e.target.value);
  $("play").onclick = () => { if (clock >= duration()) clock = 0; playing = !playing; dirty = true; };
  $("scrub").oninput = (e) => { clock = Number(e.target.value); dirty = true; };
  $("in").onclick = () => { zoom = Math.min(16, zoom + 1); $("follow").checked = true; dirty = true; };
  $("out").onclick = () => { zoom = Math.max(8, zoom - 1); dirty = true; };
  $("follow").onchange = () => { dirty = true; };

  let previous = performance.now();
  const timer = setInterval(() => {
    if (!canvas.isConnected) { clearInterval(timer); return; }
    const now = performance.now(), passed = Math.min((now - previous) / 1000, 0.2);
    previous = now;
    if (canvas.offsetParent === null) { playing = false; dirty = true; return; } // tab not shown: load nothing
    if (playing) {
      clock = Math.min(duration(), clock + passed * Number($("warp").value));
      if (clock >= duration()) playing = false;
      dirty = true;
    }
    if (dirty) { dirty = false; draw(); }
  }, 50);
}

export default function ({ data, parentElement }) {
  const box = parentElement.querySelector("#map");
  if (!box.ready) { box.ready = true; setUp(parentElement, data); }
}
