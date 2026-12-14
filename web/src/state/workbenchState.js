/**
 * Pure-JS Workbench State, Visibility, Explode, Clipping & Search Logic.
 * Zero DOM/WebGL dependencies so all rules run directly under `node --test`.
 */

export const SHIP_BOUNDS_M = {
  xMin: -0.46,
  xMax: 0.62,
  yMin: -0.06,
  yMax: 0.86,
  zMin: -0.14,
  zMax: 0.14,
};

export function createInitialState() {
  return {
    lang: "zh",
    backdrop: "museum", // "museum" | "workbench"
    stage: 7,
    isPlaying: false,
    sailMode: "full", // "full" | "furled" | "none"
    paintScheme: "obsidian_weathered", // "obsidian_weathered" | "admiralty_natural" | "storm_battleworn"
    ledMode: "flicker", // "flicker" | "steady" | "off"
    stageMode: "plinth", // "plinth" | "ocean"
    windKnots: 12.0, // 0..28 knots
    windPaused: false,
    helmRudderDeg: 0.0, // -30..+30 degrees
    captainStation: "helm", // "helm" | "bowsprit" | "maintop" | "hidden"
    upgradePackA: true,
    cutawayOpen: false,
    jigOverride: null, // null = auto (on for stage 0..1), true/false = explicit
    cradleOverride: null, // null = auto (on for stage 2..7), true/false = explicit
    explode: 0.0, // 0..1
    clip: {
      xEnabled: false,
      xValue: 0.52, // normalized 0..1
      yEnabled: false,
      yValue: 0.55,
      zEnabled: false,
      zValue: 0.5, // 0.5 = centerline half-hull longitudinal section!
    },
    activeCamera: "hero",
    selectedPartId: null,
    hoveredPartId: null,
    leftPanelCollapsed: false,
    rightPanelCollapsed: false,
    drawerTab: "parts", // "parts" | "bom"
    searchQuery: "",
    stageFilter: "all",
  };
}

export function clamp(val, min, max) {
  return Math.max(min, Math.min(max, val));
}

export function clampStage(stage) {
  const n = Math.round(Number(stage));
  if (!Number.isFinite(n)) return 7;
  return clamp(n, 0, 7);
}

export function isJigVisibleForState(state) {
  if (state.stageMode === "ocean") return false;
  if (typeof state.jigOverride === "boolean") return state.jigOverride;
  return state.stage <= 1;
}

export function isCradleVisibleForState(state) {
  if (state.stageMode === "ocean") return false;
  if (typeof state.cradleOverride === "boolean") return state.cradleOverride;
  return state.stage >= 2;
}

/**
 * Determine whether a GLB mesh node with glTF `extras` should be visible
 * under the current timeline stage, sail mode, jig & cradle settings.
 */
export function isNodeVisible(extras, state) {
  if (!extras || typeof extras !== "object") return true;
  const stage = clampStage(state.stage);
  const packOn = state.upgradePackA !== false;

  if (extras.replacedByUpgradePackA && packOn) {
    return false;
  }
  if (extras.isCaptain) {
    if (!packOn || state.captainStation === "hidden") return false;
    const reqStage = state.captainStation === "maintop" ? 5 : (Number.isFinite(Number(extras.stage)) ? Number(extras.stage) : 4);
    return stage >= reqStage;
  }
  if (extras.isUpgradePackA && !packOn) {
    return false;
  }

  if (extras.isJig) {
    return isJigVisibleForState(state);
  }
  if (extras.isDisplayPlinth) {
    return isCradleVisibleForState(state);
  }

  const minStage = Number.isFinite(Number(extras.stage)) ? Number(extras.stage) : 0;
  if (stage < minStage) return false;

  if (extras.maxStage !== undefined && extras.maxStage !== null) {
    const maxStage = Number(extras.maxStage);
    if (Number.isFinite(maxStage) && stage > maxStage) return false;
  }

  if (extras.sailMode) {
    if (state.sailMode === "none") return false;
    return extras.sailMode === state.sailMode;
  }
  return true;
}

/**
 * Compute target Three.js Y-up local offset [dx, dy, dz] & X rotation (radians)
 * combining Exploded Assembly slider (0..1) and Cutaway Panel lift-off state.
 */
