import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import {
  computeClipPlaneConstant,
  computeNodeTransformOffset,
  evaluateLedZoneFactor,
  indexNodesByPartId,
  isNodeVisible,
  resolvePaintSchemeMaterial,
  resolvePartToMeshNodes,
} from "../state/workbenchState.js";
import { LivingShipAnimator } from "./livingShipAnimator.js";
import { OceanEnvironment } from "./oceanEnvironment.js";

const BACKDROP_THEMES = {
  museum: {
    bgHex: 0x0b1019,
    fogHex: 0x0b1019,
    floorHex: 0x111723,
    gridMain: 0x2a3548,
    gridSub: 0x1a2230,
    exposure: 1.08,
    envIntensity: 0.42,
    hemiSky: 0xc2d6f5,
    hemiGround: 0x241a12,
    hemiIntensity: 0.52,
  },
  workbench: {
    bgHex: 0xebe3d5,
    fogHex: 0xebe3d5,
    floorHex: 0xdfd4c2,
    gridMain: 0xbba98e,
    gridSub: 0xd0c2ab,
    exposure: 1.08,
    envIntensity: 0.92,
    hemiSky: 0xfff8ec,
    hemiGround: 0x8b7355,
    hemiIntensity: 0.95,
  },
};

export class ShipSceneController {
  constructor(canvas, catalog, callbacks = {}) {
    this.canvas = canvas;
    this.catalog = catalog;
    this.callbacks = callbacks;
    this.partsById = new Map((catalog.parts || []).map((p) => [p.partId, p]));

    this.meshRecords = [];
    this.captainRoot = null;
    this.captainBasePos = new THREE.Vector3();
    this.captainTargetPos = new THREE.Vector3();
    this.captainCurrentPos = new THREE.Vector3();
    this.captainTargetYaw = 0;
    this._captainPinOffset = [0, 0, 0];
    this.nodeIndex = new Map();
    this.meshByUuid = new Map();
    this.selectedMeshes = new Set();
    this.hoveredMesh = null;
    this.ledZoneLights = new Map();
    this.ledZoneMaterials = new Map();
    this._activePaintScheme = null;
    this._ledMode = "flicker";
    this._ledEmissiveScale = 1.0;
    this._ledStage = 7;
    this._ledCutawayOpen = false;
    this._oceanLedBoost = 1.0;
    this._simTimeSec = 0.0;
    this._latestState = null;
    this._prevSailMode = "full";
    this._prevStage = 7;
    this.waterlineYM = Number((catalog.sprint7LivingAnimations && catalog.sprint7LivingAnimations.waterlineYThreeM) ?? 0.095);

    this.cameraTween = null;
    this.pointerDownPos = { x: 0, y: 0 };
    this.raycaster = new THREE.Raycaster();
    this.pointerNdc = new THREE.Vector2();

    this.clipPlanes = {
      x: new THREE.Plane(new THREE.Vector3(-1, 0, 0), 0.62),
      y: new THREE.Plane(new THREE.Vector3(0, -1, 0), 0.86),
      z: new THREE.Plane(new THREE.Vector3(0, 0, -1), 0.0),
    };

    this.frameCount = 0;
    this.fpsAccumTime = performance.now();
    this.currentFps = 60;
    this.lastTime = performance.now();
    this.paused = false;
    this._rafId = null;
    this._tick = null;
    this.disposed = false;

    this._initRendererAndScene();
    this._initLightsAndStage();
    this._initCamerasAndControls();
    this._bindCanvasEvents();
  }

