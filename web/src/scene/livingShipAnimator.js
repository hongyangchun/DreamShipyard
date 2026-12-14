import * as THREE from "three";
import {
  computeCaptainPinAnchoredOffset,
  cubicEaseInOut,
  evaluateBroadsideGunStates,
  evaluateBroadsideHullRollRad,
  evaluateCaptainLivingMotion,
  evaluateEnsignFlutterM,
  evaluateHelmRudderLinkage,
  evaluateSailClothDisplacementM,
  evaluateSmokePuffState,
  evaluateStageDropOffsetM,
} from "../data/animationMath.js";

function createSoftRadialTexture(stops, size = 128) {
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  const g = ctx.createRadialGradient(size / 2, size / 2, size * 0.04, size / 2, size / 2, size * 0.5);
  for (const [offset, color] of stops) g.addColorStop(offset, color);
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, size, size);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export class LivingShipAnimator {
  constructor(shipRoot, catalog) {
    this.shipRoot = shipRoot;
    this.catalog = catalog;
    this.s7 = (catalog && catalog.sprint7LivingAnimations) || {};
    this.windCfg = this.s7.windSimulation || {};
    this.linkageCfg = this.s7.helmRudderLinkage || {};
    this.saluteCfg = this.s7.broadsideSalute || {};
    this.dropCfg = this.s7.stageDropAssembly || {};
    this.capCfg = this.s7.captainLivingMotion || {};
    this.sailTransCfg = this.s7.sailTransition || {};

    this.sailDeforms = [];
    this.ensignDeforms = [];
    this.rudderRecords = [];
    this.helmWheelRecords = [];
    this.starboardGunRecords = new Map(); // gunTag -> [rec...]
    this.starboardGuns = Array.isArray(this.s7.starboardGuns) ? this.s7.starboardGuns : [];

    // Smooth sail transition state
    this.sailTrans = null;
    this._lastSailMode = "full";

    // Stage drop-in cascade state
    this.stageDrops = new Map(); // mesh.uuid -> { startTime, staggerSec }
    this._lastStage = 7;

    // Starboard broadside salute state
    this.saluteActive = false;
    this.saluteStartTime = 0;
    this.saluteFiredFlags = new Set();
    this.flashLights = [];
    this.flashSprites = [];
    this.smokePuffs = [];
    this._disposables = [];

    this.fxGroup = new THREE.Group();
    this.fxGroup.name = "Sprint7_BroadsideFxGroup";
    this.shipRoot.add(this.fxGroup);
    this._initBroadsideFxPool();
  }

  _initBroadsideFxPool() {
    this._flashTex = createSoftRadialTexture([
      [0.0, "rgba(255,248,215,1.0)"],
      [0.28, "rgba(255,168,62,0.92)"],
      [0.65, "rgba(255,95,22,0.45)"],
      [1.0, "rgba(255,60,10,0.0)"],
    ]);
    this._smokeTex = createSoftRadialTexture([
      [0.0, "rgba(232,236,242,0.90)"],
      [0.42, "rgba(186,194,205,0.58)"],
      [0.78, "rgba(128,136,148,0.22)"],
      [1.0, "rgba(96,104,116,0.0)"],
    ]);
    this._disposables.push(this._flashTex, this._smokeTex);

    // 4 pooled warm muzzle flash PointLights (high impact, minimal GPU shader overhead)
    const flashCol = new THREE.Color(this.saluteCfg.muzzleFlashColorHex || "#ff9d3b");
    for (let i = 0; i < 4; i += 1) {
      const pl = new THREE.PointLight(flashCol, 0.0, 0.55, 1.7);
      pl.visible = false;
      this.fxGroup.add(pl);
      this.flashLights.push(pl);
    }

    // 14 muzzle flash sprites (one per starboard gun)
    for (let i = 0; i < 14; i += 1) {
      const mat = new THREE.SpriteMaterial({
        map: this._flashTex,
        transparent: true,
        opacity: 0.0,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      const sp = new THREE.Sprite(mat);
      sp.visible = false;
      this.fxGroup.add(sp);
      this.flashSprites.push(sp);
      this._disposables.push(mat);
    }

    // 42 billowing black-powder smoke puffs (3 staggered puffs per gun)
    for (let i = 0; i < 42; i += 1) {
      const mat = new THREE.SpriteMaterial({
        map: this._smokeTex,
        transparent: true,
        opacity: 0.0,
        depthWrite: false,
      });
      const sp = new THREE.Sprite(mat);
      sp.visible = false;
      this.fxGroup.add(sp);
      this.smokePuffs.push({
        sprite: sp,
        origin: new THREE.Vector3(),
        spawnTime: -999,
        jitterX: ((i * 7) % 11 - 5) * 0.0022,
        jitterY: ((i * 13) % 9 - 4) * 0.0022,
        scaleMul: 0.85 + ((i * 5) % 7) * 0.075,
      });
      this._disposables.push(mat);
    }
  }

  /**
   * Bind loaded GLB mesh records into explicit Sprint 7 animation registries.
   */
  bindMeshRecords(meshRecords) {
    this.sailDeforms.length = 0;
    this.ensignDeforms.length = 0;
    this.rudderRecords.length = 0;
    this.helmWheelRecords.length = 0;
    this.starboardGunRecords.clear();

    for (const rec of meshRecords) {
      const ex = rec.extras || {};
      const role = ex.animRole;

      if (role === "rudder") {
        this.rudderRecords.push(rec);
      } else if (role === "helm_wheel") {
        this.helmWheelRecords.push(rec);
      } else if (role === "starboard_cannon" && ex.gunTag) {
        let list = this.starboardGunRecords.get(ex.gunTag);
        if (!list) {
          list = [];
          this.starboardGunRecords.set(ex.gunTag, list);
        }
        list.push(rec);
      } else if (role === "sail") {
        this._registerClothDeform(rec, this.sailDeforms, false);
      } else if (role === "ensign") {
        this._registerClothDeform(rec, this.ensignDeforms, true);
      }
    }
  }

  _registerClothDeform(rec, targetList, isEnsign) {
    const geom = rec.mesh.geometry;
    const pos = geom && geom.attributes && geom.attributes.position;
    if (!pos || pos.count === 0) return;

    const rest = new Float32Array(pos.array);
    geom.computeBoundingBox();
    const bb = geom.boundingBox;
    const spanX = Math.max(1e-4, bb.max.x - bb.min.x);
    const spanY = Math.max(1e-4, bb.max.y - bb.min.y);
    const spanZ = Math.max(1e-4, bb.max.z - bb.min.z);

    // Precompute normalized (u, v) per vertex once for zero-allocation 60 FPS frame updates
    const count = pos.count;
    const uArr = new Float32Array(count);
    const vArr = new Float32Array(count);
    const uvAttr = geom.attributes && geom.attributes.uv;

    for (let i = 0; i < count; i += 1) {
      const vx = rest[i * 3];
      const vy = rest[i * 3 + 1];
      const vz = rest[i * 3 + 2];
      if (isEnsign) {
        // Use exact mesh UV u in [0,1] so raked hoist vertices stay strictly pinned (u === 0.0)!
        if (uvAttr && uvAttr.count === count) {
          uArr[i] = Math.min(1, Math.max(0, uvAttr.getX(i)));
          vArr[i] = Math.min(1, Math.max(0, uvAttr.getY(i)));
        } else {
          uArr[i] = Math.min(1, Math.max(0, -vx / spanX));
          vArr[i] = Math.min(1, Math.max(0, (vy - bb.min.y) / spanY));
        }
      } else {
        // Sails: v=0 at top (pinned to yard/stay), v=1 at bottom (foot)
        vArr[i] = Math.min(1, Math.max(0, (bb.max.y - vy) / spanY));
        uArr[i] = spanZ >= spanX
          ? Math.min(1, Math.max(0, (vz - bb.min.z) / spanZ))
          : Math.min(1, Math.max(0, (vx - bb.min.x) / spanX));
      }
    }

    // Determine primary billowing axis: square sails billow along +X (forward), jibs/spanker/ensign along Z (lateral)
    const billowAxis = isEnsign || spanX > spanZ * 1.15 ? "z" : "x";
    targetList.push({
      rec,
      posAttr: pos,
      rest,
      uArr,
      vArr,
      billowAxis,
      isDirty: false,
    });
  }

  /**
   * Trigger a smooth 1.6s sail transition (or instant snap when requested).
   */
  notifySailModeChange(prevMode, nextMode, nowSec, instant = false) {
    if (prevMode === nextMode) return;
    this._lastSailMode = nextMode;
    const reduced = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (instant || reduced) {
      this.sailTrans = null;
      return;
    }
    this.sailTrans = {
      from: prevMode,
      to: nextMode,
      startTime: nowSec,
      duration: Number(this.sailTransCfg.durationSec ?? 1.6),
    };
  }

  /**
   * Trigger staggered drop-in cascade for newly revealed meshes when stage increases.
   */
  notifyStageChange(prevStage, nextStage, meshRecords, nowSec, instant = false) {
    const prev = this._lastStage;
    this._lastStage = nextStage;
    if (instant || nextStage <= prev) {
      this.stageDrops.clear();
      return;
    }
    const newlyRevealed = meshRecords.filter((r) => {
      const s = Number(r.extras && r.extras.stage);
      return Number.isFinite(s) && s > prev && s <= nextStage && !r.extras.isDisplayPlinth && !r.extras.isJig;
    });
    const maxStagger = Number(this.dropCfg.staggerMaxSec ?? 0.24);
    const n = Math.max(1, newlyRevealed.length - 1);
    newlyRevealed.forEach((rec, idx) => {
      this.stageDrops.set(rec.mesh.uuid, {
        startTime: nowSec,
        staggerSec: (idx / n) * maxStagger,
      });
    });
  }

  /**
   * Fire (or safely re-trigger) the Starboard Broadside Cannon Salute.
   * Always resets timers cleanly without mutating any cannon's rest `basePos`.
   */
  triggerBroadsideSalute(nowSec) {
    this.saluteActive = true;
    this.saluteStartTime = nowSec;
    this.saluteFiredFlags.clear();
    for (const p of this.smokePuffs) p.spawnTime = -999;
  }

  /**
   * Immediately reset all transient offsets (cannon recoil, stage drop, sail transition) to exact 0.000 m.
   */
  resetTransients() {
    this.saluteActive = false;
    this.saluteFiredFlags.clear();
    this.stageDrops.clear();
    this.sailTrans = null;
    for (const pl of this.flashLights) {
      pl.intensity = 0;
      pl.visible = false;
    }
    for (const sp of this.flashSprites) {
      sp.visible = false;
      sp.material.opacity = 0;
    }
    for (const p of this.smokePuffs) {
      p.spawnTime = -999;
      p.sprite.visible = false;
    }
  }

  _updateClothList(list, timeSec, windKnots, isEnsign) {
    const calm = windKnots <= 0.001;
    for (const item of list) {
      if (!item.rec.mesh.visible && !item.isDirty) continue;
      if (calm && !item.isDirty) continue;

      const arr = item.posAttr.array;
      const rest = item.rest;
      const uArr = item.uArr;
      const vArr = item.vArr;
      const count = item.posAttr.count;

      if (calm) {
        arr.set(rest);
        item.posAttr.needsUpdate = true;
        item.isDirty = false;
        continue;
      }

      const axisIdx = item.billowAxis === "z" ? 2 : 0;
      for (let i = 0; i < count; i += 1) {
        const d = isEnsign
          ? evaluateEnsignFlutterM(uArr[i], vArr[i], timeSec, windKnots, this.windCfg)
          : evaluateSailClothDisplacementM(uArr[i], vArr[i], timeSec, windKnots, this.windCfg);
        arr[i * 3] = rest[i * 3];
        arr[i * 3 + 1] = rest[i * 3 + 1];
        arr[i * 3 + 2] = rest[i * 3 + 2];
        arr[i * 3 + axisIdx] += d;
      }
      item.posAttr.needsUpdate = true;
      item.isDirty = true;
    }
  }

  _updateSailTransition(nowSec, meshRecords, state) {
    if (!this.sailTrans) {
      for (const rec of meshRecords) {
        if (rec.extras && rec.extras.sailMode) {
          rec.mesh.scale.set(1, 1, 1);
        }
      }
      return;
    }
    const rawP = (nowSec - this.sailTrans.startTime) / Math.max(0.05, this.sailTrans.duration);
    if (rawP >= 1.0) {
      this.sailTrans = null;
      for (const rec of meshRecords) {
        if (rec.extras && rec.extras.sailMode) {
          rec.mesh.scale.set(1, 1, 1);
          rec.mesh.visible = state.stage >= 7 && state.sailMode === rec.extras.sailMode;
        }
      }
      return;
    }

    const ease = cubicEaseInOut(rawP);
    const { from, to } = this.sailTrans;
    for (const rec of meshRecords) {
      const sm = rec.extras && rec.extras.sailMode;
      if (!sm || state.stage < 7) continue;
      if (sm === from) {
        const shrink = Math.max(0.02, 1.0 - ease);
        rec.mesh.visible = rawP < 0.92;
        rec.mesh.scale.set(1, shrink, 1);
      } else if (sm === to) {
        const grow = Math.max(0.02, ease);
        rec.mesh.visible = rawP > 0.08;
        rec.mesh.scale.set(1, grow, 1);
      } else {
        rec.mesh.visible = false;
        rec.mesh.scale.set(1, 1, 1);
      }
    }
  }

  _updateBroadside(nowSec, windKnots) {
    if (!this.saluteActive) {
      return { recoilByGun: null, hullRollRad: 0.0 };
    }
    const tSince = nowSec - this.saluteStartTime;
    const states = evaluateBroadsideGunStates(tSince, this.starboardGuns, this.saluteCfg);
    const recoilByGun = new Map();
    const maxIntensity = Number(this.saluteCfg.muzzleFlashIntensity ?? 3.2);

    let lightSlot = 0;
    for (const pl of this.flashLights) {
      pl.intensity = 0;
      pl.visible = false;
    }

    states.forEach((st, idx) => {
      recoilByGun.set(st.gunTag, st.recoilM);
      const gunMeta = this.starboardGuns[idx];
      const sp = this.flashSprites[idx];
      const mp = gunMeta && gunMeta.muzzlePosThreeM;

      if (st.fired && !this.saluteFiredFlags.has(st.gunTag) && mp) {
        this.saluteFiredFlags.add(st.gunTag);
        // Spawn 3 staggered billowing smoke puffs at this cannon's exact muzzle
        for (let k = 0; k < 3; k += 1) {
          const puff = this.smokePuffs[idx * 3 + k];
          if (puff) {
            puff.origin.set(mp[0] + puff.jitterX, mp[1] + puff.jitterY, mp[2] + 0.008);
            puff.spawnTime = nowSec + k * 0.055;
          }
        }
      }

      if (sp && mp && st.flashAlpha > 0.01) {
        sp.visible = true;
        sp.position.set(mp[0], mp[1], mp[2] + 0.018);
        const s = 0.068 + 0.075 * st.flashAlpha;
        sp.scale.set(s, s, 1);
        sp.material.opacity = Math.min(1, st.flashAlpha * 1.35);
        if (lightSlot < this.flashLights.length) {
          const pl = this.flashLights[lightSlot++];
          pl.visible = true;
          pl.position.set(mp[0], mp[1] + 0.008, mp[2] + 0.042);
          pl.intensity = maxIntensity * 1.35 * st.flashAlpha;
        }
      } else if (sp) {
        sp.visible = false;
        sp.material.opacity = 0;
      }
    });

    // Update rising downwind smoke puffs
    let anySmokeActive = false;
    for (const p of this.smokePuffs) {
      const age = nowSec - p.spawnTime;
      const sm = evaluateSmokePuffState(age, windKnots, this.saluteCfg);
      if (sm.active) {
        anySmokeActive = true;
        p.sprite.visible = true;
        p.sprite.position.set(p.origin.x + sm.dx, p.origin.y + sm.dy, p.origin.z + sm.dz);
        const sc = sm.scale * p.scaleMul;
        p.sprite.scale.set(sc, sc, 1);
        p.sprite.material.opacity = sm.opacity;
      } else {
        p.sprite.visible = false;
      }
    }

    const totalGunSpan =
      this.starboardGuns.length * Number(this.saluteCfg.rippleDelayMs ?? 95) * 0.001 +
      Number(this.saluteCfg.recoilOutSec ?? 0.14) +
      Number(this.saluteCfg.recoilReturnSec ?? 0.65);

    if (tSince > totalGunSpan + 0.4 && !anySmokeActive) {
      this.saluteActive = false;
    }

    return {
      recoilByGun,
      hullRollRad: evaluateBroadsideHullRollRad(tSince, this.saluteCfg),
    };
  }

  /**
   * Main per-frame living animation update.
   * Returns `{ broadsideRollRad, effectiveRudderDeg, effectiveWheelDeg }`.
   */
  update(nowSec, simTimeSec, state, meshRecords, captainRoot, captainTargetYaw) {
    const windKnots = state.windPaused ? 0.0 : Number(state.windKnots ?? 12.0);

    // 1. Billowing full sails & fluttering original black pirate ensign
    this._updateClothList(this.sailDeforms, simTimeSec, windKnots, false);
    this._updateClothList(this.ensignDeforms, simTimeSec, windKnots, true);

    // 2. Smooth 1.6s sail transition
    this._updateSailTransition(nowSec, meshRecords, state);

    // 3. Coupled Helm <-> Rudder mechanical linkage (with optional gentle Ocean auto-helm when neutral)
    let targetRudderDeg = Number(state.helmRudderDeg ?? 0.0);
    if (state.stageMode === "ocean" && Math.abs(targetRudderDeg) < 0.05 && !state.windPaused) {
      const amp = Number(this.linkageCfg.oceanAutoHelmAmpDeg ?? 5.5);
      const freq = Number(this.linkageCfg.oceanAutoHelmFreqHz ?? 0.11);
      targetRudderDeg = amp * Math.sin(2.0 * Math.PI * freq * simTimeSec);
    }
    const { rudderDeg, rudderRad, wheelDeg, wheelRad } = evaluateHelmRudderLinkage(targetRudderDeg, this.linkageCfg);
    for (const rec of this.rudderRecords) {
      rec.mesh.rotation.y = rudderRad;
    }
    for (const rec of this.helmWheelRecords) {
      rec.mesh.rotation.x = wheelRad;
    }

    // 4. Starboard broadside cannon recoil + flashes + downwind smoke + hull roll impulse
    const { recoilByGun, hullRollRad } = this._updateBroadside(nowSec, windKnots);
    for (const [gunTag, recs] of this.starboardGunRecords.entries()) {
      const recoilM = recoilByGun ? (recoilByGun.get(gunTag) || 0.0) : 0.0;
      for (const rec of recs) {
        // Inboard recoil vector in Three.js Y-up space is strictly -Z!
        rec.animRecoilZ = -recoilM;
      }
    }

    // 5. Animated 8-stage drop-in cascade vertical offset (exact 0.000 m at rest)
    const dropDur = Number(this.dropCfg.durationSec ?? 0.55);
    for (const [uuid, dropInfo] of this.stageDrops.entries()) {
      const elapsed = nowSec - dropInfo.startTime;
      if (elapsed >= dropInfo.staggerSec + dropDur) {
        this.stageDrops.delete(uuid);
      }
    }
    for (const rec of meshRecords) {
      const dropInfo = this.stageDrops.get(rec.mesh.uuid);
      rec.animDropY = dropInfo
        ? evaluateStageDropOffsetM(nowSec - dropInfo.startTime, dropInfo.staggerSec, this.dropCfg)
        : 0.0;
    }

    // 6. Captain Jackdaw subtle organic motion pivoted strictly at SSOT right-boot pin (0.000mm pin lift)
    let captainPinOffset = [0, 0, 0];
    if (captainRoot && captainRoot.visible) {
      const capMotion = evaluateCaptainLivingMotion(simTimeSec, windKnots, rudderDeg, this.capCfg);
      const pinMm = Array.isArray(this.capCfg.pinLocalOffsetMm) ? this.capCfg.pinLocalOffsetMm : [-0.8, -1.75, 0.0];
      // Blender local (x, y, z) mm -> Three.js local (x, z, -y) m
      const pinLocalThree = [Number(pinMm[0]) * 0.001, Number(pinMm[2]) * 0.001, -Number(pinMm[1]) * 0.001];
      captainRoot.rotation.order = "YXZ";
      captainRoot.rotation.set(capMotion.rollRad, captainTargetYaw + capMotion.yawOffsetRad, capMotion.pitchRad);
      captainPinOffset = computeCaptainPinAnchoredOffset(
        pinLocalThree,
        captainTargetYaw,
        capMotion.pitchRad,
        capMotion.rollRad,
        capMotion.yawOffsetRad
      );
    }

    return {
      broadsideRollRad: hullRollRad,
      effectiveRudderDeg: rudderDeg,
      effectiveWheelDeg: wheelDeg,
      captainPinOffset,
    };
  }

  dispose() {
    this.resetTransients();
    for (const item of this._disposables) {
      if (item && typeof item.dispose === "function") item.dispose();
    }
    this._disposables.length = 0;
    if (this.fxGroup.parent) this.fxGroup.parent.remove(this.fxGroup);
  }
}
