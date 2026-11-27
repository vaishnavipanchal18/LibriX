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

  const width = container.clientWidth || 560;
  const height = container.clientHeight || 460;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 100);
  camera.position.set(0, 1.4, 5.4);

  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setSize(width, height);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  container.innerHTML = "";
  container.appendChild(renderer.domElement);

  const ambient = new THREE.AmbientLight(0xffffff, 0.8);
  scene.add(ambient);
  const keyLight = new THREE.PointLight(0x6366f1, 2.2, 20);
  keyLight.position.set(3, 4, 4);
  scene.add(keyLight);
  const cyanLight = new THREE.PointLight(0x06b6d4, 1.8, 20);
  cyanLight.position.set(-3, -2, 3);
  scene.add(cyanLight);

  // Floating open book group
  const bookGroup = new THREE.Group();
  const coverMat = new THREE.MeshStandardMaterial({ color: 0x4f46e5, roughness: 0.35, metalness: 0.25 });
  const pageMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.7 });

  const leftWing = new THREE.Mesh(new THREE.BoxGeometry(1.45, 0.08, 2.0), coverMat);
  leftWing.position.set(-0.74, 0, 0);
  leftWing.rotation.z = 0.22;
  const rightWing = new THREE.Mesh(new THREE.BoxGeometry(1.45, 0.08, 2.0), coverMat);
  rightWing.position.set(0.74, 0, 0);
  rightWing.rotation.z = -0.22;

  const leftPage = new THREE.Mesh(new THREE.BoxGeometry(1.32, 0.09, 1.86), pageMat);
  leftPage.position.set(-0.71, 0.06, 0);
  leftPage.rotation.z = 0.22;
  const rightPage = new THREE.Mesh(new THREE.BoxGeometry(1.32, 0.09, 1.86), pageMat);
  rightPage.position.set(0.71, 0.06, 0);
  rightPage.rotation.z = -0.22;

  bookGroup.add(leftWing, rightWing, leftPage, rightPage);
  bookGroup.rotation.x = 0.35;
  scene.add(bookGroup);

  // Glowing data particles emerging from pages
  const isMobile = window.innerWidth < 768;
  const particleCount = prefersReducedMotion() ? 40 : isMobile ? 90 : 220;
  const positions = new Float32Array(particleCount * 3);
  for (let i = 0; i < particleCount; i++) {
    positions[i * 3] = (Math.random() - 0.5) * 5.2;
    positions[i * 3 + 1] = Math.random() * 3.2 - 0.8;
    positions[i * 3 + 2] = (Math.random() - 0.5) * 3.5;
  }
  const pGeo = new THREE.BufferGeometry();
  pGeo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  const pMat = new THREE.PointsMaterial({ color: 0x06b6d4, size: 0.055, transparent: true, opacity: 0.85 });
  const particles = new THREE.Points(pGeo, pMat);
  scene.add(particles);

  let mouseX = 0;
  let mouseY = 0;
  let isVisible = true;
  let rafId = null;

  const onPointerMove = (e) => {
    const rect = container.getBoundingClientRect();
    mouseX = ((e.clientX - rect.left) / rect.width - 0.5) * 0.6;
    mouseY = ((e.clientY - rect.top) / rect.height - 0.5) * 0.4;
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
      bookGroup.position.y = Math.sin(t * 1.4) * 0.14;
      bookGroup.rotation.y = Math.sin(t * 0.5) * 0.28 + mouseX;
      bookGroup.rotation.x = 0.35 + mouseY * 0.5;
      particles.rotation.y = t * 0.08;
    }
    renderer.render(scene, camera);
  }
  rafId = requestAnimationFrame(animate);

  const onResize = () => {
    const w = container.clientWidth || 560;
    const h = container.clientHeight || 460;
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
  if (!container || typeof THREE === "undefined" || !isWebGLAvailable()) {
    return;
  }

  const width = container.clientWidth || 900;
  const height = container.clientHeight || 360;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 100);
  camera.position.set(0, 1.5, 9.2);

  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setSize(width, height);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  container.innerHTML = "";
  container.appendChild(renderer.domElement);

  scene.add(new THREE.AmbientLight(0xffffff, 0.85));
  const dir = new THREE.DirectionalLight(0xffffff, 1.2);
  dir.position.set(4, 6, 5);
  scene.add(dir);

  const nodes = [
    { key: "sources", label: "Official Datasets & Live API", x: -4.2, color: 0x06b6d4 },
    { key: "outbox", label: "PostgreSQL Outbox", x: -2.1, color: 0x6366f1 },
    { key: "kafka", label: "Apache Kafka (KRaft Partitions)", x: 0, color: 0xa855f7 },
    { key: "consumer", label: "Python Stream Consumers", x: 2.1, color: 0x10b981 },
    { key: "analytics", label: "Analytics & ML Engine", x: 4.2, color: 0xf59e0b },
  ];

  const meshes = [];
  nodes.forEach((n) => {
    const geo = new THREE.BoxGeometry(1.1, 1.1, 1.1);
    const mat = new THREE.MeshStandardMaterial({ color: n.color, roughness: 0.3, metalness: 0.3 });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.position.set(n.x, 0, 0);
    mesh.userData = n;
    scene.add(mesh);
    meshes.push(mesh);
  });

  // Animated flowing event spheres
  const pulseSpheres = [];
  for (let i = 0; i < 6; i++) {
    const s = new THREE.Mesh(
      new THREE.SphereGeometry(0.12, 12, 12),
      new THREE.MeshBasicMaterial({ color: 0x06b6d4 })
    );
    s.userData = { offset: i * 1.4 };
    scene.add(s);
    pulseSpheres.push(s);
  }

  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  container.addEventListener("click", (ev) => {
    const rect = container.getBoundingClientRect();
    pointer.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
    pointer.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
    raycaster.setFromCamera(pointer, camera);
    const hits = raycaster.intersectObjects(meshes);
    if (hits.length > 0 && onNodeSelect) {
      onNodeSelect(hits[0].object.userData);
    }
  });

  let isVisible = true;
  const observer = new IntersectionObserver((entries) => {
    isVisible = entries[0]?.isIntersecting ?? true;
  });
  observer.observe(container);

  function animate(t) {
    requestAnimationFrame(animate);
    if (!isVisible) return;
    if (!prefersReducedMotion()) {
      const sec = t * 0.001;
      meshes.forEach((m, idx) => {
        m.rotation.y = sec * 0.4 + idx * 0.3;
      });
      pulseSpheres.forEach((s) => {
        const progress = ((sec * 1.3 + s.userData.offset) % 8.4) - 4.2;
        s.position.set(progress, Math.sin(progress * 1.5) * 0.25, 0.7);
      });
    }
    renderer.render(scene, camera);
  }
  requestAnimationFrame(animate);
}
