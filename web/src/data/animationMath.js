/**
 * Pure-JS Mathematical Engine for DreamShipyard Sprint 7 (Extension Pack C):
 * Living Ship Animations & Moonlight Ocean Hydrodynamics.
 *
 * ZERO Three.js / DOM dependencies so every formula is directly unit-tested
 * under `node --test` and matches `blender/sprint7_animations.py` SSOT bounds.
 */

export const DEG_TO_RAD = Math.PI / 180;
export const RAD_TO_DEG = 180 / Math.PI;

export function clamp(val, min, max) {
  return Math.max(min, Math.min(max, val));
}

export function cubicEaseInOut(t) {
  const u = clamp(Number(t) || 0, 0, 1);
  return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2;
}

/**
 * Wind speed envelope in [0, 1]. Strictly 0.0 at 0 knots so sails & ensign
 * rest cleanly with zero jitter when wind is calm.
 */
export function evaluateWindEnvelope(windKnots, windCfg = {}) {
  const minK = Number(windCfg.minKnots ?? 0.0);
  const maxK = Number(windCfg.maxKnots ?? 28.0);
  const k = clamp(Number(windKnots) || 0, minK, maxK);
  if (k <= 0 || maxK <= 0) return 0.0;
  return Math.pow(k / maxK, 1.15);
}

/**
 * Evaluate cloth billowing displacement (meters) on a full sail vertex.
 * `u` in [0,1] across sail span, `v` in [0,1] from head/yard (0, pinned) to foot (1).
 */
export function evaluateSailClothDisplacementM(u, v, timeSec, windKnots, windCfg = {}) {
  const env = evaluateWindEnvelope(windKnots, windCfg);
  if (env <= 0) return 0.0;
  const ampM = Number(windCfg.sailBillowAmplitudeMm ?? 6.8) * 0.001;
  const freqX = Number(windCfg.sailWaveFreqX ?? 2.6);
  const freqY = Number(windCfg.sailWaveFreqY ?? 1.85);
  const speed = Number(windCfg.sailTimeSpeed ?? 2.35);
  const phaseLag = Number(windCfg.luffToLeechPhaseRad ?? 1.85);

  const pinHead = Math.sin(clamp(v, 0, 1) * Math.PI * 0.88);
  const pinEdges = 0.25 + 0.75 * Math.sin(clamp(u, 0, 1) * Math.PI);
  const wave =
    0.58 * Math.sin(timeSec * speed * (0.7 + 0.65 * env) - u * freqX - v * freqY + u * phaseLag) +
    0.42 * Math.cos(timeSec * speed * 1.45 - v * (freqY * 1.6) + u * 1.1);
  // Steady wind-pressure belly + travelling cloth ripple
  return ampM * env * pinHead * pinEdges * (0.62 + 0.38 * wave);
}

/**
 * Evaluate lateral cloth flutter (meters) on the original black pirate ensign.
 * `u` in [0,1] from hoist (0, strictly pinned = 0.0) to fly tip (1).
 */
export function evaluateEnsignFlutterM(u, v, timeSec, windKnots, windCfg = {}) {
  const env = evaluateWindEnvelope(windKnots, windCfg);
  const uu = clamp(Number(u) || 0, 0, 1);
  if (env <= 0 || uu <= 0) return 0.0;
  const ens = (windCfg && windCfg.ensign) || {};
  const ampM = Number(ens.flutterAmplitudeMm ?? 5.6) * 0.001;
  const freq = Number(ens.flutterFreqX ?? 3.4);
  const speed = Number(ens.flutterTimeSpeed ?? 5.2);
  const t = Number(timeSec) || 0;
  const weight = Math.pow(uu, 1.35);
  const primary = Math.sin(t * speed * (0.65 + 0.75 * env) - uu * freq * Math.PI + (v - 0.5) * 0.8);
  const harmonic = 0.32 * Math.sin(t * speed * 1.9 - uu * freq * 1.75 * Math.PI + v * 1.4);
  return ampM * env * weight * (primary + harmonic);
}

/**
 * Exact mechanical Helm <-> Rudder linkage:
 * `rudderDeg` in [-30, +30] maps linearly via `gearRatio = 15.0` to `wheelDeg` in [-450, +450]
 * (2.5 full helm wheel turns lock-to-lock).
 */
export function evaluateHelmRudderLinkage(rudderDeg, linkageCfg = {}) {
  const maxRud = Number(linkageCfg.maxRudderAngleDeg ?? 30.0);
  const ratio = Number(linkageCfg.gearRatio ?? 15.0);
  const clampedRudDeg = clamp(Number(rudderDeg) || 0, -maxRud, maxRud);
  const wheelDeg = clampedRudDeg * ratio;
  return {
    rudderDeg: clampedRudDeg,
    rudderRad: clampedRudDeg * DEG_TO_RAD,
    wheelDeg,
    wheelRad: wheelDeg * DEG_TO_RAD,
  };
}

