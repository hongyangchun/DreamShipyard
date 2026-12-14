import * as THREE from "three";
import { evaluateShipBuoyancyPose, evaluateWindEnvelope } from "../data/animationMath.js";

const OCEAN_VERTEX_SHADER = /* glsl */ `
  uniform float uTime;
  uniform float uWindScale;
  uniform vec4 uWave0; // (dx, dz, ampM, wavelengthM)
  uniform vec4 uWave1;
  uniform vec4 uWave2;
  uniform vec4 uWave3;
  uniform vec4 uWaveSpeeds;

  varying vec3 vWorldPos;
  varying vec3 vWorldNormal;
  varying float vCrest;

  void evalWave(vec4 w, float spd, vec2 xz, inout float h, inout vec2 grad) {
    vec2 d = normalize(w.xy);
    float amp = w.z * uWindScale;
    float k = 6.2831853 / max(0.05, w.w);
    float ph = k * dot(d, xz) - uTime * spd;
    h += amp * sin(ph);
    grad += d * (amp * k * cos(ph));
  }

  void main() {
    vec4 worldBase = modelMatrix * vec4(position, 1.0);
    float dist = length(worldBase.xz);
    float farDamp = smoothstep(8.2, 1.8, dist);
    float h = 0.0;
    vec2 grad = vec2(0.0);
    evalWave(uWave0, uWaveSpeeds.x, worldBase.xz, h, grad);
    evalWave(uWave1, uWaveSpeeds.y, worldBase.xz, h, grad);
    evalWave(uWave2, uWaveSpeeds.z, worldBase.xz, h, grad);
    evalWave(uWave3, uWaveSpeeds.w, worldBase.xz, h, grad);

    h *= farDamp;
    grad *= farDamp;

    vec3 displaced = worldBase.xyz;
    displaced.y += h;
    vWorldPos = displaced;
    vWorldNormal = normalize(vec3(-grad.x, 1.0, -grad.y));
    vCrest = clamp(h / max(0.004, 0.011 * uWindScale), -1.0, 1.0);

    gl_Position = projectionMatrix * viewMatrix * vec4(displaced, 1.0);
  }
`;

