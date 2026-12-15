import {
  clampStage,
  computeClipPlaneConstant,
  filterCatalogParts,
  isCradleVisibleForState,
  isJigVisibleForState,
  summarizeBomCost,
} from "../state/workbenchState.js";
import { t } from "./i18n.js";

function syncSliderVars(input) {
  if (!input) return;
  input.style.setProperty("--attr-min", input.min || "0");
  input.style.setProperty("--attr-max", input.max || "100");
  input.style.setProperty("--control-value", input.value);
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

export class HudController {
  constructor(catalog, state, sceneCtrl, options = {}) {
    this.catalog = catalog;
    this.state = state;
    this.sceneCtrl = sceneCtrl;
    this._ensureFullCatalog = typeof options.ensureFullCatalog === "function" ? options.ensureFullCatalog : null;
    this.fullCatalogLoaded = Array.isArray(catalog.parts) && catalog.parts.length > 0 && Array.isArray(catalog.bom);
    this.partsById = new Map((catalog.parts || []).map((p) => [p.partId, p]));
    this.playTimer = null;
    this._lastBomLang = null;
    this._lastPartsRenderKey = null;
    this._lastInspectorKey = null;

    this._cacheDom();
    this._buildCameraButtons();
    this._buildStageTicks();
    this._renderBomDrawer();
    this._bindEvents();
    this.syncAllUi();
  }

  setFullCatalog(fullCatalog) {
    if (!fullCatalog || this.fullCatalogLoaded) return;
    this.catalog = fullCatalog;
    this.partsById = new Map((fullCatalog.parts || []).map((p) => [p.partId, p]));
    this.fullCatalogLoaded = true;
    this._lastBomLang = null;
    this._lastPartsRenderKey = null;
    this._lastInspectorKey = null;
    this._renderInspectorCard();
    this._renderPartsList();
    this._renderBomDrawer();
  }

  _requestFullCatalog() {
    if (this.fullCatalogLoaded || !this._ensureFullCatalog) return null;
    return this._ensureFullCatalog().then((full) => {
      if (full) this.setFullCatalog(full);
      return full;
    });
  }

  _cacheDom() {
    const q = (id) => document.getElementById(id);
    this.dom = {
      leftPanel: q("left-panel"),
      rightPanel: q("right-panel"),
      btnToggleLeft: q("btn-toggle-left"),
      btnToggleRight: q("btn-toggle-right"),
      cameraStrip: q("camera-presets"),
      btnWatchPromo: q("btn-watch-promo"),
      promoDialog: q("promo-theater-dialog"),
      btnClosePromo: q("btn-close-promo"),
      promoVideo: q("promo-video"),
      btnBackdrop: q("btn-backdrop"),
      btnLang: q("btn-lang"),
      btnResetView: q("btn-reset-view"),
      fpsReadout: q("fps-readout"),
      meshReadout: q("mesh-readout"),
      triReadout: q("tri-readout"),
      hoverPill: q("hover-pill"),
      stageModeBtns: Array.from(document.querySelectorAll("[data-stage-mode]")),
      btnWindPause: q("btn-wind-pause"),
      sliderWind: q("slider-wind"),
      outWind: q("out-wind"),
      sliderHelm: q("slider-helm"),
      outHelm: q("out-helm"),
      btnBroadside: q("btn-broadside"),
      paintSchemeBtns: Array.from(document.querySelectorAll("[data-paint-scheme]")),
      ledModeBtns: Array.from(document.querySelectorAll("[data-led-mode]")),
      sailBtns: Array.from(document.querySelectorAll("[data-sail]")),
      captainStationBtns: Array.from(document.querySelectorAll("[data-captain-station]")),
      chkUpgradePackA: q("chk-upgrade-pack-a"),
      btnCutaway: q("btn-cutaway"),
      chkJig: q("chk-jig"),
      chkCradle: q("chk-cradle"),
      sliderExplode: q("slider-explode"),
      outExplode: q("out-explode"),
      chkClipX: q("chk-clip-x"),
      sliderClipX: q("slider-clip-x"),
      outClipX: q("out-clip-x"),
      chkClipY: q("chk-clip-y"),
      sliderClipY: q("slider-clip-y"),
      outClipY: q("out-clip-y"),
      chkClipZ: q("chk-clip-z"),
      sliderClipZ: q("slider-clip-z"),
      outClipZ: q("out-clip-z"),
      btnClipReset: q("btn-clip-reset"),
      inspectorCard: q("inspector-card"),
      tabBtns: Array.from(document.querySelectorAll('[role="tab"]')),
      panelParts: q("panel-parts"),
      panelBom: q("panel-bom"),
      partsSearch: q("parts-search"),
      partsStageFilter: q("parts-stage-filter"),
      partsCountBar: q("parts-count-bar"),
      partsList: q("parts-list"),
      bomBanner: q("bom-summary-banner"),
      bomList: q("bom-list"),
      btnPlayStages: q("btn-play-stages"),
      playIcon: q("play-icon"),
      playLabel: q("play-label"),
      stageTitle: q("stage-title"),
      stageDesc: q("stage-desc"),
      stagePartBadge: q("stage-part-badge"),
      sliderStage: q("slider-stage"),
      stageTicks: q("stage-ticks"),
    };
  }

  _buildCameraButtons() {
    this.dom.cameraStrip.textContent = "";
    this.camButtons = {};
    for (const preset of Object.values(this.catalog.cameraPresets)) {
      const btn = el("button", "cam-btn", `${preset.key} ${preset.labelZh}`);
      btn.type = "button";
      btn.dataset.cam = preset.id;
      btn.addEventListener("click", () => {
        this.state.activeCamera = preset.id;
        this.sceneCtrl.setCameraPreset(preset.id);
        this._syncCameraButtons();
      });
      this.dom.cameraStrip.appendChild(btn);
      this.camButtons[preset.id] = btn;
    }
  }

  _buildStageTicks() {
    this.dom.stageTicks.textContent = "";
    this.tickButtons = [];
    for (const st of this.catalog.stages) {
      const btn = el("button", "tick-btn", `S${st.stage}`);
      btn.type = "button";
      btn.title = st.titleZh;
      btn.addEventListener("click", () => {
        this.stopPlayback();
        this.setStage(st.stage, false);
      });
      this.dom.stageTicks.appendChild(btn);
      this.tickButtons.push(btn);
    }
  }

  _bindEvents() {
    const isNarrowViewport = () =>
      typeof window !== "undefined" && window.matchMedia && window.matchMedia("(max-width: 900px)").matches;

    this.dom.btnToggleLeft.addEventListener("click", () => {
      this.state.leftPanelCollapsed = !this.state.leftPanelCollapsed;
      if (!this.state.leftPanelCollapsed && isNarrowViewport()) {
        this.state.rightPanelCollapsed = true;
      }
      this.syncAllUi();
    });
    this.dom.btnToggleRight.addEventListener("click", () => {
      this.state.rightPanelCollapsed = !this.state.rightPanelCollapsed;
      if (!this.state.rightPanelCollapsed && isNarrowViewport()) {
        this.state.leftPanelCollapsed = true;
      }
      this.syncAllUi();
    });
    if (this.dom.btnWatchPromo) {
      this.dom.btnWatchPromo.addEventListener("click", () => this.openPromoTheater(true));
    }
    if (this.dom.btnClosePromo) {
      this.dom.btnClosePromo.addEventListener("click", () => this.closePromoTheater());
    }
    if (this.dom.promoDialog) {
      this.dom.promoDialog.addEventListener("close", () => this._onPromoDialogClosed());
      // Safari fallback for <dialog closedby="any"> light-dismiss
      if (typeof HTMLDialogElement !== "undefined" && !("closedBy" in HTMLDialogElement.prototype)) {
        const isOutside = (ev) => {
          const r = this.dom.promoDialog.getBoundingClientRect();
          return ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom;
        };
        let pressedOutside = false;
        this.dom.promoDialog.addEventListener("pointerdown", (ev) => {
          pressedOutside = isOutside(ev);
        });
        this.dom.promoDialog.addEventListener("pointerup", (ev) => {
          if (pressedOutside && isOutside(ev)) this.closePromoTheater();
          pressedOutside = false;
        });
      }
    }
    this.dom.btnBackdrop.addEventListener("click", () => {
      this.state.backdrop = this.state.backdrop === "museum" ? "workbench" : "museum";
      this.applyAndSync();
    });
    this.dom.btnLang.addEventListener("click", () => {
      this.state.lang = this.state.lang === "zh" ? "en" : "zh";
      this.syncAllUi();
    });
    this.dom.btnResetView.addEventListener("click", () => this.resetWorkbenchView());

    for (const btn of this.dom.stageModeBtns) {
      btn.addEventListener("click", () => {
        this.state.stageMode = btn.dataset.stageMode;
        if (this.state.stageMode === "ocean" && this.state.stage < 2) {
          this.state.stage = 7;
        }
        this.applyAndSync();
      });
    }
    if (this.dom.btnWindPause) {
      this.dom.btnWindPause.addEventListener("click", () => {
        this.state.windPaused = !this.state.windPaused;
        this.applyAndSync();
      });
    }
    if (this.dom.sliderWind) {
      this.dom.sliderWind.addEventListener("input", () => {
        this.state.windKnots = Number(this.dom.sliderWind.value);
        if (this.state.windKnots > 0 && this.state.windPaused) {
          this.state.windPaused = false;
        }
        this.applyAndSync();
      });
    }
    if (this.dom.sliderHelm) {
      this.dom.sliderHelm.addEventListener("input", () => {
        this.state.helmRudderDeg = Number(this.dom.sliderHelm.value);
        this.applyAndSync();
      });
    }
    if (this.dom.btnBroadside) {
      this.dom.btnBroadside.addEventListener("click", () => this.fireBroadside());
    }

    for (const btn of this.dom.paintSchemeBtns) {
      btn.addEventListener("click", () => {
        this.state.paintScheme = btn.dataset.paintScheme;
        this.applyAndSync();
      });
    }
    for (const btn of this.dom.ledModeBtns) {
      btn.addEventListener("click", () => {
        this.state.ledMode = btn.dataset.ledMode;
        this.applyAndSync();
      });
    }

    for (const btn of this.dom.sailBtns) {
      btn.addEventListener("click", () => {
        this.state.sailMode = btn.dataset.sail;
        this.applyAndSync();
      });
    }

    for (const btn of this.dom.captainStationBtns) {
      btn.addEventListener("click", () => {
        const st = btn.dataset.captainStation;
        this.state.captainStation = st;
        if (st !== "hidden") {
          this.state.upgradePackA = true;
          const reqStage = st === "maintop" ? 5 : 4;
          if (this.state.stage < reqStage) {
            this.state.stage = reqStage;
            this.state.jigOverride = null;
            this.state.cradleOverride = null;
          }
        }
        this.applyAndSync();
      });
    }
    if (this.dom.chkUpgradePackA) {
      this.dom.chkUpgradePackA.addEventListener("change", () => {
        this.state.upgradePackA = this.dom.chkUpgradePackA.checked;
        this.applyAndSync();
      });
    }

    this.dom.btnCutaway.addEventListener("click", () => this.toggleCutaway());

    this.dom.chkJig.addEventListener("change", () => {
      this.state.jigOverride = this.dom.chkJig.checked;
      this.applyAndSync();
    });
    this.dom.chkCradle.addEventListener("change", () => {
      this.state.cradleOverride = this.dom.chkCradle.checked;
      this.applyAndSync();
    });

    this.dom.sliderExplode.addEventListener("input", () => {
      this._requestFullCatalog();
      this.state.explode = Number(this.dom.sliderExplode.value) / 100;
      this.applyAndSync();
    });

    const bindClip = (axis, chk, slider) => {
      chk.addEventListener("change", () => {
        this.state.clip[`${axis}Enabled`] = chk.checked;
        this.applyAndSync();
      });
      slider.addEventListener("input", () => {
        this.state.clip[`${axis}Value`] = Number(slider.value) / 100;
        if (!this.state.clip[`${axis}Enabled`]) {
          this.state.clip[`${axis}Enabled`] = true;
        }
        this.applyAndSync();
      });
    };
    bindClip("x", this.dom.chkClipX, this.dom.sliderClipX);
    bindClip("y", this.dom.chkClipY, this.dom.sliderClipY);
    bindClip("z", this.dom.chkClipZ, this.dom.sliderClipZ);

    this.dom.btnClipReset.addEventListener("click", () => {
      this.state.clip.xEnabled = false;
      this.state.clip.yEnabled = false;
      this.state.clip.zEnabled = false;
      this.applyAndSync();
    });

    this.dom.sliderStage.addEventListener("input", () => {
      this.stopPlayback();
      this.setStage(Number(this.dom.sliderStage.value), false);
    });

    this.dom.btnPlayStages.addEventListener("click", () => {
      if (this.state.isPlaying) {
        this.stopPlayback();
      } else {
        this.startPlayback();
      }
    });

    // Accessible tablist with click & arrow-key switching
    this.dom.tabBtns.forEach((btn, idx) => {
      btn.addEventListener("click", () => {
        this._requestFullCatalog();
        this.state.drawerTab = btn.dataset.tab;
        this._syncTabs();
      });
      btn.addEventListener("keydown", (ev) => {
        if (ev.key === "ArrowRight" || ev.key === "ArrowLeft") {
          ev.preventDefault();
          this._requestFullCatalog();
          const next = this.dom.tabBtns[(idx + (ev.key === "ArrowRight" ? 1 : -1) + this.dom.tabBtns.length) % this.dom.tabBtns.length];
          this.state.drawerTab = next.dataset.tab;
          this._syncTabs();
          next.focus();
        }
      });
    });

    this.dom.partsSearch.addEventListener("focus", () => {
      this._requestFullCatalog();
    });
    this.dom.partsSearch.addEventListener("input", () => {
      this._requestFullCatalog();
      this.state.searchQuery = this.dom.partsSearch.value;
      this._renderPartsList();
    });
    this.dom.partsStageFilter.addEventListener("change", () => {
      this._requestFullCatalog();
      this.state.stageFilter = this.dom.partsStageFilter.value;
      this._renderPartsList();
    });

    // Global keyboard shortcuts (ignored while typing inside inputs or watching promo film)
    window.addEventListener("keydown", (ev) => {
      if (this.isPromoOpen()) return;
      const tag = ev.target && ev.target.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      const presets = Object.values(this.catalog.cameraPresets);
      const hitPreset = presets.find((p) => p.key === ev.key);
      if (hitPreset) {
        this.state.activeCamera = hitPreset.id;
        this.sceneCtrl.setCameraPreset(hitPreset.id);
        this._syncCameraButtons();
        return;
      }
      const lower = ev.key.toLowerCase();
      if (lower === "r") {
        this.resetWorkbenchView();
      } else if (lower === "c") {
        this.toggleCutaway();
      } else if (lower === "f") {
        const order = ["full", "furled", "none"];
        this.state.sailMode = order[(order.indexOf(this.state.sailMode) + 1) % order.length];
        this.applyAndSync();
      } else if (lower === "p") {
        const order = ["obsidian_weathered", "admiralty_natural", "storm_battleworn"];
        this.state.paintScheme = order[(order.indexOf(this.state.paintScheme) + 1) % order.length];
        this.applyAndSync();
      } else if (lower === "l") {
        const order = ["flicker", "steady", "off"];
        this.state.ledMode = order[(order.indexOf(this.state.ledMode) + 1) % order.length];
        this.applyAndSync();
      } else if (lower === "b") {
        this.fireBroadside();
      } else if (ev.key === " ") {
        ev.preventDefault();
        if (this.state.isPlaying) this.stopPlayback();
        else this.startPlayback();
      }
    });
  }

  isPromoOpen() {
    return Boolean(this.dom.promoDialog && this.dom.promoDialog.open);
  }

  openPromoTheater(attemptPlay = false) {
    const dialog = this.dom.promoDialog;
    if (!dialog) return;
    this.stopPlayback();
    this.sceneCtrl.pause?.();

    const url = new URL(window.location.href);
    if (url.searchParams.get("watch") !== "promo") {
      url.searchParams.set("watch", "promo");
      window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
    }

    if (!dialog.open) {
      dialog.showModal();
    }
    const video = this.dom.promoVideo;
    if (video) {
      if (!video.getAttribute("poster") && video.dataset.poster) {
        video.poster = video.dataset.poster;
      }
      if (!video.getAttribute("src") && video.dataset.src) {
        video.src = video.dataset.src;
      }
      if (video.readyState === 0) video.load();
      if (attemptPlay) {
        video.play().catch(() => {});
      }
    }
  }

  closePromoTheater() {
    const dialog = this.dom.promoDialog;
    if (dialog && dialog.open) {
      dialog.close();
    }
  }

  _onPromoDialogClosed() {
    const video = this.dom.promoVideo;
    if (video && !video.paused) {
      video.pause();
    }
    const url = new URL(window.location.href);
    if (url.searchParams.get("watch") === "promo") {
      url.searchParams.delete("watch");
      const search = url.searchParams.toString();
      const nextUrl = `${url.pathname}${search ? `?${search}` : ""}${url.hash}`;
      window.history.replaceState(null, "", nextUrl);
    }
    this.sceneCtrl.resume?.();
  }

  fireBroadside() {
    if (this.state.stage < 4) {
      this.state.stage = 7;
      this.state.jigOverride = null;
      this.state.cradleOverride = null;
      this.applyAndSync(true);
    }
    this.sceneCtrl.triggerBroadsideSalute();
  }

  toggleCutaway() {
    this.state.cutawayOpen = !this.state.cutawayOpen;
    if (this.state.cutawayOpen && this.state.stage < 3) {
      this.state.stage = 3;
      this.state.jigOverride = null;
      this.state.cradleOverride = null;
    }
    this.applyAndSync();
  }

  setStage(stageNum, autoCamera = false, instant = false) {
    this.state.stage = clampStage(stageNum);
    this.state.jigOverride = null;
    this.state.cradleOverride = null;
    this.applyAndSync(instant);
    if (autoCamera) {
      const st = this.catalog.stages[this.state.stage];
      if (st && st.cameraPreset) {
        this.state.activeCamera = st.cameraPreset;
        this.sceneCtrl.setCameraPreset(st.cameraPreset, instant);
        this._syncCameraButtons();
      }
    }
  }

  startPlayback() {
    this.state.isPlaying = true;
    if (this.state.stage >= 7) {
      this.setStage(0, true);
    }
    this.syncAllUi();
    this.playTimer = window.setInterval(() => {
      if (this.state.stage >= 7) {
        this.stopPlayback();
        return;
      }
      this.setStage(this.state.stage + 1, false);
    }, 2400);
  }

  stopPlayback() {
    if (this.playTimer) {
      window.clearInterval(this.playTimer);
      this.playTimer = null;
    }
    this.state.isPlaying = false;
    this.syncAllUi();
  }

  resetWorkbenchView() {
    this.stopPlayback();
    this.state.explode = 0;
    this.state.cutawayOpen = false;
    this.state.helmRudderDeg = 0;
    this.state.clip.xEnabled = false;
    this.state.clip.yEnabled = false;
    this.state.clip.zEnabled = false;
    this.state.activeCamera = "hero";
    this.sceneCtrl.setCameraPreset("hero");
    this.applyAndSync();
  }

  selectPart(partId, shouldFocus = false, instant = false) {
    if (!partId) {
      this.state.selectedPartId = null;
      this.applyAndSync(instant);
      return;
    }
    const part = this.partsById.get(partId);
    if (!part) {
      if (!this.fullCatalogLoaded && this._ensureFullCatalog) {
        this.state.selectedPartId = partId;
        this.state.rightPanelCollapsed = false;
        this.applyAndSync(instant);
        if (shouldFocus) {
          this.sceneCtrl.focusPart(partId, this.state, instant);
        }
        return this._requestFullCatalog().then(() => {
          if (this.state.selectedPartId === partId) {
            this.selectPart(partId, shouldFocus, instant);
          }
        });
      }
      this.state.selectedPartId = null;
      this.applyAndSync(instant);
      return;
    }
    this.state.selectedPartId = partId;
    if (part.isUpgradePackA) {
      this.state.upgradePackA = true;
      if (part.partId === "FIG-CAPTAIN-JACKDAW" && this.state.captainStation === "hidden") {
        this.state.captainStation = "helm";
      }
    }
    if (this.state.stage < part.stage) {
      this.state.stage = part.stage;
      this.state.jigOverride = null;
      this.state.cradleOverride = null;
    }
    this.state.rightPanelCollapsed = false;
    this.applyAndSync(instant);
    if (shouldFocus) {
      this.sceneCtrl.focusPart(partId, this.state, instant);
    }
  }

  updateHoverTooltip(partId, ev) {
    if (!partId || !ev) {
      this.dom.hoverPill.hidden = true;
      return;
    }
    const part = this.partsById.get(partId);
    if (!part) {
      if (!this.fullCatalogLoaded) {
        this.dom.hoverPill.textContent = partId;
        this.dom.hoverPill.style.left = `${Math.min(window.innerWidth - 260, ev.clientX + 14)}px`;
        this.dom.hoverPill.style.top = `${Math.max(66, ev.clientY - 30)}px`;
        this.dom.hoverPill.hidden = false;
        return;
      }
      this.dom.hoverPill.hidden = true;
      return;
    }
    const label = this.state.lang === "zh" ? part.nameZh : part.nameEn;
    this.dom.hoverPill.textContent = `${part.partId} · ${label}`;
    this.dom.hoverPill.style.left = `${Math.min(window.innerWidth - 260, ev.clientX + 14)}px`;
    this.dom.hoverPill.style.top = `${Math.max(66, ev.clientY - 30)}px`;
    this.dom.hoverPill.hidden = false;
  }

  updateMetrics(fps, visibleMeshes, visibleTris) {
    this.dom.fpsReadout.textContent = `${fps} FPS`;
    this.dom.meshReadout.textContent = `${visibleMeshes} ${t(this.state.lang, "metricsMeshes")}`;
    this.dom.triReadout.textContent = `${(visibleTris / 1000).toFixed(1)}k ${t(this.state.lang, "metricsTris")}`;
  }

  applyAndSync(instant = false) {
    this.sceneCtrl.applyState(this.state, instant);
    this.syncAllUi();
  }

  syncAllUi() {
    const lang = this.state.lang;
    document.documentElement.lang = lang === "zh" ? "zh-CN" : "en";
    document.documentElement.dataset.theme = this.state.backdrop;

    // Translate static i18n nodes
    for (const node of document.querySelectorAll("[data-i18n]")) {
      const key = node.dataset.i18n;
      if (key === "backdropMuseum") {
        node.textContent = t(lang, this.state.backdrop === "museum" ? "backdropMuseum" : "backdropWorkbench");
      } else if (key === "cutawayToggle") {
        node.textContent = t(lang, this.state.cutawayOpen ? "cutawayClose" : "cutawayToggle");
      } else if (key === "timelinePlay") {
        node.textContent = t(lang, this.state.isPlaying ? "timelinePause" : "timelinePlay");
      } else if (key === "windPause") {
        node.textContent = t(lang, this.state.windPaused ? "windPlay" : "windPause");
      } else {
        node.textContent = t(lang, key);
      }
    }
    this.dom.partsSearch.placeholder = t(lang, "searchPlaceholder");

    // Collapse states
    this.dom.leftPanel.classList.toggle("collapsed", this.state.leftPanelCollapsed);
    this.dom.rightPanel.classList.toggle("collapsed", this.state.rightPanelCollapsed);
    this.dom.btnToggleLeft.setAttribute("aria-expanded", String(!this.state.leftPanelCollapsed));
    this.dom.btnToggleLeft.setAttribute("aria-label", t(lang, this.state.leftPanelCollapsed ? "expandLeft" : "collapseLeft"));
    this.dom.btnToggleRight.setAttribute("aria-expanded", String(!this.state.rightPanelCollapsed));
    this.dom.btnToggleRight.setAttribute("aria-label", t(lang, this.state.rightPanelCollapsed ? "expandRight" : "collapseRight"));
    if (this.dom.btnClosePromo) {
      this.dom.btnClosePromo.setAttribute("aria-label", t(lang, "promoCloseLabel"));
    }

    // Stage mode, Wind, Helm, Paint scheme, LED mode, Sail mode, Captain station & Upgrade Pack A
    for (const btn of this.dom.stageModeBtns) {
      btn.classList.toggle("active", btn.dataset.stageMode === this.state.stageMode);
    }
    if (this.dom.btnWindPause) {
      this.dom.btnWindPause.setAttribute("aria-pressed", String(Boolean(this.state.windPaused)));
    }
    if (this.dom.sliderWind) {
      const kt = Math.round(Number(this.state.windKnots ?? 12));
      this.dom.sliderWind.value = String(kt);
      this.dom.sliderWind.setAttribute("aria-valuetext", `${kt} kt`);
      this.dom.outWind.textContent = `${kt} kt`;
      syncSliderVars(this.dom.sliderWind);
    }
    if (this.dom.sliderHelm) {
      const deg = Math.round(Number(this.state.helmRudderDeg ?? 0));
      this.dom.sliderHelm.value = String(deg);
      this.dom.sliderHelm.setAttribute("aria-valuetext", `${deg > 0 ? "+" : ""}${deg}°`);
      this.dom.outHelm.textContent = `${deg > 0 ? "+" : ""}${deg}°`;
      syncSliderVars(this.dom.sliderHelm);
    }
    for (const btn of this.dom.paintSchemeBtns) {
      btn.classList.toggle("active", btn.dataset.paintScheme === this.state.paintScheme);
    }
    for (const btn of this.dom.ledModeBtns) {
      btn.classList.toggle("active", btn.dataset.ledMode === this.state.ledMode);
    }
    for (const btn of this.dom.sailBtns) {
      btn.classList.toggle("active", btn.dataset.sail === this.state.sailMode);
    }
    for (const btn of this.dom.captainStationBtns) {
      btn.classList.toggle("active", btn.dataset.captainStation === this.state.captainStation);
    }
    if (this.dom.chkUpgradePackA) {
      this.dom.chkUpgradePackA.checked = this.state.upgradePackA !== false;
    }

    // Cutaway, jig, cradle, explode
    this.dom.btnCutaway.setAttribute("aria-pressed", String(this.state.cutawayOpen));
    this.dom.chkJig.checked = isJigVisibleForState(this.state);
    this.dom.chkCradle.checked = isCradleVisibleForState(this.state);

    const expPct = Math.round(this.state.explode * 100);
    this.dom.sliderExplode.value = String(expPct);
    this.dom.sliderExplode.setAttribute("aria-valuetext", `${expPct}%`);
    this.dom.outExplode.textContent = `${expPct}%`;
    syncSliderVars(this.dom.sliderExplode);

    // Clipping sliders
    const syncClipUi = (axis, chk, slider, out) => {
      chk.checked = this.state.clip[`${axis}Enabled`];
      const pct = Math.round(this.state.clip[`${axis}Value`] * 100);
      slider.value = String(pct);
      const mm = Math.round(computeClipPlaneConstant(axis, this.state.clip[`${axis}Value`]) * 1000);
      out.textContent = `${mm >= 0 ? "+" : ""}${mm} mm`;
      syncSliderVars(slider);
    };
    syncClipUi("x", this.dom.chkClipX, this.dom.sliderClipX, this.dom.outClipX);
    syncClipUi("y", this.dom.chkClipY, this.dom.sliderClipY, this.dom.outClipY);
    syncClipUi("z", this.dom.chkClipZ, this.dom.sliderClipZ, this.dom.outClipZ);

    // Timeline stage
    const st = this.catalog.stages[this.state.stage];
    this.dom.sliderStage.value = String(this.state.stage);
    this.dom.sliderStage.setAttribute("aria-valuetext", lang === "zh" ? st.titleZh : st.titleEn);
    syncSliderVars(this.dom.sliderStage);
    this.dom.stageTitle.textContent = lang === "zh" ? st.titleZh : st.titleEn;
    this.dom.stageDesc.textContent = lang === "zh" ? st.descriptionZh : st.descriptionEn;
    this.dom.stagePartBadge.textContent = `${t(lang, "stageParts")}: ${st.partCount}`;
    this.dom.btnPlayStages.setAttribute("aria-pressed", String(this.state.isPlaying));
    this.dom.playIcon.textContent = this.state.isPlaying ? "⏸" : "▶";
    this.tickButtons.forEach((b, i) => {
      b.classList.toggle("active", i === this.state.stage);
      b.title = lang === "zh" ? this.catalog.stages[i].titleZh : this.catalog.stages[i].titleEn;
    });

    this._syncCameraButtons();
    this._syncTabs();
    this._renderInspectorCard();
    this._renderPartsList();
    this._renderBomDrawer();
  }

  _syncCameraButtons() {
    const lang = this.state.lang;
    for (const preset of Object.values(this.catalog.cameraPresets)) {
      const btn = this.camButtons[preset.id];
      if (!btn) continue;
      btn.textContent = `${preset.key} ${lang === "zh" ? preset.labelZh : preset.labelEn}`;
      btn.classList.toggle("active", this.state.activeCamera === preset.id);
    }
  }

  _syncTabs() {
    const active = this.state.drawerTab;
    for (const btn of this.dom.tabBtns) {
      btn.setAttribute("aria-selected", String(btn.dataset.tab === active));
    }
    this.dom.panelParts.hidden = active !== "parts";
    this.dom.panelBom.hidden = active !== "bom";
  }

  _renderInspectorCard() {
    const lang = this.state.lang;
    const inspKey = `${lang}|${this.fullCatalogLoaded ? "1" : "0"}|${this.state.selectedPartId || ""}`;
    if (this._lastInspectorKey === inspKey) return;
    this._lastInspectorKey = inspKey;

    const card = this.dom.inspectorCard;
    card.textContent = "";

    if (this.state.selectedPartId && !this.fullCatalogLoaded) {
      const top = el("div", "insp-top");
      top.appendChild(el("span", "insp-id", this.state.selectedPartId));
      card.appendChild(top);
      card.appendChild(el("p", "inspector-empty", t(lang, "catalogLoading")));
      return;
    }

    const part = this.state.selectedPartId ? this.partsById.get(this.state.selectedPartId) : null;
    if (!part) {
      card.appendChild(el("p", "inspector-empty", t(lang, "noPartSelected")));
      return;
    }

    const top = el("div", "insp-top");
    top.appendChild(el("span", "insp-id", part.partId));
    top.appendChild(el("span", "insp-stage-pill", `Stage ${part.stage} · S${part.sprint}`));
    card.appendChild(top);

    card.appendChild(el("h3", "insp-name", lang === "zh" ? part.nameZh : part.nameEn));

    const grid = el("div", "insp-grid");
    const addField = (labelKey, value, mono = false) => {
      const f = el("div", "insp-field");
      f.appendChild(el("span", "insp-label", t(lang, labelKey)));
      f.appendChild(el("span", mono ? "insp-val mono" : "insp-val", value));
      grid.appendChild(f);
    };

    const matText = `${lang === "zh" ? part.materialZh : part.materialEn} · ${part.thicknessOrSize}`;
    addField("fieldMaterial", matText);
    const bomTxt = `${part.bomId} · ${t(lang, "bomNet")} ${part.bomRow.netQty} / ${t(lang, "bomSpare")} ${part.bomRow.recommendedQtyWithSpare} ${part.bomRow.unit} · ¥${part.bomRow.estSubtotalCny.toFixed(2)}`;
    if (part.stlRef) {
      addField("fieldStlRef", `${part.stlRef.split("/").pop()}  (${part.stlRef})`, true);
      addField("fieldLaserSheet", `Pack A · ${bomTxt}`, true);
    } else if (part.peRef) {
      addField("fieldPeRef", `PE-BRASS-01.dxf / .svg  (${part.peRef})`, true);
      addField("fieldLaserSheet", `Pack A · ${bomTxt}`, true);
    } else {
      const sheetText = part.laserSheet || t(lang, "fieldNoSheet");
      addField("fieldLaserSheet", `${sheetText}  |  ${bomTxt}`, true);
      addField("fieldPdfRef", part.pdfRef, true);
      addField("fieldDiagramRef", part.diagramRef, true);
    }
    card.appendChild(grid);

    const tipBox = el("div", "insp-tip");
    tipBox.appendChild(el("strong", "", `${t(lang, "fieldCraftTip")}: `));
    tipBox.appendChild(document.createTextNode(lang === "zh" ? part.craftTipZh : part.craftTipEn));
    card.appendChild(tipBox);

    const actions = el("div", "insp-actions");
    const btnFocus = el("button", "insp-btn", t(lang, "focusPartBtn"));
    btnFocus.type = "button";
    btnFocus.addEventListener("click", () => this.sceneCtrl.focusPart(part.partId, this.state));

    const btnClear = el("button", "insp-btn", t(lang, "clearSelectionBtn"));
    btnClear.type = "button";
    btnClear.addEventListener("click", () => this.selectPart(null));

    actions.append(btnFocus, btnClear);
    card.appendChild(actions);
  }

  _renderPartsList() {
    const lang = this.state.lang;
    const renderKey = `${lang}|${this.fullCatalogLoaded ? "1" : "0"}|${this.state.searchQuery}|${this.state.stageFilter}|${this.state.selectedPartId || ""}`;
    if (this._lastPartsRenderKey === renderKey) return;
    this._lastPartsRenderKey = renderKey;

    const list = this.dom.partsList;
    if (!this.fullCatalogLoaded) {
      const total = this.catalog.summary?.partsCount || 1020;
      this.dom.partsCountBar.textContent = `${t(lang, "partsMatched")}: ${total}`;
      list.textContent = "";
      list.appendChild(el("div", "parts-truncation-hint", t(lang, "catalogLoading")));
      return;
    }

    const filtered = filterCatalogParts(this.catalog.parts, this.state.searchQuery, this.state.stageFilter);
    this.dom.partsCountBar.textContent = `${t(lang, "partsMatched")}: ${filtered.length} / ${this.catalog.parts.length}`;

    list.textContent = "";
    const cap = Math.min(filtered.length, 160);
    const frag = document.createDocumentFragment();
    for (let i = 0; i < cap; i += 1) {
      const p = filtered[i];
      const row = el("button", p.partId === this.state.selectedPartId ? "part-row selected" : "part-row");
      row.type = "button";
      row.setAttribute("role", "listitem");

      const main = el("div", "part-row-main");
      main.appendChild(el("span", "part-row-id", p.partId));
      main.appendChild(el("span", "part-row-name", lang === "zh" ? p.nameZh : p.nameEn));

      const metaText = p.stlRef
        ? `STL · S${p.stage}`
        : p.peRef
          ? `PE · S${p.stage}`
          : p.laserSheet
            ? `${p.laserSheet} · S${p.stage}`
            : `S${p.stage}`;
      const meta = el("span", "part-row-meta", metaText);
      row.append(main, meta);
      row.addEventListener("click", () => this.selectPart(p.partId, true));
      frag.appendChild(row);
    }
    if (filtered.length > cap) {
      const msg = t(lang, "partsTruncated").replace("{shown}", String(cap)).replace("{total}", String(filtered.length));
      frag.appendChild(el("div", "parts-truncation-hint", msg));
    }
    list.appendChild(frag);
  }

  _renderBomDrawer() {
    const lang = this.state.lang;
    const bomKey = `${lang}|${this.fullCatalogLoaded ? "1" : "0"}`;
    if (this._lastBomLang === bomKey) return;
    this._lastBomLang = bomKey;

    if (!this.fullCatalogLoaded) {
      this.dom.bomBanner.textContent = "";
      this.dom.bomBanner.appendChild(el("span", "", t(lang, "bomTotalLabel")));
      this.dom.bomList.textContent = "";
      this.dom.bomList.appendChild(el("div", "parts-truncation-hint", t(lang, "catalogLoading")));
      return;
    }

    const total = summarizeBomCost(this.catalog.bom);
    this.dom.bomBanner.textContent = "";
    this.dom.bomBanner.appendChild(el("span", "", t(lang, "bomTotalLabel")));
    this.dom.bomBanner.appendChild(el("span", "bom-price", `¥${total.toFixed(2)} RMB`));

    const list = this.dom.bomList;
    list.textContent = "";
    const frag = document.createDocumentFragment();
    for (const row of this.catalog.bom) {
      const item = el("div", "bom-row");
      const top = el("div", "bom-row-top");
      top.appendChild(el("span", "bom-id", `${row.bomId} (Sprint ${row.sprint})`));
      top.appendChild(el("span", "bom-price", `¥${row.estSubtotalCny.toFixed(2)}`));
      item.appendChild(top);
      item.appendChild(el("div", "bom-mat", row.material));
      item.appendChild(
        el(
          "div",
          "bom-spec",
          `${row.specMm} · ${t(lang, "bomNet")} ${row.netQty} / ${t(lang, "bomSpare")} ${row.recommendedQtyWithSpare} ${row.unit}`
        )
      );
      frag.appendChild(item);
    }
    list.appendChild(frag);
  }
}