/**
 * Evaluate 4-component superposed Gerstner ocean wave surface height (meters relative to DWL)
 * and analytical normal [nx, ny, nz] in Three.js Y-up space.
 */
export function evaluateGerstnerWave(xM, zM, timeSec, waves, windScale = 1.0) {
  const list = Array.isArray(waves) && waves.length > 0
    ? waves
    : [
        { dir: [0.92, 0.39], amplitudeMm: 5.4, wavelengthMm: 640.0, steepness: 0.28, speed: 1.15 },
        { dir: [0.76, -0.65], amplitudeMm: 3.6, wavelengthMm: 410.0, steepness: 0.24, speed: 1.45 },
        { dir: [-0.34, 0.94], amplitudeMm: 2.1, wavelengthMm: 230.0, steepness: 0.20, speed: 1.85 },
        { dir: [0.98, -0.18], amplitudeMm: 1.1, wavelengthMm: 125.0, steepness: 0.16, speed: 2.35 },
      ];
  const scale = clamp(Number(windScale) || 0, 0.25, 1.45);
  let y = 0.0;
  let dYdX = 0.0;
  let dYdZ = 0.0;
  const t = Number(timeSec) || 0;

  for (const w of list) {
    const dx = Number(w.dir[0]);
    const dz = Number(w.dir[1]);
    const len = Math.hypot(dx, dz) || 1.0;
    const nx = dx / len;
    const nz = dz / len;
    const amp = Number(w.amplitudeMm ?? 3.0) * 0.001 * scale;
    const wl = Math.max(0.05, Number(w.wavelengthMm ?? 400.0) * 0.001);
    const k = (2.0 * Math.PI) / wl;
    const spd = Number(w.speed ?? 1.2);
    const phase = k * (nx * xM + nz * zM) - t * spd;
    y += amp * Math.sin(phase);
    const deriv = amp * k * Math.cos(phase);
    dYdX += deriv * nx;
    dYdZ += deriv * nz;
  }

  const invLen = 1.0 / Math.hypot(-dYdX, 1.0, -dYdZ);
  return {
    heightM: y,
    normal: [-dYdX * invLen, invLen, -dYdZ * invLen],
  };
}

/**
 * Evaluate bounded ship buoyancy pose (pitchRad, rollRad, heaveM) in Moonlight Ocean mode.
 * Strictly clamped to SSOT limits: |pitch| <= 2.2 deg, |roll| <= 3.2 deg, |heave| <= 6.5 mm.
 */
export function evaluateShipBuoyancyPose(timeSec, oceanCfg = {}, windKnots = 12.0, windCfg = {}) {
  const maxPitchRad = Number(oceanCfg.pitchMaxDeg ?? 2.2) * DEG_TO_RAD;
  const maxRollRad = Number(oceanCfg.rollMaxDeg ?? 3.2) * DEG_TO_RAD;
  const maxHeaveM = Number(oceanCfg.heaveMaxMm ?? 6.5) * 0.001;
  const waves = oceanCfg.gerstnerWaves;
  const windEnv = evaluateWindEnvelope(windKnots, windCfg);
  const waveScale = 0.48 + 0.72 * windEnv;

  const hMid = evaluateGerstnerWave(0.0, 0.0, timeSec, waves, waveScale).heightM;
  const hBow = evaluateGerstnerWave(0.34, 0.0, timeSec, waves, waveScale).heightM;
  const hStern = evaluateGerstnerWave(-0.34, 0.0, timeSec, waves, waveScale).heightM;
  const hPort = evaluateGerstnerWave(0.0, -0.095, timeSec, waves, waveScale).heightM;
  const hStbd = evaluateGerstnerWave(0.0, 0.095, timeSec, waves, waveScale).heightM;

  // Gentle low-pass hydrostatics over hull length (0.68m) & beam (0.19m)
  const rawPitch = Math.atan2((hBow - hStern) * 1.15, 0.68);
  const rawRoll = Math.atan2((hStbd - hPort) * 0.42, 0.19);
  const rawHeave = (0.5 * hMid + 0.25 * (hBow + hStern)) * 0.72;

  return {
    pitchRad: clamp(rawPitch, -maxPitchRad, maxPitchRad),
    rollRad: clamp(rawRoll, -maxRollRad, maxRollRad),
    heaveM: clamp(rawHeave, -maxHeaveM, maxHeaveM),
  };
}

