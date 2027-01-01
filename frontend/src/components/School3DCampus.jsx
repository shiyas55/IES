import React, { useEffect, useRef, useState } from "react";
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

function makeSchoolBannerTexture(text) {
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
    ctx.font = "600 18px Segoe UI, sans-serif";
    ctx.fillText("MELATTUR · LIVE 3D SCHOOL PLAN", canvas.width / 2, 78);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.needsUpdate = true;
  return tex;
}

export default function School3DCampus({
  rooms = [],
  selectedRoomId = "",
  onSelectRoom,
  floorFilter = "ALL", // "ALL" | 0 | 1 | 2
  exploded = false,
  autoRoam = false,
  cameraPreset = { type: "ISO", ts: 0 },
  showLabels = true,
}) {
  const mountRef = useRef(null);
  const labelRefs = useRef({});
  const stateRef = useRef({
    rooms,
    selectedRoomId,
    floorFilter,
    exploded,
    autoRoam,
    showLabels,
    onSelectRoom,
  });
  stateRef.current = {
    rooms,
    selectedRoomId,
    floorFilter,
    exploded,
    autoRoam,
    showLabels,
    onSelectRoom,
  };

  const sceneRefs = useRef(null);
  const [webglError, setWebglError] = useState("");

  // Build Three.js renderer + static campus courtyard once
  useEffect(() => {
    const container = mountRef.current;
    if (!container) return undefined;

    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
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
    scene.background = new THREE.Color(0xeef4fb);
    scene.fog = new THREE.Fog(0xeef4fb, 55, 130);

    const camera = new THREE.PerspectiveCamera(
      46,
      (container.clientWidth || 800) / (container.clientHeight || 520),
      0.2,
      240
    );
    camera.position.set(22, 24, 28);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.07;
    controls.maxPolarAngle = Math.PI / 2 - 0.04;
    controls.minDistance = 8;
    controls.maxDistance = 85;
    controls.target.set(-2, 2.5, 0);

    // Lighting
    const hemi = new THREE.HemisphereLight(0xffffff, 0xcbd5e1, 0.95);
    scene.add(hemi);

    const sun = new THREE.DirectionalLight(0xfffbeb, 1.15);
    sun.position.set(26, 42, 24);
    sun.castShadow = true;
    sun.shadow.mapSize.set(1024, 1024);
    sun.shadow.camera.near = 5;
    sun.shadow.camera.far = 110;
    const d = 34;
    sun.shadow.camera.left = -d;
    sun.shadow.camera.right = d;
    sun.shadow.camera.top = d;
    sun.shadow.camera.bottom = -d;
    scene.add(sun);

    // Ground campus lawn + courtyard
    const lawnGeo = new THREE.BoxGeometry(64, 0.4, 48);
    const lawnMat = new THREE.MeshStandardMaterial({ color: 0xdcfce7, roughness: 0.95 });
    const lawn = new THREE.Mesh(lawnGeo, lawnMat);
    lawn.position.set(-2, -0.35, 0);
    lawn.receiveShadow = true;
    scene.add(lawn);

    const plazaGeo = new THREE.BoxGeometry(48, 0.16, 36);
    const plazaMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.85 });
    const plaza = new THREE.Mesh(plazaGeo, plazaMat);
    plaza.position.set(-2, -0.08, 0);
    plaza.receiveShadow = true;
    scene.add(plaza);

    // Central Assembly Courtyard Path
    const quadGeo = new THREE.BoxGeometry(4.2, 0.06, 28);
    const quadMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.8 });
    const quad = new THREE.Mesh(quadGeo, quadMat);
    quad.position.set(-11.8, 0.03, 0);
    quad.receiveShadow = true;
    scene.add(quad);

    // Entrance Archway Signboard
    const pillarGeo = new THREE.BoxGeometry(0.55, 4.2, 0.55);
    const pillarMat = new THREE.MeshStandardMaterial({ color: 0x0f172a });
    const lp = new THREE.Mesh(pillarGeo, pillarMat);
    lp.position.set(-14.2, 2.1, 16.5);
    const rp = new THREE.Mesh(pillarGeo, pillarMat);
    rp.position.set(-9.4, 2.1, 16.5);
    scene.add(lp, rp);

    const signGeo = new THREE.BoxGeometry(6.2, 1.35, 0.35);
    const signTex = makeSchoolBannerTexture("IRSHAD ENGLISH SCHOOL");
    const signMat = new THREE.MeshBasicMaterial({ map: signTex });
    const signBoard = new THREE.Mesh(signGeo, signMat);
    signBoard.position.set(-11.8, 4.4, 16.5);
    scene.add(signBoard);

    // Decorative campus trees
    const trunkMat = new THREE.MeshStandardMaterial({ color: 0x78350f });
    const leafMat = new THREE.MeshStandardMaterial({ color: 0x16a34a, roughness: 0.8 });
    [
      [-26, -18],
      [-26, 0],
      [-26, 18],
      [22, -18],
      [22, 18],
      [-11.8, -16],
    ].forEach(([tx, tz]) => {
      const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.25, 0.32, 1.8, 8), trunkMat);
      trunk.position.set(tx, 0.9, tz);
      const crown = new THREE.Mesh(new THREE.ConeGeometry(1.4, 2.8, 8), leafMat);
      crown.position.set(tx, 2.7, tz);
      crown.castShadow = true;
      scene.add(trunk, crown);
    });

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
      if (Math.hypot(dx, dy) > 8) return; // drag/orbit, not click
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
    };

    let rafId = 0;
    const clock = new THREE.Clock();
    const projVec = new THREE.Vector3();

    const animate = () => {
      rafId = requestAnimationFrame(animate);
      const elapsed = clock.getElapsedTime();
      const refs = sceneRefs.current;
      if (!refs) return;

      // Smooth preset / focus camera transition
      if (refs.posGoal && refs.targetGoal) {
        camera.position.lerp(refs.posGoal, 0.08);
        controls.target.lerp(refs.targetGoal, 0.1);
        if (camera.position.distanceTo(refs.posGoal) < 0.25) {
          refs.posGoal = null;
          refs.targetGoal = null;
        }
      } else if (stateRef.current.autoRoam) {
        const angle = elapsed * 0.22;
        const radius = 31;
        camera.position.x = controls.target.x + Math.cos(angle) * radius;
        camera.position.z = controls.target.z + Math.sin(angle) * radius;
        camera.position.y = 18 + Math.sin(elapsed * 0.45) * 4.5;
      }

      // Pulse red alert beacons on No-Teacher rooms
      for (const b of refs.beacons) {
        const s = 1 + Math.sin(elapsed * 5.2) * 0.28;
        b.scale.set(s, s, s);
      }

      controls.update();
      renderer.render(scene, camera);

      // Update projected 2D overlay labels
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

    // Subtle floor deck plates for visible floors
    const floorsPresent = [...new Set(visibleRooms.map((r) => Number(r.floor)))].sort();
    for (const fl of floorsPresent) {
      if (fl === 0) continue;
      const deckY = fl * floorStep - 0.12;
      const deck = new THREE.Mesh(
        new THREE.BoxGeometry(45, 0.14, 30),
        new THREE.MeshStandardMaterial({
          color: 0xf8fafc,
          transparent: true,
          opacity: 0.38,
        })
      );
      deck.position.set(-2, deckY, 0);
      roomsGroup.add(deck);
    }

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

      // Floor tile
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

      // Translucent architectural glass walls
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

      // Solid glowing perimeter base trim + wireframe edge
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

      // Miniature room interior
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

        // Teacher avatar standing in class when Present / Substitute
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
        for (let side of [-1.2, 1.2]) {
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
        // Office / Store / Principal / Library table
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

      // Red pulsing beacon when NO TEACHER / ON LEAVE!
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
      refs.posGoal = new THREE.Vector3(22, 24, 28);
      refs.targetGoal = new THREE.Vector3(-2, 2.5, 0);
    } else if (cameraPreset.type === "TOP") {
      refs.posGoal = new THREE.Vector3(-2, 46, 0.1);
      refs.targetGoal = new THREE.Vector3(-2, 0, 0);
    } else if (cameraPreset.type === "GATE") {
      refs.posGoal = new THREE.Vector3(-11.8, 10.5, 33);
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

      {/* Projected 3D floating room badges */}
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
}
