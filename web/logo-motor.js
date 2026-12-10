// © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados.
// Motor de "Llavero desde tu logo": todo en el navegador, sin Pyodide.
// Logo redondo tipo sticker → paleta (k-means) → aro original afuera → grilla de 0,1 mm por
// color (sin manchitas sueltas) → un campo suave por color → contornos interpolados (marching
// squares sobre el campo, no escalones) → simplificados → earcut → extrusión → 3MF / STL.
// El disco y el agujero salen de círculos exactos. Así el slicer recibe curvas lisas, con
// pocos vértices, y no hace retracciones por cada escalón de la grilla.
// El frente va arriba y el dorso contra la cama, espejado para que se lea al dar vuelta.

/* earcut 2.2.4 — ISC License — Copyright (c) 2016, Mapbox (https://github.com/mapbox/earcut).
   Permission to use, copy, modify, and/or distribute this software for any purpose with or without
   fee is hereby granted, provided that the above copyright notice and this permission notice appear
   in all copies. THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES. */
const earcut = (function () {
'use strict';

function earcut(data, holeIndices, dim) {

    dim = dim || 2;

    var hasHoles = holeIndices && holeIndices.length,
        outerLen = hasHoles ? holeIndices[0] * dim : data.length,
        outerNode = linkedList(data, 0, outerLen, dim, true),
        triangles = [];

    if (!outerNode || outerNode.next === outerNode.prev) return triangles;

    var minX, minY, maxX, maxY, x, y, invSize;

    if (hasHoles) outerNode = eliminateHoles(data, holeIndices, outerNode, dim);

    // if the shape is not too simple, we'll use z-order curve hash later; calculate polygon bbox
    if (data.length > 80 * dim) {
        minX = maxX = data[0];
        minY = maxY = data[1];

        for (var i = dim; i < outerLen; i += dim) {
            x = data[i];
            y = data[i + 1];
            if (x < minX) minX = x;
            if (y < minY) minY = y;
            if (x > maxX) maxX = x;
            if (y > maxY) maxY = y;
        }

        // minX, minY and invSize are later used to transform coords into integers for z-order calculation
        invSize = Math.max(maxX - minX, maxY - minY);
        invSize = invSize !== 0 ? 32767 / invSize : 0;
    }

    earcutLinked(outerNode, triangles, dim, minX, minY, invSize, 0);

    return triangles;
}

// create a circular doubly linked list from polygon points in the specified winding order
function linkedList(data, start, end, dim, clockwise) {
    var i, last;

    if (clockwise === (signedArea(data, start, end, dim) > 0)) {
        for (i = start; i < end; i += dim) last = insertNode(i, data[i], data[i + 1], last);
    } else {
        for (i = end - dim; i >= start; i -= dim) last = insertNode(i, data[i], data[i + 1], last);
    }

    if (last && equals(last, last.next)) {
        removeNode(last);
        last = last.next;
    }

    return last;
}

// eliminate colinear or duplicate points
function filterPoints(start, end) {
    if (!start) return start;
    if (!end) end = start;

    var p = start,
        again;
    do {
        again = false;

        if (!p.steiner && (equals(p, p.next) || area(p.prev, p, p.next) === 0)) {
            removeNode(p);
            p = end = p.prev;
            if (p === p.next) break;
            again = true;

        } else {
            p = p.next;
        }
    } while (again || p !== end);

    return end;
}

// main ear slicing loop which triangulates a polygon (given as a linked list)
function earcutLinked(ear, triangles, dim, minX, minY, invSize, pass) {
    if (!ear) return;

    // interlink polygon nodes in z-order
    if (!pass && invSize) indexCurve(ear, minX, minY, invSize);

    var stop = ear,
        prev, next;

    // iterate through ears, slicing them one by one
    while (ear.prev !== ear.next) {
        prev = ear.prev;
        next = ear.next;

        if (invSize ? isEarHashed(ear, minX, minY, invSize) : isEar(ear)) {
            // cut off the triangle
            triangles.push(prev.i / dim | 0);
            triangles.push(ear.i / dim | 0);
            triangles.push(next.i / dim | 0);

            removeNode(ear);

            // skipping the next vertex leads to less sliver triangles
            ear = next.next;
            stop = next.next;

            continue;
        }

        ear = next;

        // if we looped through the whole remaining polygon and can't find any more ears
        if (ear === stop) {
            // try filtering points and slicing again
            if (!pass) {
                earcutLinked(filterPoints(ear), triangles, dim, minX, minY, invSize, 1);

            // if this didn't work, try curing all small self-intersections locally
            } else if (pass === 1) {
                ear = cureLocalIntersections(filterPoints(ear), triangles, dim);
                earcutLinked(ear, triangles, dim, minX, minY, invSize, 2);

            // as a last resort, try splitting the remaining polygon into two
            } else if (pass === 2) {
                splitEarcut(ear, triangles, dim, minX, minY, invSize);
            }

            break;
        }
    }
}

// check whether a polygon node forms a valid ear with adjacent nodes
function isEar(ear) {
    var a = ear.prev,
        b = ear,
        c = ear.next;

    if (area(a, b, c) >= 0) return false; // reflex, can't be an ear

    // now make sure we don't have other points inside the potential ear
    var ax = a.x, bx = b.x, cx = c.x, ay = a.y, by = b.y, cy = c.y;

    // triangle bbox; min & max are calculated like this for speed
    var x0 = ax < bx ? (ax < cx ? ax : cx) : (bx < cx ? bx : cx),
        y0 = ay < by ? (ay < cy ? ay : cy) : (by < cy ? by : cy),
        x1 = ax > bx ? (ax > cx ? ax : cx) : (bx > cx ? bx : cx),
        y1 = ay > by ? (ay > cy ? ay : cy) : (by > cy ? by : cy);

    var p = c.next;
    while (p !== a) {
        if (p.x >= x0 && p.x <= x1 && p.y >= y0 && p.y <= y1 &&
            pointInTriangle(ax, ay, bx, by, cx, cy, p.x, p.y) &&
            area(p.prev, p, p.next) >= 0) return false;
        p = p.next;
    }

    return true;
}

function isEarHashed(ear, minX, minY, invSize) {
    var a = ear.prev,
        b = ear,
        c = ear.next;

    if (area(a, b, c) >= 0) return false; // reflex, can't be an ear

    var ax = a.x, bx = b.x, cx = c.x, ay = a.y, by = b.y, cy = c.y;

    // triangle bbox; min & max are calculated like this for speed
    var x0 = ax < bx ? (ax < cx ? ax : cx) : (bx < cx ? bx : cx),
        y0 = ay < by ? (ay < cy ? ay : cy) : (by < cy ? by : cy),
        x1 = ax > bx ? (ax > cx ? ax : cx) : (bx > cx ? bx : cx),
        y1 = ay > by ? (ay > cy ? ay : cy) : (by > cy ? by : cy);

    // z-order range for the current triangle bbox;
    var minZ = zOrder(x0, y0, minX, minY, invSize),
        maxZ = zOrder(x1, y1, minX, minY, invSize);

    var p = ear.prevZ,
        n = ear.nextZ;

    // look for points inside the triangle in both directions
    while (p && p.z >= minZ && n && n.z <= maxZ) {
        if (p.x >= x0 && p.x <= x1 && p.y >= y0 && p.y <= y1 && p !== a && p !== c &&
            pointInTriangle(ax, ay, bx, by, cx, cy, p.x, p.y) && area(p.prev, p, p.next) >= 0) return false;
        p = p.prevZ;

        if (n.x >= x0 && n.x <= x1 && n.y >= y0 && n.y <= y1 && n !== a && n !== c &&
            pointInTriangle(ax, ay, bx, by, cx, cy, n.x, n.y) && area(n.prev, n, n.next) >= 0) return false;
        n = n.nextZ;
    }

    // look for remaining points in decreasing z-order
    while (p && p.z >= minZ) {
        if (p.x >= x0 && p.x <= x1 && p.y >= y0 && p.y <= y1 && p !== a && p !== c &&
            pointInTriangle(ax, ay, bx, by, cx, cy, p.x, p.y) && area(p.prev, p, p.next) >= 0) return false;
        p = p.prevZ;
    }

    // look for remaining points in increasing z-order
    while (n && n.z <= maxZ) {
        if (n.x >= x0 && n.x <= x1 && n.y >= y0 && n.y <= y1 && n !== a && n !== c &&
            pointInTriangle(ax, ay, bx, by, cx, cy, n.x, n.y) && area(n.prev, n, n.next) >= 0) return false;
        n = n.nextZ;
    }

    return true;
}

// go through all polygon nodes and cure small local self-intersections
function cureLocalIntersections(start, triangles, dim) {
    var p = start;
    do {
        var a = p.prev,
            b = p.next.next;

        if (!equals(a, b) && intersects(a, p, p.next, b) && locallyInside(a, b) && locallyInside(b, a)) {

            triangles.push(a.i / dim | 0);
            triangles.push(p.i / dim | 0);
            triangles.push(b.i / dim | 0);

            // remove two nodes involved
            removeNode(p);
            removeNode(p.next);

            p = start = b;
        }
        p = p.next;
    } while (p !== start);

    return filterPoints(p);
}

// try splitting polygon into two and triangulate them independently
function splitEarcut(start, triangles, dim, minX, minY, invSize) {
    // look for a valid diagonal that divides the polygon into two
    var a = start;
    do {
        var b = a.next.next;
        while (b !== a.prev) {
            if (a.i !== b.i && isValidDiagonal(a, b)) {
                // split the polygon in two by the diagonal
                var c = splitPolygon(a, b);

                // filter colinear points around the cuts
                a = filterPoints(a, a.next);
                c = filterPoints(c, c.next);

                // run earcut on each half
                earcutLinked(a, triangles, dim, minX, minY, invSize, 0);
                earcutLinked(c, triangles, dim, minX, minY, invSize, 0);
                return;
            }
            b = b.next;
        }
        a = a.next;
    } while (a !== start);
}

// link every hole into the outer loop, producing a single-ring polygon without holes
function eliminateHoles(data, holeIndices, outerNode, dim) {
    var queue = [],
        i, len, start, end, list;

    for (i = 0, len = holeIndices.length; i < len; i++) {
        start = holeIndices[i] * dim;
        end = i < len - 1 ? holeIndices[i + 1] * dim : data.length;
        list = linkedList(data, start, end, dim, false);
        if (list === list.next) list.steiner = true;
        queue.push(getLeftmost(list));
    }

    queue.sort(compareX);

    // process holes from left to right
    for (i = 0; i < queue.length; i++) {
        outerNode = eliminateHole(queue[i], outerNode);
    }

    return outerNode;
}

function compareX(a, b) {
    return a.x - b.x;
}

// find a bridge between vertices that connects hole with an outer ring and and link it
function eliminateHole(hole, outerNode) {
    var bridge = findHoleBridge(hole, outerNode);
    if (!bridge) {
        return outerNode;
    }

    var bridgeReverse = splitPolygon(bridge, hole);

    // filter collinear points around the cuts
    filterPoints(bridgeReverse, bridgeReverse.next);
    return filterPoints(bridge, bridge.next);
}

// David Eberly's algorithm for finding a bridge between hole and outer polygon
function findHoleBridge(hole, outerNode) {
    var p = outerNode,
        hx = hole.x,
        hy = hole.y,
        qx = -Infinity,
        m;

    // find a segment intersected by a ray from the hole's leftmost point to the left;
    // segment's endpoint with lesser x will be potential connection point
    do {
        if (hy <= p.y && hy >= p.next.y && p.next.y !== p.y) {
            var x = p.x + (hy - p.y) * (p.next.x - p.x) / (p.next.y - p.y);
            if (x <= hx && x > qx) {
                qx = x;
                m = p.x < p.next.x ? p : p.next;
                if (x === hx) return m; // hole touches outer segment; pick leftmost endpoint
            }
        }
        p = p.next;
    } while (p !== outerNode);

    if (!m) return null;

    // look for points inside the triangle of hole point, segment intersection and endpoint;
    // if there are no points found, we have a valid connection;
    // otherwise choose the point of the minimum angle with the ray as connection point

    var stop = m,
        mx = m.x,
        my = m.y,
        tanMin = Infinity,
        tan;

    p = m;

    do {
        if (hx >= p.x && p.x >= mx && hx !== p.x &&
                pointInTriangle(hy < my ? hx : qx, hy, mx, my, hy < my ? qx : hx, hy, p.x, p.y)) {

            tan = Math.abs(hy - p.y) / (hx - p.x); // tangential

            if (locallyInside(p, hole) &&
                (tan < tanMin || (tan === tanMin && (p.x > m.x || (p.x === m.x && sectorContainsSector(m, p)))))) {
                m = p;
                tanMin = tan;
            }
        }

        p = p.next;
    } while (p !== stop);

    return m;
}

// whether sector in vertex m contains sector in vertex p in the same coordinates
function sectorContainsSector(m, p) {
    return area(m.prev, m, p.prev) < 0 && area(p.next, m, m.next) < 0;
}

// interlink polygon nodes in z-order
function indexCurve(start, minX, minY, invSize) {
    var p = start;
    do {
        if (p.z === 0) p.z = zOrder(p.x, p.y, minX, minY, invSize);
        p.prevZ = p.prev;
        p.nextZ = p.next;
        p = p.next;
    } while (p !== start);

    p.prevZ.nextZ = null;
    p.prevZ = null;

    sortLinked(p);
}

// Simon Tatham's linked list merge sort algorithm
// http://www.chiark.greenend.org.uk/~sgtatham/algorithms/listsort.html
function sortLinked(list) {
    var i, p, q, e, tail, numMerges, pSize, qSize,
        inSize = 1;

    do {
        p = list;
        list = null;
        tail = null;
        numMerges = 0;

        while (p) {
            numMerges++;
            q = p;
            pSize = 0;
            for (i = 0; i < inSize; i++) {
                pSize++;
                q = q.nextZ;
                if (!q) break;
            }
            qSize = inSize;

            while (pSize > 0 || (qSize > 0 && q)) {

                if (pSize !== 0 && (qSize === 0 || !q || p.z <= q.z)) {
                    e = p;
                    p = p.nextZ;
                    pSize--;
                } else {
                    e = q;
                    q = q.nextZ;
                    qSize--;
                }

                if (tail) tail.nextZ = e;
                else list = e;

                e.prevZ = tail;
                tail = e;
            }

            p = q;
        }

        tail.nextZ = null;
        inSize *= 2;

    } while (numMerges > 1);

    return list;
}

// z-order of a point given coords and inverse of the longer side of data bbox
function zOrder(x, y, minX, minY, invSize) {
    // coords are transformed into non-negative 15-bit integer range
    x = (x - minX) * invSize | 0;
    y = (y - minY) * invSize | 0;

    x = (x | (x << 8)) & 0x00FF00FF;
    x = (x | (x << 4)) & 0x0F0F0F0F;
    x = (x | (x << 2)) & 0x33333333;
    x = (x | (x << 1)) & 0x55555555;

    y = (y | (y << 8)) & 0x00FF00FF;
    y = (y | (y << 4)) & 0x0F0F0F0F;
    y = (y | (y << 2)) & 0x33333333;
    y = (y | (y << 1)) & 0x55555555;

    return x | (y << 1);
}

// find the leftmost node of a polygon ring
function getLeftmost(start) {
    var p = start,
        leftmost = start;
    do {
        if (p.x < leftmost.x || (p.x === leftmost.x && p.y < leftmost.y)) leftmost = p;
        p = p.next;
    } while (p !== start);

    return leftmost;
}

// check if a point lies within a convex triangle
function pointInTriangle(ax, ay, bx, by, cx, cy, px, py) {
    return (cx - px) * (ay - py) >= (ax - px) * (cy - py) &&
           (ax - px) * (by - py) >= (bx - px) * (ay - py) &&
           (bx - px) * (cy - py) >= (cx - px) * (by - py);
}

// check if a diagonal between two polygon nodes is valid (lies in polygon interior)
function isValidDiagonal(a, b) {
    return a.next.i !== b.i && a.prev.i !== b.i && !intersectsPolygon(a, b) && // dones't intersect other edges
           (locallyInside(a, b) && locallyInside(b, a) && middleInside(a, b) && // locally visible
            (area(a.prev, a, b.prev) || area(a, b.prev, b)) || // does not create opposite-facing sectors
            equals(a, b) && area(a.prev, a, a.next) > 0 && area(b.prev, b, b.next) > 0); // special zero-length case
}

// signed area of a triangle
function area(p, q, r) {
    return (q.y - p.y) * (r.x - q.x) - (q.x - p.x) * (r.y - q.y);
}

// check if two points are equal
function equals(p1, p2) {
    return p1.x === p2.x && p1.y === p2.y;
}

// check if two segments intersect
function intersects(p1, q1, p2, q2) {
    var o1 = sign(area(p1, q1, p2));
    var o2 = sign(area(p1, q1, q2));
    var o3 = sign(area(p2, q2, p1));
    var o4 = sign(area(p2, q2, q1));

    if (o1 !== o2 && o3 !== o4) return true; // general case

    if (o1 === 0 && onSegment(p1, p2, q1)) return true; // p1, q1 and p2 are collinear and p2 lies on p1q1
    if (o2 === 0 && onSegment(p1, q2, q1)) return true; // p1, q1 and q2 are collinear and q2 lies on p1q1
    if (o3 === 0 && onSegment(p2, p1, q2)) return true; // p2, q2 and p1 are collinear and p1 lies on p2q2
    if (o4 === 0 && onSegment(p2, q1, q2)) return true; // p2, q2 and q1 are collinear and q1 lies on p2q2

    return false;
}

// for collinear points p, q, r, check if point q lies on segment pr
function onSegment(p, q, r) {
    return q.x <= Math.max(p.x, r.x) && q.x >= Math.min(p.x, r.x) && q.y <= Math.max(p.y, r.y) && q.y >= Math.min(p.y, r.y);
}

function sign(num) {
    return num > 0 ? 1 : num < 0 ? -1 : 0;
}

// check if a polygon diagonal intersects any polygon segments
function intersectsPolygon(a, b) {
    var p = a;
    do {
        if (p.i !== a.i && p.next.i !== a.i && p.i !== b.i && p.next.i !== b.i &&
                intersects(p, p.next, a, b)) return true;
        p = p.next;
    } while (p !== a);

    return false;
}

// check if a polygon diagonal is locally inside the polygon
function locallyInside(a, b) {
    return area(a.prev, a, a.next) < 0 ?
        area(a, b, a.next) >= 0 && area(a, a.prev, b) >= 0 :
        area(a, b, a.prev) < 0 || area(a, a.next, b) < 0;
}

// check if the middle point of a polygon diagonal is inside the polygon
function middleInside(a, b) {
    var p = a,
        inside = false,
        px = (a.x + b.x) / 2,
        py = (a.y + b.y) / 2;
    do {
        if (((p.y > py) !== (p.next.y > py)) && p.next.y !== p.y &&
                (px < (p.next.x - p.x) * (py - p.y) / (p.next.y - p.y) + p.x))
            inside = !inside;
        p = p.next;
    } while (p !== a);

    return inside;
}

// link two polygon vertices with a bridge; if the vertices belong to the same ring, it splits polygon into two;
// if one belongs to the outer ring and another to a hole, it merges it into a single ring
function splitPolygon(a, b) {
    var a2 = new Node(a.i, a.x, a.y),
        b2 = new Node(b.i, b.x, b.y),
        an = a.next,
        bp = b.prev;

    a.next = b;
    b.prev = a;

    a2.next = an;
    an.prev = a2;

    b2.next = a2;
    a2.prev = b2;

    bp.next = b2;
    b2.prev = bp;

    return b2;
}

// create a node and optionally link it with previous one (in a circular doubly linked list)
function insertNode(i, x, y, last) {
    var p = new Node(i, x, y);

    if (!last) {
        p.prev = p;
        p.next = p;

    } else {
        p.next = last.next;
        p.prev = last;
        last.next.prev = p;
        last.next = p;
    }
    return p;
}

function removeNode(p) {
    p.next.prev = p.prev;
    p.prev.next = p.next;

    if (p.prevZ) p.prevZ.nextZ = p.nextZ;
    if (p.nextZ) p.nextZ.prevZ = p.prevZ;
}

function Node(i, x, y) {
    // vertex index in coordinates array
    this.i = i;

    // vertex coordinates
    this.x = x;
    this.y = y;

    // previous and next vertex nodes in a polygon ring
    this.prev = null;
    this.next = null;

    // z-order curve value
    this.z = 0;

    // previous and next nodes in z-order
    this.prevZ = null;
    this.nextZ = null;

    // indicates whether this is a steiner point
    this.steiner = false;
}

// return a percentage difference between the polygon area and its triangulation area;
// used to verify correctness of triangulation
const _deviation = function (data, holeIndices, dim, triangles) {
    var hasHoles = holeIndices && holeIndices.length;
    var outerLen = hasHoles ? holeIndices[0] * dim : data.length;

    var polygonArea = Math.abs(signedArea(data, 0, outerLen, dim));
    if (hasHoles) {
        for (var i = 0, len = holeIndices.length; i < len; i++) {
            var start = holeIndices[i] * dim;
            var end = i < len - 1 ? holeIndices[i + 1] * dim : data.length;
            polygonArea -= Math.abs(signedArea(data, start, end, dim));
        }
    }

    var trianglesArea = 0;
    for (i = 0; i < triangles.length; i += 3) {
        var a = triangles[i] * dim;
        var b = triangles[i + 1] * dim;
        var c = triangles[i + 2] * dim;
        trianglesArea += Math.abs(
            (data[a] - data[c]) * (data[b + 1] - data[a + 1]) -
            (data[a] - data[b]) * (data[c + 1] - data[a + 1]));
    }

    return polygonArea === 0 && trianglesArea === 0 ? 0 :
        Math.abs((trianglesArea - polygonArea) / polygonArea);
};

function signedArea(data, start, end, dim) {
    var sum = 0;
    for (var i = start, j = end - dim; i < end; i += dim) {
        sum += (data[j] - data[i]) * (data[i + 1] + data[j + 1]);
        j = i;
    }
    return sum;
}

// turn a polygon in a multi-dimensional array form (e.g. as in GeoJSON) into a form Earcut accepts
const _flatten = function (data) {
    var dim = data[0][0].length,
        result = {vertices: [], holes: [], dimensions: dim},
        holeIndex = 0;

    for (var i = 0; i < data.length; i++) {
        for (var j = 0; j < data[i].length; j++) {
            for (var d = 0; d < dim; d++) result.vertices.push(data[i][j][d]);
        }
        if (i > 0) {
            holeIndex += data[i - 1].length;
            result.holes.push(holeIndex);
        }
    }
    return result;
};

return earcut;
})();

