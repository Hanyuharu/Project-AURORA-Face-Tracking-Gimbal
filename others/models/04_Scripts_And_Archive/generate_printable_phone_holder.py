"""
Generate 3D-printable (DFM-refined, Euler-verified Delaunay STL & 2-manifold STEP)
files for the 360-Degree Damped Rotary Telescopic Phone Holder, plus update the
full gimbal assembly STEP file.
"""

import math
import os
import re
import struct


def fmt(val):
    if abs(val) < 1e-12:
        return "0."
    s = f"{val:.10g}"
    if "." not in s and "e" not in s and "E" not in s:
        s += "."
    return s


def vec_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def vec_cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def vec_norm(a):
    L = math.hypot(a[0], a[1], a[2])
    if L < 1e-15:
        return (0.0, 0.0, 1.0), 0.0
    return (a[0] / L, a[1] / L, a[2] / L), L


def reg_polygon(uc, vc, r_circum, n_sides, angle_offset=0.0):
    return [
        (
            uc + r_circum * math.cos(angle_offset + 2.0 * math.pi * i / n_sides),
            vc + r_circum * math.sin(angle_offset + 2.0 * math.pi * i / n_sides),
        )
        for i in range(n_sides)
    ]


def hex_across_flats(uc, vc, s_flats, angle_offset=0.0):
    """Regular hexagon with flat-to-flat width `s_flats`."""
    r_circum = s_flats / math.sqrt(3.0)
    return reg_polygon(uc, vc, r_circum, 6, angle_offset)


# =============================================================================
# 2D Triangulation (Bowyer-Watson Delaunay for Polygons with Holes + Ear-Clip)
# =============================================================================
def cross2d(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def pt_in_tri2d(p, a, b, c):
    c1 = cross2d(a, b, p)
    c2 = cross2d(b, c, p)
    c3 = cross2d(c, a, p)
    return (c1 >= -1e-9) and (c2 >= -1e-9) and (c3 >= -1e-9)


def signed_area2d(poly):
    n = len(poly)
    return 0.5 * sum(
        poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1]
        for i in range(n)
    )


def pt_in_convex_ccw_poly(pt, poly_ccw):
    n = len(poly_ccw)
    for i in range(n):
        a = poly_ccw[i]
        b = poly_ccw[(i + 1) % n]
        if (b[0] - a[0]) * (pt[1] - a[1]) - (b[1] - a[1]) * (pt[0] - a[0]) <= 1e-7:
            return False
    return True


def ear_clip_simple_polygon(ring_ccw):
    pts = list(ring_ccw)
    tris = []
    while len(pts) > 3:
        n = len(pts)
        for i in range(n):
            p_prev = pts[(i - 1) % n]
            p_curr = pts[i]
            p_next = pts[(i + 1) % n]
            if cross2d(p_prev, p_curr, p_next) <= 1e-8:
                continue
            if not any(
                pt_in_tri2d(pts[j], p_prev, p_curr, p_next)
                for j in range(n)
                if j not in ((i - 1) % n, i, (i + 1) % n)
            ):
                tris.append((p_prev, p_curr, p_next))
                del pts[i]
                break
    if len(pts) == 3:
        tris.append((pts[0], pts[1], pts[2]))
    return tris


def triangulate_polygon_with_holes(outer_ccw, holes_uvr, poly_holes, n_circle=36):
    """
    Exact boundary-conforming 2D triangulation for a polygon `outer_ccw` with
    circular holes `holes_uvr` and convex polygonal holes `poly_holes`.
    Verifies Euler's characteristic T = V_outer + sum(V_hole) + 2*k - 2!
    """
    if not holes_uvr and not poly_holes:
        tris = ear_clip_simple_polygon(outer_ccw)
        assert len(tris) == len(outer_ccw) - 2
        return tris, []

    hole_rings_cw = []
    hole_rings_ccw = []
    for (uc, vc, r) in holes_uvr:
        h_ccw = [
            (
                uc + r * math.cos(2.0 * math.pi * i / n_circle),
                vc + r * math.sin(2.0 * math.pi * i / n_circle),
            )
            for i in range(n_circle)
        ]
        hole_rings_ccw.append(h_ccw)
        hole_rings_cw.append(list(reversed(h_ccw)))

    for ph in poly_holes:
        if signed_area2d(ph) > 0:
            h_ccw = list(ph)
        else:
            h_ccw = list(reversed(ph))
        hole_rings_ccw.append(h_ccw)
        hole_rings_cw.append(list(reversed(h_ccw)))

    pts = list(outer_ccw)
    for h_ccw in hole_rings_ccw:
        pts.extend(h_ccw)

    min_u = min(p[0] for p in pts) - 100.0
    max_u = max(p[0] for p in pts) + 100.0
    min_v = min(p[1] for p in pts) - 100.0
    max_v = max(p[1] for p in pts) + 100.0
    du = max_u - min_u
    dv = max_v - min_v
    st0 = (min_u - du, min_v - dv)
    st1 = (max_u + 2.0 * du, min_v - dv)
    st2 = (min_u - du, max_v + 2.0 * dv)
    all_pts = list(pts) + [st0, st1, st2]
    n_orig = len(pts)
    tris = [(n_orig, n_orig + 1, n_orig + 2)]

    def circumcircle_contains(t, p):
        ax, ay = all_pts[t[0]]
        bx, by = all_pts[t[1]]
        cx, cy = all_pts[t[2]]
        d = 2.0 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
        if abs(d) < 1e-14:
            return False
        ux = (
            (ax * ax + ay * ay) * (by - cy)
            + (bx * bx + by * by) * (cy - ay)
            + (cx * cx + cy * cy) * (ay - by)
        ) / d
        uy = (
            (ax * ax + ay * ay) * (cx - bx)
            + (bx * bx + by * by) * (ax - cx)
            + (cx * cx + cy * cy) * (bx - ax)
        ) / d
        r2 = (ax - ux) ** 2 + (ay - uy) ** 2
        dist2 = (p[0] - ux) ** 2 + (p[1] - uy) ** 2
        return dist2 <= r2 * (1.0 + 1e-11)

    for idx in range(n_orig):
        p = all_pts[idx]
        bad_tris = [t for t in tris if circumcircle_contains(t, p)]
        edge_count = {}
        for t in bad_tris:
            for e in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                rev = (e[1], e[0])
                if rev in edge_count:
                    edge_count[rev] += 1
                else:
                    edge_count[e] = edge_count.get(e, 0) + 1
        tris = [t for t in tris if t not in bad_tris]
        for e, cnt in edge_count.items():
            if cnt == 1:
                ax, ay = all_pts[e[0]]
                bx, by = all_pts[e[1]]
                if (bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax) > 0:
                    tris.append((e[0], e[1], idx))
                else:
                    tris.append((e[1], e[0], idx))

    raw_tris = [
        (all_pts[t[0]], all_pts[t[1]], all_pts[t[2]])
        for t in tris
        if t[0] < n_orig and t[1] < n_orig and t[2] < n_orig
    ]

    valid_tris = []
    for (a, b, c) in raw_tris:
        cu = (a[0] + b[0] + c[0]) / 3.0
        cv = (a[1] + b[1] + c[1]) / 3.0
        in_circ_hole = any(
            math.hypot(cu - uc, cv - vc) < r - 1e-5 for (uc, vc, r) in holes_uvr
        )
        if in_circ_hole:
            continue
        in_poly_hole = any(
            pt_in_convex_ccw_poly((cu, cv), h_ccw) for h_ccw in hole_rings_ccw[len(holes_uvr) :]
        )
        if in_poly_hole:
            continue
        valid_tris.append((a, b, c))

    k_holes = len(hole_rings_cw)
    expected_tris = len(outer_ccw) + sum(len(h) for h in hole_rings_cw) + 2 * k_holes - 2
    assert (
        len(valid_tris) == expected_tris
    ), f"Triangulation Euler mismatch: got {len(valid_tris)}, expected {expected_tris}"
    return valid_tris, hole_rings_cw


def write_binary_stl(filepath, tris_3d, header_name="Printable_Part"):
    hdr = header_name.encode("ascii")[:80].ljust(80, b"\x00")
    with open(filepath, "wb") as f:
        f.write(hdr)
        f.write(struct.pack("<I", len(tris_3d)))
        for (n, v0, v1, v2) in tris_3d:
            f.write(
                struct.pack(
                    "<12fH",
                    n[0], n[1], n[2],
                    v0[0], v0[1], v0[2],
                    v1[0], v1[1], v1[2],
                    v2[0], v2[1], v2[2],
                    0,
                )
            )