const OCEAN_FRAGMENT_SHADER = /* glsl */ `
  uniform float uTime;
  uniform float uWindScale;
  uniform float uLedGlow;
  uniform vec3 uMoonDir;
  uniform vec3 uDeepColor;
  uniform vec3 uShallowColor;
  uniform vec3 uSkyHorizon;
  uniform vec3 uMoonColor;
  uniform vec3 uFoamColor;
  uniform vec3 uSternLightPos;

  varying vec3 vWorldPos;
  varying vec3 vWorldNormal;
  varying float vCrest;

  float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
  }

  float noise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
  }

  void main() {
    vec3 V = normalize(cameraPosition - vWorldPos);
    vec2 uv = vWorldPos.xz;

    // Fine capillary surface ripples for sparkling moonlit glints
    float r1 = noise2(uv * 9.5 + vec2(uTime * 0.45, uTime * 0.18));
    float r2 = noise2(uv * 19.0 + vec2(-uTime * 0.62, uTime * 0.35));
    vec3 microN = normalize(vec3((r1 - 0.5) * 0.16, 1.0, (r2 - 0.5) * 0.16));
    vec3 N = normalize(mix(vWorldNormal, microN, 0.36));

    float ndotv = max(dot(N, V), 0.0);
    float fresnel = pow(1.0 - ndotv, 4.2);

    // Base deep ocean color with moonlit scattering
    vec3 baseWater = mix(uDeepColor, uShallowColor, clamp(0.30 + 0.40 * vCrest + 0.25 * fresnel, 0.0, 1.0));
    vec3 waterCol = mix(baseWater, uSkyHorizon * 1.15, fresnel * 0.72);

    // Crisp silver-blue moonlight specular path & broad sheen
    vec3 L = normalize(uMoonDir);
    vec3 H = normalize(L + V);
    float specSharp = pow(max(dot(N, H), 0.0), 210.0);
    float specBroad = pow(max(dot(N, H), 0.0), 26.0);
    waterCol += uMoonColor * (specSharp * 2.15 + specBroad * 0.28);

    // Warm candlelight stern-lantern reflection shimmering on waves aft of ship!
    vec2 sternDelta = vWorldPos.xz - uSternLightPos.xz;
    float sternDist = length(sternDelta);
    float sternGlow = exp(-sternDist * 3.8) * uLedGlow;
    float shimmer = 0.55 + 0.45 * sin(uv.x * 38.0 + uTime * 4.2 + r1 * 6.0);
    waterCol += vec3(1.0, 0.58, 0.18) * sternGlow * (0.42 + 0.58 * shimmer) * (0.45 + 0.55 * fresnel);

    // Dynamic bow/stern white foam wake & smooth hull waterline collar (zero hard cutoff seam!)
    float ax = vWorldPos.x;
    float az = abs(vWorldPos.z);
    float hullEnvX = smoothstep(-0.44, -0.35, ax) * smoothstep(0.40, 0.32, ax);
    float tHull = clamp((ax + 0.39) / 0.77, 0.0, 1.0);
    float halfBeam = 0.105 * pow(sin(tHull * 3.14159), 0.78) + 0.004;
    float collarDist = abs(az - halfBeam);
    float collarNoise = noise2(vec2(ax * 16.0 + uTime * 2.1, az * 24.0));
    float hullMask = hullEnvX * smoothstep(0.044, 0.004, collarDist) * (0.48 + 0.52 * collarNoise);

    // Bow wave splash crest right at the cutwater entry (X ~ +0.36m)
    float bowDist = length(vec2((ax - 0.365) * 1.4, az * 2.2));
    float bowSplash = smoothstep(0.11, 0.015, bowDist) * (0.55 + 0.45 * noise2(uv * 22.0 + uTime * 3.2));

    // Kelvin V-wake trailing aft (-X) from bow (+0.37m) + stern turbulence plume
    float wakeFoam = 0.0;
    float behindBow = 0.37 - ax;
    if (behindBow > 0.0 && behindBow < 2.8) {
      float wakeSpread = 0.042 + behindBow * 0.27;
      float armDist = abs(az - wakeSpread);
      float armLine = smoothstep(0.058 + behindBow * 0.028, 0.008, armDist);
      float wakeTex = noise2(vec2(ax * 11.0 + uTime * 2.5, az * 15.0));
      float wakeFade = exp(-behindBow * 0.88) * smoothstep(0.0, 0.14, behindBow);
      wakeFoam += armLine * wakeFade * (0.42 + 0.58 * wakeTex);
    }
    float behindStern = -0.37 - ax;
    if (behindStern > -0.04 && behindStern < 1.8) {
      float sternSpread = 0.052 + max(0.0, behindStern) * 0.09;
      float plume = smoothstep(sternSpread, 0.0, az) * exp(-max(0.0, behindStern) * 1.55);
      float plumeTex = noise2(vec2(ax * 13.0 + uTime * 2.8, az * 18.0));
      wakeFoam += plume * (0.38 + 0.62 * plumeTex) * 0.82;
    }

    float crestFoam = smoothstep(0.58, 1.0, vCrest) * noise2(uv * 13.0 + uTime * 0.6) * 0.28 * uWindScale;
    float totalFoam = clamp((hullMask * 0.76 + bowSplash * 0.85 + wakeFoam * 0.66) * (0.45 + 0.55 * uWindScale) + crestFoam, 0.0, 0.90);
    waterCol = mix(waterCol, uFoamColor, totalFoam);

    // Distance atmospheric horizon fade
    float dist = length(vWorldPos.xz);
    float fogT = smoothstep(2.4, 8.8, dist);
    waterCol = mix(waterCol, uSkyHorizon, fogT);

    gl_FragColor = vec4(waterCol, 1.0);
  }
`;

const SKY_VERTEX_SHADER = /* glsl */ `
  varying vec3 vDir;
  void main() {
    vDir = normalize(position);
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const SKY_FRAGMENT_SHADER = /* glsl */ `
  uniform vec3 uZenithColor;
  uniform vec3 uHorizonColor;
  uniform vec3 uMoonDir;
  uniform vec3 uMoonColor;

  varying vec3 vDir;

  void main() {
    vec3 dir = normalize(vDir);
    float elev = clamp(dir.y, 0.0, 1.0);
    vec3 col = mix(uHorizonColor, uZenithColor, pow(elev, 0.52));

    // Soft silver moonlight atmospheric halo around moon direction
    float mDot = max(dot(dir, normalize(uMoonDir)), 0.0);
    col += uMoonColor * (pow(mDot, 16.0) * 0.16 + pow(mDot, 140.0) * 0.42);

    // Subtle moonlit mist band right above sea horizon
    float horizonBand = exp(-abs(dir.y - 0.03) * 18.0);
    col += vec3(0.05, 0.10, 0.18) * horizonBand * (0.45 + 0.55 * pow(mDot, 2.0));

    gl_FragColor = vec4(col, 1.0);
  }
