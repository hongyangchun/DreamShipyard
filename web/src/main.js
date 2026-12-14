import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import { ShipSceneController } from "./scene/shipScene.js";
import { createInitialState } from "./state/workbenchState.js";
import { HudController } from "./ui/hudController.js";

function getAssetDescriptors() {
  const injected = typeof window !== "undefined" ? window.__DREAMSHIPYARD_ASSETS__ : null;
  return {
    bootstrap: injected?.bootstrap || { url: "/data/ship_bootstrap.json", rawBytes: 0, wireBytes: 0 },
    catalog: injected?.catalog || { url: "/data/ship_catalog.json", rawBytes: 0, wireBytes: 0 },
    glb: injected?.glb || { url: "/models/obsidian_pearl.glb", rawBytes: 0, wireBytes: 0 },
  };
}

async function fetchArrayBufferWithProgress(url, assetMeta, onProgress) {
  const resp = await fetch(url, { credentials: "same-origin" });
  if (!resp.ok) throw new Error(`Failed to fetch ${url} (${resp.status})`);

  const headerLen = Number(resp.headers.get("content-length") || 0);
  const expectedRaw = assetMeta?.rawBytes || headerLen || 0;
  const expectedWire = assetMeta?.wireBytes || headerLen || expectedRaw;

  if (!resp.body || typeof resp.body.getReader !== "function") {
    const buf = await resp.arrayBuffer();
    onProgress?.(1, expectedWire || buf.byteLength, expectedWire || buf.byteLength);
    return buf;
  }

  const reader = resp.body.getReader();
  const chunks = [];
  let loadedRaw = 0;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    if (value && value.byteLength > 0) {
      chunks.push(value);
      loadedRaw += value.byteLength;
      const frac = expectedRaw > 0 ? Math.min(0.99, loadedRaw / expectedRaw) : 0.5;
      const estWireLoaded = expectedWire > 0 ? Math.min(expectedWire, Math.round(frac * expectedWire)) : loadedRaw;
      onProgress?.(frac, estWireLoaded, expectedWire);
    }
  }

  const combined = new Uint8Array(loadedRaw);
  let offset = 0;
  for (const chunk of chunks) {
    combined.set(chunk, offset);
    offset += chunk.byteLength;
  }
  onProgress?.(1, expectedWire || loadedRaw, expectedWire || loadedRaw);
  return combined.buffer;
}

function scheduleIdle(task) {
  if (typeof window !== "undefined" && typeof window.requestIdleCallback === "function") {
    window.requestIdleCallback(task, { timeout: 600 });
  } else {
    window.setTimeout(task, 80);
  }
}