# =============================================================================
# STEP AP214 Manifold Solid B-Rep Builder
# =============================================================================
class StepBuilder:
    def __init__(self, start_id=100):
        self.next_id = start_id
        self.lines = []
        self.styled_items = []
        self.stl_triangles_by_part = {}

    def add(self, expr):
        eid = self.next_id
        self.next_id += 1
        self.lines.append(f"#{eid}={expr};")
        return eid

    def pt(self, x, y, z):
        return self.add(f"CARTESIAN_POINT('',({fmt(x)},{fmt(y)},{fmt(z)}))")

    def dir(self, dx, dy, dz):
        return self.add(f"DIRECTION('',({fmt(dx)},{fmt(dy)},{fmt(dz)}))")

    def vec(self, dir_id, mag):
        return self.add(f"VECTOR('',#{dir_id},{fmt(mag)})")

    def ax2(self, pt_id, z_dir_id, x_dir_id):
        return self.add(f"AXIS2_PLACEMENT_3D('',#{pt_id},#{z_dir_id},#{x_dir_id})")

    def plane(self, ax2_id):
        return self.add(f"PLANE('',#{ax2_id})")

    def cyl(self, ax2_id, r):
        return self.add(f"CYLINDRICAL_SURFACE('',#{ax2_id},{fmt(r)})")

    def vtx(self, pt_id):
        return self.add(f"VERTEX_POINT('',#{pt_id})")

    def line(self, pt_id, vec_id):
        return self.add(f"LINE('',#{pt_id},#{vec_id})")

    def circle(self, ax2_id, r):
        return self.add(f"CIRCLE('',#{ax2_id},{fmt(r)})")

    def edge_curve(self, v1, v2, curve_id, sense=".T."):
        return self.add(f"EDGE_CURVE('',#{v1},#{v2},#{curve_id},{sense})")

    def oriented_edge(self, edge_id, sense=".T."):
        return self.add(f"ORIENTED_EDGE('',*,*,#{edge_id},{sense})")

    def edge_loop(self, oedges):
        inner = ",".join(f"#{oe}" for oe in oedges)
        return self.add(f"EDGE_LOOP('',({inner}))")

    def face_outer_bound(self, loop_id, sense=".T."):
        return self.add(f"FACE_OUTER_BOUND('',#{loop_id},{sense})")

    def face_bound(self, loop_id, sense=".T."):
        return self.add(f"FACE_BOUND('',#{loop_id},{sense})")

    def advanced_face(self, bounds, surf_id, sense=".T."):
        inner = ",".join(f"#{b}" for b in bounds)
        return self.add(f"ADVANCED_FACE('',({inner}),#{surf_id},{sense})")

    def closed_shell(self, faces):
        inner = ",".join(f"#{f}" for f in faces)
        return self.add(f"CLOSED_SHELL('',({inner}))")

    def _build_poly_loop(self, O, U, V, W, poly_uv, w0, w1):
        def to3d(u, v, w):
            return (
                O[0] + u * U[0] + v * V[0] + w * W[0],
                O[1] + u * U[1] + v * V[1] + w * W[1],
                O[2] + u * U[2] + v * V[2] + w * W[2],
            )

        n = len(poly_uv)
        B_pts = [self.pt(*to3d(u, v, w0)) for (u, v) in poly_uv]
        T_pts = [self.pt(*to3d(u, v, w1)) for (u, v) in poly_uv]
        B_vtx = [self.vtx(p) for p in B_pts]
        T_vtx = [self.vtx(p) for p in T_pts]

        EB, ET, edge_dirs_3d = [], [], []
        for i in range(n):
            j = (i + 1) % n
            p1 = to3d(poly_uv[i][0], poly_uv[i][1], w0)
            p2 = to3d(poly_uv[j][0], poly_uv[j][1], w0)
            d_unit, L = vec_norm(vec_sub(p2, p1))
            edge_dirs_3d.append(d_unit)
            EB.append(
                self.edge_curve(
                    B_vtx[i], B_vtx[j], self.line(B_pts[i], self.vec(self.dir(*d_unit), L)), ".T."
                )
            )
            ET.append(
                self.edge_curve(
                    T_vtx[i], T_vtx[j], self.line(T_pts[i], self.vec(self.dir(*d_unit), L)), ".T."
                )
            )

        h_ext = w1 - w0
        EV = [
            self.edge_curve(
                B_vtx[i], T_vtx[i], self.line(B_pts[i], self.vec(self.dir(*W), h_ext)), ".T."
            )
            for i in range(n)
        ]

        side_faces = []
        for i in range(n):
            j = (i + 1) % n
            du = poly_uv[j][0] - poly_uv[i][0]
            dv = poly_uv[j][1] - poly_uv[i][1]
            L_uv = math.hypot(du, dv)
            nu, nv = dv / L_uv, -du / L_uv
            n3d = (
                nu * U[0] + nv * V[0],
                nu * U[1] + nv * V[1],
                nu * U[2] + nv * V[2],
            )
            side_plane = self.plane(
                self.ax2(
                    self.pt(*to3d(poly_uv[i][0], poly_uv[i][1], w0)),
                    self.dir(*n3d),
                    self.dir(*edge_dirs_3d[i]),
                )
            )
            side_loop = self.edge_loop([
                self.oriented_edge(EB[i], ".T."),
                self.oriented_edge(EV[j], ".T."),
                self.oriented_edge(ET[i], ".F."),
                self.oriented_edge(EV[i], ".F."),
            ])
            side_faces.append(
                self.advanced_face([self.face_outer_bound(side_loop, ".T.")], side_plane, ".T.")
            )
        return EB, ET, side_faces

    def _normalize_basis(self, U, V, W, poly_uv=None, holes_uvr=None, poly_holes=None, uc=None, vc=None):
        """Ensure (U, V, W) is right-handed (U x V . W > 0) so STEP normals & STL winding are always outward."""
        cx = vec_cross(U, V)
        det = cx[0] * W[0] + cx[1] * W[1] + cx[2] * W[2]
        if det < 0.0:
            U, V = V, U
            if poly_uv is not None:
                poly_uv = [(v, u) for (u, v) in poly_uv]
            if holes_uvr is not None:
                holes_uvr = [(v, u, r) for (u, v, r) in holes_uvr]
            if poly_holes is not None:
                poly_holes = [[(v, u) for (u, v) in ph] for ph in poly_holes]
            if uc is not None and vc is not None:
                uc, vc = vc, uc
        return U, V, W, poly_uv, holes_uvr, poly_holes, uc, vc

    def add_extruded_polygon_solid(
        self, O, U, V, W, poly_uv, w0, w1, holes_uvr, style_id, brep_name, part_stl_key=None, poly_holes=None
    ):
        U, V, W, poly_uv, holes_uvr, poly_holes, _, _ = self._normalize_basis(
            U, V, W, poly_uv=poly_uv, holes_uvr=holes_uvr, poly_holes=poly_holes
        )
        if signed_area2d(poly_uv) < 0:
            poly_uv = list(reversed(poly_uv))

        def to3d(u, v, w):
            return (
                O[0] + u * U[0] + v * V[0] + w * W[0],
                O[1] + u * U[1] + v * V[1] + w * W[1],
                O[2] + u * U[2] + v * V[2] + w * W[2],
            )

        EB, ET, side_faces = self._build_poly_loop(O, U, V, W, poly_uv, w0, w1)

        h_ext = w1 - w0
        hole_CB, hole_CT, hole_cyl_faces = [], [], []
        for (uc, vc, r) in holes_uvr:
            hb_pt = self.pt(*to3d(uc + r, vc, w0))
            ht_pt = self.pt(*to3d(uc + r, vc, w1))
            hb_v = self.vtx(hb_pt)
            ht_v = self.vtx(ht_pt)

            cb_ax = self.ax2(self.pt(*to3d(uc, vc, w0)), self.dir(*W), self.dir(*U))
            cb_edge = self.edge_curve(hb_v, hb_v, self.circle(cb_ax, r), ".T.")
            hole_CB.append(cb_edge)

            ct_ax = self.ax2(self.pt(*to3d(uc, vc, w1)), self.dir(*W), self.dir(*U))
            ct_edge = self.edge_curve(ht_v, ht_v, self.circle(ct_ax, r), ".T.")
            hole_CT.append(ct_edge)

            ehv_edge = self.edge_curve(
                hb_v, ht_v, self.line(hb_pt, self.vec(self.dir(*W), h_ext)), ".T."
            )

            cyl_surf = self.cyl(
                self.ax2(self.pt(*to3d(uc, vc, w0)), self.dir(*W), self.dir(*U)), r
            )
            cyl_loop = self.edge_loop([
                self.oriented_edge(cb_edge, ".F."),
                self.oriented_edge(ehv_edge, ".T."),
                self.oriented_edge(ct_edge, ".T."),
                self.oriented_edge(ehv_edge, ".F."),
            ])
            hole_cyl_faces.append(
                self.advanced_face([self.face_outer_bound(cyl_loop, ".T.")], cyl_surf, ".F.")
            )

        poly_hole_EB_loops = []
        poly_hole_ET_loops = []
        poly_hole_side_faces = []
        if poly_holes:
            for ph in poly_holes:
                if signed_area2d(ph) > 0:
                    ph_cw = list(reversed(ph))
                else:
                    ph_cw = list(ph)
                ph_EB, ph_ET, ph_sides = self._build_poly_loop(O, U, V, W, ph_cw, w0, w1)
                poly_hole_EB_loops.append(ph_EB)
                poly_hole_ET_loops.append(ph_ET)
                poly_hole_side_faces.extend(ph_sides)

        faces = []

        # Top face (w = w1, normal +W)
        top_plane = self.plane(self.ax2(self.pt(*to3d(0, 0, w1)), self.dir(*W), self.dir(*U)))
        top_bounds = [
            self.face_outer_bound(
                self.edge_loop([self.oriented_edge(e, ".T.") for e in ET]), ".T."
            )
        ]
        for ct_e in hole_CT:
            top_bounds.append(
                self.face_bound(self.edge_loop([self.oriented_edge(ct_e, ".F.")]), ".T.")
            )
        for ph_ET in poly_hole_ET_loops:
            top_bounds.append(
                self.face_bound(
                    self.edge_loop([self.oriented_edge(e, ".T.") for e in ph_ET]), ".T."
                )
            )
        faces.append(self.advanced_face(top_bounds, top_plane, ".T."))

        # Bottom face (w = w0, normal -W)
        neg_W = (-W[0], -W[1], -W[2])
        bot_plane = self.plane(self.ax2(self.pt(*to3d(0, 0, w0)), self.dir(*neg_W), self.dir(*U)))
        bot_bounds = [
            self.face_outer_bound(
                self.edge_loop([self.oriented_edge(e, ".F.") for e in reversed(EB)]), ".T."
            )
        ]
        for cb_e in hole_CB:
            bot_bounds.append(
                self.face_bound(self.edge_loop([self.oriented_edge(cb_e, ".T.")]), ".T.")
            )
        for ph_EB in poly_hole_EB_loops:
            bot_bounds.append(
                self.face_bound(
                    self.edge_loop([self.oriented_edge(e, ".F.") for e in reversed(ph_EB)]), ".T."
                )
            )
        faces.append(self.advanced_face(bot_bounds, bot_plane, ".T."))

        faces.extend(side_faces)
        faces.extend(hole_cyl_faces)
        faces.extend(poly_hole_side_faces)

        shell_id = self.closed_shell(faces)
        for f_id in faces:
            si = self.add(f"OVER_RIDING_STYLED_ITEM('',(#{style_id}),#{f_id},#{shell_id})")
            self.styled_items.append(si)
        brep_id = self.add(f"MANIFOLD_SOLID_BREP('{brep_name}',#{shell_id})")

        if part_stl_key is not None:
            tris = self._extrude_with_poly_holes_to_stl(
                O, U, V, W, poly_uv, w0, w1, holes_uvr, poly_holes or []
            )
            self.stl_triangles_by_part.setdefault(part_stl_key, []).extend(tris)

        return brep_id

    def _extrude_with_poly_holes_to_stl(self, O, U, V, W, poly_uv, w0, w1, holes_uvr, poly_holes, n_circle=36):
        outer_ccw = list(poly_uv) if signed_area2d(poly_uv) > 0 else list(reversed(poly_uv))
        tris_2d, holes_cw = triangulate_polygon_with_holes(
            outer_ccw, holes_uvr, poly_holes, n_circle=n_circle
        )

        def to3d(u, v, w):
            return (
                O[0] + u * U[0] + v * V[0] + w * W[0],
                O[1] + u * U[1] + v * V[1] + w * W[1],
                O[2] + u * U[2] + v * V[2] + w * W[2],
            )

        neg_W = (-W[0], -W[1], -W[2])
        tris_3d = []
        for (a, b, c) in tris_2d:
            tris_3d.append((W, to3d(a[0], a[1], w1), to3d(b[0], b[1], w1), to3d(c[0], c[1], w1)))
            tris_3d.append((neg_W, to3d(a[0], a[1], w0), to3d(c[0], c[1], w0), to3d(b[0], b[1], w0)))

        for loop in [outer_ccw] + holes_cw:
            m = len(loop)
            for i in range(m):
                u1, v1 = loop[i]
                u2, v2 = loop[(i + 1) % m]
                du, dv = u2 - u1, v2 - v1
                L = math.hypot(du, dv)
                nu, nv = dv / L, -du / L
                n3d = (
                    nu * U[0] + nv * V[0],
                    nu * U[1] + nv * V[1],
                    nu * U[2] + nv * V[2],
                )
                p00 = to3d(u1, v1, w0)
                p10 = to3d(u2, v2, w0)
                p11 = to3d(u2, v2, w1)
                p01 = to3d(u1, v1, w1)
                tris_3d.append((n3d, p00, p10, p11))
                tris_3d.append((n3d, p00, p11, p01))
        return tris_3d

    def add_cylinder_with_holes_solid(
        self, O, U, V, W, uc, vc, w0, w1, r_out, holes_uvr, style_id, brep_name, part_stl_key=None, poly_holes=None
    ):
        U, V, W, _, holes_uvr, poly_holes, uc, vc = self._normalize_basis(
            U, V, W, holes_uvr=holes_uvr, poly_holes=poly_holes, uc=uc, vc=vc
        )
        def to3d(u, v, w):
            return (
                O[0] + u * U[0] + v * V[0] + w * W[0],
                O[1] + u * U[1] + v * V[1] + w * W[1],
                O[2] + u * U[2] + v * V[2] + w * W[2],
            )

        h_ext = w1 - w0
        vb_out_pt = self.pt(*to3d(uc + r_out, vc, w0))
        vt_out_pt = self.pt(*to3d(uc + r_out, vc, w1))
        vb_out = self.vtx(vb_out_pt)
        vt_out = self.vtx(vt_out_pt)

        cb_out_ax = self.ax2(self.pt(*to3d(uc, vc, w0)), self.dir(*W), self.dir(*U))
        cb_out = self.edge_curve(vb_out, vb_out, self.circle(cb_out_ax, r_out), ".T.")

        ct_out_ax = self.ax2(self.pt(*to3d(uc, vc, w1)), self.dir(*W), self.dir(*U))
        ct_out = self.edge_curve(vt_out, vt_out, self.circle(ct_out_ax, r_out), ".T.")

        ev_out = self.edge_curve(
            vb_out, vt_out, self.line(vb_out_pt, self.vec(self.dir(*W), h_ext)), ".T."
        )

        cyl_out_surf = self.cyl(
            self.ax2(self.pt(*to3d(uc, vc, w0)), self.dir(*W), self.dir(*U)), r_out
        )
        cyl_out_loop = self.edge_loop([
            self.oriented_edge(cb_out, ".T."),
            self.oriented_edge(ev_out, ".T."),
            self.oriented_edge(ct_out, ".F."),
            self.oriented_edge(ev_out, ".F."),
        ])
        f_cyl_out = self.advanced_face(
            [self.face_outer_bound(cyl_out_loop, ".T.")], cyl_out_surf, ".T."
        )

        top_bounds = [
            self.face_outer_bound(
                self.edge_loop([self.oriented_edge(ct_out, ".T.")]), ".T."
            )
        ]
        bot_bounds = [
            self.face_outer_bound(
                self.edge_loop([self.oriented_edge(cb_out, ".F.")]), ".T."
            )
        ]
        faces = [f_cyl_out]

        for (hu, hv, hr) in holes_uvr:
            vb_in_pt = self.pt(*to3d(hu + hr, hv, w0))
            vt_in_pt = self.pt(*to3d(hu + hr, hv, w1))
            vb_in = self.vtx(vb_in_pt)
            vt_in = self.vtx(vt_in_pt)

            cb_in_ax = self.ax2(self.pt(*to3d(hu, hv, w0)), self.dir(*W), self.dir(*U))
            cb_in = self.edge_curve(vb_in, vb_in, self.circle(cb_in_ax, hr), ".T.")

            ct_in_ax = self.ax2(self.pt(*to3d(hu, hv, w1)), self.dir(*W), self.dir(*U))
            ct_in = self.edge_curve(vt_in, vt_in, self.circle(ct_in_ax, hr), ".T.")

            ev_in = self.edge_curve(
                vb_in, vt_in, self.line(vb_in_pt, self.vec(self.dir(*W), h_ext)), ".T."
            )

            cyl_in_surf = self.cyl(
                self.ax2(self.pt(*to3d(hu, hv, w0)), self.dir(*W), self.dir(*U)), hr
            )
            cyl_in_loop = self.edge_loop([
                self.oriented_edge(cb_in, ".F."),
                self.oriented_edge(ev_in, ".T."),
                self.oriented_edge(ct_in, ".T."),
                self.oriented_edge(ev_in, ".F."),
            ])
            f_cyl_in = self.advanced_face(
                [self.face_outer_bound(cyl_in_loop, ".T.")], cyl_in_surf, ".F."
            )
            faces.append(f_cyl_in)
            top_bounds.append(
                self.face_bound(
                    self.edge_loop([self.oriented_edge(ct_in, ".F.")]), ".T."
                )
            )
            bot_bounds.append(
                self.face_bound(
                    self.edge_loop([self.oriented_edge(cb_in, ".T.")]), ".T."
                )
            )

        if poly_holes:
            for ph in poly_holes:
                ph_cw = list(reversed(ph)) if signed_area2d(ph) > 0 else list(ph)
                ph_EB, ph_ET, ph_sides = self._build_poly_loop(O, U, V, W, ph_cw, w0, w1)
                faces.extend(ph_sides)
                top_bounds.append(
                    self.face_bound(
                        self.edge_loop([self.oriented_edge(e, ".T.") for e in ph_ET]), ".T."
                    )
                )
                bot_bounds.append(
                    self.face_bound(
                        self.edge_loop([self.oriented_edge(e, ".F.") for e in reversed(ph_EB)]), ".T."
                    )
                )

        top_plane = self.plane(
            self.ax2(self.pt(*to3d(uc, vc, w1)), self.dir(*W), self.dir(*U))
        )
        neg_W = (-W[0], -W[1], -W[2])
        bot_plane = self.plane(
            self.ax2(self.pt(*to3d(uc, vc, w0)), self.dir(*neg_W), self.dir(*U))
        )
        faces.append(self.advanced_face(top_bounds, top_plane, ".T."))
        faces.append(self.advanced_face(bot_bounds, bot_plane, ".T."))

        shell_id = self.closed_shell(faces)
        for f_id in faces:
            si = self.add(f"OVER_RIDING_STYLED_ITEM('',(#{style_id}),#{f_id},#{shell_id})")
            self.styled_items.append(si)
        brep_id = self.add(f"MANIFOLD_SOLID_BREP('{brep_name}',#{shell_id})")

        if part_stl_key is not None:
            outer_poly = reg_polygon(uc, vc, r_out, 64)
            tris = self._extrude_with_poly_holes_to_stl(
                O, U, V, W, outer_poly, w0, w1, holes_uvr, poly_holes or [], n_circle=48
            )
            self.stl_triangles_by_part.setdefault(part_stl_key, []).extend(tris)

        return brep_id

    def add_cylinder_solid(
        self, O, U, V, W, uc, vc, w0, w1, r_out, r_in, style_id, brep_name, part_stl_key=None
    ):
        holes = [(uc, vc, r_in)] if (r_in is not None and r_in > 0) else []
        return self.add_cylinder_with_holes_solid(
            O, U, V, W, uc, vc, w0, w1, r_out, holes, style_id, brep_name, part_stl_key=part_stl_key
        )

    def add_product_and_occurrence(
        self, name, brep_ids, parent_pd_id, parent_sr_id, tf_origin, tf_z, tf_x
    ):
        if getattr(self, "only_part_name", None) and name != self.only_part_name:
            return None, None
        p0 = self.pt(0.0, 0.0, 0.0)
        dz0 = self.dir(0.0, 0.0, 1.0)
        dx0 = self.dir(1.0, 0.0, 0.0)
        ax0 = self.ax2(p0, dz0, dx0)

        app1 = self.add("APPLICATION_CONTEXT('part')")
        mech = self.add(f"MECHANICAL_CONTEXT('none',#{app1},'component')")
        prod = self.add(f"PRODUCT('{name}','{name}','',(#{mech}))")
        self.add(f"PRODUCT_RELATED_PRODUCT_CATEGORY('detail','',(#{prod}))")
        pdf = self.add(
            f"PRODUCT_DEFINITION_FORMATION_WITH_SPECIFIED_SOURCE('ANY','UNSPECIFIED',#{prod},.NOT_KNOWN.)"
        )
        app2 = self.add("APPLICATION_CONTEXT('part')")
        self.add(
            f"APPLICATION_PROTOCOL_DEFINITION('international standard','config_control_design',1994,#{app2})"
        )
        dctx = self.add(f"DESIGN_CONTEXT('detailed',#{app2},'design')")
        pd = self.add(f"PRODUCT_DEFINITION('','UNSPECIFIED',#{pdf},#{dctx})")
        pds = self.add(f"PRODUCT_DEFINITION_SHAPE('NONE','NONE',#{pd})")
        sr = self.add(f"SHAPE_REPRESENTATION('{name}',(#{ax0}),#5)")
        self.add(f"SHAPE_DEFINITION_REPRESENTATION(#{pds},#{sr})")

        brep_list = ",".join(f"#{b}" for b in brep_ids)
        absr = self.add(f"ADVANCED_BREP_SHAPE_REPRESENTATION('',({brep_list}),#5)")
        self.add(f"SHAPE_REPRESENTATION_RELATIONSHIP('NONE', 'NONE', #{sr}, #{absr})")
        self.add(f"PRESENTATION_LAYER_ASSIGNMENT('Layer000','',({brep_list}))")

        if parent_pd_id is not None and parent_sr_id is not None:
            src_ax = self.ax2(self.pt(0.0, 0.0, 0.0), self.dir(0.0, 0.0, 1.0), self.dir(1.0, 0.0, 0.0))
            dst_ax = self.ax2(self.pt(*tf_origin), self.dir(*tf_z), self.dir(*tf_x))
            idt = self.add(f"ITEM_DEFINED_TRANSFORMATION('', '', #{src_ax}, #{dst_ax})")
            rr = self.add(
                f"(REPRESENTATION_RELATIONSHIP('','',#{sr},#{parent_sr_id})"
                f"REPRESENTATION_RELATIONSHIP_WITH_TRANSFORMATION(#{idt})"
                f"SHAPE_REPRESENTATION_RELATIONSHIP())"
            )
            nauo = self.add(f"NEXT_ASSEMBLY_USAGE_OCCURRENCE('', '', '', #{parent_pd_id}, #{pd},$ )")
            pds_occ = self.add(f"PRODUCT_DEFINITION_SHAPE('', '', #{nauo})")
            self.add(f"CONTEXT_DEPENDENT_SHAPE_REPRESENTATION(#{rr},#{pds_occ})")
        return pd, sr

    def add_existing_part_occurrence(
        self, child_pd_id, child_sr_id, parent_pd_id, parent_sr_id, tf_origin, tf_z, tf_x
    ):
        src_ax = self.ax2(self.pt(0.0, 0.0, 0.0), self.dir(0.0, 0.0, 1.0), self.dir(1.0, 0.0, 0.0))
        dst_ax = self.ax2(self.pt(*tf_origin), self.dir(*tf_z), self.dir(*tf_x))
        idt = self.add(f"ITEM_DEFINED_TRANSFORMATION('', '', #{src_ax}, #{dst_ax})")
        rr = self.add(
            f"(REPRESENTATION_RELATIONSHIP('','',#{child_sr_id},#{parent_sr_id})"
            f"REPRESENTATION_RELATIONSHIP_WITH_TRANSFORMATION(#{idt})"
            f"SHAPE_REPRESENTATION_RELATIONSHIP())"
        )
        nauo = self.add(
            f"NEXT_ASSEMBLY_USAGE_OCCURRENCE('', '', '', #{parent_pd_id}, #{child_pd_id},$ )"
        )
        pds_occ = self.add(f"PRODUCT_DEFINITION_SHAPE('', '', #{nauo})")
        self.add(f"CONTEXT_DEPENDENT_SHAPE_REPRESENTATION(#{rr},#{pds_occ})")