/* ---------------- fin de earcut ---------------- */

const SRC = 600; // resolución de trabajo del logo (px)

// ---------- 1. imagen -> cuadrado normalizado al círculo del logo ----------
// img: {width,height,data(RGBA)}; devuelve {rgb:Uint8Array(SRC*SRC*3), valid:Uint8Array}
function normalizeLogo(img, resample) {
  const { width: w, height: h, data } = img;
  let x0 = w, x1 = -1, y0 = h, y1 = -1;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const i = (y * w + x) * 4;
    if (data[i + 3] > 128 && data[i] + data[i + 1] + data[i + 2] < 200) {
      if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
    }
  }
  if (x1 - x0 < w * 0.3 || y1 - y0 < h * 0.3) { x0 = 0; y0 = 0; x1 = w - 1; y1 = h - 1; }
  const box = { x0, y0, x1, y1 };
  // resample(box) -> RGBA SRC*SRC (en navegador lo hace un canvas con suavizado)
  const sq = resample ? resample(box) : nearestResample(img, box);
  const rgb = new Uint8Array(SRC * SRC * 3), valid = new Uint8Array(SRC * SRC);
  const c = (SRC - 1) / 2;
  for (let y = 0; y < SRC; y++) for (let x = 0; x < SRC; x++) {
    const k = y * SRC + x, i = k * 4;
    const a = sq[i + 3] / 255;
    rgb[k * 3] = sq[i] * a + 255 * (1 - a);
    rgb[k * 3 + 1] = sq[i + 1] * a + 255 * (1 - a);
    rgb[k * 3 + 2] = sq[i + 2] * a + 255 * (1 - a);
    valid[k] = Math.hypot(x - c, y - c) <= c ? 1 : 0;
  }
  return { rgb, valid };
}
function nearestResample(img, b) {
  const out = new Uint8ClampedArray(SRC * SRC * 4);
  const bw = b.x1 - b.x0 + 1, bh = b.y1 - b.y0 + 1;
  for (let y = 0; y < SRC; y++) for (let x = 0; x < SRC; x++) {
    const sx = Math.min(img.width - 1, Math.floor(b.x0 + (x + 0.5) * bw / SRC));
    const sy = Math.min(img.height - 1, Math.floor(b.y0 + (y + 0.5) * bh / SRC));
    const si = (sy * img.width + sx) * 4, di = (y * SRC + x) * 4;
    for (let j = 0; j < 4; j++) out[di + j] = img.data[si + j];
  }
  return out;
}

