// Simplified car physics shared by the driving simulator and the trip planner.
const CAR = {
  mass: 1580, roll: 0.011, dragArea: 0.75, air: 1.1, capacityKwh: 40,
  efficiency: 0.85, regen: 0.6, baseKw: 0.5, acKw: 1.5,
  calibration: 1.4, // brings typical use near the ~45 % per 100 km seen in the dataset
};
const WINDOW_S = 600;
const STYLES = { calm: [45, 40], normal: [65, 55], aggressive: [105, 85] }; // target km/h, max pedal %

function newState(startBattery) {
  return {
    running: false, battery: startBattery, speed: 0, pedal: 0, brake: 0,
    km: 0, time: 0, history: [], used: 0,
  };
}

function altitudeAt(road, km) {
  const x = (km % road.length_km) / road.step_km;
  const i = Math.floor(x), a = road.altitude[i];
  const b = road.altitude[Math.min(i + 1, road.altitude.length - 1)];
  return a + (b - a) * (x - i);
}

const gradeAt = (road, km) =>
  Math.max(-0.1, Math.min(0.1, (altitudeAt(road, km + 0.1) - altitudeAt(road, km)) / 100));

function driverInput(s, ui, dt) {
  if (ui.mode !== "manual") {
    const [target, maxPedal] = STYLES[ui.mode];
    const gap = target - s.speed * 3.6;
    s.pedal = Math.max(0, Math.min(maxPedal, 14 + gap * (maxPedal / 25)));
    s.brake = gap < -8 ? Math.min(60, -gap * 2) : 0;
    return;
  }
  if (ui.keys.cruise !== null) {
    const gap = ui.keys.cruise - s.speed * 3.6;
    s.pedal = Math.max(0, Math.min(80, 15 + gap * 5));
    s.brake = gap < -10 ? 20 : 0;
  } else {
    s.pedal = ui.keys.up ? Math.min(ui.keys.boost ? 100 : 40, s.pedal + (ui.keys.boost ? 150 : 40) * dt)
                         : Math.max(0, s.pedal - 90 * dt);
    s.brake = 0;
  }
  if (ui.keys.down) { s.pedal = 0; s.brake = Math.min(100, s.brake + 120 * dt); }
}

function step(s, road, ui, dt) {
  driverInput(s, ui, dt);
  const v = s.speed, grade = gradeAt(road, s.km);
  let traction = 5000 * Math.pow(s.pedal / 100, 1.5) * (ui.eco ? 0.7 : 1);
  if (s.battery <= 0) traction = 0;
  if (v > 1) traction = Math.min(traction, 100000 / v);
  const moving = v > 0.3;
  const liftOff = moving && s.pedal < 2 ? 600 : 0;
  const brakeForce = moving ? 80 * s.brake : 0;
  const resistance = (moving ? CAR.roll * CAR.mass * 9.81 : 0) + 0.5 * CAR.air * CAR.dragArea * v * v;
  const force = traction - liftOff - brakeForce - resistance - CAR.mass * 9.81 * grade;

  // energy drawn from (or returned to) the battery
  const wheelKw = (traction - liftOff - Math.min(brakeForce, 30000 / Math.max(v, 1))) * v / 1000;
  const driveKw = wheelKw > 0 ? wheelKw / CAR.efficiency * CAR.calibration : wheelKw * CAR.regen;
  const auxKw = CAR.baseKw * (ui.eco ? 0.7 : 1) + (ui.ac ? CAR.acKw : 0);
  const percent = (driveKw + auxKw) * dt / 3600 / CAR.capacityKwh * 100;
  s.battery = Math.max(0, Math.min(100, s.battery - percent));
  s.used += percent;

  s.speed = Math.max(0, Math.min(140 / 3.6, v + force / CAR.mass * dt));
  s.km += s.speed * dt / 1000;
  s.time += dt;
  const last = s.history[s.history.length - 1];
  if (!last || s.time - last.time >= 2) {
    s.history.push({ time: s.time, km: s.km, used: s.used, speed: s.speed * 3.6,
                     pedal: s.pedal, hard: s.pedal > 30 ? 100 : 0, braking: s.brake > 0 ? 100 : 0 });
    while (s.history[0].time < s.time - WINDOW_S) s.history.shift();
  }
}

function features(s, ui) {
  const h = s.history;
  if (h.length < 15) return null; // under 30 s of driving: too little to judge
  const mean = (k) => h.reduce((sum, row) => sum + row[k], 0) / h.length;
  const km = h[h.length - 1].km - h[0].km;
  const used = h[h.length - 1].used - h[0].used;
  const round = (x) => Math.round(x * 10) / 10;
  return {
    battery: round(s.battery), speed: round(mean("speed")), acceleration: round(mean("pedal")),
    hard_accel: round(mean("hard")), braking: round(mean("braking")),
    consumption: km > 5 ? round(used / km * 100) : null, // null = not enough distance yet
    ac: ui.ac ? 1 : 0, eco: ui.eco ? 1 : 0,
  };
}