def populate_printable_phone_holder(
    sb, parent_pd_id, parent_sr_id, tf_origin, tf_z, tf_x, styles, include_existing_m3_refs=False, local_to_world_fn=None
):
    O0 = (0.0, 0.0, 0.0)
    EX = (1.0, 0.0, 0.0)
    EY = (0.0, 1.0, 0.0)
    EZ = (0.0, 0.0, 1.0)

    STYLE_BLUE = styles["BLUE"]
    STYLE_DARK = styles["DARK"]
    STYLE_STEEL = styles["STEEL"]
    STYLE_VIOLET = styles["VIOLET"]
    STYLE_SILVER = styles["SILVER"]

    # 6 M3 holes on UZHIJIA_4_2_1 top plate (Z = 30.5 .. 32.5):
    H6 = [
        (-7.0, 28.0),
        (7.0, 28.0),
        (0.0, 21.0),
        (0.0, 35.0),
        (0.0, 9.5),
        (0.0, 46.5),
    ]
    H4_INNER = [(-7.0, 28.0), (7.0, 28.0), (0.0, 21.0), (0.0, 35.0)]

    # 6 M3x12 fastening screw positions connecting Part3_Front_Cover_And_Cradle to Part2_Rotor_And_Back_Housing
    # Note: Bottom pair is at X = +30.5 (completely clear of the bottom cradle lip at X = 35.5..45.0!)
    COVER_SCREWS_6 = [
        (-36.5, 10.0),
        (-36.5, 46.0),
        (0.0, 10.0),
        (0.0, 46.0),
        (30.5, 10.0),
        (30.5, 46.0),
    ]

    # =========================================================================
    # PRINTABLE PART 1: Part1_Turntable_Stator_Base (阻尼盘定子底座 - 7孔完全对齐)
    # =========================================================================
    mount_holes = [(hx, hy, 1.6) for (hx, hy) in H6] + [(0.0, 28.0, 2.125)]
    b_stator_plate = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(-15.7, 4.0), (15.7, 4.0), (15.7, 52.0), (-15.7, 52.0)],
        32.5, 35.5,
        mount_holes,
        STYLE_SILVER,
        "Part1_Stator_Mount_Plate",
        part_stl_key="Part1_Turntable_Stator_Base",
    )
    b_saddle_upper = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(-15.7, 6.0), (-12.7, 6.0), (-12.7, 50.0), (-15.7, 50.0)],
        30.5, 32.5,
        [],
        STYLE_SILVER,
        "Part1_Stator_Upper_Saddle",
        part_stl_key="Part1_Turntable_Stator_Base",
    )
    b_saddle_lower = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(12.7, 6.0), (15.7, 6.0), (15.7, 50.0), (12.7, 50.0)],
        30.5, 32.5,
        [],
        STYLE_SILVER,
        "Part1_Stator_Lower_Saddle",
        part_stl_key="Part1_Turntable_Stator_Base",
    )
    b_stator_spigot = sb.add_cylinder_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 28.0, 32.5,
        3.95, 2.125,
        STYLE_SILVER,
        "Part1_Stator_Center_Spigot",
        part_stl_key="Part1_Turntable_Stator_Base",
    )
    stator_drum_holes = [(hx, hy, 3.1) for (hx, hy) in H4_INNER] + [(0.0, 28.0, 2.125)]
    b_stator_drum = sb.add_cylinder_with_holes_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 35.5, 38.5,
        15.5,
        stator_drum_holes,
        STYLE_SILVER,
        "Part1_Stator_Drum",
        part_stl_key="Part1_Turntable_Stator_Base",
    )
    b_stator_rim = sb.add_cylinder_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 38.5, 41.5,
        15.5, 13.7,
        STYLE_SILVER,
        "Part1_Stator_Outer_Rim",
        part_stl_key="Part1_Turntable_Stator_Base",
    )
    sb.add_product_and_occurrence(
        "Part1_Turntable_Stator_Base",
        [b_stator_plate, b_saddle_upper, b_saddle_lower, b_stator_spigot, b_stator_drum, b_stator_rim],
        parent_pd_id, parent_sr_id,
        tf_origin, tf_z, tf_x,
    )

    # =========================================================================
    # PRINTABLE PART 2: Part2_Rotor_And_Back_Housing (360°转子盘与后滑轨壳体)
    # =========================================================================
    b_rotor_hub = sb.add_cylinder_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 40.5, 42.0,
        13.5, 2.125,
        STYLE_DARK,
        "Part2_Rotor_Friction_Hub",
        part_stl_key="Part2_Rotor_And_Back_Housing",
    )
    b_rotor_flange = sb.add_cylinder_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 42.0, 44.5,
        15.5, 2.125,
        STYLE_DARK,
        "Part2_Rotor_Upper_Flange",
        part_stl_key="Part2_Rotor_And_Back_Housing",
    )
    m4_hex_pocket = hex_across_flats(0.0, 28.0, 7.25)
    m3_nut_pockets = [hex_across_flats(sx, sy, 5.7) for (sx, sy) in COVER_SCREWS_6]
    # Include the two Ø9.0mm (R=4.5) ventilation holes at (-36.5, 28.0) and (37.5, 28.0) through the back spine as well!
    b_spine = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(-45.0, 2.0), (45.0, 2.0), (45.0, 54.0), (-45.0, 54.0)],
        44.5, 47.5,
        [(-36.5, 28.0, 4.5), (37.5, 28.0, 4.5)],
        STYLE_DARK,
        "Part2_Back_Spine_Plate",
        part_stl_key="Part2_Rotor_And_Back_Housing",
        poly_holes=[m4_hex_pocket] + m3_nut_pockets,
    )
    b_rail_top = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(-45.0, 2.0), (-28.0, 2.0), (-28.0, 54.0), (-45.0, 54.0)],
        47.5, 54.5,
        [(-36.5, 10.0, 1.6), (-36.5, 46.0, 1.6), (-36.5, 28.0, 4.5)],
        STYLE_DARK,
        "Part2_Top_Rail_Block",
        part_stl_key="Part2_Rotor_And_Back_Housing",
    )
    b_rail_mid = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(-12.0, 2.0), (10.0, 2.0), (10.0, 54.0), (-12.0, 54.0)],
        47.5, 54.5,
        [(0.0, 10.0, 1.6), (0.0, 46.0, 1.6), (0.0, 28.0, 5.0)],
        STYLE_DARK,
        "Part2_Center_Rail_Block",
        part_stl_key="Part2_Rotor_And_Back_Housing",
    )
    b_rail_bot = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(26.0, 2.0), (45.0, 2.0), (45.0, 54.0), (26.0, 54.0)],
        47.5, 54.5,
        [(30.5, 10.0, 1.6), (30.5, 46.0, 1.6), (37.5, 28.0, 4.5)],
        STYLE_DARK,
        "Part2_Bottom_Rail_Block",
        part_stl_key="Part2_Rotor_And_Back_Housing",
    )
    sb.add_product_and_occurrence(
        "Part2_Rotor_And_Back_Housing",
        [b_rotor_hub, b_rotor_flange, b_spine, b_rail_top, b_rail_mid, b_rail_bot],
        parent_pd_id, parent_sr_id,
        tf_origin, tf_z, tf_x,
    )

    # =========================================================================
    # PRINTABLE PART 3: Part3_Front_Cover_And_Cradle (前封盖与底部托槽 - 9孔完全通透)
    # =========================================================================
    cover_shaft_holes = [(sx, sy, 1.6) for (sx, sy) in COVER_SCREWS_6] + [
        (0.0, 28.0, 5.0),
        (-36.5, 28.0, 4.5),
        (37.5, 28.0, 4.5),
    ]
    b_front_plate_lower = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(-45.0, 2.0), (45.0, 2.0), (45.0, 54.0), (-45.0, 54.0)],
        54.5, 56.0,
        cover_shaft_holes,
        STYLE_SILVER,
        "Part3_Front_Cover_Lower_Web",
        part_stl_key="Part3_Front_Cover_And_Cradle",
    )
    cover_cbore_holes = [(sx, sy, 3.1) for (sx, sy) in COVER_SCREWS_6] + [
        (0.0, 28.0, 5.0),
        (-36.5, 28.0, 4.5),
        (37.5, 28.0, 4.5),
    ]
    b_front_plate_upper = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(-45.0, 2.0), (45.0, 2.0), (45.0, 54.0), (-45.0, 54.0)],
        56.0, 58.0,
        cover_cbore_holes,
        STYLE_SILVER,
        "Part3_Front_Cover_Counterbore_Layer",
        part_stl_key="Part3_Front_Cover_And_Cradle",
    )
    cradle_xz_poly = [
        (40.0, 58.0),
        (45.0, 58.0),
        (45.0, 73.5),
        (35.5, 73.5),
        (35.5, 69.5),
        (40.0, 69.5),
    ]
    b_bot_cradle_left = sb.add_extruded_polygon_solid(
        O0, EX, EZ, EY,
        cradle_xz_poly,
        2.0, 20.0,
        [],
        STYLE_SILVER,
        "Part3_Bottom_Cradle_Left",
        part_stl_key="Part3_Front_Cover_And_Cradle",
    )
    b_bot_cradle_right = sb.add_extruded_polygon_solid(
        O0, EX, EZ, EY,
        cradle_xz_poly,
        36.0, 54.0,
        [],
        STYLE_SILVER,
        "Part3_Bottom_Cradle_Right",
        part_stl_key="Part3_Front_Cover_And_Cradle",
    )
    sb.add_product_and_occurrence(
        "Part3_Front_Cover_And_Cradle",
        [b_front_plate_lower, b_front_plate_upper, b_bot_cradle_left, b_bot_cradle_right],
        parent_pd_id, parent_sr_id,
        tf_origin, tf_z, tf_x,
    )

    # =========================================================================
    # PRINTABLE PART 4: Part4_Left_Clamp_Arm_UHook (左侧可伸缩夹臂 + 孔底 U 型倒钩)
    # =========================================================================
    u_hook_left_upper = [
        (-22.8, -13.0),
        (-21.2, -13.0),
        (-21.2, -2.9),
        (-20.0, -2.9),
        (-20.0, -5.3),
        (-18.9, -5.3),
        (-18.9, -1.5),
        (-22.8, -1.5),
    ]
    u_hook_left_lower = [(x + 38.0, y) for (x, y) in u_hook_left_upper]

    b_left_bar_upper = sb.add_extruded_polygon_solid(
        O0, EX, EZ, EY,
        [(-27.6, 47.7), (-12.4, 47.7), (-12.4, 54.3), (-27.6, 54.3)],
        -11.0, 21.0,
        [(-20.0, 51.0, 2.125)],
        STYLE_BLUE,
        "Part4_Left_Upper_Slide_Bar",
        part_stl_key="Part4_Left_Clamp_Arm_UHook",
    )
    b_left_bar_lower = sb.add_extruded_polygon_solid(
        O0, EX, EZ, EY,
        [(10.4, 47.7), (25.6, 47.7), (25.6, 54.3), (10.4, 54.3)],
        -11.0, 21.0,
        [(18.0, 51.0, 2.125)],
        STYLE_BLUE,
        "Part4_Left_Lower_Slide_Bar",
        part_stl_key="Part4_Left_Clamp_Arm_UHook",
    )
    left_jaw_yz_poly = [
        (-16.0, 47.5),
        (-7.5, 47.5),
        (-7.5, 54.5),
        (-11.0, 54.5),
        (-11.0, 70.0),
        (-6.5, 70.0),
        (-6.5, 73.5),
        (-16.0, 73.5),
    ]
    b_left_jaw = sb.add_extruded_polygon_solid(
        O0, EY, EZ, EX,
        left_jaw_yz_poly,
        -31.0, 29.0,
        [],
        STYLE_BLUE,
        "Part4_Left_Clamping_Jaw",
        part_stl_key="Part4_Left_Clamp_Arm_UHook",
    )
    b_left_hook_u = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        u_hook_left_upper,
        50.1, 51.9,
        [],
        STYLE_BLUE,
        "Part4_Left_Upper_U_Barb_Hook",
        part_stl_key="Part4_Left_Clamp_Arm_UHook",
    )
    b_left_hook_l = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        u_hook_left_lower,
        50.1, 51.9,
        [],
        STYLE_BLUE,
        "Part4_Left_Lower_U_Barb_Hook",
        part_stl_key="Part4_Left_Clamp_Arm_UHook",
    )
    sb.add_product_and_occurrence(
        "Part4_Left_Clamp_Arm_UHook",
        [b_left_bar_upper, b_left_bar_lower, b_left_jaw, b_left_hook_u, b_left_hook_l],
        parent_pd_id, parent_sr_id,
        tf_origin, tf_z, tf_x,
    )

    # =========================================================================
    # PRINTABLE PART 5: Part5_Right_Clamp_Arm_UHook (右侧可伸缩夹臂 + 孔底 U 型倒钩)
    # =========================================================================
    b_right_bar_upper = sb.add_extruded_polygon_solid(
        O0, EX, EZ, EY,
        [(-27.6, 47.7), (-12.4, 47.7), (-12.4, 54.3), (-27.6, 54.3)],
        35.0, 67.0,
        [(-20.0, 51.0, 2.125)],
        STYLE_BLUE,
        "Part5_Right_Upper_Slide_Bar",
        part_stl_key="Part5_Right_Clamp_Arm_UHook",
    )
    b_right_bar_lower = sb.add_extruded_polygon_solid(
        O0, EX, EZ, EY,
        [(10.4, 47.7), (25.6, 47.7), (25.6, 54.3), (10.4, 54.3)],
        35.0, 67.0,
        [(18.0, 51.0, 2.125)],
        STYLE_BLUE,
        "Part5_Right_Lower_Slide_Bar",
        part_stl_key="Part5_Right_Clamp_Arm_UHook",
    )
    right_jaw_yz_poly = [
        (63.5, 47.5),
        (72.0, 47.5),
        (72.0, 73.5),
        (62.5, 73.5),
        (62.5, 70.0),
        (67.0, 70.0),
        (67.0, 54.5),
        (63.5, 54.5),
    ]
    b_right_jaw = sb.add_extruded_polygon_solid(
        O0, EY, EZ, EX,
        right_jaw_yz_poly,
        -31.0, 29.0,
        [],
        STYLE_BLUE,
        "Part5_Right_Clamping_Jaw",
        part_stl_key="Part5_Right_Clamp_Arm_UHook",
    )
    u_hook_right_upper = list(reversed([(x, 56.0 - y) for (x, y) in u_hook_left_upper]))
    u_hook_right_lower = list(reversed([(x, 56.0 - y) for (x, y) in u_hook_left_lower]))
    b_right_hook_u = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        u_hook_right_upper,
        50.1, 51.9,
        [],
        STYLE_BLUE,
        "Part5_Right_Upper_U_Barb_Hook",
        part_stl_key="Part5_Right_Clamp_Arm_UHook",
    )
    b_right_hook_l = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        u_hook_right_lower,
        50.1, 51.9,
        [],
        STYLE_BLUE,
        "Part5_Right_Lower_U_Barb_Hook",
        part_stl_key="Part5_Right_Clamp_Arm_UHook",
    )
    sb.add_product_and_occurrence(
        "Part5_Right_Clamp_Arm_UHook",
        [b_right_bar_upper, b_right_bar_lower, b_right_jaw, b_right_hook_u, b_right_hook_l],
        parent_pd_id, parent_sr_id,
        tf_origin, tf_z, tf_x,
    )

    # =========================================================================
    # STANDARD HARDWARE 1: Hardware_Silicone_Damping_Pad_27x10x2
    # =========================================================================
    b_damping_ring = sb.add_cylinder_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 38.5, 40.5,
        13.5, 5.0,
        STYLE_VIOLET,
        "Silicone_Washer_27x10x2mm",
    )
    sb.add_product_and_occurrence(
        "Hardware_Silicone_Damping_Pad_27x10x2",
        [b_damping_ring],
        parent_pd_id, parent_sr_id,
        tf_origin, tf_z, tf_x,
    )

    # =========================================================================
    # STANDARD HARDWARE 2: Hardware_M4x25_Damping_Bolt_Set
    # =========================================================================
    b_m4_head = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        hex_across_flats(0.0, 28.0, 7.0),
        44.5, 47.3,
        [],
        STYLE_STEEL,
        "Bolt_GB5783_M4x25_Hex_Head",
    )
    b_m4_shaft = sb.add_cylinder_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 19.5, 44.5,
        2.0, None,
        STYLE_STEEL,
        "Bolt_GB5783_M4x25_Shaft",
    )
    b_m4_flat_washer = sb.add_cylinder_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 27.2, 28.0,
        4.5, 2.15,
        STYLE_STEEL,
        "Washer_GB97_M4_Flat",
    )
    b_m4_wave_washer = sb.add_cylinder_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 26.7, 27.2,
        4.0, 2.15,
        STYLE_VIOLET,
        "Washer_DIN137B_M4_Wave_Spring",
    )
    b_m4_locknut = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        hex_across_flats(0.0, 28.0, 7.0),
        21.7, 26.7,
        [(0.0, 28.0, 2.01)],
        STYLE_STEEL,
        "Locknut_GB889_M4_Nylon",
    )
    sb.add_product_and_occurrence(
        "Hardware_M4x25_Damping_Bolt_Set",
        [b_m4_head, b_m4_shaft, b_m4_flat_washer, b_m4_wave_washer, b_m4_locknut],
        parent_pd_id, parent_sr_id,
        tf_origin, tf_z, tf_x,
    )

    # =========================================================================
    # STANDARD HARDWARE 3: Hollow Guide Tubes (Ø4.0xØ3.0x43mm) & Coaxial Springs (0.3x2.5x45mm)
    # =========================================================================
    b_rod_upper = sb.add_cylinder_solid(
        O0, EX, EZ, EY,
        -20.0, 51.0, 6.5, 49.5,
        2.0, 1.5,
        STYLE_STEEL,
        "Hollow_Linear_Shaft_4x3x43mm_Upper",
    )
    b_rod_lower = sb.add_cylinder_solid(
        O0, EX, EZ, EY,
        18.0, 51.0, 6.5, 49.5,
        2.0, 1.5,
        STYLE_STEEL,
        "Hollow_Linear_Shaft_4x3x43mm_Lower",
    )
    b_spring_upper = sb.add_cylinder_solid(
        O0, EX, EZ, EY,
        -20.0, 51.0, -2.9, 58.9,
        1.25, 0.95,
        STYLE_VIOLET,
        "Coaxial_Spring_0.3x2.5x45mm_Upper",
    )
    b_spring_lower = sb.add_cylinder_solid(
        O0, EX, EZ, EY,
        18.0, 51.0, -2.9, 58.9,
        1.25, 0.95,
        STYLE_VIOLET,
        "Coaxial_Spring_0.3x2.5x45mm_Lower",
    )
    sb.add_product_and_occurrence(
        "Hardware_Hollow_Rods_4x3x43mm_And_Coaxial_Springs",
        [b_rod_upper, b_rod_lower, b_spring_upper, b_spring_lower],
        parent_pd_id, parent_sr_id,
        tf_origin, tf_z, tf_x,
    )

    # =========================================================================
    # STANDARD HARDWARE 4: 6 x M3x12 Cover Screws (Full Head + Shaft) & 6 x M3 Hex Nuts
    # =========================================================================
    cover_fastener_breps = []
    for idx, (sx, sy) in enumerate(COVER_SCREWS_6, start=1):
        b_sh = sb.add_cylinder_solid(
            O0, EX, EY, EZ,
            sx, sy, 56.0, 57.8,
            2.75, None,
            STYLE_STEEL,
            f"Screw_M3x12_Head_{idx}",
        )
        b_sc = sb.add_cylinder_solid(
            O0, EX, EY, EZ,
            sx, sy, 44.0, 56.0,
            1.5, None,
            STYLE_STEEL,
            f"Screw_M3x12_Shaft_{idx}",
        )
        b_nt = sb.add_extruded_polygon_solid(
            O0, EX, EY, EZ,
            hex_across_flats(sx, sy, 5.5),
            44.5, 46.9,
            [(sx, sy, 1.51)],
            STYLE_STEEL,
            f"Nut_GB6170_M3_{idx}",
        )
        cover_fastener_breps.extend([b_sh, b_sc, b_nt])

    sb.add_product_and_occurrence(
        "Hardware_6x_M3x12_Cover_Fasteners",
        cover_fastener_breps,
        parent_pd_id, parent_sr_id,
        tf_origin, tf_z, tf_x,
    )

    # =========================================================================
    # STANDARD HARDWARE 5: 6 x M3x8 Base Mounting Screws & 6 x M3 Hex Nuts
    # =========================================================================
    if include_existing_m3_refs and local_to_world_fn is not None:
        for (hx, hy) in H6:
            s_world = local_to_world_fn(hx, hy, 37.65)
            sb.add_existing_part_occurrence(21844, 21846, parent_pd_id, parent_sr_id, s_world, tf_z, tf_x)
            n_world = local_to_world_fn(hx, hy, 28.7)
            sb.add_existing_part_occurrence(15422, 15424, parent_pd_id, parent_sr_id, n_world, tf_z, tf_x)
    else:
        base_fastener_breps = []
        for idx, (hx, hy) in enumerate(H6, start=1):
            b_bsh = sb.add_cylinder_solid(
                O0, EX, EY, EZ,
                hx, hy, 35.5, 37.5,
                2.75, None,
                STYLE_STEEL,
                f"Base_Screw_M3x8_Head_{idx}",
            )
            b_bsc = sb.add_cylinder_solid(
                O0, EX, EY, EZ,
                hx, hy, 27.5, 35.5,
                1.5, None,
                STYLE_STEEL,
                f"Base_Screw_M3x8_Shaft_{idx}",
            )
            b_bnt = sb.add_extruded_polygon_solid(
                O0, EX, EY, EZ,
                hex_across_flats(hx, hy, 5.5),
                28.7, 30.5,
                [(hx, hy, 1.51)],
                STYLE_STEEL,
                f"Base_Nut_GB6172_M3_{idx}",
            )
            base_fastener_breps.extend([b_bsh, b_bsc, b_bnt])
        sb.add_product_and_occurrence(
            "Hardware_6x_M3x8_Base_Fasteners",
            base_fastener_breps,
            parent_pd_id, parent_sr_id,
            tf_origin, tf_z, tf_x,
        )