/**
 * Single cannon recoil displacement in meters along inboard recoil axis (`-Z` in Three.js).
 * Guaranteed 0.0 at t <= 0, smooth peak at `recoilOutSec`, and EXACT 0.0 at `t >= recoilOutSec + recoilReturnSec`.
 */
export function evaluateCannonRecoilM(elapsedSec, saluteCfg = {}) {
  const t = Number(elapsedSec) || 0;
  if (t <= 0) return 0.0;
  const tOut = Number(saluteCfg.recoilOutSec ?? 0.14);
  const tRet = Number(saluteCfg.recoilReturnSec ?? 0.65);
  const distM = Number(saluteCfg.recoilDistanceMm ?? 10.5) * 0.001;
  if (t >= tOut + tRet) return 0.0;
  if (t < tOut) {
    const u = t / Math.max(1e-6, tOut);
    return distM * (1.0 - Math.pow(1.0 - u, 3));
  }
  const u = (t - tOut) / Math.max(1e-6, tRet);
  const ease = 3 * u * u - 2 * u * u * u;
  return distM * (1.0 - ease);
}

/**
 * Evaluate all starboard battery gun states for a broadside salute ripple.
 */
export function evaluateBroadsideGunStates(timeSinceTriggerSec, guns, saluteCfg = {}) {
  const delaySec = Number(saluteCfg.rippleDelayMs ?? 95) * 0.001;
  const flashDur = Number(saluteCfg.muzzleFlashDurationSec ?? 0.16);
  const tAll = Number(timeSinceTriggerSec);

  return (guns || []).map((g, idx) => {
    const rippleIdx = Number.isFinite(Number(g.rippleIndex)) ? Number(g.rippleIndex) : idx;
    const elapsed = tAll - rippleIdx * delaySec;
    const recoilM = evaluateCannonRecoilM(elapsed, saluteCfg);
    let flashAlpha = 0.0;
    if (elapsed > 0 && elapsed < flashDur) {
      const u = elapsed / flashDur;
      flashAlpha = Math.sin(u * Math.PI) * (1.0 - 0.35 * u);
    }
    return {
      gunTag: g.gunTag,
      rippleIndex: rippleIdx,
      elapsedSec: elapsed,
      fired: elapsed > 0,
      recoilM,
      flashAlpha,
    };
  });
}

/**
 * Subtle damped hull roll kick (radians) when starboard broadside fires.
 * Decays smoothly to exact 0.0 after ~3.2s.
 */
export function evaluateBroadsideHullRollRad(timeSinceTriggerSec, saluteCfg = {}) {
  const t = Number(timeSinceTriggerSec);
  if (!Number.isFinite(t) || t <= 0 || t >= 3.2) return 0.0;
  const peakRad = Number(saluteCfg.hullRollImpulseDeg ?? 1.45) * DEG_TO_RAD;
  const damp = Number(saluteCfg.hullRollDamping ?? 2.6);
  // Broadside energy accumulates over the ripple (~0.6s) then rocks & damps smoothly
  const rise = 1.0 - Math.exp(-t * 4.5);
  const decay = Math.exp(-Math.max(0, t - 0.35) * damp * 0.65);
  const tail = clamp(1.0 - Math.max(0, (t - 2.6) / 0.6), 0, 1);
  return -peakRad * rise * decay * Math.cos(t * 3.1) * tail;
}

/**
 * Rising downwind translucent black-powder smoke puff kinematics.
 */
export function evaluateSmokePuffState(ageSec, windKnots = 12.0, saluteCfg = {}) {
  const age = Number(ageSec);
  const dur = Number(saluteCfg.smokeDurationSec ?? 2.6);
  if (!Number.isFinite(age) || age <= 0 || age >= dur) {
    return { active: false, dx: 0, dy: 0, dz: 0, scale: 0, opacity: 0 };
  }
  const u = age / dur;
  const riseSpeed = Number(saluteCfg.smokeRiseSpeedMs ?? 0.13);
  const windPush = 0.06 + (clamp(windKnots, 0, 28) / 28) * 0.22;
  const dz = 0.045 * (1.0 - Math.exp(-age * 4.2)) + 0.03 * age; // outboard (+Z) blast expansion
  const dy = riseSpeed * age * (1.0 - 0.25 * u);
  const dx = -windPush * age * age * 0.65; // drift aft (-X) downwind
  const scale = 0.024 + 0.11 * Math.pow(u, 0.58);
  const fadeIn = clamp(u / 0.08, 0, 1);
  const fadeOut = Math.pow(1.0 - u, 1.45);
  return {
    active: true,
    dx,
    dy,
    dz,
    scale,
    opacity: 0.62 * fadeIn * fadeOut,
  };
}

