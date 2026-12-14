import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  clampStage,
  computeClipPlaneConstant,
  computeNodeTransformOffset,
  createInitialState,
  evaluateLedZoneFactor,
  filterCatalogParts,
  indexNodesByPartId,
  isNodeVisible,
  resolvePaintSchemeMaterial,
  resolvePartToMeshNodes,
  SHIP_BOUNDS_M,
  summarizeBomCost,
} from "../src/state/workbenchState.js";
import {
  computeCaptainPinAnchoredOffset,
  cubicEaseInOut,
  evaluateBroadsideGunStates,
  evaluateBroadsideHullRollRad,
  evaluateCannonRecoilM,
  evaluateCaptainLivingMotion,
  evaluateEnsignFlutterM,
  evaluateGerstnerWave,
  evaluateHelmRudderLinkage,
  evaluateSailClothDisplacementM,
  evaluateShipBuoyancyPose,
  evaluateSmokePuffState,
  evaluateStageDropOffsetM,
  evaluateWindEnvelope,
  RAD_TO_DEG,
  rotateVecYXZ,
} from "../src/data/animationMath.js";
import { I18N } from "../src/ui/i18n.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const CATALOG_PATH = path.resolve(__dirname, "../public/data/ship_catalog.json");
const catalog = JSON.parse(fs.readFileSync(CATALOG_PATH, "utf-8"));

test("ship_catalog.json preserves SSOT 965 base parts / 33 base BOM (¥789.80) + Pack A + Pack B + Pack C", () => {
  const baseParts = catalog.parts.filter((p) => p.sprint <= 3);
  const s5Parts = catalog.parts.filter((p) => p.isUpgradePackA);
  const s6Parts = catalog.parts.filter((p) => p.isUpgradePackB);
  const s7Parts = catalog.parts.filter((p) => p.isUpgradePackC);
  const baseBom = catalog.bom.filter((b) => b.sprint <= 3);
  const s5Bom = catalog.bom.filter((b) => b.sprint === 5);
  const s6Bom = catalog.bom.filter((b) => b.sprint === 6);

  assert.equal(baseParts.length, 965);
  assert.equal(s5Parts.length, 43);
  assert.equal(s6Parts.length, 11);
  assert.equal(s7Parts.length, 1);
  assert.equal(catalog.parts.length, 1020);
  assert.equal(baseBom.length, 33);
  assert.equal(s5Bom.length, 7);
  assert.equal(s6Bom.length, 6);
  assert.equal(catalog.bom.length, 46);
  assert.equal(catalog.stages.length, 8);
  assert.equal(Object.keys(catalog.cameraPresets).length, 7);
  assert.equal(summarizeBomCost(baseBom), 789.8);
  assert.equal(summarizeBomCost(s5Bom), 238.0);
  assert.equal(summarizeBomCost(s6Bom), 242.0);
  assert.equal(Object.keys(catalog.meta.captainStations).length, 3);

  const bomIds = new Set(catalog.bom.map((b) => b.bomId));
  for (const part of catalog.parts) {
    assert.ok(part.partId.length > 0);
    assert.ok(part.stage >= 0 && part.stage <= 7);
    assert.ok(bomIds.has(part.bomId), `Invalid bomId ${part.bomId} on ${part.partId}`);
    assert.equal(part.explodeVector.length, 3);
    if (part.isUpgradePackA) {
      assert.ok(part.stlRef || part.peRef, `Sprint 5 part ${part.partId} missing stlRef/peRef`);
    } else if (part.isUpgradePackB) {
      assert.ok(part.diagramRef.endsWith(".svg"), `Sprint 6 part ${part.partId} missing diagramRef`);
    } else {
      assert.ok(part.pdfRef.endsWith(".pdf"));
      assert.ok(part.diagramRef.endsWith(".svg"));
    }
    assert.ok(part.craftTipZh.length > 5 && part.craftTipEn.length > 5);
  }
});