// ---------- 2. paleta común (k-means) ----------
function kmeans(logos, k) {
  const pts = [];
  for (const L of logos) for (let i = 0; i < SRC * SRC; i += 7) if (L.valid[i]) pts.push(L.rgb[i * 3], L.rgb[i * 3 + 1], L.rgb[i * 3 + 2]);
  const n = pts.length / 3;
  const d2 = (i, c) => { const a = pts[i * 3] - c[0], b = pts[i * 3 + 1] - c[1], e = pts[i * 3 + 2] - c[2]; return a * a + b * b + e * e; };
  // inicio: el más oscuro y luego puntos más lejanos
  let best = 0, bs = 1e9;
  for (let i = 0; i < n; i++) { const s = pts[i * 3] + pts[i * 3 + 1] + pts[i * 3 + 2]; if (s < bs) { bs = s; best = i; } }
  const C = [[pts[best * 3], pts[best * 3 + 1], pts[best * 3 + 2]]];
  while (C.length < k) {
    let far = 0, fd = -1;
    for (let i = 0; i < n; i++) { let m = 1e18; for (const c of C) m = Math.min(m, d2(i, c)); if (m > fd) { fd = m; far = i; } }
    C.push([pts[far * 3], pts[far * 3 + 1], pts[far * 3 + 2]]);
  }
  for (let it = 0; it < 15; it++) {
    const S = C.map(() => [0, 0, 0, 0]);
    for (let i = 0; i < n; i++) { let bj = 0, bd = 1e18; for (let j = 0; j < k; j++) { const d = d2(i, C[j]); if (d < bd) { bd = d; bj = j; } } const s = S[bj]; s[0] += pts[i * 3]; s[1] += pts[i * 3 + 1]; s[2] += pts[i * 3 + 2]; s[3]++; }
    for (let j = 0; j < k; j++) if (S[j][3]) C[j] = [S[j][0] / S[j][3], S[j][1] / S[j][3], S[j][2] / S[j][3]];
  }
  return C.map(c => c.map(Math.round));
}