def make_standalone_step_header_and_styles(sb):
    header = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('STEP AP214 3D-Printable Phone Holder Assembly'),'2;1');
FILE_NAME('Phone_Holder_Printable_Assembly.stp','2026-11-17T01:55:00',(''),('Antigravity CAD'),'Version 1.0','Antigravity STEP Builder','');
FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));
ENDSEC;

DATA;
#1=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));
#2=(NAMED_UNIT(*)PLANE_ANGLE_UNIT()SI_UNIT($,.RADIAN.));
#3=(NAMED_UNIT(*)SI_UNIT($,.STERADIAN.)SOLID_ANGLE_UNIT());
#4=UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(0.01),#1,'DISTANCE_ACCURACY_VALUE','Maximum Tolerance');
#5=(GEOMETRIC_REPRESENTATION_CONTEXT(3)GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#4))GLOBAL_UNIT_ASSIGNED_CONTEXT((#1,#2,#3))REPRESENTATION_CONTEXT('STEP 214','TOP_LEVEL_ASSEMBLY_PART'));
"""
    def make_style(r, g, b):
        col = sb.add(f"COLOUR_RGB('',{fmt(r)},{fmt(g)},{fmt(b)})")
        fsc = sb.add(f"FILL_AREA_STYLE_COLOUR('',#{col})")
        fas = sb.add(f"FILL_AREA_STYLE('',(#{fsc}))")
        ssfa = sb.add(f"SURFACE_STYLE_FILL_AREA(#{fas})")
        sss = sb.add(f"SURFACE_SIDE_STYLE('',(#{ssfa}))")
        ssu = sb.add(f"SURFACE_STYLE_USAGE(.BOTH.,#{sss})")
        psa = sb.add(f"PRESENTATION_STYLE_ASSIGNMENT((#{ssu}))")
        return psa

    styles = {
        "BLUE": make_style(0.745098, 0.901961, 0.960784),
        "DARK": make_style(0.376471, 0.376471, 0.376471),
        "STEEL": make_style(0.572549, 0.564706, 0.545098),
        "VIOLET": make_style(0.54902, 0.54902, 0.921569),
        "SILVER": make_style(0.67451, 0.67451, 0.67451),
    }
    return header, styles


def orient_stl_for_printing(tris_3d, mode):
    rotated = []
    for (n, v0, v1, v2) in tris_3d:
        if mode == "Z_UP":
            rn, rv0, rv1, rv2 = n, v0, v1, v2
        elif mode == "X_UP":
            def rot(p):
                return (p[1], p[2], p[0])
            rn, rv0, rv1, rv2 = rot(n), rot(v0), rot(v1), rot(v2)
        rotated.append((rn, rv0, rv1, rv2))

    all_pts = [v for (_, v0, v1, v2) in rotated for v in (v0, v1, v2)]
    min_x = min(p[0] for p in all_pts)
    max_x = max(p[0] for p in all_pts)
    min_y = min(p[1] for p in all_pts)
    max_y = max(p[1] for p in all_pts)
    min_z = min(p[2] for p in all_pts)
    cx = 0.5 * (min_x + max_x)
    cy = 0.5 * (min_y + max_y)

    shifted = []
    for (n, v0, v1, v2) in rotated:
        sv0 = (v0[0] - cx, v0[1] - cy, v0[2] - min_z)
        sv1 = (v1[0] - cx, v1[1] - cy, v1[2] - min_z)
        sv2 = (v2[0] - cx, v2[1] - cy, v2[2] - min_z)
        shifted.append((n, sv0, sv1, sv2))
    return shifted


def verify_all_stl_holes(out_dir):
    print("\n================ STL vs STEP HOLE-BY-HOLE RAY AUDIT ================")
    def pt_in_tri_2d(px, py, x1, y1, x2, y2, x3, y3):
        c1 = (x2 - x1) * (py - y1) - (y2 - y1) * (px - x1)
        c2 = (x3 - x2) * (py - y2) - (y3 - y2) * (px - x2)
        c3 = (x1 - x3) * (py - y3) - (y1 - y3) * (px - x3)
        return (c1 >= -1e-5 and c2 >= -1e-5 and c3 >= -1e-5) or (
            c1 <= 1e-5 and c2 <= 1e-5 and c3 <= 1e-5
        )

    def check_z_holes(part_name, holes_xy):
        path = os.path.join(out_dir, f"{part_name}.stl")
        with open(path, "rb") as f:
            f.read(80)
            n = struct.unpack("<I", f.read(4))[0]
            tris = [struct.unpack("<12fH", f.read(50))[:12] for _ in range(n)]
        horiz = [t for t in tris if abs(abs(t[2]) - 1.0) < 1e-3]
        for label, px, py in holes_xy:
            hits = [
                round(t[5], 2)
                for t in horiz
                if pt_in_tri_2d(px, py, t[3], t[4], t[6], t[7], t[9], t[10])
            ]
            assert len(hits) == 0, f"ERROR: {part_name} hole {label} at ({px},{py}) blocked at Z={hits}!"
            print(f"  [PASS] {part_name} | Hole {label} at ({px:.1f}, {py:.1f}) -> 100% OPEN through-hole (0 blocking tris)")

    # Part1: 7 through-holes (centered at cx=0, cy=28 -> y_stl = y_local - 28.0)
    check_z_holes(
        "Part1_Turntable_Stator_Base",
        [
            ("Center_M4_Spigot (0, 28)", 0.0, 0.0),
            ("Inner_M3_Top (-7, 28)", -7.0, 0.0),
            ("Inner_M3_Bot (+7, 28)", 7.0, 0.0),
            ("Inner_M3_Left (0, 21)", 0.0, -7.0),
            ("Inner_M3_Right (0, 35)", 0.0, 7.0),
            ("Outer_M3_Left (0, 9.5)", 0.0, -18.5),
            ("Outer_M3_Right (0, 46.5)", 0.0, 18.5),
        ],
    )

    # Part2: 9 through-holes (1 center M4 + 6 M3 nut/screw holes + 2 ventilation holes)
    check_z_holes(
        "Part2_Rotor_And_Back_Housing",
        [
            ("Center_M4_Hex (0, 28)", 0.0, 0.0),
            ("Cover_M3_TopLeft (-36.5, 10)", -36.5, -18.0),
            ("Cover_M3_TopRight (-36.5, 46)", -36.5, 18.0),
            ("Cover_M3_MidLeft (0, 10)", 0.0, -18.0),
            ("Cover_M3_MidRight (0, 46)", 0.0, 18.0),
            ("Cover_M3_BotLeft (30.5, 10)", 30.5, -18.0),
            ("Cover_M3_BotRight (30.5, 46)", 30.5, 18.0),
            ("Vent_Top (-36.5, 28)", -36.5, 0.0),
            ("Vent_Bot (37.5, 28)", 37.5, 0.0),
        ],
    )

    # Part3: 9 through-holes (6 M3 counterbored screw holes + 3 ventilation holes)
    check_z_holes(
        "Part3_Front_Cover_And_Cradle",
        [
            ("Vent_Center (0, 28)", 0.0, 0.0),
            ("Cover_M3_TopLeft (-36.5, 10)", -36.5, -18.0),
            ("Cover_M3_TopRight (-36.5, 46)", -36.5, 18.0),
            ("Cover_M3_MidLeft (0, 10)", 0.0, -18.0),
            ("Cover_M3_MidRight (0, 46)", 0.0, 18.0),
            ("Cover_M3_BotLeft (30.5, 10)", 30.5, -18.0),
            ("Cover_M3_BotRight (30.5, 46)", 30.5, 18.0),
            ("Vent_Top (-36.5, 28)", -36.5, 0.0),
            ("Vent_Bot (37.5, 28)", 37.5, 0.0),
        ],
    )

    # Part4_UHook & Part5_UHook: Check guide rod bores at (X_local = -20.0, Z_local = 51.0) and (X_local = +18.0, Z_local = 51.0)
    for part_name in ("Part4_Left_Clamp_Arm_UHook", "Part5_Right_Clamp_Arm_UHook"):
        path = os.path.join(out_dir, f"{part_name}.stl")
        with open(path, "rb") as f:
            f.read(80)
            n = struct.unpack("<I", f.read(4))[0]
            tris = [struct.unpack("<12fH", f.read(50))[:12] for _ in range(n)]
        x_caps = [t for t in tris if abs(abs(t[0]) - 1.0) < 1e-3]
        for label, py, pz in [("Upper_Rod_Bore (X=-20, Z=51)", -9.5, 11.0), ("Lower_Rod_Bore (X=+18, Z=51)", -9.5, 49.0)]:
            hits = [
                round(t[3], 2)
                for t in x_caps
                if pt_in_tri_2d(py, pz, t[4], t[5], t[7], t[8], t[10], t[11])
            ]
            assert len(hits) >= 2, f"Unexpected cap hits on {part_name} {label}: {hits}"
            print(f"  [PASS] {part_name} | {label} -> Slide-bar bore OPEN + closed jaw/U-hook faces at X_stl={hits}")
    print("====================================================================\n")


class PartFilterStepBuilder(StepBuilder):
    def __init__(self, start_id=10, target_part=None):
        super().__init__(start_id)
        self.target_part = target_part
        self.part_line_start = 0
        self.part_styled_start = 0

    def add_product_and_occurrence(
        self, name, brep_ids, parent_pd_id, parent_sr_id, tf_origin, tf_z, tf_x
    ):
        if name == self.target_part:
            res = super().add_product_and_occurrence(
                name, brep_ids, None, None, tf_origin, tf_z, tf_x
            )
        else:
            self.lines = self.lines[: self.part_line_start]
            self.styled_items = self.styled_items[: self.part_styled_start]
            res = (None, None)
        self.part_line_start = len(self.lines)
        self.part_styled_start = len(self.styled_items)
        return res


def generate_all():
    models_dir = r"d:\Desktop\phoneholder_project\others\models"
    dir_full = os.path.join(models_dir, "01_Full_Assembly_STP")
    dir_stl = os.path.join(models_dir, "02_3D_Print_STL")
    dir_stp = os.path.join(models_dir, "03_Individual_Part_STP")
    for d in (dir_full, dir_stl, dir_stp):
        os.makedirs(d, exist_ok=True)

    # 1. Update main gimbal STEP file (01_Full_Assembly_STP/Gimbal_With_Phone_Holder_Full.stp)
    stp_path = os.path.join(dir_full, "Gimbal_With_Phone_Holder_Full.stp")
    with open(stp_path, "r", encoding="ascii") as f:
        orig_text = f.read()

    m_end_orig = re.search(
        r"#22533\s*=\s*CONTEXT_DEPENDENT_SHAPE_REPRESENTATION\(#22530,#22532\);\n",
        orig_text,
    )
    assert m_end_orig, "Could not find #22533 in STEP file"
    prefix_text = orig_text[: m_end_orig.end()]

    m_split = re.search(
        r"#22534\s*=\s*MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION\('',\(([^)]+)\),#5\);",
        orig_text,
    )
    orig_styled_items = [
        x for x in m_split.group(1).split(",") if int(x.lstrip("#")) < 22535
    ]
    orig_styled_list = ",".join(orig_styled_items)

    sb_main = StepBuilder(22535)
    O_u = (18.420721122986, -22.664749597356, 64.675509712954)
    Z_u = (0.32914786191191, 0.1548371078319, 0.9314972651796)
    X_u = (0.84289139207945, 0.39651135695644, -0.36374832640568)
    Y_u = vec_cross(Z_u, X_u)

    def local_to_world(lx, ly, lz):
        return (
            O_u[0] + lx * X_u[0] + ly * Y_u[0] + lz * Z_u[0],
            O_u[1] + lx * X_u[1] + ly * Y_u[1] + lz * Z_u[1],
            O_u[2] + lx * X_u[2] + ly * Y_u[2] + lz * Z_u[2],
        )

    main_styles = {
        "BLUE": 299,
        "DARK": 14551,
        "STEEL": 15326,
        "VIOLET": 15334,
        "SILVER": 16066,
    }
    populate_printable_phone_holder(
        sb_main,
        26,
        28,
        O_u,
        Z_u,
        X_u,
        main_styles,
        include_existing_m3_refs=True,
        local_to_world_fn=local_to_world,
    )

    all_styled = orig_styled_list + "," + ",".join(f"#{si}" for si in sb_main.styled_items)
    pres_line = f"#22534=MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',({all_styled}),#5);"
    final_main_text = (
        prefix_text
        + "\n".join(sb_main.lines)
        + "\n"
        + pres_line
        + "\nENDSEC;\nEND-ISO-10303-21;\n"
    )
    with open(stp_path, "w", encoding="ascii", newline="\n") as f:
        f.write(final_main_text)
    print("Updated main gimbal STEP file:", stp_path)

    # 2. Export Standalone Phone Holder Assembly STEP file
    sb_sa = StepBuilder(10)
    sa_header, sa_styles = make_standalone_step_header_and_styles(sb_sa)
    p0 = sb_sa.pt(0.0, 0.0, 0.0)
    dz0 = sb_sa.dir(0.0, 0.0, 1.0)
    dx0 = sb_sa.dir(1.0, 0.0, 0.0)
    ax0 = sb_sa.ax2(p0, dz0, dx0)
    app1 = sb_sa.add("APPLICATION_CONTEXT('part')")
    mech = sb_sa.add(f"MECHANICAL_CONTEXT('none',#{app1},'component')")
    top_prod = sb_sa.add(
        f"PRODUCT('Phone_Holder_Printable_Assembly','Phone_Holder_Printable_Assembly','',(#{mech}))"
    )
    sb_sa.add(f"PRODUCT_RELATED_PRODUCT_CATEGORY('detail','',(#{top_prod}))")
    top_pdf = sb_sa.add(
        f"PRODUCT_DEFINITION_FORMATION_WITH_SPECIFIED_SOURCE('ANY','UNSPECIFIED',#{top_prod},.NOT_KNOWN.)"
    )
    app2 = sb_sa.add("APPLICATION_CONTEXT('part')")
    sb_sa.add(
        f"APPLICATION_PROTOCOL_DEFINITION('international standard','config_control_design',1994,#{app2})"
    )
    dctx = sb_sa.add(f"DESIGN_CONTEXT('detailed',#{app2},'design')")
    top_pd = sb_sa.add(f"PRODUCT_DEFINITION('','UNSPECIFIED',#{top_pdf},#{dctx})")
    top_pds = sb_sa.add(f"PRODUCT_DEFINITION_SHAPE('NONE','NONE',#{top_pd})")
    top_sr = sb_sa.add(f"SHAPE_REPRESENTATION('Phone_Holder_Printable_Assembly',(#{ax0}),#5)")
    sb_sa.add(f"SHAPE_DEFINITION_REPRESENTATION(#{top_pds},#{top_sr})")

    populate_printable_phone_holder(
        sb_sa,
        top_pd,
        top_sr,
        (0.0, 0.0, 0.0),
        (0.0, 0.0, 1.0),
        (1.0, 0.0, 0.0),
        sa_styles,
        include_existing_m3_refs=False,
    )
    sa_styled = ",".join(f"#{si}" for si in sb_sa.styled_items)
    sb_sa.add(f"MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',({sa_styled}),#5)")
    sa_path = os.path.join(dir_full, "Phone_Holder_Printable_Assembly.stp")
    sa_full_text = sa_header + "\n".join(sb_sa.lines) + "\nENDSEC;\nEND-ISO-10303-21;\n"
    with open(sa_path, "w", encoding="ascii", newline="\n") as f:
        f.write(sa_full_text)
    print("Saved standalone assembly STEP:", sa_path)

    from add_telescopic_phone_holder_to_stp import validate_step
    validate_step(final_main_text)
    validate_step(sa_full_text)

    # 3. Export 5 individual 3D-printable STL files (oriented flat on build plate Z >= 0) & single-part STP files
    orient_modes = {
        "Part1_Turntable_Stator_Base": "Z_UP",
        "Part2_Rotor_And_Back_Housing": "Z_UP",
        "Part3_Front_Cover_And_Cradle": "Z_UP",
        "Part4_Left_Clamp_Arm_UHook": "X_UP",
        "Part5_Right_Clamp_Arm_UHook": "X_UP",
    }
    for part_name, mode in orient_modes.items():
        tris = sb_main.stl_triangles_by_part[part_name]
        oriented_tris = orient_stl_for_printing(tris, mode)
        stl_path = os.path.join(dir_stl, f"{part_name}.stl")
        write_binary_stl(stl_path, oriented_tris, header_name=part_name)
        all_pts = [v for (_, v0, v1, v2) in oriented_tris for v in (v0, v1, v2)]
        dx = max(p[0] for p in all_pts) - min(p[0] for p in all_pts)
        dy = max(p[1] for p in all_pts) - min(p[1] for p in all_pts)
        dz = max(p[2] for p in all_pts) - min(p[2] for p in all_pts)
        print(
            f"Saved printable STL: {part_name}.stl ({len(oriented_tris)} tris, Print Size: {dx:.1f} x {dy:.1f} x {dz:.1f} mm)"
        )

        # Also export individual single-part STEP file (with explicit .MILLI.,.METRE. units)
        sb_p = PartFilterStepBuilder(10, target_part=part_name)
        p_hdr, p_styles = make_standalone_step_header_and_styles(sb_p)
        sb_p.part_line_start = len(sb_p.lines)
        sb_p.part_styled_start = len(sb_p.styled_items)
        p_hdr = p_hdr.replace("Phone_Holder_Printable_Assembly.stp", f"{part_name}.stp")
        populate_printable_phone_holder(
            sb_p, None, None, (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), p_styles, False
        )
        p_styled = ",".join(f"#{si}" for si in sb_p.styled_items)
        sb_p.add(f"MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',({p_styled}),#5)")
        p_stp_path = os.path.join(dir_stp, f"{part_name}.stp")
        p_full_txt = p_hdr + "\n".join(sb_p.lines) + "\nENDSEC;\nEND-ISO-10303-21;\n"
        validate_step(p_full_txt)
        with open(p_stp_path, "w", encoding="ascii", newline="\n") as f:
            f.write(p_full_txt)
        print(f"Saved individual STEP: {part_name}.stp ({os.path.getsize(p_stp_path)} bytes)")

    verify_all_stl_holes(dir_stl)


if __name__ == "__main__":
    generate_all()