test("stage visibility rules (0..7) & automatic jig/cradle swap work cleanly", () => {
  const state = createInitialState();
  const jigNode = { partId: "JIG-BASE-A", stage: 0, maxStage: 1, isJig: true };
  const s1Bulkhead = { partId: "BH-08", stage: 1, maxStage: 1 };
  const s2InternalBh = { partId: "BH-08", stage: 2 };
  const cradleNode = { partId: "FIT-CRADLE", stage: 2, isDisplayPlinth: true };
  const hullNode = { partId: "PLK-2-UPPER", stage: 2 };
  const cannonNode = { partId: "ORD-BARREL-L01P", stage: 4 };

  // Stage 0: only Jig visible
  state.stage = 0;
  assert.equal(isNodeVisible(jigNode, state), true);
  assert.equal(isNodeVisible(s1Bulkhead, state), false);
  assert.equal(isNodeVisible(cradleNode, state), false);

  // Stage 1: Jig + full untrimmed birch skeleton visible
  state.stage = 1;
  assert.equal(isNodeVisible(jigNode, state), true);
  assert.equal(isNodeVisible(s1Bulkhead, state), true);
  assert.equal(isNodeVisible(s2InternalBh, state), false);
  assert.equal(isNodeVisible(cradleNode, state), false);

  // Stage 2: Jig auto-hides, walnut cradle & planked hull & trimmed internal skeleton appear
  state.stage = 2;
  assert.equal(isNodeVisible(jigNode, state), false);
  assert.equal(isNodeVisible(s1Bulkhead, state), false);
  assert.equal(isNodeVisible(s2InternalBh, state), true);
  assert.equal(isNodeVisible(cradleNode, state), true);
  assert.equal(isNodeVisible(hullNode, state), true);
  assert.equal(isNodeVisible(cannonNode, state), false);

  // Explicit override lets user toggle jig on even at Stage 7
  state.stage = 7;
  state.jigOverride = true;
  assert.equal(isNodeVisible(jigNode, state), true);
  assert.equal(isNodeVisible(cannonNode, state), true);
});

test("sail mode switching (full / furled / none) strictly gates Stage 7 sails", () => {
  const state = createInitialState();
  const fullSail = { partId: "SAIL-M1", stage: 7, sailMode: "full" };
  const furledSail = { partId: "SAIL-M1", stage: 7, sailMode: "furled" };

  state.stage = 7;
  state.sailMode = "full";
  assert.equal(isNodeVisible(fullSail, state), true);
  assert.equal(isNodeVisible(furledSail, state), false);

  state.sailMode = "furled";
  assert.equal(isNodeVisible(fullSail, state), false);
  assert.equal(isNodeVisible(furledSail, state), true);

  state.sailMode = "none";
  assert.equal(isNodeVisible(fullSail, state), false);
  assert.equal(isNodeVisible(furledSail, state), false);

  // Below Stage 7, sails never render regardless of sailMode
  state.stage = 6;
  state.sailMode = "full";
  assert.equal(isNodeVisible(fullSail, state), false);
});

test("cutaway lift-off and explode vector transforms compose cleanly", () => {
  const cutawayPart = catalog.parts.find((p) => p.partId === "DK-CUTAWAY-MAIN");
  assert.ok(cutawayPart);

  const closed = computeNodeTransformOffset(cutawayPart, { isCutaway: true }, { explode: 0, cutawayOpen: false });
  assert.deepEqual(closed.offset, [0, 0, 0]);
  assert.equal(closed.rotX, 0);

  const lifted = computeNodeTransformOffset(cutawayPart, { isCutaway: true }, { explode: 0, cutawayOpen: true });
  assert.ok(lifted.offset[1] > 0.07);
  assert.ok(lifted.rotX < 0);

  const exploded = computeNodeTransformOffset(cutawayPart, { isCutaway: true }, { explode: 1.5, cutawayOpen: false });
  assert.deepEqual(exploded.offset, cutawayPart.explodeVector);
});

test("3-axis clipping plane constants clamp strictly to ship bounds", () => {
  assert.equal(computeClipPlaneConstant("x", -1), SHIP_BOUNDS_M.xMin);
  assert.equal(computeClipPlaneConstant("x", 2), SHIP_BOUNDS_M.xMax);
  assert.equal(computeClipPlaneConstant("y", 0), SHIP_BOUNDS_M.yMin);
  assert.equal(computeClipPlaneConstant("y", 1), SHIP_BOUNDS_M.yMax);
  assert.equal(Math.abs(computeClipPlaneConstant("z", 0.5)), 0);
  assert.throws(() => computeClipPlaneConstant("w", 0.5));
  assert.equal(clampStage(-3), 0);
  assert.equal(clampStage(12), 7);
});

