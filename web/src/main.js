import { ShipSceneController } from "./scene/shipScene.js";
import { createInitialState } from "./state/workbenchState.js";
import { HudController } from "./ui/hudController.js";

async function bootstrap() {
  const canvas = document.getElementById("ship-canvas");
  const overlay = document.getElementById("loading-overlay");
  const barFill = document.getElementById("loading-bar-fill");
  const statusText = document.getElementById("loading-status-text");

  const setProgress = (pct, note) => {
    const clamped = Math.max(4, Math.min(100, Math.round(pct)));
    if (barFill) barFill.style.width = `${clamped}%`;
    if (statusText) statusText.textContent = note ? `${clamped}% · ${note}` : `${clamped}%`;
  };

  try {
    setProgress(12, "Catalog");
    const catResp = await fetch("./data/ship_catalog.json");
    if (!catResp.ok) throw new Error(`Failed to fetch ship_catalog.json (${catResp.status})`);
    const catalog = await catResp.json();

    const state = createInitialState();
    if (typeof window !== "undefined" && window.matchMedia && window.matchMedia("(max-width: 900px)").matches) {
      state.leftPanelCollapsed = true;
      state.rightPanelCollapsed = true;
    }
    let hud = null;

    const sceneCtrl = new ShipSceneController(canvas, catalog, {
      onPartPicked: (partId) => hud && hud.selectPart(partId, false),
      onPartHovered: (partId, ev) => hud && hud.updateHoverTooltip(partId, ev),
      onMetrics: (fps, meshes, tris) => hud && hud.updateMetrics(fps, meshes, tris),
    });

    setProgress(24, "GLB 3D Mesh");
    const loadStats = await sceneCtrl.loadModel("./models/obsidian_pearl.glb", (frac) => {
      setProgress(24 + frac * 72, "GLB 3D Mesh");
    });

    hud = new HudController(catalog, state, sceneCtrl);
    hud.applyAndSync(true);
    sceneCtrl.setCameraPreset("hero", true);
    sceneCtrl.start();

    setProgress(100, "Ready");
    if (overlay) overlay.classList.add("hidden");

    const params = new URLSearchParams(window.location.search);
    if (params.get("watch") === "promo") {
      hud.openPromoTheater(true);
    }

    // Expose clean deterministic API for live browser E2E inspection & verification
    window.__DREAMSHIPYARD__ = {
      ready: true,
      loadStats,
      state,
      catalogMeta: catalog.meta,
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
      selectPart: (partId, focus = true) => {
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
        const pinMm = catalog.sprint7LivingAnimations?.captainLivingMotion?.pinLocalOffsetMm || [-0.8, -1.75, 0.0];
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