  _initRendererAndScene() {
    this.renderer = new THREE.WebGLRenderer({
      canvas: this.canvas,
      antialias: true,
      powerPreference: "high-performance",
      alpha: false,
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(window.innerWidth, window.innerHeight, false);
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = BACKDROP_THEMES.museum.exposure;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.localClippingEnabled = true;

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(BACKDROP_THEMES.museum.bgHex);
    this.scene.fog = new THREE.FogExp2(BACKDROP_THEMES.museum.fogHex, 0.14);

    const pmrem = new THREE.PMREMGenerator(this.renderer);
    const roomEnv = new RoomEnvironment();
    this.envRT = pmrem.fromScene(roomEnv, 0.04);
    this.scene.environment = this.envRT.texture;
    this.scene.environmentIntensity = BACKDROP_THEMES.museum.envIntensity;
    roomEnv.dispose();
    pmrem.dispose();

    this.shipPivot = new THREE.Group();
    this.shipPivot.name = "ObsidianPearlBuoyancyPivot";
    this.shipPivot.position.set(0, this.waterlineYM, 0);
    this.scene.add(this.shipPivot);

    this.shipRoot = new THREE.Group();
    this.shipRoot.name = "ObsidianPearlRoot";
    this.shipRoot.position.set(0, -this.waterlineYM, 0);
    this.shipPivot.add(this.shipRoot);

    this.oceanEnv = new OceanEnvironment(this.scene, this.catalog);
    this.livingAnimator = new LivingShipAnimator(this.shipRoot, this.catalog);
  }

  _initLightsAndStage() {
    this.hemiLight = new THREE.HemisphereLight(0xc9dbf5, 0x261e16, 0.75);
    this.scene.add(this.hemiLight);

    // Warm museum gallery key light
    this.keyLight = new THREE.DirectionalLight(0xfff1dc, 2.35);
    this.keyLight.position.set(1.6, 2.1, 1.85);
    this.keyLight.castShadow = true;
    this.keyLight.shadow.mapSize.set(2048, 2048);
    this.keyLight.shadow.camera.near = 0.4;
    this.keyLight.shadow.camera.far = 6.5;
    const d = 1.05;
    this.keyLight.shadow.camera.left = -d;
    this.keyLight.shadow.camera.right = d;
    this.keyLight.shadow.camera.top = d;
    this.keyLight.shadow.camera.bottom = -d;
    this.keyLight.shadow.bias = -0.0004;
    this.keyLight.shadow.normalBias = 0.012;
    this.scene.add(this.keyLight);

    // Cool museum rim light for obsidian hull & black linen sail edge separation
    this.rimLight = new THREE.DirectionalLight(0x9bc4ff, 1.75);
    this.rimLight.position.set(-1.35, 1.65, -1.75);
    this.scene.add(this.rimLight);

    // Warm bow & stern accent fill lights
    this.bowFill = new THREE.DirectionalLight(0xffe9cc, 0.95);
    this.bowFill.position.set(1.8, 0.85, -0.7);
    this.scene.add(this.bowFill);

    this.sternAccent = new THREE.DirectionalLight(0xffdba8, 0.9);
    this.sternAccent.position.set(-1.55, 0.75, 0.95);
    this.scene.add(this.sternAccent);

    // 4-Zone 5V Warm LED PointLights driven directly from SSOT `ledLightingSystem.zones`
    const zones = (this.catalog.ledLightingSystem && this.catalog.ledLightingSystem.zones) || [];
    for (const z of zones) {
      const col = new THREE.Color(z.colorHex || "#ffaa44");
      const pl = new THREE.PointLight(col, Number(z.basePointLightIntensity || 0.5), Number(z.pointLightDistanceM || 0.45), 1.65);
      const pos = Array.isArray(z.lightPosThreeM) ? z.lightPosThreeM : [-0.43, 0.28, 0.0];
      pl.position.set(pos[0], pos[1], pos[2]);
      pl.userData = {
        zoneId: z.zoneId,
        baseIntensity: Number(z.basePointLightIntensity || 0.5),
      };
      this.shipRoot.add(pl);
      this.ledZoneLights.set(z.zoneId, pl);
    }

    // Gallery floor shadow receiver + subtle workbench scale grid
    const floorGeo = new THREE.CircleGeometry(4.5, 64);
    this.floorMat = new THREE.MeshStandardMaterial({
      color: BACKDROP_THEMES.museum.floorHex,
      roughness: 0.88,
      metalness: 0.05,
    });
    this.floorMesh = new THREE.Mesh(floorGeo, this.floorMat);
    this.floorMesh.rotation.x = -Math.PI / 2;
    this.floorMesh.position.y = -0.049;
    this.floorMesh.receiveShadow = true;
    this.scene.add(this.floorMesh);

    this.gridHelper = new THREE.GridHelper(2.4, 24, BACKDROP_THEMES.museum.gridMain, BACKDROP_THEMES.museum.gridSub);
    this.gridHelper.position.y = -0.048;
    this.gridHelper.material.opacity = 0.28;
    this.gridHelper.material.transparent = true;
    this.scene.add(this.gridHelper);
  }

  _initCamerasAndControls() {
    const aspect = window.innerWidth / Math.max(1, window.innerHeight);
    this.perspCamera = new THREE.PerspectiveCamera(38, aspect, 0.02, 24);
    const frustum = 0.92;
    this.orthoCamera = new THREE.OrthographicCamera(
      (-frustum * aspect) / 2,
      (frustum * aspect) / 2,
      frustum / 2,
      -frustum / 2,
      0.02,
      24
    );
    this.activeCamera = this.perspCamera;

    const hero = this.catalog.cameraPresets.hero;
    this.perspCamera.position.set(...hero.position);
    this.orthoCamera.position.set(...hero.position);

    this.controls = new OrbitControls(this.activeCamera, this.canvas);
    this.controls.target.set(...hero.target);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.075;
    this.controls.minDistance = 0.18;
    this.controls.maxDistance = 4.2;
    this.controls.maxPolarAngle = Math.PI * 0.56;
    this.controls.update();

    this.controls.addEventListener("start", () => {
      this.cameraTween = null;
    });
  }

  _bindCanvasEvents() {
    this._onResize = () => {
      const w = window.innerWidth;
      const h = Math.max(1, window.innerHeight);
      const aspect = w / h;
      this.renderer.setSize(w, h, false);
      this.perspCamera.aspect = aspect;
      this.perspCamera.updateProjectionMatrix();
      const frustum = 0.92;
      this.orthoCamera.left = (-frustum * aspect) / 2;
      this.orthoCamera.right = (frustum * aspect) / 2;
      this.orthoCamera.top = frustum / 2;
      this.orthoCamera.bottom = -frustum / 2;
      this.orthoCamera.updateProjectionMatrix();
    };
    window.addEventListener("resize", this._onResize);

    this._onPointerDown = (ev) => {
      this.pointerDownPos = { x: ev.clientX, y: ev.clientY };
    };

    this._onPointerMove = (ev) => {
      if (ev.buttons !== 0) {
        this._setHoveredMesh(null, ev);
        return;
      }
      const hit = this._raycastVisibleMeshes(ev);
      this._setHoveredMesh(hit ? hit.object : null, ev);
    };

    this._onPointerUp = (ev) => {
      if (ev.button !== 0) return;
      const dx = ev.clientX - this.pointerDownPos.x;
      const dy = ev.clientY - this.pointerDownPos.y;
      if (dx * dx + dy * dy > 25) return; // Dragged orbit, not click
      const hit = this._raycastVisibleMeshes(ev);
      if (hit && hit.object && hit.object.userData && hit.object.userData.partId) {
        this.callbacks.onPartPicked?.(hit.object.userData.partId, hit.object);
      }
    };

    this.canvas.addEventListener("pointerdown", this._onPointerDown);
    this.canvas.addEventListener("pointermove", this._onPointerMove);
    this.canvas.addEventListener("pointerup", this._onPointerUp);
  }

  setFullCatalog(fullCatalog) {
    if (!fullCatalog) return;
    this.catalog = fullCatalog;
    this.partsById = new Map((fullCatalog.parts || []).map((p) => [p.partId, p]));
    if (this._latestState && this._latestState.explode > 0) {
      this.applyState(this._latestState, false);
    }
  }

  async loadModel(url, onProgress) {
    await MeshoptDecoder.ready;
    const loader = new GLTFLoader();
    loader.setMeshoptDecoder(MeshoptDecoder);
    const gltf = await new Promise((resolve, reject) => {
      loader.load(
        url,
        resolve,
        (xhr) => {
          if (xhr.lengthComputable && onProgress) {
            onProgress(Math.min(1, xhr.loaded / xhr.total));
          }
        },
        reject
      );
    });
    return this._ingestLoadedGltf(gltf);
  }

  async loadModelFromBuffer(arrayBuffer) {
    await MeshoptDecoder.ready;
    const loader = new GLTFLoader();
    loader.setMeshoptDecoder(MeshoptDecoder);
    const gltf = await new Promise((resolve, reject) => {
      loader.parse(arrayBuffer, "", resolve, reject);
    });
    return this._ingestLoadedGltf(gltf);
  }

  _ingestLoadedGltf(gltf) {

    const root = gltf.scene;
    root.traverse((obj) => {
      if (obj.name === "FIG-CAPTAIN-JACKDAW" || (obj.userData && obj.userData.isCaptain && !this.captainRoot)) {
        this.captainRoot = obj;
        this.captainBasePos.copy(obj.position);
        this.captainTargetPos.copy(obj.position);
        this.captainCurrentPos.copy(obj.position);
        this.captainTargetYaw = obj.rotation.y;
      }
      if (!obj.isMesh) return;
      // Inherit extras from parent group node if multi-material primitive split occurred
      if (!obj.userData.partId && obj.parent && obj.parent.userData && obj.parent.userData.partId) {
        Object.assign(obj.userData, obj.parent.userData);
      }
      obj.castShadow = true;
      obj.receiveShadow = true;

      // Clone material per mesh for independent selection emissive glow without side effects
      if (Array.isArray(obj.material)) {
        obj.material = obj.material.map((m) => this._prepareMaterial(m));
      } else if (obj.material) {
        obj.material = this._prepareMaterial(obj.material);
      }

      const partId = obj.userData.partId || null;
      const basePos = obj.position.clone();
      const baseRotX = obj.rotation.x;
      const triCount = obj.geometry.index
        ? obj.geometry.index.count / 3
        : (obj.geometry.attributes.position ? obj.geometry.attributes.position.count / 3 : 0);

      const rec = {
        mesh: obj,
        partId,
        extras: { ...obj.userData },
        basePos,
        baseRotX,
        targetOffset: new THREE.Vector3(),
        currentOffset: new THREE.Vector3(),
        targetRotX: baseRotX,
        animDropY: 0.0,
        animRecoilZ: 0.0,
        triCount: Math.round(triCount),
      };
      this.meshRecords.push(rec);
      this.meshByUuid.set(obj.uuid, rec);

      // Register LED emitter materials by canonical ledZone (`LED-ZONE-01..04`)
      const matsArr = Array.isArray(obj.material) ? obj.material : [obj.material];
      for (const m of matsArr) {
        if (!m) continue;
        const zoneId = (m.userData && m.userData.ledZone) || rec.extras.ledZone || null;
        if (zoneId) {
          m.userData.ledZone = zoneId;
          let list = this.ledZoneMaterials.get(zoneId);
          if (!list) {
            list = [];
            this.ledZoneMaterials.set(zoneId, list);
          }
          list.push({ mesh: obj, mat: m });
        }
      }
    });

    this.nodeIndex = indexNodesByPartId(this.meshRecords.map((r) => r.mesh));
    this.shipRoot.add(root);
    this.livingAnimator.bindMeshRecords(this.meshRecords);
    return {
      meshCount: this.meshRecords.length,
      triangleCount: this.meshRecords.reduce((a, r) => a + r.triCount, 0),
    };
  }

  _prepareMaterial(mat) {
    const cloned = mat.clone();
    const prevUd = mat.userData || {};
    cloned.userData = {
      materialName: mat.name || "",
      materialSlot: prevUd.materialSlot || null,
      ledZone: prevUd.ledZone || null,
      origColor: cloned.color ? cloned.color.clone() : new THREE.Color(0xffffff),
      origRoughness: cloned.roughness ?? 0.5,
      origMetalness: cloned.metalness ?? 0.0,
      origEnvMapIntensity: cloned.envMapIntensity ?? 1.0,
      origEmissive: cloned.emissive ? cloned.emissive.clone() : new THREE.Color(0x000000),
      origEmissiveIntensity: cloned.emissiveIntensity ?? 1.0,
      origSide: cloned.side,
    };
    return cloned;
  }

  _applyPaintScheme(state) {
    const schemeId = state.paintScheme || this.catalog.defaultPaintScheme || "obsidian_weathered";
    const scheme = this.catalog.paintSchemes && this.catalog.paintSchemes[schemeId];
    this._ledEmissiveScale = Number((scheme && scheme.emissiveScale) ?? 1.0);
    if (this._activePaintScheme === schemeId) return;
    this._activePaintScheme = schemeId;

    const capBoxwoodNames = new Set([
      "Mat_S5_CapLeather",
      "Mat_S5_CapShirt",
      "Mat_S5_CapSkin",
      "Mat_S5_CapHair",
      "Mat_S5_MonkeyFur",
    ]);

    for (const rec of this.meshRecords) {
      const mats = Array.isArray(rec.mesh.material) ? rec.mesh.material : [rec.mesh.material];
      for (const m of mats) {
        if (!m || !m.userData || m.userData.ledZone) continue;
        const mName = m.userData.materialName || "";
        if (mName === "Mat_S7_BlackEnsign") {
          if (schemeId === "admiralty_natural") {
            m.color.setRGB(0.95, 0.90, 0.80);
            m.roughness = 0.82;
          } else if (schemeId === "storm_battleworn") {
            m.color.setRGB(0.76, 0.82, 0.92);
            m.roughness = 0.58;
          } else {
            m.color.setRGB(0.92, 0.94, 0.98);
            m.roughness = 0.84;
          }
          continue;
        }
        if (capBoxwoodNames.has(mName)) {
          if (schemeId === "admiralty_natural") {
            const box = resolvePaintSchemeMaterial(this.catalog, schemeId, "sculpt_relief");
            if (box) {
              m.color.set(box.baseColorHex);
              m.roughness = box.roughness;
              m.metalness = box.metalness;
              m.envMapIntensity = box.envMapIntensity;
            }
          } else {
            m.color.copy(m.userData.origColor);
            m.roughness = m.userData.origRoughness;
            m.metalness = m.userData.origMetalness;
            m.envMapIntensity = m.userData.origEnvMapIntensity;
          }
          continue;
        }
        const slot = m.userData.materialSlot || rec.extras.materialSlot;
        const resolved = resolvePaintSchemeMaterial(this.catalog, schemeId, slot);
        if (!resolved) continue;
        if (m.color) m.color.set(resolved.baseColorHex);
        if (typeof m.roughness === "number") m.roughness = resolved.roughness;
        if (typeof m.metalness === "number") m.metalness = resolved.metalness;
        if (typeof m.envMapIntensity === "number") m.envMapIntensity = resolved.envMapIntensity;
      }
    }
  }

  _updateLedLighting(timeSec) {
    const mode = this._ledMode || "flicker";
    const ledSys = this.catalog.ledLightingSystem;
    const emScale = (this._ledEmissiveScale || 1.0) * (this._oceanLedBoost || 1.0);

    for (const [zoneId, pl] of this.ledZoneLights.entries()) {
      const stageOk = zoneId === "LED-ZONE-03" ? this._ledStage >= 4 : this._ledStage >= 3;
      const factor = stageOk ? evaluateLedZoneFactor(timeSec, zoneId, mode, ledSys) : 0.0;
      const cutawayBoost = zoneId === "LED-ZONE-04" ? (this._ledCutawayOpen ? 1.55 : 0.35) : 1.0;
      pl.intensity = pl.userData.baseIntensity * factor * emScale * cutawayBoost;
    }

    for (const [zoneId, entries] of this.ledZoneMaterials.entries()) {
      const stageOk = zoneId === "LED-ZONE-03" ? this._ledStage >= 4 : this._ledStage >= 3;
      const factor = stageOk ? evaluateLedZoneFactor(timeSec, zoneId, mode, ledSys) : 0.0;
      for (const { mesh, mat } of entries) {
        if (this.selectedMeshes.has(mesh) || this.hoveredMesh === mesh) continue;
        if (mode === "off" || factor <= 0.001) {
          mat.emissive.setHex(0x000000);
          mat.emissiveIntensity = 0.0;
          if (mat.color) mat.color.setHex(0x4a3822);
        } else {
          mat.emissive.copy(mat.userData.origEmissive);
          mat.emissiveIntensity = mat.userData.origEmissiveIntensity * factor * emScale;
          if (mat.color) mat.color.copy(mat.userData.origColor);
        }
      }
    }
  }

  _raycastVisibleMeshes(ev) {
    const rect = this.canvas.getBoundingClientRect();
    this.pointerNdc.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
    this.pointerNdc.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
    this.raycaster.setFromCamera(this.pointerNdc, this.activeCamera);

    const visibleMeshes = [];
    for (const rec of this.meshRecords) {
      if (rec.mesh.visible) visibleMeshes.push(rec.mesh);
    }
    const hits = this.raycaster.intersectObjects(visibleMeshes, false);
    if (!hits.length) return null;

    // Respect active clipping planes so clicks never pick invisible clipped faces!
    const activePlanes = this.renderer.clippingPlanes;
    for (const hit of hits) {
      if (activePlanes.length === 0 || activePlanes.every((pl) => pl.distanceToPoint(hit.point) >= -0.0005)) {
        return hit;
      }
    }
    return null;
  }

  _setHoveredMesh(mesh, ev) {
    if (this.hoveredMesh !== mesh) {
      const prev = this.hoveredMesh;
      this.hoveredMesh = mesh;
      if (prev) this._refreshMeshHighlight(prev);
      if (mesh) this._refreshMeshHighlight(mesh);
      this.canvas.style.cursor = mesh ? "pointer" : "grab";
    }
    const partId = mesh && mesh.userData ? mesh.userData.partId : null;
    this.callbacks.onPartHovered?.(partId, ev);
  }

  _refreshMeshHighlight(mesh) {
    const isSel = this.selectedMeshes.has(mesh);
    const isHov = this.hoveredMesh === mesh;
    const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
    for (const m of mats) {
      if (!m || !m.emissive || !m.userData || !m.userData.origEmissive) continue;
      if (isSel) {
        m.emissive.setHex(0xe8a838);
        m.emissiveIntensity = Math.max(0.68, m.userData.origEmissiveIntensity);
      } else if (isHov) {
        m.emissive.setHex(0xd4a44e);
        m.emissiveIntensity = Math.max(0.28, m.userData.origEmissiveIntensity);
      } else {
        m.emissive.copy(m.userData.origEmissive);
        m.emissiveIntensity = m.userData.origEmissiveIntensity;
      }
    }
  }

  applyState(state, instantTransforms = false) {
    this._latestState = state;
    const nowSec = performance.now() * 0.001;

    // Track transitions for smooth Sprint 7 sail transition & 8-stage drop-in cascade
    if (this._prevSailMode !== state.sailMode) {
      this.livingAnimator.notifySailModeChange(this._prevSailMode, state.sailMode, nowSec, instantTransforms);
      this._prevSailMode = state.sailMode;
    }
    if (this._prevStage !== state.stage) {
      this.livingAnimator.notifyStageChange(this._prevStage, state.stage, this.meshRecords, nowSec, instantTransforms);
      this._prevStage = state.stage;
    }

    // 1. Theme / Backdrop + Stage Environment Mode (`plinth` vs `ocean`) + Paint Mood
    const isOcean = state.stageMode === "ocean";
    this.oceanEnv.setActive(isOcean);
    this.floorMesh.visible = !isOcean;
    this.gridHelper.visible = !isOcean;
    this.controls.maxPolarAngle = isOcean ? Math.PI * 0.485 : Math.PI * 0.56;

    const theme = BACKDROP_THEMES[state.backdrop] || BACKDROP_THEMES.museum;
    const schemeId = state.paintScheme || this.catalog.defaultPaintScheme || "obsidian_weathered";
    const scheme = this.catalog.paintSchemes && this.catalog.paintSchemes[schemeId];
    const mood = (scheme && scheme.sceneMood) || { exposureOffset: 0, envScale: 1, keyScale: 1, rimTintHex: "#9bc4ff" };
    const ledOn = (state.ledMode || "flicker") !== "off";
    const ledDim = ledOn && state.backdrop === "museum" ? 0.92 : 1.0;

    const ocMode = this.catalog.sprint7LivingAnimations?.stageEnvironmentModes?.modes?.ocean;
    this._oceanLedBoost = isOcean ? Number((ocMode && ocMode.ledContrastBoost) ?? 1.38) : 1.0;

    if (isOcean) {
      this.scene.background.setHex(0x040b18);
      this.scene.fog.color.setHex(0x08162a);
      this.scene.fog.density = 0.055;
      this.renderer.toneMappingExposure = 1.06 + Number(mood.exposureOffset || 0);
      this.scene.environmentIntensity = 0.34 * Number(mood.envScale || 1.0);
      this.hemiLight.color.setHex(0x7ca6dc);
      this.hemiLight.groundColor.setHex(0x091628);
      this.hemiLight.intensity = 0.56;
      this.keyLight.color.setHex(0xd4e6ff);
      this.keyLight.position.set(-1.65, 1.95, -1.75);
      this.keyLight.intensity = 1.85 * Number(mood.keyScale || 1.0);
      this.rimLight.color.setHex(0x9bc7ff);
      this.rimLight.position.set(1.45, 1.55, 1.65);
      this.rimLight.intensity = 1.65;
      this.bowFill.intensity = 0.55;
      this.sternAccent.intensity = 0.48;
    } else {
      this.scene.background.setHex(theme.bgHex);
      this.scene.fog.color.setHex(theme.fogHex);
      this.scene.fog.density = 0.14;
      this.floorMat.color.setHex(theme.floorHex);
      this.renderer.toneMappingExposure = theme.exposure + Number(mood.exposureOffset || 0);
      this.scene.environmentIntensity = theme.envIntensity * Number(mood.envScale || 1.0) * ledDim;
      this.hemiLight.color.setHex(theme.hemiSky);
      this.hemiLight.groundColor.setHex(theme.hemiGround);
      this.hemiLight.intensity = theme.hemiIntensity * ledDim;
      this.keyLight.color.setHex(0xfff1dc);
      this.keyLight.position.set(1.6, 2.1, 1.85);
      this.keyLight.intensity = 2.35 * Number(mood.keyScale || 1.0) * ledDim;
      this.rimLight.color.set(mood.rimTintHex || "#9bc4ff");
      this.rimLight.position.set(-1.35, 1.65, -1.75);
      this.rimLight.intensity = 1.75;
      this.bowFill.intensity = 0.95;
      this.sternAccent.intensity = 0.9;
      if (!this.livingAnimator.saluteActive) {
        this.shipPivot.position.set(0, this.waterlineYM, 0);
        this.shipPivot.rotation.set(0, 0, 0);
      }
    }

    // 2. Active Clipping Planes
    const activePlanes = [];
    if (state.clip.xEnabled) {
      this.clipPlanes.x.constant = computeClipPlaneConstant("x", state.clip.xValue);
      activePlanes.push(this.clipPlanes.x);
    }
    if (state.clip.yEnabled) {
      this.clipPlanes.y.constant = computeClipPlaneConstant("y", state.clip.yValue);
      activePlanes.push(this.clipPlanes.y);
    }
    if (state.clip.zEnabled) {
      this.clipPlanes.z.constant = computeClipPlaneConstant("z", state.clip.zValue);
      activePlanes.push(this.clipPlanes.z);
    }
    this.renderer.clippingPlanes = activePlanes;
    const isClipping = activePlanes.length > 0;

    // 3. Sprint 6 Paint Scheme + 4-Zone 5V LED State
    this._applyPaintScheme(state);
    this._ledMode = state.ledMode || "flicker";
    this._ledStage = state.stage;
    this._ledCutawayOpen = Boolean(state.cutawayOpen);
    this._updateLedLighting(performance.now() * 0.001);

    if (this.captainRoot && state.captainStation && state.captainStation !== "hidden") {
      const stations = this.catalog.meta && this.catalog.meta.captainStations;
      const stCfg = stations && stations[state.captainStation];
      if (stCfg && Array.isArray(stCfg.posThreeM)) {
        const capPart = this.partsById.get("FIG-CAPTAIN-JACKDAW");
        const exp = computeNodeTransformOffset(capPart, { isCaptain: true }, state);
        this.captainTargetPos.set(
          stCfg.posThreeM[0] + exp.offset[0],
          stCfg.posThreeM[1] + exp.offset[1],
          stCfg.posThreeM[2] + exp.offset[2]
        );
        this.captainTargetYaw = ((Number(stCfg.yawDeg) || 0) * Math.PI) / 180;
        if (instantTransforms) {
          this.captainCurrentPos.copy(this.captainTargetPos);
          this.captainRoot.position.copy(this.captainTargetPos);
          this.captainRoot.rotation.order = "YXZ";
          this.captainRoot.rotation.set(0, this.captainTargetYaw, 0);
        }
      }
    }

    let visibleMeshes = 0;
    let visibleTris = 0;

    for (const rec of this.meshRecords) {
      const vis = isNodeVisible(rec.extras, state);
      rec.mesh.visible = vis;
      if (vis) {
        visibleMeshes += 1;
        visibleTris += rec.triCount;
      }
      const catalogPart = this.partsById.get(rec.partId);
      const isChildOfCaptainRoot = Boolean(this.captainRoot && rec.mesh !== this.captainRoot && rec.mesh.parent === this.captainRoot);
      if (isChildOfCaptainRoot) {
        rec.targetOffset.set(0, 0, 0);
        rec.targetRotX = rec.baseRotX;
      } else {
        const { offset, rotX } = computeNodeTransformOffset(catalogPart, rec.extras, state);
        rec.targetOffset.set(offset[0], offset[1], offset[2]);
        rec.targetRotX = rec.baseRotX + rotX;
      }

      if (instantTransforms && rec.mesh !== this.captainRoot) {
        rec.currentOffset.copy(rec.targetOffset);
        rec.mesh.position.set(
          rec.basePos.x + rec.currentOffset.x,
          rec.basePos.y + rec.currentOffset.y + (rec.animDropY || 0),
          rec.basePos.z + rec.currentOffset.z + (rec.animRecoilZ || 0)
        );
        if (rec.extras.animRole !== "helm_wheel") {
          rec.mesh.rotation.x = rec.targetRotX;
        }
      }

      const mats = Array.isArray(rec.mesh.material) ? rec.mesh.material : [rec.mesh.material];
      for (const m of mats) {
        if (m && m.userData) {
          m.side = isClipping ? THREE.DoubleSide : m.userData.origSide;
        }
      }
    }

    // 4. Clear stale hover if hovered mesh is now hidden
    if (this.hoveredMesh && !this.hoveredMesh.visible) {
      this._setHoveredMesh(null, null);
    }

    // 5. Selection Highlight
    const prevSelected = new Set(this.selectedMeshes);
    this.selectedMeshes.clear();
    if (state.selectedPartId) {
      const matches = resolvePartToMeshNodes(
        state.selectedPartId,
        this.nodeIndex,
        state.stage,
        state.sailMode,
        state.upgradePackA,
        state.captainStation
      );
      for (const m of matches) this.selectedMeshes.add(m);
    }
    for (const m of prevSelected) this._refreshMeshHighlight(m);
    for (const m of this.selectedMeshes) this._refreshMeshHighlight(m);

    this.visibleStats = { visibleMeshes, visibleTris };
    this.callbacks.onMetrics?.(this.currentFps, visibleMeshes, visibleTris);
  }

  setCameraPreset(presetId, instant = false) {
    const preset = this.catalog.cameraPresets[presetId];
    if (!preset) return;
    const wantOrtho = Boolean(preset.ortho);
    const nextCam = wantOrtho ? this.orthoCamera : this.perspCamera;

    if (this.activeCamera !== nextCam) {
      nextCam.position.copy(this.activeCamera.position);
      this.activeCamera = nextCam;
      this.controls.object = nextCam;
    }

    if (!wantOrtho && preset.fov) {
      this.perspCamera.fov = preset.fov;
      this.perspCamera.updateProjectionMatrix();
    }
    if (wantOrtho) {
      this.orthoCamera.zoom = 0.78;
      this.orthoCamera.updateProjectionMatrix();
    }

    const toPos = new THREE.Vector3(...preset.position);
    const toTarget = new THREE.Vector3(...preset.target);
    if (instant) {
      this.cameraTween = null;
      this.activeCamera.position.copy(toPos);
      this.controls.target.copy(toTarget);
      this.controls.update();
      return;
    }
    this.cameraTween = {
      startTime: performance.now(),
      duration: 620,
      fromPos: this.activeCamera.position.clone(),
      toPos,
      fromTarget: this.controls.target.clone(),
      toTarget,
    };
  }

  focusPart(partId, state, instant = false) {
    const matches = resolvePartToMeshNodes(
      partId,
      this.nodeIndex,
      state.stage,
      state.sailMode,
      state.upgradePackA,
      state.captainStation
    );
    if (!matches.length) return false;

    this.scene.updateMatrixWorld(true);
    const box = new THREE.Box3();
    for (const m of matches) {
      box.expandByObject(m);
    }
    if (box.isEmpty()) return false;

    const center = box.getCenter(new THREE.Vector3());
    const sphere = box.getBoundingSphere(new THREE.Sphere());
    const isTinySculpt = sphere.radius < 0.045;
    const radius = Math.max(0.035, Math.min(0.65, sphere.radius));

    if (this.activeCamera !== this.perspCamera) {
      this.perspCamera.position.copy(this.activeCamera.position);
      this.activeCamera = this.perspCamera;
      this.controls.object = this.perspCamera;
    }

    const isMaintopCaptain = partId === "FIG-CAPTAIN-JACKDAW" && state.captainStation === "maintop";
    const viewDir = isMaintopCaptain
      ? new THREE.Vector3(-0.62, 0.38, 0.68).normalize()
      : isTinySculpt
        ? new THREE.Vector3(0.45, 0.34, 0.88).normalize()
        : new THREE.Vector3(0.55, 0.42, 0.85).normalize();
    const dist = isMaintopCaptain
      ? Math.max(0.16, radius * 4.2)
      : isTinySculpt
        ? Math.max(0.19, radius * 4.4)
        : Math.max(0.32, radius * 3.1);
    const toPos = center.clone().addScaledVector(viewDir, dist);
    toPos.y = Math.max(0.05, toPos.y);

    if (instant) {
      this.cameraTween = null;
      this.activeCamera.position.copy(toPos);
      this.controls.target.copy(center);
      this.controls.update();
      return true;
    }
    this.cameraTween = {
      startTime: performance.now(),
      duration: 580,
      fromPos: this.activeCamera.position.clone(),
      toPos,
      fromTarget: this.controls.target.clone(),
      toTarget: center,
    };
    return true;
  }

  triggerBroadsideSalute() {
    this.livingAnimator.triggerBroadsideSalute(performance.now() * 0.001);
  }

  setCameraCustom(position, target, fov = 38) {
    this.cameraTween = null;
    if (this.activeCamera !== this.perspCamera) {
      this.activeCamera = this.perspCamera;
      this.controls.object = this.perspCamera;
    }
    this.perspCamera.fov = fov;
    this.perspCamera.updateProjectionMatrix();
    this.perspCamera.position.set(position[0], position[1], position[2]);
    this.controls.target.set(target[0], target[1], target[2]);
    this.controls.update();
  }

  _stepLivingAnimations(nowSec, dt) {
    const st = this._latestState;
    if (!st) return;
    if (!st.windPaused) {
      this._simTimeSec += dt;
    }
    const animOut = this.livingAnimator.update(
      nowSec,
      this._simTimeSec,
      st,
      this.meshRecords,
      this.captainRoot,
      this.captainTargetYaw
    );
    const windKnots = st.windPaused ? 0.0 : Number(st.windKnots ?? 12.0);
    const ledOn = (st.ledMode || "flicker") !== "off";
    const isOcean = st.stageMode === "ocean";
    const buoy = this.oceanEnv.update(this._simTimeSec, windKnots, ledOn);
    this._captainPinOffset = animOut.captainPinOffset || [0, 0, 0];

    // Never rock the solid walnut display plinth off the floor in Plinth mode!
    this.shipPivot.position.set(0, this.waterlineYM + (isOcean ? buoy.heaveM : 0.0), 0);
    this.shipPivot.rotation.set(isOcean ? buoy.rollRad + animOut.broadsideRollRad : 0.0, 0, isOcean ? buoy.pitchRad : 0.0);
  }

  start() {
    if (this._tick) {
      this.resume();
      return;
    }
    this._tick = (now) => {
      this._rafId = null;
      if (this.disposed || this.paused) return;
      this._rafId = requestAnimationFrame(this._tick);

      const rawDtMs = now - this.lastTime;
      const dt = Math.min(0.08, Math.max(0, rawDtMs / 1000));
      this.lastTime = now;
      const nowSec = now * 0.001;

      this._stepLivingAnimations(nowSec, dt);

      // Smoothly animate cutaway lift, Captain station, explode, stage drop-in & cannon recoil
      const lerpAlpha = 1 - Math.exp(-9.5 * dt);
      if (this.captainRoot) {
        if (this.captainCurrentPos.distanceToSquared(this.captainTargetPos) > 1e-8) {
          this.captainCurrentPos.lerp(this.captainTargetPos, lerpAlpha);
        }
        const [pdx, pdy, pdz] = this._captainPinOffset;
        this.captainRoot.position.set(
          this.captainCurrentPos.x + pdx,
          this.captainCurrentPos.y + pdy,
          this.captainCurrentPos.z + pdz
        );
      }
      for (const rec of this.meshRecords) {
        if (rec.mesh === this.captainRoot) continue;
        if (rec.currentOffset.distanceToSquared(rec.targetOffset) > 1e-8) {
          rec.currentOffset.lerp(rec.targetOffset, lerpAlpha);
        }
        const tx = rec.basePos.x + rec.currentOffset.x;
        const ty = rec.basePos.y + rec.currentOffset.y + (rec.animDropY || 0);
        const tz = rec.basePos.z + rec.currentOffset.z + (rec.animRecoilZ || 0);
        if (
          Math.abs(rec.mesh.position.x - tx) > 1e-7 ||
          Math.abs(rec.mesh.position.y - ty) > 1e-7 ||
          Math.abs(rec.mesh.position.z - tz) > 1e-7
        ) {
          rec.mesh.position.set(tx, ty, tz);
        }
        if (rec.extras.animRole !== "helm_wheel" && Math.abs(rec.mesh.rotation.x - rec.targetRotX) > 1e-4) {
          rec.mesh.rotation.x += (rec.targetRotX - rec.mesh.rotation.x) * lerpAlpha;
        }
      }

      // Smooth camera transition
      if (this.cameraTween) {
        const elapsed = (now - this.cameraTween.startTime) / this.cameraTween.duration;
        const p = Math.min(1, Math.max(0, elapsed));
        const ease = 1 - Math.pow(1 - p, 3);
        this.activeCamera.position.lerpVectors(this.cameraTween.fromPos, this.cameraTween.toPos, ease);
        this.controls.target.lerpVectors(this.cameraTween.fromTarget, this.cameraTween.toTarget, ease);
        if (p >= 1) this.cameraTween = null;
      }

      // Live 4-Zone 5V LED organic candlelight flicker animation
      this._updateLedLighting(nowSec);

      this.controls.update();
      this.renderer.render(this.scene, this.activeCamera);

      // Update lightweight FPS readout twice per second, ignoring tab-sleep / screenshot stalls (>250ms)
      if (rawDtMs > 250) {
        this.frameCount = 0;
        this.fpsAccumTime = now;
      } else {
        this.frameCount += 1;
        const elapsedMs = now - this.fpsAccumTime;
        if (elapsedMs >= 500 && this.frameCount >= 4) {
          this.currentFps = Math.max(1, Math.min(120, Math.round((this.frameCount * 1000) / elapsedMs)));
          this.frameCount = 0;
          this.fpsAccumTime = now;
          if (this.visibleStats) {
            this.callbacks.onMetrics?.(this.currentFps, this.visibleStats.visibleMeshes, this.visibleStats.visibleTris);
          }
        }
      }
    };
    this.paused = false;
    this.lastTime = performance.now();
    this._rafId = requestAnimationFrame(this._tick);
  }

  pause() {
    this.paused = true;
    if (this._rafId !== null) {
      cancelAnimationFrame(this._rafId);
      this._rafId = null;
    }
  }

  resume() {
    if (this.disposed || !this._tick) return;
    this.paused = false;
    this.lastTime = performance.now();
    this.frameCount = 0;
    this.fpsAccumTime = this.lastTime;
    if (this._rafId === null) {
      this._rafId = requestAnimationFrame(this._tick);
    }
  }

  renderNow() {
    const nowSec = performance.now() * 0.001;
    this._stepLivingAnimations(nowSec, 0.0);
    if (this.captainRoot) {
      const [pdx, pdy, pdz] = this._captainPinOffset;
      this.captainRoot.position.set(
        this.captainCurrentPos.x + pdx,
        this.captainCurrentPos.y + pdy,
        this.captainCurrentPos.z + pdz
      );
    }
    for (const rec of this.meshRecords) {
      if (rec.mesh === this.captainRoot) continue;
      rec.mesh.position.set(
        rec.basePos.x + rec.currentOffset.x,
        rec.basePos.y + rec.currentOffset.y + (rec.animDropY || 0),
        rec.basePos.z + rec.currentOffset.z + (rec.animRecoilZ || 0)
      );
    }
    this._updateLedLighting(nowSec);
    this.controls.update();
    this.renderer.render(this.scene, this.activeCamera);
  }

  dispose() {
    this.pause();
    this.disposed = true;
    this.oceanEnv?.dispose();
    this.livingAnimator?.dispose();
    window.removeEventListener("resize", this._onResize);
    this.canvas.removeEventListener("pointerdown", this._onPointerDown);
    this.canvas.removeEventListener("pointermove", this._onPointerMove);
    this.canvas.removeEventListener("pointerup", this._onPointerUp);
    const disposedGeos = new Set();
    const disposedMats = new Set();
    const disposedTex = new Set();
    this.scene?.traverse((obj) => {
      if (obj.geometry && !disposedGeos.has(obj.geometry)) {
        disposedGeos.add(obj.geometry);
        obj.geometry.dispose();
      }
      if (!obj.material) return;
      const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
      for (const m of mats) {
        if (!m || disposedMats.has(m)) continue;
        disposedMats.add(m);
        for (const val of Object.values(m)) {
          if (val && val.isTexture && !disposedTex.has(val)) {
            disposedTex.add(val);
            val.dispose();
          }
        }
        m.dispose();
      }
    });
    this.controls?.dispose();
    this.envRT?.dispose();
    this.renderer?.dispose();
  }
}