test("part search, stage filter, and primary/related mesh node resolution", () => {
  const bh08 = filterCatalogParts(catalog.parts, "BH-08", "all");
  assert.equal(bh08.length, 1);
  assert.equal(bh08[0].laserSheet, "SHEET-5MM-02");

  const spanker = filterCatalogParts(catalog.parts, "SAIL-SPANKER", 7);
  assert.equal(spanker.length, 1);
  assert.equal(spanker[0].bomId, "BOM-S3-SAILCLOTH");

  const sheetRig = filterCatalogParts(catalog.parts, "SHEET-RIG-01", "all");
  assert.equal(sheetRig.length, 28);

  const mockNodes = [
    { name: "S1_BH-08", userData: { partId: "BH-08", stage: 1, maxStage: 1 } },
    { name: "Skel_BH-08", userData: { partId: "BH-08", stage: 2 } },
    { name: "SPR-MASTS", userData: { partId: "SPR-MAST-MAIN-LO", stage: 5, relatedPartIds: ["SPR-YARD-M1"] } },
  ];
  const idx = indexNodesByPartId(mockNodes);
  assert.equal(resolvePartToMeshNodes("BH-08", idx, 1)[0].name, "S1_BH-08");
  assert.equal(resolvePartToMeshNodes("BH-08", idx, 7)[0].name, "Skel_BH-08");
  assert.equal(resolvePartToMeshNodes("SPR-YARD-M1", idx, 7)[0].name, "SPR-MASTS");
});

test("every search placeholder example ID and domain alias GUN-U3 return non-empty results", () => {
  const placeholderIds = [
    ...(I18N.zh.searchPlaceholder.match(/[A-Z][A-Z0-9-]+/g) || []),
    ...(I18N.en.searchPlaceholder.match(/[A-Z][A-Z0-9-]+/g) || []),
    "GUN-U3",
  ];
  const uniqueIds = [...new Set(placeholderIds)].filter((tok) => tok.length >= 3);
  assert.ok(uniqueIds.includes("BH-08"));
  assert.ok(uniqueIds.includes("K-01A"));
  assert.ok(uniqueIds.includes("ORD-BARREL-U03P"));
  assert.ok(uniqueIds.includes("SAIL-SPANKER"));
  assert.ok(uniqueIds.includes("GUN-U3"));

  for (const token of uniqueIds) {
    const hits = filterCatalogParts(catalog.parts, token, "all");
    assert.ok(hits.length > 0, `Expected search token "${token}" to return >= 1 part, got 0`);
  }
});