function labelize(L, pal) {
  const lab = new Int8Array(SRC * SRC).fill(-1);
  for (let i = 0; i < SRC * SRC; i++) {
    if (!L.valid[i]) continue;
    let bj = 0, bd = 1e18;
    for (let j = 0; j < pal.length; j++) { const a = L.rgb[i * 3] - pal[j][0], b = L.rgb[i * 3 + 1] - pal[j][1], c = L.rgb[i * 3 + 2] - pal[j][2]; const d = a * a + b * b + c * c; if (d < bd) { bd = d; bj = j; } }
    lab[i] = bj;
  }
  return modeFilter(modeFilter(lab, SRC, SRC, pal.length), SRC, SRC, pal.length);
}
function modeFilter(lab, W, H, k) {
  const out = new Int8Array(lab.length); const cnt = new Int32Array(k);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const i = y * W + x; if (lab[i] < 0) { out[i] = -1; continue; }
    cnt.fill(0);
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
      const yy = y + dy, xx = x + dx; if (yy < 0 || xx < 0 || yy >= H || xx >= W) continue;
      const v = lab[yy * W + xx]; if (v >= 0) cnt[v]++;
    }
    let b = lab[i], bc = cnt[b];
    for (let j = 0; j < k; j++) if (cnt[j] > bc) { bc = cnt[j]; b = j; }
    out[i] = b;
  }
  return out;
}

