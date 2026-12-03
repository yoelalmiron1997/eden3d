// © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados.
// Impresora de cama móvil estilo "A1 mini" (genérica, sin marcas) para ver una placa de
// llaveros como queda en la impresora. Coordenadas del motor: milímetros, z hacia arriba,
// (0, 0, 0) en el centro de la superficie de la placa; y crece hacia atrás.
import * as THREE from "three";

const MAT = {};
function mat(key, opts) {
  if (!MAT[key]) MAT[key] = new THREE.MeshStandardMaterial(opts);
  return MAT[key];
}

// textura de la placa PEI texturada: granulado fino y las marcas de esquina
function texturaPlaca(cama) {
  const n = 1024;
  const cv = document.createElement("canvas");
  cv.width = cv.height = n;
  const c = cv.getContext("2d");
  c.fillStyle = "#2a2723";
  c.fillRect(0, 0, n, n);
  // granulado: puntitos dorados y oscuros (la PEI texturada brilla apenas)
  let s = 7;
  const rnd = () => ((s = (s * 16807) % 2147483647) / 2147483647);
  for (let i = 0; i < 60000; i++) {
    const v = rnd();
    c.fillStyle = v < 0.5 ? `rgba(196,160,96,${0.05 + rnd() * 0.10})` : `rgba(0,0,0,${0.10 + rnd() * 0.15})`;
    c.fillRect(rnd() * n, rnd() * n, 1.6, 1.6);
  }
  const mm = n / cama;
  // marcas de las esquinas (sirven para ver el borde útil de la cama)
  c.strokeStyle = "rgba(220,200,160,0.55)";
  c.lineWidth = Math.max(2, 0.6 * mm);
  const m = 4 * mm, L = 14 * mm;
  for (const [x, y, dx, dy] of [[m, m, 1, 1], [n - m, m, -1, 1], [m, n - m, 1, -1], [n - m, n - m, -1, -1]]) {
    c.beginPath();
    c.moveTo(x + dx * L, y);
    c.lineTo(x, y);
    c.lineTo(x, y + dy * L);
    c.stroke();
  }
  // grilla tenue cada 10 mm
  c.strokeStyle = "rgba(220,200,160,0.07)";
  c.lineWidth = 1;
  for (let k = 10; k < cama; k += 10) {
    const p = k * mm;
    c.beginPath(); c.moveTo(p, 0); c.lineTo(p, n); c.stroke();
    c.beginPath(); c.moveTo(0, p); c.lineTo(n, p); c.stroke();
  }
  c.fillStyle = "rgba(220,200,160,0.45)";
  c.font = `${Math.round(4.5 * mm)}px system-ui, sans-serif`;
  c.textAlign = "center";
  c.fillText(`${cama} × ${cama} mm`, n / 2, n - 6 * mm);
  const t = new THREE.CanvasTexture(cv);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return t;
}

function caja(w, d, h, m, x, y, z, name) {
  const g = new THREE.Mesh(new THREE.BoxGeometry(w, d, h), m);
  g.position.set(x, y, z + h / 2);
  if (name) g.name = name;
  return g;
}

// rectángulo redondeado extruido (la placa y la cama)
function losa(w, d, r, h, m) {
  const s = new THREE.Shape();
  const x = -w / 2, y = -d / 2;
  s.moveTo(x + r, y);
  s.lineTo(x + w - r, y); s.quadraticCurveTo(x + w, y, x + w, y + r);
  s.lineTo(x + w, y + d - r); s.quadraticCurveTo(x + w, y + d, x + w - r, y + d);
  s.lineTo(x + r, y + d); s.quadraticCurveTo(x, y + d, x, y + d - r);
  s.lineTo(x, y + r); s.quadraticCurveTo(x, y, x + r, y);
  const g = new THREE.ExtrudeGeometry(s, { depth: h, bevelEnabled: false, curveSegments: 6 });
  return new THREE.Mesh(g, m);
}