async function bootstrap() {
  const tBoot0 = performance.now();
  const canvas = document.getElementById("ship-canvas");
  const overlay = document.getElementById("loading-overlay");
  const barFill = document.getElementById("loading-bar-fill");
  const statusText = document.getElementById("loading-status-text");

  const setProgress = (pct, label) => {
    const clamped = Math.max(4, Math.min(100, Math.round(pct)));
    if (barFill) barFill.style.width = `${clamped}%`;
    if (statusText) statusText.textContent = label || `${clamped}%`;
  };

  try {
    const assets = getAssetDescriptors();

    // Start WASM init + bootstrap JSON + compressed GLB fetch in parallel at T=0 (zero waterfall!)
    const wasmReadyPromise = MeshoptDecoder.ready;
    const bootstrapPromise = fetch(assets.bootstrap.url, { credentials: "same-origin" }).then((resp) => {
      if (!resp.ok) throw new Error(`Failed to fetch ship_bootstrap.json (${resp.status})`);
      return resp.json();
    });

    const tGlbFetch0 = performance.now();
    const glbBufferPromise = fetchArrayBufferWithProgress(assets.glb.url, assets.glb, (frac, loadedWire, totalWire) => {
      const pct = 8 + frac * 84;
      if (totalWire > 0) {
        const loadedKb = Math.round(loadedWire / 1024);
        const totalKb = Math.max(1, Math.round(totalWire / 1024));
        setProgress(pct, `加载 3D 船体 · ${loadedKb} / ${totalKb} KB (${Math.round(frac * 100)}%)`);
      } else {
        setProgress(pct, `加载 3D 船体 · ${Math.round(frac * 100)}%`);
      }
    });

    // Build Three.js scene & PMREM while GLB is still streaming in parallel
    const bootCatalog = await bootstrapPromise;
    const bootstrapMs = Math.round(performance.now() - tBoot0);

    const state = createInitialState();
    if (typeof window !== "undefined" && window.matchMedia && window.matchMedia("(max-width: 900px)").matches) {
      state.leftPanelCollapsed = true;
      state.rightPanelCollapsed = true;
    }
    let hud = null;
    let activeCatalog = bootCatalog;
    let fullCatalogPromise = null;

    const sceneCtrl = new ShipSceneController(canvas, bootCatalog, {
      onPartPicked: (partId) => hud && hud.selectPart(partId, false),
      onPartHovered: (partId, ev) => hud && hud.updateHoverTooltip(partId, ev),
      onMetrics: (fps, meshes, tris) => hud && hud.updateMetrics(fps, meshes, tris),
    });

    const ensureFullCatalog = () => {
      if (fullCatalogPromise) return fullCatalogPromise;
      fullCatalogPromise = fetch(assets.catalog.url, { credentials: "same-origin" })
        .then((resp) => {
          if (!resp.ok) throw new Error(`Failed to fetch ship_catalog.json (${resp.status})`);
          return resp.json();
        })
        .then((fullCat) => {
          activeCatalog = fullCat;
          sceneCtrl.setFullCatalog(fullCat);
          hud?.setFullCatalog(fullCat);
          if (window.__DREAMSHIPYARD__) {
            window.__DREAMSHIPYARD__.catalogMeta = fullCat.meta;
            window.__DREAMSHIPYARD__.fullCatalogLoaded = true;
          }
          return fullCat;
        })
        .catch((err) => {
          fullCatalogPromise = null;
          console.error("Failed to lazy-load full ship_catalog.json:", err);
          return null;
        });
      return fullCatalogPromise;
    };

    const [glbBuffer] = await Promise.all([glbBufferPromise, wasmReadyPromise]);
    const glbFetchMs = Math.round(performance.now() - tGlbFetch0);

    setProgress(95, "解码 3D 网格…");
    const tParse0 = performance.now();
    const loadStats = await sceneCtrl.loadModelFromBuffer(glbBuffer);
    const glbParseMs = Math.round(performance.now() - tParse0);

    hud = new HudController(bootCatalog, state, sceneCtrl, { ensureFullCatalog });
    hud.applyAndSync(true);
    sceneCtrl.setCameraPreset("hero", true);
    sceneCtrl.start();

    const firstFrameMs = Math.round(performance.now() - tBoot0);
    setProgress(100, "就绪 · 100%");
    if (overlay) overlay.classList.add("hidden");

    // Lazy-load full 1,020-part catalog + 46 BOM rows right after Frame 1 paints!
    scheduleIdle(() => {
      ensureFullCatalog();
    });

    const params = new URLSearchParams(window.location.search);
    if (params.get("watch") === "promo") {
      hud.openPromoTheater(true);
    }

    // Expose clean deterministic API for live browser E2E inspection & verification
    window.__DREAMSHIPYARD__ = {
      ready: true,
      fullCatalogLoaded: false,
      perfTiming: { bootstrapMs, glbFetchMs, glbParseMs, firstFrameMs },
      loadStats,
      state,
      catalogMeta: activeCatalog.meta,
      ensureFullCatalog,
      setStage: (s, autoCam = false) => {
        hud.stopPlayback();
        hud.setStage(s, autoCam, true);
        sceneCtrl.renderNow();
      },
      setSailMode: (mode) => {
        state.sailMode = mode;
        hud.applyAndSync(true);
        sceneCtrl.renderNow();
      },
      setPaintScheme: (schemeId) => {
        state.paintScheme = schemeId;
        hud.applyAndSync(true);
        sceneCtrl.renderNow();
      },
      setLedMode: (mode) => {
        state.ledMode = mode;
        hud.applyAndSync(true);
        sceneCtrl.renderNow();
      },
      setCaptainStation: (station) => {
        state.captainStation = station;
        if (station !== "hidden") state.upgradePackA = true;
        hud.applyAndSync(true);
        sceneCtrl.renderNow();
      },
      setUpgradePackA: (enabled) => {
        state.upgradePackA = Boolean(enabled);
        hud.applyAndSync(true);
        sceneCtrl.renderNow();
      },
      setCutaway: (open) => {
        state.cutawayOpen = Boolean(open);
        hud.applyAndSync(true);
        sceneCtrl.renderNow();
      },
      setExplode: (val) => {
        ensureFullCatalog();
        state.explode = Number(val);
        hud.applyAndSync(true);
        sceneCtrl.renderNow();
      },
      setClip: (axis, enabled, val) => {
        state.clip[`${axis}Enabled`] = Boolean(enabled);
        if (val !== undefined) state.clip[`${axis}Value`] = Number(val);
        hud.applyAndSync(true);
        sceneCtrl.renderNow();
      },
      setCameraPreset: (id) => {
        state.activeCamera = id;
        sceneCtrl.setCameraPreset(id, true);
        hud.syncAllUi();
        sceneCtrl.renderNow();
      },
      selectPart: async (partId, focus = true) => {
        if (partId && !hud.fullCatalogLoaded) {
          await ensureFullCatalog();
        }
        hud.selectPart(partId, focus, true);
        sceneCtrl.renderNow();
      },
      setBackdrop: (theme) => {
        state.backdrop = theme;
        hud.applyAndSync(true);
        sceneCtrl.renderNow();
      },
      setStageMode: (mode) => {
        state.stageMode = mode === "ocean" ? "ocean" : "plinth";
        hud.applyAndSync(true);
        sceneCtrl.renderNow();
      },
      setWindKnots: (knots) => {
        state.windKnots = Number(knots);
        hud.applyAndSync(true);
        sceneCtrl.renderNow();
      },
      setWindPaused: (paused) => {
        state.windPaused = Boolean(paused);
        hud.applyAndSync(true);
        sceneCtrl.renderNow();
      },
      setHelmRudderDeg: (deg) => {
        state.helmRudderDeg = Number(deg);
        hud.applyAndSync(true);
        sceneCtrl.renderNow();
      },
      fireBroadside: () => {
        hud.fireBroadside();
        sceneCtrl.renderNow();
      },
      setCameraCustom: (pos, target, fov = 38) => {
        sceneCtrl.setCameraCustom(pos, target, fov);
        sceneCtrl.renderNow();
      },
      setPanelsCollapsed: (left, right) => {
        state.leftPanelCollapsed = Boolean(left);
        state.rightPanelCollapsed = Boolean(right);
        hud.syncAllUi();
      },
      setStageAnimated: (s) => {
        hud.stopPlayback();
        hud.setStage(s, false, false);
      },
      getAnimationDiagnostics: () => {
        sceneCtrl.scene.updateMatrixWorld(true);
        const cap = sceneCtrl.captainRoot;
        const pinMm = activeCatalog.sprint7LivingAnimations?.captainLivingMotion?.pinLocalOffsetMm || [-0.8, -1.75, 0.0];
        let capPinWorld = null;
        if (cap) {
          const p = cap.localToWorld(
            cap.position.clone().set(pinMm[0] * 0.001, pinMm[2] * 0.001, -pinMm[1] * 0.001)
          );
          capPinWorld = [p.x, p.y, p.z];
        }
        return {
          shipPivotRot: [sceneCtrl.shipPivot.rotation.x, sceneCtrl.shipPivot.rotation.y, sceneCtrl.shipPivot.rotation.z],
          shipPivotPos: [sceneCtrl.shipPivot.position.x, sceneCtrl.shipPivot.position.y, sceneCtrl.shipPivot.position.z],
          captainPinWorld: capPinWorld,
          isPlaying: state.isPlaying,
        };
      },
      setLang: (lang) => {
        state.lang = lang;
        hud.syncAllUi();
      },
      openPromoTheater: (attemptPlay = false) => hud.openPromoTheater(attemptPlay),
      closePromoTheater: () => hud.closePromoTheater(),
      isPromoOpen: () => hud.isPromoOpen(),
      isRenderPaused: () => Boolean(sceneCtrl.paused),
    };
  } catch (err) {
    console.error("DreamShipyard initialization failed:", err);
    if (statusText) statusText.textContent = `Error: ${err.message}`;
  }
}

bootstrap();
