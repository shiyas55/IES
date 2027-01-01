import React, { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

const ALERT_COLORS = {
  TEACHER_IN_CLASS: { wall: 0x10b981, floor: 0xd1fae5, border: 0x059669 },
  SUBSTITUTE_ACTIVE: { wall: 0x06b6d4, floor: 0xcffafe, border: 0x0891b2 },
  NO_TEACHER_ABSENT: { wall: 0xef4444, floor: 0xfee2e2, border: 0xdc2626 },
  NO_TEACHER_UNASSIGNED: { wall: 0xf59e0b, floor: 0xfef3c7, border: 0xd97706 },
  BREAK_TIME: { wall: 0x6366f1, floor: 0xe0e7ff, border: 0x4f46e5 },
  FACILITY_OPEN: { wall: 0x3b82f6, floor: 0xdbeafe, border: 0x2563eb },
};

function makeSchoolBannerTexture(text, subtitle = "MELATTUR · LIVE 3D SCHOOL PLAN") {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 112;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    ctx.fillStyle = "#0a235a";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.strokeStyle = "#facc15";
    ctx.lineWidth = 6;
    ctx.strokeRect(4, 4, canvas.width - 8, canvas.height - 8);
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 28px Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, canvas.width / 2, 42);
    ctx.fillStyle = "#93c5fd";
    ctx.font = "600 17px Segoe UI, sans-serif";
    ctx.fillText(subtitle, canvas.width / 2, 78);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.needsUpdate = true;
  return tex;
}

function getDroneStageLabel(t) {
  if (t < 0.16) return "MAIN GATE & ASSEMBLY ENTRANCE";
  if (t < 0.34) return "GROUND FLOOR · OFFICE, STORE & KG WING";
  if (t < 0.54) return "1ST FLOOR · PRIMARY BLOCK & COMPUTER LAB";
  if (t < 0.74) return "2ND FLOOR · HIGH SCHOOL & SCIENCE LAB";
  if (t < 0.9) return "PLAYGROUND TURF & COURTYARD PANORAMA";
  return "FULL CAMPUS AERIAL OVERVIEW";
}