export function computeNodeTransformOffset(catalogPart, extras, state) {
  const factor = clamp(Number(state.explode) || 0, 0, 1);
  const vec = catalogPart && Array.isArray(catalogPart.explodeVector) ? catalogPart.explodeVector : [0, 0, 0];
  let dx = vec[0] * factor || 0;
  let dy = vec[1] * factor || 0;
  let dz = vec[2] * factor || 0;
  let rotX = 0;

  if (extras && extras.isCutaway && state.cutawayOpen) {
    // Lift cutaway cleanly upward & slightly port so BH-07..10 birch ribs, oak beams & lower cannons shine
    dy += 0.082;
    dz -= 0.022;
    rotX = -0.105;
  }
  return { offset: [dx, dy, dz], rotX };
}

/**
 * Convert normalized [0..1] clipping slider into Three.js plane constant.
 * Three.js Plane equation: normal.dot(point) + constant >= 0 is KEPT.
 * - X clip (normal = -1, 0, 0): keeps x <= cutX -> constant = cutX
 * - Y clip (normal = 0, -1, 0): keeps y <= cutY -> constant = cutY
 * - Z clip (normal = 0, 0, -1): keeps z <= cutZ -> constant = cutZ (cuts starboard +Z side to reveal port interior!)
 */
export function computeClipPlaneConstant(axis, normalizedValue) {
  const t = clamp(Number(normalizedValue), 0, 1);
  if (axis === "x") {
    return Math.round((SHIP_BOUNDS_M.xMin + t * (SHIP_BOUNDS_M.xMax - SHIP_BOUNDS_M.xMin)) * 1e6) / 1e6;
  }
  if (axis === "y") {
    return Math.round((SHIP_BOUNDS_M.yMin + t * (SHIP_BOUNDS_M.yMax - SHIP_BOUNDS_M.yMin)) * 1e6) / 1e6;
  }
  if (axis === "z") {
    return Math.round((SHIP_BOUNDS_M.zMin + t * (SHIP_BOUNDS_M.zMax - SHIP_BOUNDS_M.zMin)) * 1e6) / 1e6;
  }
  throw new Error(`Unsupported clip axis: ${axis}`);
}

/**
 * Filter the 965-part catalog by search text and optional stage filter ("all" or 0..7).
 */
export function filterCatalogParts(parts, query = "", stageFilter = "all") {
  const q = String(query || "").trim().toLowerCase();
  const hasStage = stageFilter !== "all" && stageFilter !== null && stageFilter !== undefined && stageFilter !== "";
  const targetStage = hasStage ? Number(stageFilter) : -1;

  return parts.filter((p) => {
    if (hasStage && p.stage !== targetStage) return false;
    if (!q) return true;
    return (
      p.partId.toLowerCase().includes(q) ||
      p.nameZh.toLowerCase().includes(q) ||
      p.nameEn.toLowerCase().includes(q) ||
      (p.laserSheet && p.laserSheet.toLowerCase().includes(q)) ||
      p.bomId.toLowerCase().includes(q) ||
      p.materialZh.toLowerCase().includes(q) ||
      p.materialEn.toLowerCase().includes(q) ||
      (p.stlRef && p.stlRef.toLowerCase().includes(q)) ||
      (p.peRef && p.peRef.toLowerCase().includes(q)) ||
      (p.craftTipZh && p.craftTipZh.toLowerCase().includes(q)) ||
      (p.craftTipEn && p.craftTipEn.toLowerCase().includes(q))
    );
  });
}

/**
 * Build fast Map from any canonical partId -> array of matching GLB node keys/objects,
 * indexing both primary `extras.partId` and `extras.relatedPartIds`.
 */
export function indexNodesByPartId(nodes) {
  const map = new Map();
  const push = (pid, node) => {
    if (!pid) return;
    let list = map.get(pid);
    if (!list) {
      list = [];
      map.set(pid, list);
    }
    if (!list.includes(node)) list.push(node);
  };
  for (const node of nodes) {
    const extras = node.userData || node.extras || {};
    push(extras.partId, node);
    if (Array.isArray(extras.relatedPartIds)) {
      for (const rel of extras.relatedPartIds) push(rel, node);
    }
  }
  return map;
}