// ---------- 3. detectar el aro original y el color de fondo ----------
function analyzeRing(lab, dark) {
  const c = (SRC - 1) / 2, R = c, A = 360;
  const raw = new Float64Array(A);
  for (let a = 0; a < A; a++) {
    const ca = Math.cos(a * Math.PI / 180), sa = Math.sin(a * Math.PI / 180);
    let seenDark = false, run = 0, rin = 0.92;
    for (let r = 1; r > 0.7; r -= 0.002) {
      const x = Math.round(c + ca * r * R), y = Math.round(c - sa * r * R);
      const v = lab[y * SRC + x];
      if (v === dark) { seenDark = true; run = 0; }
      else if (seenDark && v >= 0) { run++; if (run >= 3) { rin = r - 0.006; break; } }
    }
    raw[a] = rin;
  }
  const table = new Float64Array(A);
  for (let a = 0; a < A; a++) { const w = []; for (let d = -4; d <= 4; d++) w.push(raw[(a + d + A) % A]); w.sort((p, q) => p - q); table[a] = w[4]; }
  const cnt = {};
  for (let a = 0; a < A; a++) {
    const ca = Math.cos(a * Math.PI / 180), sa = Math.sin(a * Math.PI / 180);
    for (let r = table[a] - 0.04; r < table[a]; r += 0.005) {
      const v = lab[Math.round(c - sa * r * R) * SRC + Math.round(c + ca * r * R)];
      if (v >= 0) cnt[v] = (cnt[v] || 0) + 1;
    }
  }
  let bg = 0, bc = -1; for (const k in cnt) if (cnt[k] > bc) { bc = cnt[k]; bg = +k; }
  return { table, bg };
}

// muestreo del contenido: q normalizado (1 = borde interno del aro original, por ángulo)
function sampler(lab, info) {
  const c = (SRC - 1) / 2, T = info.table, A = T.length;
  return function (qx, qy) {
    const r = Math.hypot(qx, qy);
    if (r >= 1) return info.bg;
    let ang = Math.atan2(qy, qx) * 180 / Math.PI; if (ang < 0) ang += 360;
    const i0 = Math.floor(ang) % A, f = ang - Math.floor(ang);
    const rin = T[i0] * (1 - f) + T[(i0 + 1) % A] * f;
    const x = Math.round(c + qx * rin * c), y = Math.round(c - qy * rin * c);
    const v = lab[y * SRC + x];
    return v < 0 ? info.bg : v;
  };
}

// ---------- 4. armar las grillas de color del llavero ----------
// p: {diam, outline, scale, hole:{on,d,rim,gap,down}, cell}
function holeGeom(p) {
  const R = p.diam / 2, hr = p.hole.d / 2;
  const hy = R - p.outline - p.hole.gap - p.hole.rim - hr - p.hole.down;
  return { x: 0, y: hy, r: hr, ro: hr + p.hole.rim };
}
function collides(p, sides, scales) {
  if (!p.hole.on) return false;
  const R = p.diam / 2, Rin = R - p.outline, H = holeGeom(p);
  const rr = H.ro + p.hole.gap, step = 0.08;
  for (let si = 0; si < sides.length; si++) {
    const s = sides[si], sc = scales[si];
    for (let y = H.y - rr; y <= H.y + rr; y += step) for (let x = -rr; x <= rr; x += step) {
      if (Math.hypot(x, y - H.y) > rr) continue;
      const v = s.sample((s.mirror ? -x : x) / (Rin * sc), y / (Rin * sc));
      if (v !== s.info.bg && v !== undefined) return true;
    }
  }
  return false;
}
// tamaño máximo del dibujo de una cara para que el agujero no lo toque
function autoScale(p, side) {
  for (let s = 1.0; s >= 0.6; s -= 0.005) if (!collides(p, [side], [s])) return Math.round(s * 1000) / 1000;
  return 0.6;
}

function buildGrids(p, sides, dark) {
  const R = p.diam / 2, Rin = R - p.outline, cell = p.cell;
  const N = Math.ceil(p.diam / cell) + 4;
  const org = -N * cell / 2;
  const H = holeGeom(p);
  const grids = sides.map(() => new Int8Array(N * N).fill(-1));
  const solid = new Uint8Array(N * N);
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    const x = org + (i + 0.5) * cell, y = org + (j + 0.5) * cell, k = j * N + i;
    const r = Math.hypot(x, y);
    if (r > R) continue;
    const dh = Math.hypot(x - H.x, y - H.y);
    if (p.hole.on && dh < H.r) continue;
    solid[k] = 1;
    const edge = r > Rin || (p.hole.on && dh < H.ro);
    sides.forEach((s, si) => {
      grids[si][k] = edge ? dark : s.sample((s.mirror ? -x : x) / (Rin * p.scales[si]), y / (Rin * p.scales[si]));
    });
  }
  // suavizado de bordes entre colores (mayoría ponderada) y sin manchitas sueltas: cada isla de
  // color de menos de ~0,6 mm² pasa al color que la rodea (cada una es una retracción más)
  const minCeldas = Math.max(4, Math.round(0.6 / (cell * cell)));
  const smooth = grids.map(g => sinManchas(modeFilter(g, N, N, 8), N, minCeldas));
  return { N, org, cell, grids: smooth, solid, hole: H, R, ro: p.hole.on ? H.r : 0, Rin, rim: p.hole.on ? H.ro : 0 };
}

// islas de un mismo color más chicas que minCeldas → al color vecino más frecuente
function sinManchas(g, N, minCeldas) {
  const comp = new Int32Array(g.length).fill(-1);
  const pila = new Int32Array(g.length);
  const vec = [1, -1, N, -N];
  let id = 0;
  for (let s0 = 0; s0 < g.length; s0++) {
    if (g[s0] < 0 || comp[s0] >= 0) continue;
    const c = g[s0];
    let top = 0, n = 0;
    pila[top++] = s0; comp[s0] = id;
    const celdas = [];
    while (top) {
      const k = pila[--top]; celdas.push(k); n++;
      const x = k % N;
      for (const d of vec) {
        const q = k + d;
        if (q < 0 || q >= g.length || (d === 1 && x === N - 1) || (d === -1 && x === 0)) continue;
        if (comp[q] < 0 && g[q] === c) { comp[q] = id; pila[top++] = q; }
      }
    }
    if (n < minCeldas) {
      const cnt = new Map();
      for (const k of celdas) {
        const x = k % N;
        for (const d of vec) {
          const q = k + d;
          if (q < 0 || q >= g.length || (d === 1 && x === N - 1) || (d === -1 && x === 0)) continue;
          const v = g[q];
          if (v >= 0 && v !== c) cnt.set(v, (cnt.get(v) || 0) + 1);
        }
      }
      let mejor = -1, mc = 0;
      for (const [v, m] of cnt) if (m > mc) { mc = m; mejor = v; }
      if (mejor >= 0) for (const k of celdas) g[k] = mejor;
    }
    id++;
  }
  return g;
}