`;

/**
 * Create a soft radial glow texture for the Moon halo and star points.
 */
function createGlowSpriteTexture(innerRgba, outerRgba, size = 128) {
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  const g = ctx.createRadialGradient(size / 2, size / 2, size * 0.04, size / 2, size / 2, size * 0.5);
  g.addColorStop(0.0, innerRgba);
  g.addColorStop(0.32, innerRgba);
  g.addColorStop(1.0, outerRgba);
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, size, size);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export class OceanEnvironment {
  constructor(scene, catalog) {
    this.scene = scene;
    this.s7 = (catalog && catalog.sprint7LivingAnimations) || {};
    this.envCfg = this.s7.stageEnvironmentModes || {};
    this.oceanCfg = (this.envCfg.modes && this.envCfg.modes.ocean) || {};
    this.windCfg = this.s7.windSimulation || {};
    this.waterlineYM = Number(this.s7.waterlineYThreeM ?? 0.095);
    this.active = false;
    this._disposables = [];

    // Moon placed in aft-port sky so crisp reflection path leads directly across ocean toward hero camera!
    this.moonDir = new THREE.Vector3(-0.62, 0.34, -0.71).normalize();

    this.group = new THREE.Group();
    this.group.name = "Sprint7_MoonlightOceanGroup";
    this.group.visible = false;
    this.scene.add(this.group);

    this._buildSkyDomeAndMoon();
    this._buildStarfield();
    this._buildOceanSurface();
  }

  _buildSkyDomeAndMoon() {
    const skyGeo = new THREE.SphereGeometry(14.5, 40, 24);
    this.skyMat = new THREE.ShaderMaterial({
      vertexShader: SKY_VERTEX_SHADER,
      fragmentShader: SKY_FRAGMENT_SHADER,
      side: THREE.BackSide,
      depthWrite: false,
      uniforms: {
        uZenithColor: { value: new THREE.Color(this.oceanCfg.skyZenithHex || "#030712") },
        uHorizonColor: { value: new THREE.Color(this.oceanCfg.skyHorizonHex || "#0a1930") },
        uMoonDir: { value: this.moonDir.clone() },
        uMoonColor: { value: new THREE.Color(this.oceanCfg.moonColorHex || "#dcecff") },
      },
    });
    const skyMesh = new THREE.Mesh(skyGeo, this.skyMat);
    skyMesh.renderOrder = -2;
    this.group.add(skyMesh);
    this._disposables.push(skyGeo, this.skyMat);

    // Crisp glowing Full Moon disc + atmospheric halo
    const moonPos = this.moonDir.clone().multiplyScalar(11.8);
    const moonGeo = new THREE.SphereGeometry(0.46, 28, 20);
    const moonMat = new THREE.MeshBasicMaterial({
      color: new THREE.Color(this.oceanCfg.moonColorHex || "#eef5ff"),
      fog: false,
    });
    this.moonMesh = new THREE.Mesh(moonGeo, moonMat);
    this.moonMesh.position.copy(moonPos);
    this.group.add(this.moonMesh);
    this._disposables.push(moonGeo, moonMat);

    const haloTex = createGlowSpriteTexture("rgba(220,238,255,0.58)", "rgba(120,170,240,0.0)", 128);
    const haloMat = new THREE.SpriteMaterial({
      map: haloTex,
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      fog: false,
    });
    const halo = new THREE.Sprite(haloMat);
    halo.position.copy(moonPos);
    halo.scale.set(3.4, 3.4, 1);
    this.group.add(halo);
    this._disposables.push(haloTex, haloMat);
  }

  _buildStarfield() {
    const count = 420;
    const positions = new Float32Array(count * 3);
    const colors = new Float32Array(count * 3);

    // Deterministic LCG star positions above horizon
    let seed = 171705;
    const rand = () => {
      seed = (seed * 1664525 + 1013904223) >>> 0;
      return seed / 4294967296;
    };

    for (let i = 0; i < count; i += 1) {
      const theta = rand() * Math.PI * 2;
      const elev = 0.08 + Math.pow(rand(), 0.72) * (Math.PI * 0.44);
      const r = 13.0;
      positions[i * 3] = r * Math.cos(elev) * Math.cos(theta);
      positions[i * 3 + 1] = r * Math.sin(elev);
      positions[i * 3 + 2] = r * Math.cos(elev) * Math.sin(theta);

      const tint = 0.75 + 0.25 * rand();
      colors[i * 3] = tint * (0.9 + 0.1 * rand());
      colors[i * 3 + 1] = tint * 0.95;
      colors[i * 3 + 2] = tint;
    }

    const starGeo = new THREE.BufferGeometry();
    starGeo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    starGeo.setAttribute("color", new THREE.BufferAttribute(colors, 3));
    const starMat = new THREE.PointsMaterial({
      size: 0.085,
      vertexColors: true,
      transparent: true,
      opacity: 0.92,
      sizeAttenuation: true,
      depthWrite: false,
      fog: false,
    });
    this.starsPoints = new THREE.Points(starGeo, starMat);
    this.group.add(this.starsPoints);
    this._disposables.push(starGeo, starMat);
  }

  _buildOceanSurface() {
    const waves = this.oceanCfg.gerstnerWaves || [];
    const wVec = (idx, fallback) => {
      const w = waves[idx] || fallback;
      return new THREE.Vector4(
        Number(w.dir[0]),
        Number(w.dir[1]),
        Number(w.amplitudeMm) * 0.001,
        Number(w.wavelengthMm) * 0.001
      );
    };
    const wSpd = (idx, fallback) => Number((waves[idx] && waves[idx].speed) ?? fallback);

    const oceanGeo = new THREE.PlaneGeometry(18.0, 18.0, 144, 144);
    oceanGeo.rotateX(-Math.PI / 2);

    this.oceanMat = new THREE.ShaderMaterial({
      vertexShader: OCEAN_VERTEX_SHADER,
      fragmentShader: OCEAN_FRAGMENT_SHADER,
      uniforms: {
        uTime: { value: 0.0 },
        uWindScale: { value: 0.85 },
        uLedGlow: { value: 1.0 },
        uWave0: { value: wVec(0, { dir: [0.92, 0.39], amplitudeMm: 5.4, wavelengthMm: 640 }) },
        uWave1: { value: wVec(1, { dir: [0.76, -0.65], amplitudeMm: 3.6, wavelengthMm: 410 }) },
        uWave2: { value: wVec(2, { dir: [-0.34, 0.94], amplitudeMm: 2.1, wavelengthMm: 230 }) },
        uWave3: { value: wVec(3, { dir: [0.98, -0.18], amplitudeMm: 1.1, wavelengthMm: 125 }) },
        uWaveSpeeds: { value: new THREE.Vector4(wSpd(0, 1.15), wSpd(1, 1.45), wSpd(2, 1.85), wSpd(3, 2.35)) },
        uMoonDir: { value: this.moonDir.clone() },
        uDeepColor: { value: new THREE.Color(this.oceanCfg.deepWaterHex || "#030d1c") },
        uShallowColor: { value: new THREE.Color(this.oceanCfg.shallowWaterHex || "#0b2847") },
        uSkyHorizon: { value: new THREE.Color(this.oceanCfg.skyHorizonHex || "#0a1930") },
        uMoonColor: { value: new THREE.Color(this.oceanCfg.moonColorHex || "#dcecff") },
        uFoamColor: { value: new THREE.Color(this.oceanCfg.foamColorHex || "#cfe2f5") },
        uSternLightPos: { value: new THREE.Vector3(-0.42, this.waterlineYM, 0.0) },
      },
    });

    this.oceanMesh = new THREE.Mesh(oceanGeo, this.oceanMat);
    // Exact Designed Waterline DWL = 95.0 mm -> Y = 0.095 m!
    this.oceanMesh.position.y = this.waterlineYM;
    this.oceanMesh.receiveShadow = false;
    this.group.add(this.oceanMesh);
    this._disposables.push(oceanGeo, this.oceanMat);
  }

  setActive(isOcean) {
    this.active = Boolean(isOcean);
    this.group.visible = this.active;
  }

  /**
   * Update animated moonlight ocean shader and compute buoyant ship pose centered at DWL.
   */
  update(timeSec, windKnots, ledActive = true) {
    if (!this.active) {
      return { pitchRad: 0.0, rollRad: 0.0, heaveM: 0.0 };
    }
    const windEnv = evaluateWindEnvelope(windKnots, this.windCfg);
    const waveScale = 0.48 + 0.72 * windEnv;
    this.oceanMat.uniforms.uTime.value = timeSec;
    this.oceanMat.uniforms.uWindScale.value = waveScale;
    this.oceanMat.uniforms.uLedGlow.value = ledActive ? 1.0 : 0.0;
    return evaluateShipBuoyancyPose(timeSec, this.oceanCfg, windKnots, this.windCfg);
  }

  dispose() {
    for (const item of this._disposables) {
      if (item && typeof item.dispose === "function") item.dispose();
    }
    this._disposables.length = 0;
    if (this.group.parent) this.group.parent.remove(this.group);
  }
}