/** La impresora con su placa de `cama` mm. Devuelve un grupo; la superficie de la placa en z = 0. */
export function buildImpresora(cama = 180) {
  const g = new THREE.Group();
  g.name = "IMPRESORA";
  const blanco = mat("blanco", { color: 0xe9e9e6, roughness: 0.55 });
  const gris = mat("gris", { color: 0x3a3d42, roughness: 0.6, metalness: 0.1 });
  const alu = mat("alu", { color: 0xb9bcc0, roughness: 0.35, metalness: 0.6 });
  const negro = mat("negro", { color: 0x1b1c1f, roughness: 0.7 });

  // placa (PEI texturada) con la lengüeta adelante
  const tex = texturaPlaca(cama);
  const caraPlaca = new THREE.MeshStandardMaterial({ map: tex, roughness: 0.85, metalness: 0.15 });
  const placa = losa(cama, cama, 5, 1, [caraPlaca, mat("cantoPlaca", { color: 0x8a7552, roughness: 0.5, metalness: 0.5 })]);
  // UV de la tapa: de 0..1 sobre la placa
  const uv = placa.geometry.attributes.uv, pos = placa.geometry.attributes.position;
  for (let i = 0; i < uv.count; i++) uv.setXY(i, pos.getX(i) / cama + 0.5, pos.getY(i) / cama + 0.5);
  placa.position.z = -1;
  placa.name = "PLACA";
  g.add(placa);
  const lengueta = losa(28, 16, 4, 1, caraPlaca);
  lengueta.position.set(0, -cama / 2 - 3, -1);
  g.add(lengueta);

  // cama (aluminio) y el carro del eje Y
  const cama0 = losa(cama + 8, cama + 8, 6, 5, alu);
  cama0.position.z = -6;
  g.add(cama0);
  g.add(caja(cama * 0.7, cama * 0.8, 10, gris, 0, 0, -16));

  // base larga (la cama corre de adelante para atrás)
  const largo = cama * 2.05, ancho = cama + 70, alto = 46;
  const base = losa(ancho, largo, 14, alto, blanco);
  base.position.set(-18, 0, -16 - alto);
  g.add(base);
  g.add(caja(cama * 0.55, largo - 30, 3.6, negro, 0, 0, -19));          // ranura del eje Y (asoma 0,6 mm)
  // patas
  for (const [x, y] of [[-ancho / 2 + 4, -largo / 2 + 18], [ancho / 2 - 40, -largo / 2 + 18],
    [-ancho / 2 + 4, largo / 2 - 18], [ancho / 2 - 40, largo / 2 - 18]]) {
    const p = new THREE.Mesh(new THREE.CylinderGeometry(9, 10, 8, 20), negro);
    p.rotation.x = Math.PI / 2;
    p.position.set(x, y, -16 - alto - 4);
    g.add(p);
  }

  // columna del eje Z a la izquierda, con la pantallita al frente
  const zx = -cama / 2 - 42, alturaZ = cama * 1.75;
  g.add(caja(44, 56, alturaZ, blanco, zx, cama * 0.1, -16));
  g.add(caja(3, 40, alturaZ - 30, negro, zx + 22, cama * 0.1, 0));          // guía
  const pantalla = caja(36, 2, 26, negro, zx, cama * 0.1 - 29, 18);
  g.add(pantalla);
  g.add(caja(30, 1, 20, mat("pantalla", { color: 0x2d6a5f, emissive: 0x14302b, roughness: 0.3 }), zx, cama * 0.1 - 30.2, 21));

  // brazo del eje X (en voladizo sobre la placa) con el cabezal estacionado a la derecha
  const zb = cama * 0.95;
  g.add(caja(cama + 70, 30, 34, gris, zx + 22 + (cama + 70) / 2, cama * 0.1, zb));
  const cabezal = caja(54, 52, 72, blanco, cama / 2 + 8, cama * 0.1 - 40, zb - 30);
  g.add(cabezal);
  g.add(caja(46, 2, 50, negro, cama / 2 + 8, cama * 0.1 - 66.5, zb - 18));
  const pico = new THREE.Mesh(new THREE.ConeGeometry(4, 10, 16), alu);
  pico.rotation.x = -Math.PI / 2;
  pico.position.set(cama / 2 + 8, cama * 0.1 - 40, zb - 35);
  g.add(pico);
  // tubo del filamento
  const curva = new THREE.CatmullRomCurve3([new THREE.Vector3(cama / 2 + 8, cama * 0.1 - 40, zb + 42),
    new THREE.Vector3(cama / 2 - 20, cama * 0.1, zb + 120), new THREE.Vector3(zx, cama * 0.1 + 30, alturaZ - 10)]);
  g.add(new THREE.Mesh(new THREE.TubeGeometry(curva, 40, 2.2, 10), mat("tubo", { color: 0xf2f2f2, roughness: 0.3, transparent: true, opacity: 0.85 })));

  g.traverse((o) => { if (o.isMesh) { o.castShadow = o.name !== "PLACA"; o.receiveShadow = true; o.userData.impresora = true; } });
  return g;
}