/**
 * Animated 8-stage drop-in cascade vertical offset (meters).
 * Starts at +dropHeightMm, settles with damped spring, guaranteed EXACT 0.0 at rest!
 */
export function evaluateStageDropOffsetM(elapsedSec, staggerSec = 0.0, dropCfg = {}) {
  const t = Number(elapsedSec) - Number(staggerSec || 0);
  const dur = Math.max(0.05, Number(dropCfg.durationSec ?? 0.55));
  const hM = Number(dropCfg.dropHeightMm ?? 75.0) * 0.001;
  if (t <= 0) return hM;
  if (t >= dur) return 0.0;

  const p = t / dur;
  const zeta = Number(dropCfg.dampingRatio ?? 0.78);
  const omega = Number(dropCfg.springOmega ?? 14.0);
  const sqrtTerm = Math.sqrt(Math.max(0.05, 1.0 - zeta * zeta));
  const wd = omega * sqrtTerm;
  const env = Math.exp(-zeta * omega * p);
  const osc = Math.cos(wd * p) + (zeta / sqrtTerm) * Math.sin(wd * p);
  const tail = 1.0 - p;
  return hM * env * osc * (tail * tail * (3.0 - 2.0 * tail) + (1.0 - tail) * (1.0 - p));
}

/**
 * Captain Jackdaw subtle organic breathing & coat/torso sway synced to wind & helm motion.
 * Strictly anchored at his 1.0 mm right-boot pin pivot (`bootLiftM === 0.0` ALWAYS).
 */
export function evaluateCaptainLivingMotion(timeSec, windKnots, rudderDeg, capCfg = {}) {
  const t = Number(timeSec) || 0;
  const freq = Number(capCfg.breathFreqHz ?? 0.26);
  const maxPitch = Number(capCfg.swayPitchMaxDeg ?? 1.8) * DEG_TO_RAD;
  const maxRoll = Number(capCfg.swayRollMaxDeg ?? 2.2) * DEG_TO_RAD;
  const maxHelmYaw = Number(capCfg.helmTurnInfluenceDeg ?? 6.5) * DEG_TO_RAD;

  const windFactor = 0.35 + 0.65 * clamp((Number(windKnots) || 0) / 28.0, 0, 1);
  const breath = Math.sin(2.0 * Math.PI * freq * t);
  const sway = Math.sin(2.0 * Math.PI * freq * 0.63 * t + 0.9);
  const pitchRad = clamp(maxPitch * 0.65 * windFactor * breath, -maxPitch, maxPitch);
  const rollRad = clamp(maxRoll * 0.72 * windFactor * sway, -maxRoll, maxRoll);
  const helmFrac = clamp((Number(rudderDeg) || 0) / 30.0, -1, 1);
  const yawOffsetRad = clamp(helmFrac * maxHelmYaw, -maxHelmYaw, maxHelmYaw);

  return {
    pitchRad,
    rollRad,
    yawOffsetRad,
    bootLiftM: 0.0,
  };
}

/**
 * Rotate a 3D local vector by Three.js Euler(rx, ry, rz, 'YXZ') — i.e., R = Ry(ry) * Rx(rx) * Rz(rz).
 */
export function rotateVecYXZ(vec, rx, ry, rz) {
  const [vx, vy, vz] = vec;
  const cz = Math.cos(rz);
  const sz = Math.sin(rz);
  const x1 = vx * cz - vy * sz;
  const y1 = vx * sz + vy * cz;
  const z1 = vz;

  const cx = Math.cos(rx);
  const sx = Math.sin(rx);
  const x2 = x1;
  const y2 = y1 * cx - z1 * sx;
  const z2 = y1 * sx + z1 * cx;

  const cy = Math.cos(ry);
  const sy = Math.sin(ry);
  return [x2 * cy + z2 * sy, y2, -x2 * sy + z2 * cy];
}

/**
 * Compute exact position compensation [dx, dy, dz] so Captain Jackdaw pivots strictly
 * around his SSOT 1.0mm right-boot pin (`pinLocalThreeM`) with 0.000000 mm pin excursion!
 */
export function computeCaptainPinAnchoredOffset(pinLocalThreeM, baseYawRad, pitchRad, rollRad, yawOffsetRad) {
  const restPin = rotateVecYXZ(pinLocalThreeM, 0, baseYawRad, 0);
  const livePin = rotateVecYXZ(pinLocalThreeM, rollRad, baseYawRad + yawOffsetRad, pitchRad);
  return [restPin[0] - livePin[0], restPin[1] - livePin[1], restPin[2] - livePin[2]];
}