test("Sprint 5 Captain station switching, Upgrade Pack A toggle & STL/PE part search", () => {
  const state = createInitialState();
  const captainNode = { partId: "FIG-CAPTAIN-JACKDAW", stage: 4, isUpgradePackA: true, isCaptain: true };
  const boatNode = { partId: "BOAT-JOLLY-01", stage: 4, isUpgradePackA: true };
  const s5Figurehead = { partId: "SCULPT-FIGUREHEAD", stage: 2, isUpgradePackA: true };
  const s2Figurehead = { partId: "FIT-FIGUREHEAD", stage: 2, replacedByUpgradePackA: true };

  // Default: Upgrade Pack A ON, Captain at helm -> S5 figurehead replaces S2 placeholder
  assert.equal(state.upgradePackA, true);
  assert.equal(state.captainStation, "helm");
  assert.equal(isNodeVisible(captainNode, state), true);
  assert.equal(isNodeVisible(boatNode, state), true);
  assert.equal(isNodeVisible(s5Figurehead, state), true);
  assert.equal(isNodeVisible(s2Figurehead, state), false);

  // Switch Captain to bowsprit, maintop, and hidden
  state.captainStation = "bowsprit";
  assert.equal(isNodeVisible(captainNode, state), true);
  state.captainStation = "maintop";
  state.stage = 4;
  assert.equal(isNodeVisible(captainNode, state), false); // Maintop requires Stage 5 mast
  state.stage = 5;
  assert.equal(isNodeVisible(captainNode, state), true);
  state.captainStation = "hidden";
  assert.equal(isNodeVisible(captainNode, state), false);
  assert.equal(isNodeVisible(boatNode, state), true);

  // Toggle Upgrade Pack A OFF -> hides all Sprint 5 meshes and restores Sprint 2 figurehead
  state.stage = 7;
  state.captainStation = "helm";
  state.upgradePackA = false;
  assert.equal(isNodeVisible(captainNode, state), false);
  assert.equal(isNodeVisible(boatNode, state), false);
  assert.equal(isNodeVisible(s5Figurehead, state), false);
  assert.equal(isNodeVisible(s2Figurehead, state), true);

  // Verify searching Sprint 5 flagship Part IDs
  const capHits = filterCatalogParts(catalog.parts, "FIG-CAPTAIN-JACKDAW", "all");
  assert.equal(capHits.length, 1);
  assert.ok(capHits[0].stlRef.endsWith("FIG-CAPTAIN-JACKDAW_1to50_36mm.stl"));

  const boatHits = filterCatalogParts(catalog.parts, "BOAT-JOLLY-01", "all");
  assert.equal(boatHits.length, 7);
  assert.ok(boatHits.some((p) => p.partId === "BOAT-JOLLY-01" && p.stlRef.endsWith("BOAT-JOLLY-01_1to50_110mm.stl")));

  const peHits = filterCatalogParts(catalog.parts, "PE-BRASS-01", "all");
  assert.ok(peHits.length >= 6);
  assert.ok(peHits.some((p) => p.partId === "PE-BRASS-01" && p.peRef.endsWith("PE-BRASS-01.svg")));
});