// ---------- 5. contornos ----------
// Un campo suave por color: el indicador del color difuminado (gaussiana de ~0,8 celdas) menos
// el máximo de los otros colores y de "afuera" (círculo exacto del disco y del agujero). El
// borde entre dos colores es donde sus campos se igualan: los dos lados lo calculan igual, así
// que los colores siguen encastrando sin huecos, pero el borde sale liso y no en escalones.
function difuminar(I, N) {
  const K = [0.0545, 0.2442, 0.4026, 0.2442, 0.0545];          // gaussiana σ ≈ 0,8 celdas
  const a = new Float32Array(I.length), b = new Float32Array(I.length);
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    let s = 0;
    for (let d = -2; d <= 2; d++) { const x = Math.min(N - 1, Math.max(0, i + d)); s += K[d + 2] * I[j * N + x]; }
    a[j * N + i] = s;
  }
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    let s = 0;
    for (let d = -2; d <= 2; d++) { const y = Math.min(N - 1, Math.max(0, j + d)); s += K[d + 2] * a[y * N + i]; }
    b[j * N + i] = s;
  }
  return b;
}
// campo de "afuera": 0,5 justo sobre el círculo del disco (y del agujero), con la misma pendiente
// que un borde difuminado
function campoAfuera(G) {
  const { N, org, cell, R, ro, hole } = G;
  const f = new Float32Array(N * N);
  const k = 0.5 / (cell * 1.0);
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    const x = org + (i + 0.5) * cell, y = org + (j + 0.5) * cell;
    let d = Math.hypot(x, y) - R;
    if (ro > 0) d = Math.max(d, ro - Math.hypot(x - hole.x, y - hole.y));
    f[j * N + i] = Math.min(1, Math.max(0, 0.5 + d * k));
  }
  return f;
}
function camposColores(G, g, k, dark) {
  const { N, org, cell, Rin, rim, hole } = G;
  const I = Array.from({ length: k }, () => new Float32Array(N * N));
  for (let i = 0; i < g.length; i++) if (g[i] >= 0) I[g[i]][i] = 1;
  const F = I.map(x => difuminar(x, N));
  // el aro de afuera y el borde del agujero (color oscuro) salen de sus círculos exactos
  const kk = 0.5 / cell;
  const D = F[dark];
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    const x = org + (i + 0.5) * cell, y = org + (j + 0.5) * cell;
    // el aro: entre Rin y R; el borde del agujero: entre su radio y el del borde
    const r = Math.hypot(x, y);
    let d = Math.min(r - Rin, G.R - r);
    if (rim > 0) { const dh = Math.hypot(x - hole.x, y - hole.y); d = Math.max(d, Math.min(rim - dh, dh - G.ro)); }
    const f = Math.min(1, Math.max(0, 0.5 + d * kk));
    const q = j * N + i;
    if (f > D[q]) D[q] = f;
    if (f > 0.5) for (let c = 0; c < k; c++) if (c !== dark) F[c][q] = Math.min(F[c][q], 1 - f);
  }
  return F;
}
// el campo con signo de un color: positivo adentro de su zona
function campoDe(ci, F, fuera) {
  const n = fuera.length, out = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    let m = fuera[i];
    for (let j = 0; j < F.length; j++) if (j !== ci && F[j][i] > m) m = F[j][i];
    out[i] = F[ci][i] - m;
  }
  return out;
}

// marching squares sobre un campo (positivo = adentro), con el corte interpolado en cada arista.
// devuelve polígonos [{outer:[[x,y]...], holes:[[...]]}] en mm
function contours(F, N, org, cell, tol) {
  const W = N + 2;
  const V = new Float32Array(W * W).fill(-1);
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) V[(j + 1) * W + i + 1] = F[j * N + i];
  const B = new Uint8Array(W * W);
  for (let q = 0; q < V.length; q++) B[q] = V[q] > 0 ? 1 : 0;
  // puntos medios de aristas: id horizontal (i,j)-(i+1,j): 2*(j*W+i); vertical (i,j)-(i,j+1): 2*(j*W+i)+1
  const next = new Map();
  const hE = (i, j) => 2 * (j * W + i), vE = (i, j) => 2 * (j * W + i) + 1;
  const seg = (a, b) => next.set(a, b);
  for (let j = 0; j < W - 1; j++) for (let i = 0; i < W - 1; i++) {
    const a = B[j * W + i], b = B[j * W + i + 1], c = B[(j + 1) * W + i + 1], d = B[(j + 1) * W + i];
    // esquinas: a=(i,j) b=(i+1,j) c=(i+1,j+1) d=(i,j+1); y crece hacia arriba
    const code = a | (b << 1) | (c << 2) | (d << 3);
    const S = hE(i, j), E = vE(i + 1, j), Nn = hE(i, j + 1), Ww = vE(i, j);
    switch (code) {
      case 1: seg(Ww, S); break;
      case 2: seg(S, E); break;
      case 3: seg(Ww, E); break;
      case 4: seg(E, Nn); break;
      case 5: seg(Ww, Nn); seg(E, S); break; // a y c unidos
      case 6: seg(S, Nn); break;
      case 7: seg(Ww, Nn); break;
      case 8: seg(Nn, Ww); break;
      case 9: seg(Nn, S); break;
      case 10: seg(Nn, E); seg(S, Ww); break; // b y d unidos
      case 11: seg(Nn, E); break;
      case 12: seg(E, Ww); break;
      case 13: seg(E, S); break;
      case 14: seg(S, Ww); break;
    }
  }
  const pt = (id) => {
    const k = id >> 1, i = k % W, j = (k - i) / W;
    // arista horizontal (i,j)-(i+1,j) o vertical (i,j)-(i,j+1): el cero del campo, interpolado
    const a = V[j * W + i], b = (id & 1) ? V[(j + 1) * W + i] : V[j * W + i + 1];
    let t = a / (a - b);
    if (!(t >= 0.02 && t <= 0.98)) t = t < 0.02 || t !== t ? 0.02 : 0.98;
    const gx = (id & 1) ? i : i + t, gy = (id & 1) ? j + t : j;
    return [org + (gx - 1 + 0.5) * cell, org + (gy - 1 + 0.5) * cell];
  };
  const loops = [];
  for (const start of next.keys()) {
    if (!next.has(start)) continue;
    const loop = []; let cur = start;
    while (next.has(cur)) { loop.push(pt(cur)); const n = next.get(cur); next.delete(cur); cur = n; }
    if (loop.length >= 3) loops.push(simplificar(loop.reverse(), tol));
  }
  const outers = [], holes = [];
  for (const l of loops) { if (l.length < 3) continue; const a = area(l); if (Math.abs(a) < 0.0005) continue; (a > 0 ? outers : holes).push({ pts: l, a: Math.abs(a), bb: bbox(l) }); }
  outers.sort((p, q) => p.a - q.a);
  const polys = outers.map(o => ({ outer: o.pts, holes: [], o }));
  for (const h of holes) {
    const p0 = h.pts[0];
    for (const P of polys) {
      const b = P.o.bb;
      if (P.o.a < h.a || p0[0] < b[0] || p0[0] > b[2] || p0[1] < b[1] || p0[1] > b[3]) continue;
      if (pip(p0, P.outer)) { P.holes.push(h.pts); break; }
    }
  }
  return polys;
}
function area(l) { let s = 0; for (let i = 0, n = l.length; i < n; i++) { const a = l[i], b = l[(i + 1) % n]; s += a[0] * b[1] - b[0] * a[1]; } return s / 2; }
function bbox(l) { let a = 1e9, b = 1e9, c = -1e9, d = -1e9; for (const p of l) { if (p[0] < a) a = p[0]; if (p[1] < b) b = p[1]; if (p[0] > c) c = p[0]; if (p[1] > d) d = p[1]; } return [a, b, c, d]; }
function pip(p, l) { let ins = false; for (let i = 0, j = l.length - 1; i < l.length; j = i++) { const a = l[i], b = l[j]; if ((a[1] > p[1]) !== (b[1] > p[1]) && p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]) ins = !ins; } return ins; }
// Douglas–Peucker en lazo cerrado: deja los vértices que se apartan más de tol (mm) de la cuerda
function simplificar(l, tol) {
  const n = l.length;
  if (n < 8 || !(tol > 0)) return simplify(l);
  // partir en el punto más lejano del primero, para tener dos tramos abiertos
  let far = 0, fd = -1;
  for (let i = 1; i < n; i++) { const d = (l[i][0] - l[0][0]) ** 2 + (l[i][1] - l[0][1]) ** 2; if (d > fd) { fd = d; far = i; } }
  const keep = new Uint8Array(n); keep[0] = keep[far] = 1;
  const t2 = tol * tol;
  const tramo = (a, b) => {               // a < b, índices en l (b puede ser n = vuelta a 0)
    const pila = [[a, b]];
    while (pila.length) {
      const [i0, i1] = pila.pop();
      if (i1 - i0 < 2) continue;
      const A = l[i0], Bp = l[i1 % n];
      const dx = Bp[0] - A[0], dy = Bp[1] - A[1], L2 = dx * dx + dy * dy || 1e-12;
      let md = -1, mi = -1;
      for (let i = i0 + 1; i < i1; i++) {
        const P = l[i];
        const t = Math.max(0, Math.min(1, ((P[0] - A[0]) * dx + (P[1] - A[1]) * dy) / L2));
        const ex = A[0] + t * dx - P[0], ey = A[1] + t * dy - P[1];
        const d = ex * ex + ey * ey;
        if (d > md) { md = d; mi = i; }
      }
      if (md > t2) { keep[mi] = 1; pila.push([i0, mi], [mi, i1]); }
    }
  };
  tramo(0, far); tramo(far, n);
  const out = [];
  for (let i = 0; i < n; i++) if (keep[i]) out.push(l[i]);
  return out.length >= 3 ? out : simplify(l);
}
function simplify(l) { // saca puntos colineales (exacto, no mueve bordes compartidos)
  const out = []; const n = l.length;
  for (let i = 0; i < n; i++) {
    const a = l[(i - 1 + n) % n], b = l[i], c = l[(i + 1) % n];
    const cr = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]);
    if (Math.abs(cr) > 1e-9) out.push(b);
  }
  return out;
}

