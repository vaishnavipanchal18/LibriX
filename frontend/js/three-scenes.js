/**
 * LibriX Interactive 3D WebGL Scenes (Three.js)
 * Implements reduced-motion, offscreen pause, mobile particle reduction, and graceful WebGL fallback.
 */

function prefersReducedMotion() {
  return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function isWebGLAvailable() {
  try {
    const canvas = document.createElement("canvas");
    return !!(window.WebGLRenderingContext && (canvas.getContext("webgl") || canvas.getContext("experimental-webgl")));
  } catch {
    return false;
  }
}

export function initHeroBookScene(containerId) {
  const container = document.getElementById(containerId);
  if (!container) return;

  if (typeof THREE === "undefined" || !isWebGLAvailable()) {
    container.innerHTML = `<div class="lx-empty-state" style="height:100%;display:grid;place-items:center;">
      <div><strong>LibriX 3D Knowledge Engine</strong><p style="margin:0.5rem 0 0;">WebGL preview unavailable; all analytics and catalog features remain fully accessible.</p></div>
    </div>`;
    return;
  }

  const width  = container.clientWidth  || 560;
  const height = container.clientHeight || 480;

  const scene  = new THREE.Scene();
  // Deep space background gradient via fog
  scene.background = new THREE.Color(0x060d1f);
  scene.fog = new THREE.FogExp2(0x060d1f, 0.045);

  const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 120);
  camera.position.set(0, 1.4, 6.2);

  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setSize(width, height);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.shadowMap.enabled = true;
  container.innerHTML = "";
  container.appendChild(renderer.domElement);

  // ── Lighting ──────────────────────────────────────────────
  scene.add(new THREE.AmbientLight(0x1a2040, 1.2));

  const keyLight = new THREE.PointLight(0x6366f1, 5.5, 18);
  keyLight.position.set(3.5, 5, 4.5);
  keyLight.castShadow = true;
  scene.add(keyLight);

  const cyanLight = new THREE.PointLight(0x06b6d4, 4.5, 18);
  cyanLight.position.set(-4, 2, 3.5);
  scene.add(cyanLight);

  const rimLight = new THREE.PointLight(0xa855f7, 3.0, 20);
  rimLight.position.set(0, -3, -4);
  scene.add(rimLight);

  const fillLight = new THREE.PointLight(0x0ea5e9, 2.5, 15);
  fillLight.position.set(0, 4, 2);
  scene.add(fillLight);

  // ── Open Book Group ───────────────────────────────────────
  const bookGroup = new THREE.Group();

  const coverMat    = new THREE.MeshStandardMaterial({ color: 0x1e1b4b, roughness: 0.28, metalness: 0.65, envMapIntensity: 1.2 });
  const coverGlowMat = new THREE.MeshStandardMaterial({ color: 0x312e81, roughness: 0.3,  metalness: 0.5, emissive: 0x1e1b4b, emissiveIntensity: 0.3 });
  const spineMat    = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.35, metalness: 0.7 });
  const pageMat     = new THREE.MeshStandardMaterial({ color: 0xf1f5f9, roughness: 0.9 });
  const pageEdgeMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.95 });
  const ribbonMat   = new THREE.MeshStandardMaterial({ color: 0x06b6d4, emissive: 0x06b6d4, emissiveIntensity: 1.2, metalness: 0.3 });
  const goldMat     = new THREE.MeshStandardMaterial({ color: 0xf59e0b, emissive: 0xd97706, emissiveIntensity: 0.6, metalness: 0.8, roughness: 0.2 });

  // Spine cylinder
  const spine = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.12, 2.3, 20), spineMat);
  spine.rotation.x = Math.PI / 2;
  spine.position.set(0, -0.06, 0);
  spine.castShadow = true;
  bookGroup.add(spine);

  // Left cover (open, spread)
  const leftCover = new THREE.Mesh(new THREE.BoxGeometry(1.65, 0.075, 2.3), coverMat);
  leftCover.position.set(-0.84, 0.02, 0);
  leftCover.rotation.z = 0.24;
  leftCover.castShadow = true;
  leftCover.receiveShadow = true;

  // Right cover
  const rightCover = new THREE.Mesh(new THREE.BoxGeometry(1.65, 0.075, 2.3), coverGlowMat);
  rightCover.position.set(0.84, 0.02, 0);
  rightCover.rotation.z = -0.24;
  rightCover.castShadow = true;
  bookGroup.add(leftCover, rightCover);

  // Page stacks (4 layers each side)
  for (let layer = 0; layer < 5; layer++) {
    const w    = 1.52 - layer * 0.025;
    const yOff = 0.09 + layer * 0.03;
    const mat  = layer >= 3 ? pageMat : pageEdgeMat;
    const zSz  = 2.14 - layer * 0.02;

    const lp = new THREE.Mesh(new THREE.BoxGeometry(w, 0.022, zSz), mat);
    lp.position.set(-0.78, yOff, 0);
    lp.rotation.z = 0.24 - layer * 0.012;
    const rp = new THREE.Mesh(new THREE.BoxGeometry(w, 0.022, zSz), mat);
    rp.position.set(0.78, yOff, 0);
    rp.rotation.z = -0.24 + layer * 0.012;
    bookGroup.add(lp, rp);
  }

  // Gold clasp / binding detail
  [-0.65, 0.65].forEach((x) => {
    const clasp = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.08, 0.08), goldMat);
    clasp.position.set(x, 0.22, 1.1);
    bookGroup.add(clasp);
  });

  // Glowing cyan bookmark ribbon
  const ribbon = new THREE.Mesh(new THREE.BoxGeometry(0.07, 0.03, 2.5), ribbonMat);
  ribbon.position.set(0.2, 0.18, 0.1);
  ribbon.rotation.z = -0.18;
  bookGroup.add(ribbon);

  bookGroup.position.set(0, 0.1, 0);
  bookGroup.rotation.x = 0.4;
  bookGroup.castShadow = true;
  scene.add(bookGroup);

  // ── Holographic Data Rings ────────────────────────────────
  const rings = [];
  const ringDefs = [
    { r: 2.3,  t: 0.016, color: 0x06b6d4, opacity: 0.55, rx: Math.PI / 2.2, ry: 0 },
    { r: 2.65, t: 0.011, color: 0xa855f7, opacity: 0.40, rx: Math.PI / 3.0, ry: 0.5 },
    { r: 3.0,  t: 0.008, color: 0x6366f1, opacity: 0.25, rx: Math.PI / 4.0, ry: -0.3 },
  ];
  ringDefs.forEach((def) => {
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(def.r, def.t, 14, 120),
      new THREE.MeshBasicMaterial({ color: def.color, transparent: true, opacity: def.opacity })
    );
    ring.rotation.x = def.rx;
    ring.rotation.y = def.ry;
    scene.add(ring);
    rings.push(ring);
  });

  // ── Floating Data-Node Spheres ────────────────────────────
  const nodeDefs = [
    { pos: [-2.4, 1.6, -0.5], color: 0x06b6d4, r: 0.14 },
    { pos: [ 2.6, 0.9, -0.3], color: 0xa855f7, r: 0.11 },
    { pos: [-1.5,-1.2,  0.4], color: 0x10b981, r: 0.10 },
    { pos: [ 1.8, 2.0,  0.6], color: 0xf59e0b, r: 0.09 },
    { pos: [-3.0, 0.2, -0.8], color: 0x6366f1, r: 0.08 },
    { pos: [ 0.5,-2.0, -0.5], color: 0xef4444, r: 0.07 },
  ];
  const dataNodes = nodeDefs.map(({ pos, color, r }) => {
    const mesh = new THREE.Mesh(
      new THREE.SphereGeometry(r, 16, 16),
      new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 1.5, metalness: 0.3 })
    );
    mesh.position.set(...pos);
    mesh.userData.baseY = pos[1];
    mesh.userData.phase = Math.random() * Math.PI * 2;
    scene.add(mesh);
    return mesh;
  });

  // Connecting lines from book to data nodes
  const lineMat = new THREE.LineBasicMaterial({ color: 0x06b6d4, transparent: true, opacity: 0.18 });
  dataNodes.forEach((node) => {
    const pts = [new THREE.Vector3(0, 0.15, 0), node.position.clone()];
    const geo = new THREE.BufferGeometry().setFromPoints(pts);
    scene.add(new THREE.Line(geo, lineMat));
  });

  // ── Particle Field ────────────────────────────────────────
  const isMobile = window.innerWidth < 768;
  const pCount   = prefersReducedMotion() ? 80 : isMobile ? 180 : 380;
  const pPos     = new Float32Array(pCount * 3);
  const pColors  = new Float32Array(pCount * 3);
  const palette  = [new THREE.Color(0x06b6d4), new THREE.Color(0x6366f1), new THREE.Color(0xa855f7), new THREE.Color(0x0ea5e9)];

  for (let i = 0; i < pCount; i++) {
    pPos[i * 3]     = (Math.random() - 0.5) * 10;
    pPos[i * 3 + 1] = (Math.random() - 0.5) * 7;
    pPos[i * 3 + 2] = (Math.random() - 0.5) * 8;
    const col = palette[i % palette.length];
    pColors[i * 3] = col.r; pColors[i * 3 + 1] = col.g; pColors[i * 3 + 2] = col.b;
  }
  const pGeo = new THREE.BufferGeometry();
  pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
  pGeo.setAttribute("color",    new THREE.BufferAttribute(pColors, 3));
  const pMat     = new THREE.PointsMaterial({ size: 0.06, vertexColors: true, transparent: true, opacity: 0.9 });
  const particles = new THREE.Points(pGeo, pMat);
  scene.add(particles);

  let mouseX = 0;
  let mouseY = 0;
  let isVisible = true;
  let rafId = null;

  const onPointerMove = (e) => {
    const rect = container.getBoundingClientRect();
    mouseX = ((e.clientX - rect.left) / rect.width - 0.5) * 0.55;
    mouseY = ((e.clientY - rect.top) / rect.height - 0.5) * 0.35;
  };
  container.addEventListener("pointermove", onPointerMove);

  const observer = new IntersectionObserver((entries) => {
    isVisible = entries[0]?.isIntersecting ?? true;
  });
  observer.observe(container);

  function animate(time) {
    rafId = requestAnimationFrame(animate);
    if (!isVisible) return;
    if (!prefersReducedMotion()) {
      const t = time * 0.001;
      // Book floating + mouse parallax
      bookGroup.position.y = 0.1 + Math.sin(t * 1.3) * 0.14;
      bookGroup.rotation.y = Math.sin(t * 0.4) * 0.3 + mouseX * 0.8;
      bookGroup.rotation.x = 0.4 + mouseY * 0.35;

      // Rings orbit at different speeds
      rings[0].rotation.z =  t * 0.24;
      rings[1].rotation.z = -t * 0.17;
      rings[2].rotation.z =  t * 0.11;

      // Data nodes bob independently
      dataNodes.forEach((node) => {
        node.position.y = node.userData.baseY + Math.sin(t * 1.1 + node.userData.phase) * 0.12;
        node.rotation.y = t * 0.5;
      });

      // Particles slow drift
      particles.rotation.y =  t * 0.055;
      particles.rotation.x =  t * 0.018;

      // Key light orbit for dynamic shadows
      keyLight.position.x = Math.sin(t * 0.3) * 4;
      keyLight.position.z = Math.cos(t * 0.3) * 4;
    }
    renderer.render(scene, camera);
  }
  rafId = requestAnimationFrame(animate);

  const onResize = () => {
    const w = container.clientWidth || 560;
    const h = container.clientHeight || 480;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
  };
  window.addEventListener("resize", onResize);

  return () => {
    if (rafId) cancelAnimationFrame(rafId);
    observer.disconnect();
    window.removeEventListener("resize", onResize);
    container.removeEventListener("pointermove", onPointerMove);
    pGeo.dispose();
    pMat.dispose();
    renderer.dispose();
  };
}