test("Sprint 6 paint schemes resolve all 15 canonical slots without flat #000000 black & preserve tan hemp contrast", () => {
  const schemeIds = ["obsidian_weathered", "admiralty_natural", "storm_battleworn"];
  const slots = catalog.canonicalMaterialSlots;
  assert.equal(slots.length, 15);
  assert.ok(slots.includes("running_rigging"));
  assert.equal(catalog.defaultPaintScheme, "obsidian_weathered");

  for (const sid of schemeIds) {
    assert.ok(catalog.paintSchemes[sid], `Missing scheme ${sid}`);
    for (const slot of slots) {
      const mat = resolvePaintSchemeMaterial(catalog, sid, slot);
      assert.ok(mat, `Failed to resolve ${sid}.${slot}`);
      assert.match(mat.baseColorHex, /^#[0-9a-fA-F]{6}$/);
      assert.notEqual(mat.baseColorHex.toLowerCase(), "#000000");
      assert.ok(mat.roughness >= 0.05 && mat.roughness <= 0.98);
      assert.ok(mat.metalness >= 0.0 && mat.metalness <= 1.0);
    }
    const stand = resolvePaintSchemeMaterial(catalog, sid, "rigging");
    const run = resolvePaintSchemeMaterial(catalog, sid, "running_rigging");
    assert.notEqual(stand.baseColorHex.toLowerCase(), run.baseColorHex.toLowerCase());
  }

  const obsHull = resolvePaintSchemeMaterial(catalog, "obsidian_weathered", "hull_outer");
  const admHull = resolvePaintSchemeMaterial(catalog, "admiralty_natural", "hull_outer");
  const stmHull = resolvePaintSchemeMaterial(catalog, "storm_battleworn", "hull_outer");
  assert.equal(obsHull.baseColorHex.toLowerCase(), "#1e1c1b");
  assert.notEqual(admHull.baseColorHex.toLowerCase(), obsHull.baseColorHex.toLowerCase());
  assert.ok(stmHull.roughness < obsHull.roughness, "Storm wet tar hull must be glossier than Obsidian");
  assert.equal(resolvePaintSchemeMaterial(catalog, "obsidian_weathered", "nonexistent_slot"), null);
});

test("Sprint 6 4-zone 5V LED catalog contract and deterministic flicker waveform bounds", () => {
  const led = catalog.ledLightingSystem;
  assert.ok(led && led.summary);
  assert.equal(led.supplyVoltageV, 5.0);
  assert.equal(led.zones.length, 4);
  assert.equal(led.summary.totalLedCount, 10);
  assert.ok(led.summary.totalSystemCurrentMa <= 180.0);
  assert.ok(Math.abs(led.summary.totalSystemCurrentMa - 135.45) < 0.1);

  const zones = ["LED-ZONE-01", "LED-ZONE-02", "LED-ZONE-03", "LED-ZONE-04"];
  const fl = led.modes.flicker;
  for (const zid of zones) {
    assert.equal(evaluateLedZoneFactor(1.25, zid, "off", led), 0.0);
    assert.equal(evaluateLedZoneFactor(1.25, zid, "steady", led), 1.0);
    const v1 = evaluateLedZoneFactor(2.345, zid, "flicker", led);
    const v2 = evaluateLedZoneFactor(2.345, zid, "flicker", led);
    assert.equal(v1, v2, "Flicker function must be strictly deterministic");
    for (let k = 0; k < 50; k += 1) {
      const f = evaluateLedZoneFactor(k * 0.11, zid, "flicker", led);
      assert.ok(f >= fl.minFactor && f <= fl.maxFactor, `Flicker ${zid} out of bounds: ${f}`);
    }
  }
  // Zones should be phase-shifted so candles flicker organically out of lockstep
  const f1 = evaluateLedZoneFactor(0.42, "LED-ZONE-01", "flicker", led);
  const f2 = evaluateLedZoneFactor(0.42, "LED-ZONE-02", "flicker", led);
  assert.notEqual(f1, f2);
});

test("Sprint 7 catalog contract & Ocean mode auto-hides plinth and building jig", () => {
  const s7 = catalog.sprint7LivingAnimations;
  assert.ok(s7, "Missing sprint7LivingAnimations in ship_catalog.json");
  assert.equal(s7.waterlineYThreeM, 0.095);
  assert.equal(s7.starboardGuns.length, 14);
  assert.equal(s7.helmRudderLinkage.gearRatio, 15.0);
  assert.deepEqual(s7.rudderPivotThreeM, [-0.38, 0.066, 0.0]);
  assert.ok(Math.abs(s7.helmAxlePivotThreeM[0] - -0.1756) < 1e-4);

  const ensignPart = catalog.parts.find((p) => p.partId === "FLAG-BLACK-ENSIGN");
  assert.ok(ensignPart);
  assert.equal(ensignPart.bomId, "BOM-S3-SAILCLOTH");
  assert.equal(ensignPart.isUpgradePackC, true);

  const state = createInitialState();
  const cradleNode = { partId: "FIT-CRADLE", stage: 2, isDisplayPlinth: true };
  const jigNode = { partId: "JIG-BASE-A", stage: 0, maxStage: 1, isJig: true };
  const ensignNode = { partId: "FLAG-BLACK-ENSIGN", stage: 7, isUpgradePackC: true };

  assert.equal(state.stageMode, "plinth");
  assert.equal(isNodeVisible(cradleNode, state), true);
  assert.equal(isNodeVisible(ensignNode, state), true);

  state.stageMode = "ocean";
  state.cradleOverride = true;
  state.jigOverride = true;
  assert.equal(isNodeVisible(cradleNode, state), false, "Ocean mode must hide walnut plinth");
  assert.equal(isNodeVisible(jigNode, state), false, "Ocean mode must hide building jig");
  assert.equal(isNodeVisible(ensignNode, state), true, "Ensign stays visible in Ocean mode");
});

test("Sprint 7 animationMath: Gerstner waves, bounded buoyancy, helm-rudder ratio & wind envelope", () => {
  const s7 = catalog.sprint7LivingAnimations;
  const oceanCfg = s7.stageEnvironmentModes.modes.ocean;
  const windCfg = s7.windSimulation;

  // Gerstner wave & unit normal
  const w0 = evaluateGerstnerWave(0.15, -0.05, 1.8, oceanCfg.gerstnerWaves, 1.0);
  assert.ok(Number.isFinite(w0.heightM));
  const nLen = Math.hypot(...w0.normal);
  assert.ok(Math.abs(nLen - 1.0) < 1e-5, `Expected unit normal, got length ${nLen}`);
  assert.ok(w0.normal[1] > 0.8, "Ocean normal must point generally upward");

  // Buoyancy strictly respects SSOT bounds across high wind & 100 time samples
  for (let i = 0; i < 100; i += 1) {
    const pose = evaluateShipBuoyancyPose(i * 0.23, oceanCfg, 28.0, windCfg);
    assert.ok(Math.abs(pose.pitchRad * RAD_TO_DEG) <= 2.2 + 1e-6);
    assert.ok(Math.abs(pose.rollRad * RAD_TO_DEG) <= 3.2 + 1e-6);
    assert.ok(Math.abs(pose.heaveM * 1000.0) <= 6.5 + 1e-6);
  }

  // Exact helm-to-rudder linkage: 15.0 ratio, +/-30 deg rudder -> +/-450 deg wheel (2.5 turns)
  const mid = evaluateHelmRudderLinkage(0, s7.helmRudderLinkage);
  assert.equal(mid.rudderDeg, 0);
  assert.equal(mid.wheelDeg, 0);
  const fullStbd = evaluateHelmRudderLinkage(30, s7.helmRudderLinkage);
  assert.equal(fullStbd.rudderDeg, 30);
  assert.equal(fullStbd.wheelDeg, 450);
  const clamped = evaluateHelmRudderLinkage(-60, s7.helmRudderLinkage);
  assert.equal(clamped.rudderDeg, -30);
  assert.equal(clamped.wheelDeg, -450);

  // Wind envelope: exact 0.0 displacement at 0 knots & hoist pin = 0.0
  assert.equal(evaluateWindEnvelope(0, windCfg), 0.0);
  assert.equal(evaluateSailClothDisplacementM(0.5, 0.6, 2.5, 0.0, windCfg), 0.0);
  assert.equal(evaluateEnsignFlutterM(0.8, 0.5, 2.5, 0.0, windCfg), 0.0);
  assert.equal(evaluateEnsignFlutterM(0.0, 0.5, 2.5, 20.0, windCfg), 0.0);
  assert.ok(Math.abs(evaluateSailClothDisplacementM(0.5, 0.6, 1.2, 18.0, windCfg)) > 0.0);
});

test("Sprint 7 animationMath: broadside recoil exact 0 rest, sail ease, stage drop & captain pin anchor", () => {
  const s7 = catalog.sprint7LivingAnimations;
  const salute = s7.broadsideSalute;
  const drop = s7.stageDropAssembly;
  const cap = s7.captainLivingMotion;

  // Cannon recoil: 0 at t<=0, exact 10.5mm collision-free peak, exact 0.000mm at rest
  assert.equal(evaluateCannonRecoilM(0.0, salute), 0.0);
  assert.ok(Math.abs(evaluateCannonRecoilM(salute.recoilOutSec, salute) - 0.0105) < 1e-6);
  assert.equal(evaluateCannonRecoilM(salute.recoilOutSec + salute.recoilReturnSec, salute), 0.0);
  assert.equal(evaluateCannonRecoilM(5.0, salute), 0.0);

  // Ripple schedule across 14 starboard guns & hull roll decay to exact 0
  const states = evaluateBroadsideGunStates(0.5, s7.starboardGuns, salute);
  assert.equal(states.length, 14);
  assert.ok(states[0].fired && !states[13].fired, "Ripple must stagger fore-to-aft at 95ms");
  assert.ok(Math.abs(evaluateBroadsideHullRollRad(0.4, salute)) > 0.0);
  assert.equal(evaluateBroadsideHullRollRad(3.5, salute), 0.0);

  // Smoke puff kinematics
  const puffMid = evaluateSmokePuffState(0.6, 14.0, salute);
  assert.equal(puffMid.active, true);
  assert.ok(puffMid.dy > 0 && puffMid.dx < 0 && puffMid.dz > 0 && puffMid.opacity > 0);
  assert.equal(evaluateSmokePuffState(3.5, 14.0, salute).active, false);

  // Sail transition cubic ease-in-out
  assert.equal(cubicEaseInOut(0), 0);
  assert.equal(cubicEaseInOut(0.5), 0.5);
  assert.equal(cubicEaseInOut(1), 1);

  // 8-stage drop-in cascade: starts at +75mm, settles to exact 0.000mm
  assert.ok(Math.abs(evaluateStageDropOffsetM(0.0, 0.0, drop) - 0.075) < 1e-6);
  assert.equal(evaluateStageDropOffsetM(drop.durationSec, 0.0, drop), 0.0);
  assert.equal(evaluateStageDropOffsetM(2.0, 0.24, drop), 0.0);

  // Captain living motion: strictly zero boot lift & exact 0.000000mm excursion at SSOT right-boot pin across all 3 stations
  const pinMm = cap.pinLocalOffsetMm;
  const pinLocalThree = [pinMm[0] * 0.001, pinMm[2] * 0.001, -pinMm[1] * 0.001];
  for (const baseYawDeg of [-25, 14, 0]) {
    const baseYaw = (baseYawDeg * Math.PI) / 180;
    const restPin = rotateVecYXZ(pinLocalThree, 0, baseYaw, 0);
    for (const rud of [-30, 0, 28]) {
      const cm = evaluateCaptainLivingMotion(1.75, 22.0, rud, cap);
      assert.equal(cm.bootLiftM, 0.0);
      assert.ok(Math.abs(cm.pitchRad * RAD_TO_DEG) <= cap.swayPitchMaxDeg + 1e-6);
      assert.ok(Math.abs(cm.rollRad * RAD_TO_DEG) <= cap.swayRollMaxDeg + 1e-6);
      const off = computeCaptainPinAnchoredOffset(pinLocalThree, baseYaw, cm.pitchRad, cm.rollRad, cm.yawOffsetRad);
      const liveRot = rotateVecYXZ(pinLocalThree, cm.rollRad, baseYaw + cm.yawOffsetRad, cm.pitchRad);
      const actualPin = [off[0] + liveRot[0], off[1] + liveRot[1], off[2] + liveRot[2]];
      const errM = Math.hypot(actualPin[0] - restPin[0], actualPin[1] - restPin[1], actualPin[2] - restPin[2]);
      assert.ok(errM < 1e-9, `Captain boot pin drifted by ${errM * 1000} mm`);
    }
  }
});

test("ship_bootstrap.json stays compact (<= 18 KiB raw) while preserving all first-frame essentials", () => {
  const bootPath = path.resolve(__dirname, "../public/data/ship_bootstrap.json");
  const raw = fs.readFileSync(bootPath);
  assert.ok(raw.byteLength > 0 && raw.byteLength <= 18 * 1024, `ship_bootstrap.json raw ${raw.byteLength} B exceeds 18 KiB`);
  const boot = JSON.parse(raw.toString("utf-8"));

  assert.equal(boot.stages.length, 8);
  assert.equal(Object.keys(boot.cameraPresets).length, 7);
  assert.equal(Object.keys(boot.paintSchemes).length, 3);
  assert.equal(boot.canonicalMaterialSlots.length, 15);
  assert.equal(boot.ledLightingSystem.zones.length, 4);
  assert.equal(boot.sprint7LivingAnimations.starboardGuns.length, 14);
  assert.equal(boot.summary.partsCount, catalog.parts.length);
  assert.equal(boot.summary.bomCount, catalog.bom.length);
  assert.equal(boot.parts, undefined, "Bootstrap JSON must exclude heavy 1,020-part catalog array");
  assert.equal(boot.bom, undefined, "Bootstrap JSON must exclude 46-row BOM array");

  // Every canonical slot in every scheme resolves identically from bootstrap & full catalog
  for (const sid of ["obsidian_weathered", "admiralty_natural", "storm_battleworn"]) {
    for (const slot of boot.canonicalMaterialSlots) {
      assert.deepEqual(
        resolvePaintSchemeMaterial(boot, sid, slot),
        resolvePaintSchemeMaterial(catalog, sid, slot),
        `Bootstrap paint mismatch for ${sid}.${slot}`
      );
    }
  }
});