// ---------- 6. extrusión a malla ----------
function extrude(polys, z0, z1, mesh) {
  mesh = mesh || { v: [], t: [] };
  for (const P of polys) {
    const rings = [P.outer, ...P.holes];
    const flat = [], holeIdx = [];
    for (const r of rings) { if (r !== P.outer) holeIdx.push(flat.length / 2); for (const p of r) flat.push(p[0], p[1]); }
    const tri = earcut(flat, holeIdx, 2);
    const n = flat.length / 2, base = mesh.v.length / 3;
    for (let i = 0; i < n; i++) mesh.v.push(flat[i * 2], flat[i * 2 + 1], z0);
    for (let i = 0; i < n; i++) mesh.v.push(flat[i * 2], flat[i * 2 + 1], z1);
    for (let i = 0; i < tri.length; i += 3) {
      let a = tri[i], b = tri[i + 1], c = tri[i + 2];
      const cr = (flat[b * 2] - flat[a * 2]) * (flat[c * 2 + 1] - flat[a * 2 + 1]) - (flat[b * 2 + 1] - flat[a * 2 + 1]) * (flat[c * 2] - flat[a * 2]);
      if (cr < 0) { const t = b; b = c; c = t; }
      mesh.t.push(base + n + a, base + n + b, base + n + c); // arriba
      mesh.t.push(base + a, base + c, base + b);             // abajo
    }
    let off = 0;
    for (const r of rings) {
      const m = r.length;
      for (let i = 0; i < m; i++) {
        const a = off + i, b = off + (i + 1) % m;
        mesh.t.push(base + a, base + b, base + n + b, base + a, base + n + b, base + n + a);
      }
      off += m;
    }
  }
  return mesh;
}