export function initKafkaPipelineScene(containerId, onNodeSelect) {
  const container = document.getElementById(containerId);
  if (!container) return;
  if (typeof THREE === "undefined" || !isWebGLAvailable()) {
    container.innerHTML = `<div class="lx-empty-state">WebGL unavailable. See component breakdown below.</div>`;
    return;
  }

  container.style.position = "relative";
  const width = container.clientWidth || 960;
  const height = container.clientHeight || 420;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
  camera.position.set(0, 2.3, 10.2);
  camera.lookAt(0, 0, 0);

  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setSize(width, height);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  container.innerHTML = "";
  container.appendChild(renderer.domElement);

  scene.add(new THREE.AmbientLight(0xe2e8f0, 0.85));
  const dir = new THREE.DirectionalLight(0xffffff, 1.2);
  dir.position.set(4, 8, 6);
  scene.add(dir);

  // Subtle floor grid for architectural depth
  const grid = new THREE.GridHelper(16, 24, 0x334155, 0x1e293b);
  grid.position.y = -1.35;
  scene.add(grid);

  const nodes = [
    { key: "sources", label: "1. Datasets & FastAPI", sub: "Seattle / Princeton / Live Loans", pos: new THREE.Vector3(-5.2, 0.1, 0), color: 0x06b6d4 },
    { key: "outbox", label: "2. PostgreSQL Outbox", sub: "ACID streaming.outbox_events", pos: new THREE.Vector3(-2.6, 0.1, 0), color: 0x6366f1 },
    { key: "kafka", label: "3. Kafka KRaft Broker", sub: "3 Partitions (P0, P1, P2)", pos: new THREE.Vector3(0, 0.1, 0), color: 0xa855f7, isKafka: true },
    { key: "consumer", label: "4. Stream Consumers", sub: "Idempotent Deduplication", pos: new THREE.Vector3(2.6, 0.1, 0), color: 0x10b981 },
    { key: "analytics", label: "5. Analytics & 75:25 ML", sub: "PostgreSQL + Dashboards", pos: new THREE.Vector3(5.2, 0.1, 0), color: 0xf59e0b },
    { key: "dlq", label: "Dead-Letter Topic", sub: "library.dead-letter.v1", pos: new THREE.Vector3(0, -1.05, 1.5), color: 0xef4444 },
  ];

  const interactiveMeshes = [];
  const labelLayer = document.createElement("div");
  labelLayer.style.cssText = "position:absolute;inset:0;pointer-events:none;overflow:hidden;";
  container.appendChild(labelLayer);

  const labelEls = [];

  nodes.forEach((n) => {
    const group = new THREE.Group();
    group.position.copy(n.pos);

    if (n.isKafka) {
      // Render 3 distinct partition slabs inside Kafka cluster
      [-0.42, 0, 0.42].forEach((zOff) => {
        const slab = new THREE.Mesh(
          new THREE.BoxGeometry(1.35, 0.28, 0.32),
          new THREE.MeshStandardMaterial({ color: n.color, roughness: 0.25, metalness: 0.4 })
        );
        slab.position.set(0, 0, zOff);
        slab.userData = n;
        group.add(slab);
        interactiveMeshes.push(slab);
      });
    } else {
      const size = n.key === "dlq" ? [1.2, 0.45, 0.65] : [1.05, 0.85, 0.85];
      const mesh = new THREE.Mesh(
        new THREE.BoxGeometry(...size),
        new THREE.MeshStandardMaterial({ color: n.color, roughness: 0.3, metalness: 0.35 })
      );
      mesh.userData = n;
      group.add(mesh);
      interactiveMeshes.push(mesh);
    }
    scene.add(group);

    const lbl = document.createElement("div");
    lbl.style.cssText = "position:absolute;transform:translate(-50%,-100%);background:rgba(8,12,23,0.86);border:1px solid rgba(148,163,184,0.28);border-radius:8px;padding:4px 8px;color:#F8FAFC;font-size:11px;white-space:nowrap;text-align:center;";
    lbl.innerHTML = `<strong>${n.label}</strong><div style="font-size:10px;color:#94A3B8;">${n.sub}</div>`;
    labelLayer.appendChild(lbl);
    labelEls.push({ el: lbl, worldPos: n.pos.clone().add(new THREE.Vector3(0, 0.72, 0)) });
  });

  // Curved connection pipelines between main stages + DLQ branch
  const mainCurve = new THREE.CatmullRomCurve3(nodes.slice(0, 5).map((n) => n.pos));
  const mainTube = new THREE.Mesh(
    new THREE.TubeGeometry(mainCurve, 64, 0.045, 8, false),
    new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.45 })
  );
  scene.add(mainTube);

  const dlqCurve = new THREE.CatmullRomCurve3([nodes[2].pos, nodes[5].pos]);
  const dlqTube = new THREE.Mesh(
    new THREE.TubeGeometry(dlqCurve, 20, 0.03, 8, false),
    new THREE.MeshBasicMaterial({ color: 0xef4444, transparent: true, opacity: 0.45 })
  );
  scene.add(dlqTube);

  // Flowing event packets along the main pipeline curve
  const packets = [];
  for (let i = 0; i < 8; i++) {
    const p = new THREE.Mesh(
      new THREE.SphereGeometry(0.11, 12, 12),
      new THREE.MeshBasicMaterial({ color: 0x06b6d4 })
    );
    p.userData = { t: i / 8 };
    scene.add(p);
    packets.push(p);
  }

  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  container.addEventListener("click", (ev) => {
    const rect = container.getBoundingClientRect();
    pointer.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
    pointer.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
    raycaster.setFromCamera(pointer, camera);
    const hits = raycaster.intersectObjects(interactiveMeshes);
    if (hits.length > 0 && onNodeSelect) {
      onNodeSelect(hits[0].object.userData);
    }
  });

  let isVisible = true;
  const observer = new IntersectionObserver((entries) => {
    isVisible = entries[0]?.isIntersecting ?? true;
  });
  observer.observe(container);

  function updateLabels() {
    const w = container.clientWidth || width;
    const h = container.clientHeight || height;
    labelEls.forEach(({ el, worldPos }) => {
      const projected = worldPos.clone().project(camera);
      const x = (projected.x * 0.5 + 0.5) * w;
      const y = (-projected.y * 0.5 + 0.5) * h;
      el.style.left = `${x}px`;
      el.style.top = `${y}px`;
    });
  }

  function animate(time) {
    requestAnimationFrame(animate);
    if (!isVisible) return;
    if (!prefersReducedMotion()) {
      const dt = 0.0028;
      packets.forEach((p) => {
        p.userData.t = (p.userData.t + dt) % 1;
        const pt = mainCurve.getPointAt(p.userData.t);
        p.position.copy(pt);
      });
      camera.position.x = Math.sin(time * 0.0003) * 0.45;
      camera.lookAt(0, -0.1, 0);
    }
    updateLabels();
    renderer.render(scene, camera);
  }
  requestAnimationFrame(animate);
}