export function resolvePartToMeshNodes(partId, nodeIndex, stage = 7, sailMode = "full", upgradePackA = true, captainStation = "helm") {
  const candidates = nodeIndex.get(partId) || [];
  if (candidates.length <= 1) return candidates;
  // Prefer nodes visible in the active stage / sailMode / Upgrade Pack A state
  const probeState = { stage, sailMode, upgradePackA, captainStation, jigOverride: null, cradleOverride: null };
  const visible = candidates.filter((n) => isNodeVisible(n.userData || n.extras || {}, probeState));
  return visible.length > 0 ? visible : candidates;
}

export function summarizeBomCost(bomRows) {
  const total = bomRows.reduce((acc, row) => acc + Number(row.estSubtotalCny || 0), 0);
  return Math.round(total * 100) / 100;
}

/**
 * Resolve PBR overrides for a canonical `materialSlot` under the selected Sprint 6 paint scheme.
 * Returns null if the scheme or slot is missing (caller keeps baked GLB defaults).
 */
export function resolvePaintSchemeMaterial(catalog, schemeId, materialSlot) {
  if (!catalog || !catalog.paintSchemes || !materialSlot) return null;
  const fallbackId = catalog.defaultPaintScheme || "obsidian_weathered";
  const scheme = catalog.paintSchemes[schemeId] || catalog.paintSchemes[fallbackId];
  if (!scheme || !scheme.materialSlots) return null;
  const slot = scheme.materialSlots[materialSlot];
  if (!slot) return null;
  return {
    schemeId: scheme.id,
    slotName: materialSlot,
    baseColorHex: slot.baseColorHex,
    roughness: clamp(Number(slot.roughness ?? 0.5), 0.05, 0.98),
    metalness: clamp(Number(slot.metalness ?? 0.0), 0.0, 1.0),
    envMapIntensity: clamp(Number(slot.envMapIntensity ?? 1.0), 0.2, 2.5),
    emissiveScale: Number(scheme.emissiveScale ?? 1.0),
  };
}

/**
 * Deterministic multi-frequency harmonic candlelight flicker factor matching Python SSOT solver.
 * Returns `0.0` in `off` mode, `1.0` in `steady` mode, and smoothly bounded `[minFactor, maxFactor]` in `flicker`.
 */
export function evaluateLedZoneFactor(timeSec, zoneId, ledMode, ledSystem) {
  if (ledMode === "off") return 0.0;
  const modes = (ledSystem && ledSystem.modes) || {};
  if (ledMode === "steady") {
    return Number((modes.steady && modes.steady.factor) ?? 1.0);
  }
  const fl = modes.flicker || {
    baseIntensity: 0.88,
    amplitude: 0.16,
    minFactor: 0.62,
    maxFactor: 1.14,
    harmonicsHz: [1.73, 3.91, 7.13, 12.4],
    weights: [0.42, 0.28, 0.18, 0.12],
    zonePhaseOffsetsRad: {
      "LED-ZONE-01": 0.0,
      "LED-ZONE-02": 1.35,
      "LED-ZONE-03": 2.72,
      "LED-ZONE-04": 4.18,
    },
  };
  const base = Number(fl.baseIntensity ?? 0.88);
  const amp = Number(fl.amplitude ?? 0.16);
  const lo = Number(fl.minFactor ?? 0.62);
  const hi = Number(fl.maxFactor ?? 1.14);
  const harmonics = Array.isArray(fl.harmonicsHz) ? fl.harmonicsHz : [1.73, 3.91, 7.13, 12.4];
  const weights = Array.isArray(fl.weights) ? fl.weights : [0.42, 0.28, 0.18, 0.12];
  const phase = Number((fl.zonePhaseOffsetsRad && fl.zonePhaseOffsetsRad[zoneId]) ?? 0.0);

  let wave = 0.0;
  for (let i = 0; i < harmonics.length; i += 1) {
    const freq = Number(harmonics[i]);
    const weight = Number(weights[i] ?? 0);
    wave += weight * Math.sin(2.0 * Math.PI * freq * Number(timeSec) + phase + i * 1.17);
  }
  return clamp(base + amp * wave, lo, hi);
}