const School3DCampus = forwardRef(function School3DCampus(
  {
    rooms = [],
    selectedRoomId = "",
    onSelectRoom,
    floorFilter = "ALL", // "ALL" | 0 | 1 | 2
    exploded = false,
    autoRoam = false,
    droneTour = false,
    cameraPreset = { type: "ISO", ts: 0 },
    showLabels = true,
    hudMeta = {},
    onRecordingProgress,
    onRecordingComplete,
  },
  ref
) {
  const mountRef = useRef(null);
  const labelRefs = useRef({});
  const stateRef = useRef({});
  stateRef.current = {
    rooms,
    selectedRoomId,
    floorFilter,
    exploded,
    autoRoam,
    droneTour,
    showLabels,
    hudMeta,
    onSelectRoom,
    onRecordingProgress,
    onRecordingComplete,
  };

  const sceneRefs = useRef(null);
  const recorderRef = useRef(null);
  const [webglError, setWebglError] = useState("");
  const [droneTelemetry, setDroneTelemetry] = useState({ alt: "22m", stage: "ORBIT VIEW" });

  const renderCompositeFrame = (compCtx, compCanvas) => {
    const refs = sceneRefs.current;
    if (!refs || !compCtx) return;
    const glCanvas = refs.renderer.domElement;
    const cw = compCanvas.width;
    const ch = compCanvas.height;

    compCtx.drawImage(glCanvas, 0, 0, cw, ch);

    const meta = stateRef.current.hudMeta || {};
    const counts = meta.counts || {};

    // Top branded header inside recorded video / snapshot
    compCtx.fillStyle = "rgba(10, 35, 90, 0.84)";
    compCtx.fillRect(0, 0, cw, 54);
    compCtx.fillStyle = "#facc15";
    compCtx.fillRect(0, 52, cw, 2);

    compCtx.fillStyle = "#ffffff";
    compCtx.font = "bold 19px Segoe UI, sans-serif";
    compCtx.textAlign = "left";
    compCtx.fillText("IRSHAD ENGLISH SCHOOL, MELATTUR — 3D SCHOOL PLAN", 18, 25);

    compCtx.fillStyle = "#bfdbfe";
    compCtx.font = "600 13px Segoe UI, sans-serif";
    const bellTxt = meta.bellLabel ? `${meta.bellLabel}  |  ${meta.date || ""}` : (meta.date || "");
    compCtx.fillText(bellTxt, 18, 44);

    compCtx.textAlign = "right";
    compCtx.fillStyle = "#ecfdf5";
    compCtx.font = "bold 13px Segoe UI, sans-serif";
    compCtx.fillText(
      `Rooms: ${counts.total_rooms || 0}   In Class: ${counts.teacher_in_class || 0}   Sub: ${counts.substitute_active || 0}   No-Tr Alerts: ${counts.no_teacher_absent || 0}`,
      cw - 18,
      32
    );

    // Bottom drone telemetry strip
    compCtx.fillStyle = "rgba(15, 23, 42, 0.82)";
    compCtx.fillRect(0, ch - 36, cw, 36);
    compCtx.textAlign = "left";
    compCtx.fillStyle = "#38bdf8";
    compCtx.font = "bold 13px Segoe UI, monospace";
    const altM = Math.max(2, Math.round(refs.camera.position.y));
    const tVal = refs.droneProgress || 0;
    compCtx.fillText(
      `DRONE CAM · ALT ${altM}m · ${getDroneStageLabel(tVal)}`,
      18,
      ch - 13
    );

    compCtx.textAlign = "right";
    compCtx.fillStyle = "#f8fafc";
    compCtx.font = "600 12px Segoe UI, sans-serif";
    compCtx.fillText("Local PC Live Campus Twin", cw - 18, ch - 13);
  };

  useImperativeHandle(ref, () => ({
    downloadSnapshot: () => {
      const refs = sceneRefs.current;
      if (!refs) return;
      const glCanvas = refs.renderer.domElement;
      const compCanvas = document.createElement("canvas");
      compCanvas.width = Math.min(1440, glCanvas.width || 1280);
      compCanvas.height = Math.min(900, glCanvas.height || 720);
      const ctx = compCanvas.getContext("2d");
      refs.renderer.render(refs.scene, refs.camera);
      renderCompositeFrame(ctx, compCanvas);
      compCanvas.toBlob((blob) => {
        if (!blob) return;
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `IES_School_3D_Plan_${stateRef.current.hudMeta?.date || "today"}.png`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 4000);
      }, "image/png");
    },
    startDroneVideoRecording: ({ durationSec = 14 } = {}) => {
      const refs = sceneRefs.current;
      if (!refs || typeof MediaRecorder === "undefined") {
        throw new Error("Video recording is not supported in this browser.");
      }
      if (recorderRef.current?.active) return;

      const compCanvas = document.createElement("canvas");
      compCanvas.width = 1280;
      compCanvas.height = 720;
      const compCtx = compCanvas.getContext("2d");

      const stream = compCanvas.captureStream(30);
      const mimeTypes = [
        "video/webm;codecs=vp9",
        "video/webm;codecs=vp8",
        "video/webm",
      ];
      const mimeType = mimeTypes.find((m) => MediaRecorder.isTypeSupported(m)) || "";
      const mr = mimeType
        ? new MediaRecorder(stream, { mimeType, videoBitsPerSecond: 3_500_000 })
        : new MediaRecorder(stream);

      const chunks = [];
      mr.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunks.push(ev.data);
      };

      const startMs = performance.now();
      const totalMs = Math.max(4000, durationSec * 1000);
      refs.droneProgress = 0;

      const recState = {
        active: true,
        mr,
        compCanvas,
        compCtx,
        startMs,
        totalMs,
        timer: 0,
      };
      recorderRef.current = recState;

      mr.onstop = () => {
        recState.active = false;
        clearInterval(recState.timer);
        recorderRef.current = null;
        if (chunks.length > 0) {
          const blob = new Blob(chunks, { type: mimeType || "video/webm" });
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = `IES_School_3D_Drone_Tour_${stateRef.current.hudMeta?.date || "today"}.webm`;
          a.click();
          setTimeout(() => URL.revokeObjectURL(url), 10000);
        }
        if (stateRef.current.onRecordingProgress) stateRef.current.onRecordingProgress(0);
        if (stateRef.current.onRecordingComplete) stateRef.current.onRecordingComplete();
      };

      mr.start(250);
      recState.timer = setInterval(() => {
        const elapsed = performance.now() - startMs;
        const pct = Math.min(100, Math.round((elapsed / totalMs) * 100));
        if (stateRef.current.onRecordingProgress) {
          stateRef.current.onRecordingProgress(pct);
        }
        if (elapsed >= totalMs && mr.state === "recording") {
          mr.stop();
        }
      }, 150);
    },
    stopDroneVideoRecording: () => {
      if (recorderRef.current?.mr && recorderRef.current.mr.state === "recording") {
        recorderRef.current.mr.stop();
      }
    },
  }));

  // Build Three.js renderer + full campus architecture once
  useEffect(() => {
    const container = mountRef.current;
    if (!container) return undefined;

    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        preserveDrawingBuffer: true,
        powerPreference: "high-performance",
      });
    } catch {
      setWebglError("WebGL 3D is unavailable on this browser.");
      return undefined;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(container.clientWidth || 800, container.clientHeight || 520);
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0xdbeafe);
    scene.fog = new THREE.Fog(0xdbeafe, 62, 155);

    const camera = new THREE.PerspectiveCamera(
      46,
      (container.clientWidth || 800) / (container.clientHeight || 520),
      0.2,
      260
    );
    camera.position.set(22, 24, 28);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.07;
    controls.maxPolarAngle = Math.PI / 2 - 0.04;
    controls.minDistance = 8;
    controls.maxDistance = 90;
    controls.target.set(-2, 2.5, 0);

    const hemi = new THREE.HemisphereLight(0xffffff, 0xcbd5e1, 0.95);
    scene.add(hemi);

    const sun = new THREE.DirectionalLight(0xfffbeb, 1.2);
    sun.position.set(28, 46, 26);
    sun.castShadow = true;
    sun.shadow.mapSize.set(1024, 1024);
    sun.shadow.camera.near = 5;
    sun.shadow.camera.far = 120;
    const d = 40;
    sun.shadow.camera.left = -d;
    sun.shadow.camera.right = d;
    sun.shadow.camera.top = d;
    sun.shadow.camera.bottom = -d;
    scene.add(sun);

    // Ground campus lawn + paved plaza
    const lawn = new THREE.Mesh(
      new THREE.BoxGeometry(74, 0.4, 54),
      new THREE.MeshStandardMaterial({ color: 0xbbf7d0, roughness: 0.95 })
    );
    lawn.position.set(-1, -0.35, 0);
    lawn.receiveShadow = true;
    scene.add(lawn);

    const plaza = new THREE.Mesh(
      new THREE.BoxGeometry(56, 0.16, 40),
      new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.85 })
    );
    plaza.position.set(-2, -0.08, 0);
    plaza.receiveShadow = true;
    scene.add(plaza);

    // Perimeter low compound wall
    const wallMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.7 });
    [
      [-1, 0.45, -24, 68, 0.9, 0.4],
      [-35, 0.45, 0, 0.4, 0.9, 48],
      [33, 0.45, 0, 0.4, 0.9, 48],
      [-26, 0.45, 24, 18, 0.9, 0.4],
      [12, 0.45, 24, 42, 0.9, 0.4],
    ].forEach(([wx, wy, wz, ww, wh, wd]) => {
      const m = new THREE.Mesh(new THREE.BoxGeometry(ww, wh, wd), wallMat);
      m.position.set(wx, wy, wz);
      m.receiveShadow = true;
      scene.add(m);
    });

    // Central Assembly Courtyard Path + Stage + Flagpole
    const quad = new THREE.Mesh(
      new THREE.BoxGeometry(4.8, 0.06, 36),
      new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.8 })
    );
    quad.position.set(-11.8, 0.03, 2);
    quad.receiveShadow = true;
    scene.add(quad);

    const stage = new THREE.Mesh(
      new THREE.BoxGeometry(4.6, 0.45, 3.0),
      new THREE.MeshStandardMaterial({ color: 0x1e3a8a, roughness: 0.7 })
    );
    stage.position.set(-11.8, 0.22, -13.5);
    scene.add(stage);

    const flagPole = new THREE.Mesh(
      new THREE.CylinderGeometry(0.06, 0.08, 5.2, 8),
      new THREE.MeshStandardMaterial({ color: 0xe2e8f0, metalness: 0.7 })
    );
    flagPole.position.set(-11.8, 2.8, -13.5);
    scene.add(flagPole);

    const flag = new THREE.Mesh(
      new THREE.BoxGeometry(1.2, 0.7, 0.05),
      new THREE.MeshStandardMaterial({ color: 0xf97316 })
    );
    flag.position.set(-11.15, 4.95, -13.5);
    scene.add(flag);

    // East Playground / Basketball Sports Turf
    const turf = new THREE.Mesh(
      new THREE.BoxGeometry(10.5, 0.08, 16),
      new THREE.MeshStandardMaterial({ color: 0x15803d, roughness: 0.9 })
    );
    turf.position.set(24.5, 0.04, 0);
    turf.receiveShadow = true;
    scene.add(turf);

    const courtLine = new THREE.Mesh(
      new THREE.BoxGeometry(9.2, 0.02, 14.5),
      new THREE.MeshStandardMaterial({ color: 0xfef08a })
    );
    courtLine.position.set(24.5, 0.09, 0);
    const innerTurf = new THREE.Mesh(
      new THREE.BoxGeometry(8.8, 0.03, 14.1),
      new THREE.MeshStandardMaterial({ color: 0x16a34a })
    );
    innerTurf.position.set(24.5, 0.095, 0);
    scene.add(courtLine, innerTurf);

    // School Bus parked near Main Gate
    const busGroup = new THREE.Group();
    busGroup.position.set(3.5, 0.0, 21.2);
    const busBody = new THREE.Mesh(
      new THREE.BoxGeometry(5.2, 1.85, 1.9),
      new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.4 })
    );
    busBody.position.y = 1.15;
    busBody.castShadow = true;
    const busWin = new THREE.Mesh(
      new THREE.BoxGeometry(4.4, 0.65, 1.96),
      new THREE.MeshStandardMaterial({ color: 0x1e293b })
    );
    busWin.position.y = 1.48;
    const wheelGeo = new THREE.CylinderGeometry(0.42, 0.42, 0.3, 12);
    const wheelMat = new THREE.MeshStandardMaterial({ color: 0x0f172a });
    [
      [-1.6, 0.42, 0.92],
      [1.6, 0.42, 0.92],
      [-1.6, 0.42, -0.92],
      [1.6, 0.42, -0.92],
    ].forEach(([wx, wy, wz]) => {
      const w = new THREE.Mesh(wheelGeo, wheelMat);
      w.rotation.x = Math.PI / 2;
      w.position.set(wx, wy, wz);
      busGroup.add(w);
    });
    busGroup.add(busBody, busWin);
    scene.add(busGroup);

    // Staircase Tower connecting Ground -> 1st -> 2nd floor
    const stairGroup = new THREE.Group();
    stairGroup.position.set(-11.8, 0, -18.2);
    const stairShaft = new THREE.Mesh(
      new THREE.BoxGeometry(3.4, 13.8, 3.2),
      new THREE.MeshStandardMaterial({ color: 0x94a3b8, transparent: true, opacity: 0.28 })
    );
    stairShaft.position.y = 6.9;
    stairGroup.add(stairShaft);
    for (let s = 0; s < 16; s++) {
      const step = new THREE.Mesh(
        new THREE.BoxGeometry(2.4, 0.22, 0.6),
        new THREE.MeshStandardMaterial({ color: 0x475569 })
      );
      step.position.set(0, 0.4 + s * 0.8, (s % 4) * 0.45 - 0.6);
      stairGroup.add(step);
    }
    scene.add(stairGroup);

    // Main Entrance Archway Signboard
    const pillarGeo = new THREE.BoxGeometry(0.6, 4.4, 0.6);
    const pillarMat = new THREE.MeshStandardMaterial({ color: 0x0f172a });
    const lp = new THREE.Mesh(pillarGeo, pillarMat);
    lp.position.set(-14.4, 2.2, 23.2);
    const rp = new THREE.Mesh(pillarGeo, pillarMat);
    rp.position.set(-9.2, 2.2, 23.2);
    scene.add(lp, rp);

    const signBoard = new THREE.Mesh(
      new THREE.BoxGeometry(6.6, 1.45, 0.4),
      new THREE.MeshBasicMaterial({ map: makeSchoolBannerTexture("IRSHAD ENGLISH SCHOOL") })
    );
    signBoard.position.set(-11.8, 4.6, 23.2);
    scene.add(signBoard);

    const adminSign = new THREE.Mesh(
      new THREE.BoxGeometry(5.5, 0.9, 0.2),
      new THREE.MeshBasicMaterial({ map: makeSchoolBannerTexture("ADMIN & LAB WING", "OFFICE · STORE · COMP & SCI LAB") })
    );
    adminSign.position.set(-18, 12.2, 0);
    adminSign.rotation.y = Math.PI / 2;
    scene.add(adminSign);

    const acadSign = new THREE.Mesh(
      new THREE.BoxGeometry(8.5, 1.0, 0.25),
      new THREE.MeshBasicMaterial({ map: makeSchoolBannerTexture("ACADEMIC BLOCK", "KG · PRIMARY · HIGH SCHOOL") })
    );
    acadSign.position.set(5.5, 14.5, 14.5);
    scene.add(acadSign);

    // Decorative campus trees
    const trunkMat = new THREE.MeshStandardMaterial({ color: 0x78350f });
    const leafMat = new THREE.MeshStandardMaterial({ color: 0x16a34a, roughness: 0.8 });
    [
      [-31, -20],
      [-31, -4],
      [-31, 14],
      [29, -20],
      [29, 18],
      [-20, 20],
      [15, 20],
    ].forEach(([tx, tz]) => {
      const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.34, 1.9, 8), trunkMat);
      trunk.position.set(tx, 0.95, tz);
      const crown = new THREE.Mesh(new THREE.ConeGeometry(1.5, 3.0, 8), leafMat);
      crown.position.set(tx, 2.8, tz);
      crown.castShadow = true;
      scene.add(trunk, crown);
    });

    // Animated 3D Quadcopter Drone (visible during free orbit)
    const droneGroup = new THREE.Group();
    const droneBody = new THREE.Mesh(
      new THREE.BoxGeometry(1.1, 0.32, 1.1),
      new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.5 })
    );
    const droneCam = new THREE.Mesh(
      new THREE.SphereGeometry(0.22, 10, 10),
      new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x0284c7, emissiveIntensity: 0.8 })
    );
    droneCam.position.set(0, -0.22, 0.3);
    droneGroup.add(droneBody, droneCam);
    const rotors = [];
    [
      [-0.85, 0.22, -0.85],
      [0.85, 0.22, -0.85],
      [-0.85, 0.22, 0.85],
      [0.85, 0.22, 0.85],
    ].forEach(([rx, ry, rz]) => {
      const rotor = new THREE.Mesh(
        new THREE.BoxGeometry(0.95, 0.04, 0.14),
        new THREE.MeshStandardMaterial({ color: 0xfacc15 })
      );
      rotor.position.set(rx, ry, rz);
      droneGroup.add(rotor);
      rotors.push(rotor);
    });
    scene.add(droneGroup);

    const dronePath = new THREE.CatmullRomCurve3(
      [
        new THREE.Vector3(-11.8, 13.5, 34),
        new THREE.Vector3(-11.8, 7.5, 19),
        new THREE.Vector3(-22, 6.8, 6),
        new THREE.Vector3(-17, 10.2, -12),
        new THREE.Vector3(6, 11.2, 17),
        new THREE.Vector3(18, 16.5, -14),
        new THREE.Vector3(26, 20.5, 14),
        new THREE.Vector3(18, 22, 32),
      ],
      true
    );
    const droneLookPath = new THREE.CatmullRomCurve3(
      [
        new THREE.Vector3(-10, 4, 4),
        new THREE.Vector3(-12, 2, -2),
        new THREE.Vector3(-14, 2, 0),
        new THREE.Vector3(-2, 5, 0),
        new THREE.Vector3(2, 6, -2),
        new THREE.Vector3(-2, 9, 0),
        new THREE.Vector3(2, 4, 0),
        new THREE.Vector3(-3, 3, 0),
      ],
      true
    );

    const roomsGroup = new THREE.Group();
    scene.add(roomsGroup);

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let downPt = null;

    const onPointerDown = (e) => {
      downPt = { x: e.clientX, y: e.clientY };
    };
    const onPointerUp = (e) => {
      if (!downPt) return;
      const dx = e.clientX - downPt.x;
      const dy = e.clientY - downPt.y;
      if (Math.hypot(dx, dy) > 8) return;
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(roomsGroup.children, true);
      const hitRoom = hits.find((h) => h.object?.userData?.roomId);
      if (hitRoom && stateRef.current.onSelectRoom) {
        stateRef.current.onSelectRoom(hitRoom.object.userData.roomId);
      }
    };

    renderer.domElement.addEventListener("pointerdown", onPointerDown);
    renderer.domElement.addEventListener("pointerup", onPointerUp);

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || 800;
      const h = container.clientHeight || 520;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    const ro = new ResizeObserver(onResize);
    ro.observe(container);

    sceneRefs.current = {
      renderer,
      scene,
      camera,
      controls,
      roomsGroup,
      beacons: [],
      roomAnchors: {},
      targetGoal: null,
      posGoal: null,
      droneProgress: 0,
    };

    let rafId = 0;
    const clock = new THREE.Clock();
    const projVec = new THREE.Vector3();
    let lastHudUpdate = 0;

    const animate = () => {
      rafId = requestAnimationFrame(animate);
      const elapsed = clock.getElapsedTime();
      const refs = sceneRefs.current;
      if (!refs) return;

      for (const r of rotors) r.rotation.y += 0.45;
      const propT = (elapsed * 0.065) % 1;
      const dronePt = dronePath.getPointAt(propT);
      droneGroup.position.copy(dronePt);
      droneGroup.lookAt(droneLookPath.getPointAt(propT));

      if (stateRef.current.droneTour) {
        droneGroup.visible = false;
        let t = (elapsed * 0.071) % 1;
        if (recorderRef.current?.active) {
          const recElapsed = performance.now() - recorderRef.current.startMs;
          t = Math.min(0.999, recElapsed / recorderRef.current.totalMs);
        }
        refs.droneProgress = t;
        camera.position.copy(dronePath.getPointAt(t));
        controls.target.copy(droneLookPath.getPointAt(t));
      } else {
        droneGroup.visible = true;
        if (refs.posGoal && refs.targetGoal) {
          camera.position.lerp(refs.posGoal, 0.08);
          controls.target.lerp(refs.targetGoal, 0.1);
          if (camera.position.distanceTo(refs.posGoal) < 0.25) {
            refs.posGoal = null;
            refs.targetGoal = null;
          }
        } else if (stateRef.current.autoRoam) {
          const angle = elapsed * 0.22;
          const radius = 32;
          camera.position.x = controls.target.x + Math.cos(angle) * radius;
          camera.position.z = controls.target.z + Math.sin(angle) * radius;
          camera.position.y = 18 + Math.sin(elapsed * 0.45) * 4.5;
        }
      }

      if (elapsed - lastHudUpdate > 0.25) {
        lastHudUpdate = elapsed;
        setDroneTelemetry({
          alt: `${Math.max(2, Math.round(camera.position.y))}m`,
          stage: stateRef.current.droneTour ? getDroneStageLabel(refs.droneProgress) : "FREE 3D ORBIT",
        });
      }

      for (const b of refs.beacons) {
        const s = 1 + Math.sin(elapsed * 5.2) * 0.28;
        b.scale.set(s, s, s);
      }

      controls.update();
      renderer.render(scene, camera);

      if (recorderRef.current?.active && recorderRef.current.compCtx) {
        renderCompositeFrame(recorderRef.current.compCtx, recorderRef.current.compCanvas);
      }

      const w = container.clientWidth || 800;
      const h = container.clientHeight || 520;
      for (const r of stateRef.current.rooms) {
        const el = labelRefs.current[r.id];
        const anchor = refs.roomAnchors[r.id];
        if (!el) continue;
        if (!anchor || !stateRef.current.showLabels) {
          el.style.display = "none";
          continue;
        }
        projVec.copy(anchor).project(camera);
        if (projVec.z > 1 || projVec.z < -1) {
          el.style.display = "none";
          continue;
        }
        const sx = (projVec.x * 0.5 + 0.5) * w;
        const sy = (-projVec.y * 0.5 + 0.5) * h;
        if (sx < -60 || sx > w + 60 || sy < -40 || sy > h + 40) {
          el.style.display = "none";
          continue;
        }
        el.style.display = "block";
        el.style.transform = `translate3d(${sx.toFixed(1)}px, ${sy.toFixed(1)}px, 0) translate(-50%, -100%)`;
      }
    };
    animate();

    return () => {
      cancelAnimationFrame(rafId);
      if (recorderRef.current?.mr && recorderRef.current.mr.state === "recording") {
        recorderRef.current.mr.stop();
      }
      ro.disconnect();
      renderer.domElement.removeEventListener("pointerdown", onPointerDown);
      renderer.domElement.removeEventListener("pointerup", onPointerUp);
      controls.dispose();
      renderer.dispose();
    };
  }, []);

  // Rebuild 3D room meshes when rooms / floor / selection / exploded state updates
  useEffect(() => {
    const refs = sceneRefs.current;
    if (!refs) return;
    const { roomsGroup } = refs;

    while (roomsGroup.children.length > 0) {
      roomsGroup.remove(roomsGroup.children[0]);
    }
    refs.beacons = [];
    refs.roomAnchors = {};

    const floorStep = exploded ? 7.6 : 4.6;
    const visibleRooms = rooms.filter(
      (r) => floorFilter === "ALL" || Number(r.floor) === Number(floorFilter)
    );

    const floorsPresent = [...new Set(visibleRooms.map((r) => Number(r.floor)))].sort();
    for (const fl of floorsPresent) {
      if (fl === 0) continue;
      const deckY = fl * floorStep - 0.12;
      const deck = new THREE.Mesh(
        new THREE.BoxGeometry(47, 0.16, 32),
        new THREE.MeshStandardMaterial({
          color: 0xf8fafc,
          transparent: true,
          opacity: 0.42,
        })
      );
      deck.position.set(-1.5, deckY, 0);
      roomsGroup.add(deck);
    }

    const pillarMat = new THREE.MeshStandardMaterial({ color: 0x64748b });
    const topH = Math.max(1, floorsPresent.length) * floorStep;
    [
      [-21, -13],
      [-21, 13],
      [-8, -12],
      [-8, 12],
      [19, -12],
      [19, 12],
    ].forEach(([px, pz]) => {
      const col = new THREE.Mesh(new THREE.BoxGeometry(0.35, topH, 0.35), pillarMat);
      col.position.set(px, topH / 2, pz);
      roomsGroup.add(col);
    });

    const deskGeo = new THREE.BoxGeometry(0.68, 0.42, 0.48);
    const deskMat = new THREE.MeshStandardMaterial({ color: 0xd97706 });
    const podiumMat = new THREE.MeshStandardMaterial({ color: 0x334155 });
    const boardMat = new THREE.MeshStandardMaterial({ color: 0x166534 });
    const bodyMat = new THREE.MeshStandardMaterial({ color: 0x1d4ed8 });
    const headMat = new THREE.MeshStandardMaterial({ color: 0xfdba74 });
    const monitorMat = new THREE.MeshStandardMaterial({
      color: 0x06b6d4,
      emissive: 0x0891b2,
      emissiveIntensity: 0.65,
    });

    for (const r of visibleRooms) {
      const fl = Number(r.floor || 0);
      const baseY = fl * floorStep;
      const palette = ALERT_COLORS[r.alert_state] || ALERT_COLORS.FACILITY_OPEN;
      const isSelected = r.id === selectedRoomId;
      const roomH = 3.2;

      const group = new THREE.Group();
      group.position.set(Number(r.pos_x || 0), baseY, Number(r.pos_z || 0));

      const w = Number(r.width || 5.6);
      const d = Number(r.depth || 5.0);

      const tile = new THREE.Mesh(
        new THREE.BoxGeometry(w, 0.16, d),
        new THREE.MeshStandardMaterial({
          color: isSelected ? 0xfef08a : palette.floor,
          roughness: 0.7,
        })
      );
      tile.position.y = 0.08;
      tile.receiveShadow = true;
      tile.userData = { roomId: r.id };
      group.add(tile);

      const glass = new THREE.Mesh(
        new THREE.BoxGeometry(w, roomH, d),
        new THREE.MeshStandardMaterial({
          color: palette.wall,
          transparent: true,
          opacity: isSelected ? 0.42 : r.alert_state === "NO_TEACHER_ABSENT" ? 0.36 : 0.22,
          roughness: 0.25,
        })
      );
      glass.position.y = roomH / 2 + 0.12;
      glass.userData = { roomId: r.id };
      group.add(glass);

      const trim = new THREE.Mesh(
        new THREE.BoxGeometry(w + 0.14, 0.26, d + 0.14),
        new THREE.MeshStandardMaterial({
          color: isSelected ? 0x1d4ed8 : palette.border,
          emissive: isSelected ? 0x1d4ed8 : palette.border,
          emissiveIntensity: r.alert_state === "NO_TEACHER_ABSENT" ? 0.55 : 0.18,
        })
      );
      trim.position.y = 0.16;
      trim.userData = { roomId: r.id };
      group.add(trim);

      if (r.room_type === "CLASSROOM") {
        const board = new THREE.Mesh(new THREE.BoxGeometry(w * 0.55, 0.9, 0.12), boardMat);
        board.position.set(0, 1.5, -d / 2 + 0.2);
        group.add(board);

        const podium = new THREE.Mesh(new THREE.BoxGeometry(1.1, 0.72, 0.55), podiumMat);
        podium.position.set(0, 0.5, -d / 2 + 0.95);
        group.add(podium);

        for (let row = 0; row < 3; row++) {
          for (let col = -1; col <= 1; col++) {
            const desk = new THREE.Mesh(deskGeo, deskMat);
            desk.position.set(col * (w * 0.26), 0.35, -0.3 + row * 1.15);
            group.add(desk);
          }
        }

        if (r.alert_state === "TEACHER_IN_CLASS" || r.alert_state === "SUBSTITUTE_ACTIVE") {
          const torso = new THREE.Mesh(
            new THREE.CylinderGeometry(0.22, 0.26, 0.95, 10),
            r.alert_state === "SUBSTITUTE_ACTIVE"
              ? new THREE.MeshStandardMaterial({ color: 0x0891b2 })
              : bodyMat
          );
          torso.position.set(0.85, 0.72, -d / 2 + 0.9);
          const head = new THREE.Mesh(new THREE.SphereGeometry(0.2, 12, 12), headMat);
          head.position.set(0.85, 1.38, -d / 2 + 0.9);
          group.add(torso, head);
        }
      } else if (r.room_type === "LAB") {
        for (const side of [-1.2, 1.2]) {
          const bench = new THREE.Mesh(new THREE.BoxGeometry(1.0, 0.65, d * 0.68), podiumMat);
          bench.position.set(side, 0.45, 0);
          group.add(bench);
          for (let k = -1; k <= 1; k++) {
            const item = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.35, 0.14), monitorMat);
            item.position.set(side, 0.95, k * 1.4);
            group.add(item);
          }
        }
      } else {
        const table = new THREE.Mesh(new THREE.BoxGeometry(w * 0.48, 0.7, 1.0), podiumMat);
        table.position.set(0, 0.48, 0);
        group.add(table);
        if (r.room_type === "STORE" || r.room_type === "LIBRARY") {
          const shelf = new THREE.Mesh(
            new THREE.BoxGeometry(w * 0.7, 1.8, 0.45),
            new THREE.MeshStandardMaterial({ color: r.room_type === "STORE" ? 0x0284c7 : 0x92400e })
          );
          shelf.position.set(0, 1.0, -d / 2 + 0.45);
          group.add(shelf);
        }
      }

      if (r.alert_state === "NO_TEACHER_ABSENT" || r.alert_state === "NO_TEACHER_UNASSIGNED") {
        const beaconColor = r.alert_state === "NO_TEACHER_ABSENT" ? 0xef4444 : 0xf59e0b;
        const beacon = new THREE.Mesh(
          new THREE.SphereGeometry(0.42, 14, 14),
          new THREE.MeshStandardMaterial({
            color: beaconColor,
            emissive: beaconColor,
            emissiveIntensity: 0.95,
          })
        );
        beacon.position.set(0, roomH + 0.65, 0);
        beacon.userData = { roomId: r.id };
        group.add(beacon);
        refs.beacons.push(beacon);
      }

      roomsGroup.add(group);
      refs.roomAnchors[r.id] = new THREE.Vector3(
        Number(r.pos_x || 0),
        baseY + roomH + 0.35,
        Number(r.pos_z || 0)
      );
    }
  }, [rooms, selectedRoomId, floorFilter, exploded]);

  // Camera presets & Fly-To room trigger
  useEffect(() => {
    const refs = sceneRefs.current;
    if (!refs || !cameraPreset?.ts) return;
    if (cameraPreset.type === "ISO") {
      refs.posGoal = new THREE.Vector3(24, 24, 30);
      refs.targetGoal = new THREE.Vector3(-2, 2.5, 0);
    } else if (cameraPreset.type === "TOP") {
      refs.posGoal = new THREE.Vector3(-2, 48, 0.1);
      refs.targetGoal = new THREE.Vector3(-2, 0, 0);
    } else if (cameraPreset.type === "GATE") {
      refs.posGoal = new THREE.Vector3(-11.8, 10.5, 36);
      refs.targetGoal = new THREE.Vector3(-8, 2.5, 0);
    } else if (cameraPreset.type === "FOCUS" && cameraPreset.room) {
      const r = cameraPreset.room;
      const floorStep = exploded ? 7.6 : 4.6;
      const ry = Number(r.floor || 0) * floorStep + 1.5;
      const rx = Number(r.pos_x || 0);
      const rz = Number(r.pos_z || 0);
      refs.targetGoal = new THREE.Vector3(rx, ry, rz);
      refs.posGoal = new THREE.Vector3(rx + 8.5, ry + 8.5, rz + 10.5);
    }
  }, [cameraPreset, exploded]);

  if (webglError) {
    return (
      <div className="h-[460px] flex items-center justify-center bg-slate-900 text-slate-200 rounded-xl p-6 text-center text-sm">
        {webglError}
      </div>
    );
  }

  return (
    <div className="relative w-full h-[460px] sm:h-[540px] lg:h-[600px] rounded-xl overflow-hidden border border-slate-200 bg-slate-100 select-none">
      <div ref={mountRef} className="w-full h-full touch-none" />

      {/* Top-Left Live Drone Telemetry Badge */}
      <div className="pointer-events-none absolute top-2.5 left-2.5 flex items-center gap-2 px-2.5 py-1 rounded-lg bg-slate-900/80 text-white text-[10px] font-mono backdrop-blur-xs">
        <span className={`w-2 h-2 rounded-full ${droneTour ? "bg-red-500 animate-ping" : "bg-sky-400"}`} />
        <span>ALT {droneTelemetry.alt}</span>
        <span className="text-sky-300 font-semibold">{droneTelemetry.stage}</span>
      </div>

      {/* Projected 2D room labels */}
      <div className="pointer-events-none absolute inset-0 overflow-hidden">
        {rooms.map((r) => {
          const isAlert = r.alert_state === "NO_TEACHER_ABSENT";
          const isUnassigned = r.alert_state === "NO_TEACHER_UNASSIGNED";
          const isSub = r.alert_state === "SUBSTITUTE_ACTIVE";
          const isSelected = r.id === selectedRoomId;
          const effName = r.effective_teacher?.full_name;
          return (
            <button
              key={r.id}
              ref={(el) => {
                labelRefs.current[r.id] = el;
              }}
              type="button"
              onClick={() => onSelectRoom && onSelectRoom(r.id)}
              style={{ display: "none" }}
              className={`pointer-events-auto absolute top-0 left-0 px-2 py-1 rounded-lg text-[10px] leading-tight shadow-md border transition-colors ${
                isSelected
                  ? "bg-blue-700 text-white border-yellow-300 ring-2 ring-yellow-300 z-20"
                  : isAlert
                  ? "bg-red-600 text-white border-red-200 animate-pulse z-10"
                  : isUnassigned
                  ? "bg-amber-500 text-white border-amber-200 z-10"
                  : isSub
                  ? "bg-cyan-700 text-white border-cyan-200"
                  : "bg-slate-900/85 text-white border-white/25 hover:bg-slate-900"
              }`}
            >
              <div className="font-bold whitespace-nowrap">{r.name}</div>
              <div className="text-[9px] opacity-95 whitespace-nowrap">
                {isAlert
                  ? `NO TEACHER (${r.scheduled_teacher?.full_name || "Leave"})`
                  : isUnassigned
                  ? "No Teacher Set"
                  : isSub
                  ? `Sub: ${effName}`
                  : effName || (r.room_type === "CLASSROOM" ? "Free" : r.subject)}
                {r.student_stats?.total > 0
                  ? ` · P:${r.student_stats.present}/A:${r.student_stats.absent}`
                  : ""}
              </div>
            </button>
          );
        })}
      </div>

      {/* Bottom Legend HUD */}
      <div className="pointer-events-none absolute bottom-2.5 left-2.5 right-2.5 flex flex-wrap items-center justify-between gap-2">
        <div className="pointer-events-auto flex flex-wrap items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-900/80 text-white text-[10px] backdrop-blur-xs">
          <span className="inline-flex items-center gap-1">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-400" /> Teacher in Class
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="w-2.5 h-2.5 rounded-full bg-red-500" /> Leave / No Teacher
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="w-2.5 h-2.5 rounded-full bg-cyan-400" /> Substitute
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="w-2.5 h-2.5 rounded-full bg-amber-400" /> Unassigned
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="w-2.5 h-2.5 rounded-full bg-blue-400" /> Labs / Office / Store
          </span>
        </div>
        <div className="px-2.5 py-1 rounded-lg bg-slate-900/75 text-slate-200 text-[10px]">
          Drag to Rotate · Pinch / Scroll to Zoom · Click Room to Inspect
        </div>
      </div>
    </div>
  );
});

export default School3DCampus;