// ---------- 7. salida: 3MF (Bambu Studio) y STL ----------
function threeMF(parts, center) {
  const enc = (m, id) => {
    const v = m.v, t = m.t; const out = [`<object id="${id}" type="model"><mesh><vertices>`];
    for (let i = 0; i < v.length; i += 3) out.push(`<vertex x="${v[i].toFixed(3)}" y="${v[i + 1].toFixed(3)}" z="${v[i + 2].toFixed(3)}"/>`);
    out.push("</vertices><triangles>");
    for (let i = 0; i < t.length; i += 3) out.push(`<triangle v1="${t[i]}" v2="${t[i + 1]}" v3="${t[i + 2]}"/>`);
    out.push("</triangles></mesh></object>");
    return out.join("");
  };
  const NS = 'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p"';
  const sub = `<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" ${NS}><resources>` + parts.map((p, i) => enc(p.mesh, i + 1)).join("") + "</resources><build/></model>";
  const mid = parts.length + 1;
  const comps = parts.map((p, i) => `<component p:path="/3D/Objects/object_1.model" objectid="${i + 1}" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>`).join("");
  const main = `<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" ${NS} xmlns:BambuStudio="http://schemas.bambulab.com/package/2021"><metadata name="Application">BambuStudio-01.09.00.00</metadata><metadata name="BambuStudio:3mfVersion">1</metadata><metadata name="Title">Llavero TecnoBear</metadata><resources><object id="${mid}" type="model"><components>${comps}</components></object></resources><build><item objectid="${mid}" transform="1 0 0 0 1 0 0 0 1 ${center} ${center} 0" printable="1"/></build></model>`;
  let cfg = `<?xml version="1.0" encoding="UTF-8"?>\n<config>\n  <object id="${mid}">\n    <metadata key="name" value="Llavero"/>\n    <metadata key="extruder" value="${parts[0].ext}"/>\n`;
  parts.forEach((p, i) => { cfg += `    <part id="${i + 1}" subtype="normal_part">\n      <metadata key="name" value="${p.name}"/>\n      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n      <metadata key="extruder" value="${p.ext}"/>\n    </part>\n`; });
  cfg += `  </object>\n  <plate>\n    <metadata key="plater_id" value="1"/>\n    <metadata key="plater_name" value=""/>\n    <metadata key="locked" value="false"/>\n    <model_instance>\n      <metadata key="object_id" value="${mid}"/>\n      <metadata key="instance_id" value="0"/>\n      <metadata key="identify_id" value="1"/>\n    </model_instance>\n  </plate>\n</config>\n`;
  return [
    ["[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/><Default Extension="png" ContentType="image/png"/></Types>'],
    ["_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'],
    ["3D/3dmodel.model", main],
    ["3D/_rels/3dmodel.model.rels", '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/Objects/object_1.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'],
    ["3D/Objects/object_1.model", sub],
    ["Metadata/model_settings.config", cfg],
  ];
}
function stl(mesh) {
  const nt = mesh.t.length / 3, buf = new ArrayBuffer(84 + nt * 50), dv = new DataView(buf);
  dv.setUint32(80, nt, true);
  const v = mesh.v, t = mesh.t;
  for (let i = 0; i < nt; i++) {
    const o = 84 + i * 50;
    for (let j = 0; j < 3; j++) { const k = t[i * 3 + j] * 3; dv.setFloat32(o + 12 + j * 12, v[k], true); dv.setFloat32(o + 16 + j * 12, v[k + 1], true); dv.setFloat32(o + 20 + j * 12, v[k + 2], true); }
  }
  return new Uint8Array(buf);
}

// ZIP (con deflate si el navegador tiene CompressionStream)
const CRC = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
function crc32(u8) { let c = 0xffffffff; for (let i = 0; i < u8.length; i++) c = CRC[(c ^ u8[i]) & 0xff] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; }
async function deflate(u8) {
  if (typeof CompressionStream === "undefined") return null;
  try { const s = new Blob([u8]).stream().pipeThrough(new CompressionStream("deflate-raw")); return new Uint8Array(await new Response(s).arrayBuffer()); } catch (e) { return null; }
}
async function zip(files) {
  const te = new TextEncoder(), chunks = [], central = []; let off = 0;
  for (const [name, content] of files) {
    const raw = typeof content === "string" ? te.encode(content) : content;
    const comp = await deflate(raw); const method = comp ? 8 : 0, data = comp || raw;
    const nm = te.encode(name), crc = crc32(raw);
    const lh = new DataView(new ArrayBuffer(30));
    lh.setUint32(0, 0x04034b50, true); lh.setUint16(4, 20, true); lh.setUint16(8, method, true);
    lh.setUint32(14, crc, true); lh.setUint32(18, data.length, true); lh.setUint32(22, raw.length, true); lh.setUint16(26, nm.length, true);
    chunks.push(new Uint8Array(lh.buffer), nm, data);
    const ch = new DataView(new ArrayBuffer(46));
    ch.setUint32(0, 0x02014b50, true); ch.setUint16(4, 20, true); ch.setUint16(6, 20, true); ch.setUint16(10, method, true);
    ch.setUint32(16, crc, true); ch.setUint32(20, data.length, true); ch.setUint32(24, raw.length, true); ch.setUint16(28, nm.length, true); ch.setUint32(42, off, true);
    central.push(new Uint8Array(ch.buffer), nm);
    off += 30 + nm.length + data.length;
  }
  const csize = central.reduce((s, c) => s + c.length, 0);
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, files.length, true); end.setUint16(10, files.length, true); end.setUint32(12, csize, true); end.setUint32(16, off, true);
  return new Blob([...chunks, ...central, new Uint8Array(end.buffer)]);
}

// ---------- 8. orquestación ----------
function prepare(imgs, k, resamplers) {
  const logos = imgs.map((im, i) => normalizeLogo(im, resamplers && resamplers[i]));
  let pal = kmeans(logos, k);
  // orden: oscuro primero para detectar aro
  const lum = c => c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11;
  const dark = pal.reduce((b, c, i) => lum(c) < lum(pal[b]) ? i : b, 0);
  const labs = logos.map(L => labelize(L, pal));
  const sides = labs.map((lab, i) => { const info = analyzeRing(lab, dark); return { lab, info, sample: sampler(lab, info), mirror: i === 1 }; });
  // filamentos: 1 = fondo del frente, 2 = oscuro, luego por área
  const area = pal.map(() => 0); for (const lab of labs) for (let i = 0; i < lab.length; i++) if (lab[i] >= 0) area[lab[i]]++;
  const bg = sides[0].info.bg;
  const order = [bg, ...(dark !== bg ? [dark] : []), ...pal.map((_, i) => i).filter(i => i !== bg && i !== dark).sort((a, b) => area[b] - area[a])];
  const ext = pal.map(() => 0); order.forEach((ci, n) => ext[ci] = n + 1);
  return { pal, dark, sides, ext };
}

// p.modo: "plano" (todo al ras, los colores en las últimas capas de cada cara) o
// "relieve" (en el frente los detalles sobresalen p.relieve mm sobre el fondo; con
// p.escalonado el color oscuro (contornos) sube la mitad, como un sticker en capas).
// El dorso va contra la cama: siempre plano.
function generate(prep, p) {
  const G = buildGrids(p, prep.sides, prep.dark);
  const { N, org, cell } = G;
  const dos = prep.sides.length > 1;
  const zb = dos ? p.tColor : 0;
  const parts = [];
  const tol = cell * 0.2;                         // 0,02 mm: no se ve, y saca miles de vértices
  // el núcleo: el disco con el agujero, de círculos exactos (lados de ~0,15 mm)
  const circ = (cx, cy, r, horario) => {
    const n = Math.max(48, Math.ceil(2 * Math.PI * r / 0.15)), out = [];
    for (let i = 0; i < n; i++) { const a = (horario ? -1 : 1) * 2 * Math.PI * i / n; out.push([cx + r * Math.cos(a), cy + r * Math.sin(a)]); }
    return out;
  };
  const nucleo = [{ outer: circ(0, 0, G.R, false), holes: G.ro > 0 ? [circ(G.hole.x, G.hole.y, G.ro, true)] : [] }];
  parts.push({ name: "nucleo", ext: prep.ext[prep.dark], ci: prep.dark, mesh: extrude(nucleo, zb, zb + p.tCore) });
  const fuera = campoAfuera(G);
  const zf = zb + p.tCore;
  const capas = dos ? [["dorso", 1, 0], ["frente", 0, zf]] : [["frente", 0, zf]];
  const bg = prep.sides[0].info.bg;
  let alto = zf + p.tColor;
  for (const [nm, si, z0] of capas) {
    const g = G.grids[si];
    const F = camposColores(G, g, prep.pal.length, prep.dark);
    for (let ci = 0; ci < prep.pal.length; ci++) {
      let any = false;
      for (let i = 0; i < g.length; i++) if (g[i] === ci) { any = true; break; }
      if (!any) continue;
      const m = campoDe(ci, F, fuera);
      let z1 = z0 + p.tColor;
      if (nm === "frente" && p.modo === "relieve" && ci !== bg)
        z1 += p.relieve * (p.escalonado && ci === prep.dark ? 0.5 : 1);
      alto = Math.max(alto, z1);
      const mesh = extrude(contours(m, N, org, cell, tol), z0, z1);
      if (mesh.t.length) parts.push({ name: `${nm}_color${prep.ext[ci]}`, ext: prep.ext[ci], ci, mesh });
    }
  }
  return { G, parts, total: alto };
}

// volumen de una malla cerrada (mm³)
function volumen(m) {
  const v = m.v, t = m.t; let s = 0;
  for (let i = 0; i < t.length; i += 3) {
    const a = t[i] * 3, b = t[i + 1] * 3, c = t[i + 2] * 3;
    s += v[a] * (v[b + 1] * v[c + 2] - v[b + 2] * v[c + 1]) - v[a + 1] * (v[b] * v[c + 2] - v[b + 2] * v[c]) + v[a + 2] * (v[b] * v[c + 1] - v[b + 1] * v[c]);
  }
  return s / 6;
}

// una malla por filamento (para el visor, el STL y los gramos)
function porFilamento(parts) {
  const by = new Map();
  for (const pt of parts) {
    let m = by.get(pt.ext);
    if (!m) { m = { ext: pt.ext, ci: pt.ci, v: [], t: [] }; by.set(pt.ext, m); }
    const b = m.v.length / 3;
    for (const x of pt.mesh.v) m.v.push(x);
    for (const x of pt.mesh.t) m.t.push(x + b);
  }
  return [...by.values()].sort((a, b) => a.ext - b.ext);
}

export { SRC, prepare, generate, buildGrids, autoScale, collides, holeGeom, threeMF, stl, zip, volumen, porFilamento };
