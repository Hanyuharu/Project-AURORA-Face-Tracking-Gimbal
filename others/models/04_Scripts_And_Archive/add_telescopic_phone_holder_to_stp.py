"""
Add a complete 360-Degree Damped Rotary Turntable + Telescopic Phone Holder Assembly
between UZHIJIA_4_2_1 and the phone clamp in the STEP model.
"""

import math
import re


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
    return (a[0] / L, a[1] / L, a[2] / L), L


class StepBuilder:
    def __init__(self, start_id):
        self.next_id = start_id
        self.lines = []
        self.styled_items = []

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

    def add_extruded_polygon_solid(
        self, O, U, V, W, poly_uv, w0, w1, holes_uvr, style_id, brep_name
    ):
        """
        Build a watertight MANIFOLD_SOLID_BREP by extruding a 2D CCW polygon `poly_uv`
        in basis (O, U, V, W) from w=w0 to w=w1, with circular through-holes `holes_uvr`.
        """
        area2 = 0.0
        n = len(poly_uv)
        for i in range(n):
            u1, v1 = poly_uv[i]
            u2, v2 = poly_uv[(i + 1) % n]
            area2 += (u2 - u1) * (v2 + v1)
        if area2 > 0:
            poly_uv = list(reversed(poly_uv))

        def to3d(u, v, w):
            return (
                O[0] + u * U[0] + v * V[0] + w * W[0],
                O[1] + u * U[1] + v * V[1] + w * W[1],
                O[2] + u * U[2] + v * V[2] + w * W[2],
            )

        B_pts = [self.pt(*to3d(u, v, w0)) for (u, v) in poly_uv]
        T_pts = [self.pt(*to3d(u, v, w1)) for (u, v) in poly_uv]
        B_vtx = [self.vtx(p) for p in B_pts]
        T_vtx = [self.vtx(p) for p in T_pts]

        EB = []
        ET = []
        edge_dirs_3d = []
        for i in range(n):
            j = (i + 1) % n
            p1 = to3d(poly_uv[i][0], poly_uv[i][1], w0)
            p2 = to3d(poly_uv[j][0], poly_uv[j][1], w0)
            d_unit, L = vec_norm(vec_sub(p2, p1))
            edge_dirs_3d.append(d_unit)
            d_id_b = self.dir(*d_unit)
            v_id_b = self.vec(d_id_b, L)
            l_id_b = self.line(B_pts[i], v_id_b)
            EB.append(self.edge_curve(B_vtx[i], B_vtx[j], l_id_b, ".T."))

            d_id_t = self.dir(*d_unit)
            v_id_t = self.vec(d_id_t, L)
            l_id_t = self.line(T_pts[i], v_id_t)
            ET.append(self.edge_curve(T_vtx[i], T_vtx[j], l_id_t, ".T."))

        EV = []
        h_ext = w1 - w0
        for i in range(n):
            d_w = self.dir(*W)
            v_w = self.vec(d_w, h_ext)
            l_w = self.line(B_pts[i], v_w)
            EV.append(self.edge_curve(B_vtx[i], T_vtx[i], l_w, ".T."))

        hole_CB = []
        hole_CT = []
        hole_EHV = []
        hole_cyl_faces = []
        for (uc, vc, r) in holes_uvr:
            hb_pt = self.pt(*to3d(uc + r, vc, w0))
            ht_pt = self.pt(*to3d(uc + r, vc, w1))
            hb_v = self.vtx(hb_pt)
            ht_v = self.vtx(ht_pt)

            cb_center = self.pt(*to3d(uc, vc, w0))
            cb_ax = self.ax2(cb_center, self.dir(*W), self.dir(*U))
            cb_cir = self.circle(cb_ax, r)
            cb_edge = self.edge_curve(hb_v, hb_v, cb_cir, ".T.")
            hole_CB.append(cb_edge)

            ct_center = self.pt(*to3d(uc, vc, w1))
            ct_ax = self.ax2(ct_center, self.dir(*W), self.dir(*U))
            ct_cir = self.circle(ct_ax, r)
            ct_edge = self.edge_curve(ht_v, ht_v, ct_cir, ".T.")
            hole_CT.append(ct_edge)

            ehv_dir = self.dir(*W)
            ehv_vec = self.vec(ehv_dir, h_ext)
            ehv_line = self.line(hb_pt, ehv_vec)
            ehv_edge = self.edge_curve(hb_v, ht_v, ehv_line, ".T.")
            hole_EHV.append(ehv_edge)

            cyl_ax = self.ax2(self.pt(*to3d(uc, vc, w0)), self.dir(*W), self.dir(*U))
            cyl_surf = self.cyl(cyl_ax, r)
            cyl_loop = self.edge_loop([
                self.oriented_edge(cb_edge, ".F."),
                self.oriented_edge(ehv_edge, ".T."),
                self.oriented_edge(ct_edge, ".T."),
                self.oriented_edge(ehv_edge, ".F."),
            ])
            cyl_bound = self.face_outer_bound(cyl_loop, ".T.")
            hole_cyl_faces.append(self.advanced_face([cyl_bound], cyl_surf, ".F."))

        faces = []

        # 1. Top face (w = w1, normal +W)
        top_plane = self.plane(self.ax2(self.pt(*to3d(0, 0, w1)), self.dir(*W), self.dir(*U)))
        top_outer_loop = self.edge_loop([self.oriented_edge(e, ".T.") for e in ET])
        top_bounds = [self.face_outer_bound(top_outer_loop, ".T.")]
        for ct_e in hole_CT:
            h_loop = self.edge_loop([self.oriented_edge(ct_e, ".F.")])
            top_bounds.append(self.face_bound(h_loop, ".T."))
        faces.append(self.advanced_face(top_bounds, top_plane, ".T."))

        # 2. Bottom face (w = w0, normal -W)
        neg_W = (-W[0], -W[1], -W[2])
        bot_plane = self.plane(self.ax2(self.pt(*to3d(0, 0, w0)), self.dir(*neg_W), self.dir(*U)))
        bot_outer_loop = self.edge_loop([self.oriented_edge(e, ".F.") for e in reversed(EB)])
        bot_bounds = [self.face_outer_bound(bot_outer_loop, ".T.")]
        for cb_e in hole_CB:
            h_loop = self.edge_loop([self.oriented_edge(cb_e, ".T.")])
            bot_bounds.append(self.face_bound(h_loop, ".T."))
        faces.append(self.advanced_face(bot_bounds, bot_plane, ".T."))

        # 3. Side faces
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
            faces.append(self.advanced_face([self.face_outer_bound(side_loop, ".T.")], side_plane, ".T."))

        # 4. Hole cylindrical faces
        faces.extend(hole_cyl_faces)

        shell_id = self.closed_shell(faces)
        for f_id in faces:
            si = self.add(f"OVER_RIDING_STYLED_ITEM('',(#{style_id}),#{f_id},#{shell_id})")
            self.styled_items.append(si)
        brep_id = self.add(f"MANIFOLD_SOLID_BREP('{brep_name}',#{shell_id})")
        return brep_id

    def add_cylinder_with_holes_solid(
        self, O, U, V, W, uc, vc, w0, w1, r_out, holes_uvr, style_id, brep_name
    ):
        """
        Build a circular disc/cylinder centered at (uc, vc) with radius r_out
        from w=w0 to w=w1 along W, containing arbitrary circular through-holes `holes_uvr`
        [(hu, hv, hr), ...] inside the disc.
        """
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
        return brep_id

    def add_cylinder_solid(
        self, O, U, V, W, uc, vc, w0, w1, r_out, r_in, style_id, brep_name
    ):
        holes = [(uc, vc, r_in)] if (r_in is not None and r_in > 0) else []
        return self.add_cylinder_with_holes_solid(
            O, U, V, W, uc, vc, w0, w1, r_out, holes, style_id, brep_name
        )

    def add_product_and_occurrence(
        self, name, brep_ids, parent_pd_id, parent_sr_id, tf_origin, tf_z, tf_x
    ):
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


def build_phone_holder():
    stp_path = r"d:\Desktop\phoneholder_project\others\final_model_en.stp"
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
    assert m_split, "Could not find #22534 in STEP file"
    orig_styled_items = [
        x for x in m_split.group(1).split(",") if int(x.lstrip("#")) < 22535
    ]
    orig_styled_list = ",".join(orig_styled_items)

    sb = StepBuilder(22535)

    # Coordinate frame of UZHIJIA_4_2_1 (#20855 in Assembly_2DOF_Gimbal_Counterbore_Mod):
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

    O0 = (0.0, 0.0, 0.0)
    EX = (1.0, 0.0, 0.0)
    EY = (0.0, 1.0, 0.0)
    EZ = (0.0, 0.0, 1.0)

    # Style IDs in existing STEP file:
    STYLE_BLUE = 299       # Light cyan-blue
    STYLE_DARK = 14551     # Dark charcoal grey
    STYLE_STEEL = 15326    # Metallic steel grey
    STYLE_VIOLET = 15334   # Accent blue-violet
    STYLE_SILVER = 16066   # Silver metallic

    # 6 M3 holes on UZHIJIA_4_2_1 top plate (Z = 30.5 .. 32.5):
    H6 = [
        (-7.0, 28.0),
        (7.0, 28.0),
        (0.0, 21.0),
        (0.0, 35.0),
        (0.0, 9.5),
        (0.0, 46.5),
    ]

    # 4 inner cross M3 holes (at radius 7.0 from center (0, 28.0)) and 2 outer M3 holes (at Y=9.5, 46.5):
    H4_INNER = [(-7.0, 28.0), (7.0, 28.0), (0.0, 21.0), (0.0, 35.0)]
    # 4 Rotor-to-Holder mounting pin positions on radius 15.0 mm around (0, 28.0):
    ROTOR_PINS = [
        (-10.5, 17.5),
        (10.5, 17.5),
        (10.5, 38.5),
        (-10.5, 38.5),
    ]

    # =========================================================================
    # PART 1: Turntable_Stator_Base_1 (阻尼转向盘定子底座 - 固定于 UZHIJIA_4_2_1 顶板)
    # =========================================================================
    # 1a. Rectangular base plate mating to UZHIJIA_4_2_1 (Z in [32.5, 35.5]):
    #     X in [-15.5, 15.5], Y in [4.0, 52.0], with 6 x R1.55 M3 holes + 1 x R4.0 center bore
    mount_holes = [(hx, hy, 1.55) for (hx, hy) in H6] + [(0.0, 28.0, 4.0)]
    b_stator_plate = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(-15.5, 4.0), (15.5, 4.0), (15.5, 52.0), (-15.5, 52.0)],
        32.5, 35.5,
        mount_holes,
        STYLE_SILVER,
        "Turntable_Stator_Mount_Plate",
    )
    # 1b. Upper & Lower anti-rotation saddle lips hugging UZHIJIA_4_2_1 X=+-12.5 edges (Z in [30.5, 32.5]):
    b_saddle_upper = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(-15.5, 6.0), (-12.5, 6.0), (-12.5, 50.0), (-15.5, 50.0)],
        30.5, 32.5,
        [],
        STYLE_SILVER,
        "Turntable_Stator_Upper_Saddle",
    )
    b_saddle_lower = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(12.5, 6.0), (15.5, 6.0), (15.5, 50.0), (12.5, 50.0)],
        30.5, 32.5,
        [],
        STYLE_SILVER,
        "Turntable_Stator_Lower_Saddle",
    )
    # 1c. Circular Stator Friction Drum (Z in [35.5, 38.5], centered at (0, 28.0), R_out=22.0):
    #     Contains 4 x R3.0 counterbores for the 4 inner M3 screw heads + R4.0 center shaft bore
    stator_drum_holes = [(hx, hy, 3.0) for (hx, hy) in H4_INNER] + [(0.0, 28.0, 4.0)]
    b_stator_drum = sb.add_cylinder_with_holes_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 35.5, 38.5,
        22.0,
        stator_drum_holes,
        STYLE_SILVER,
        "Turntable_Stator_Drum",
    )
    # 1d. Stator Outer Radial Guide Rim (Z in [38.5, 41.2], R_out=22.0, R_in=19.5):
    #     Encloses the damping friction ring and guides the rotor disc!
    b_stator_rim = sb.add_cylinder_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 38.5, 41.2,
        22.0, 19.5,
        STYLE_SILVER,
        "Turntable_Stator_Outer_Rim",
    )
    sb.add_product_and_occurrence(
        "Turntable_Stator_Base_1",
        [b_stator_plate, b_saddle_upper, b_saddle_lower, b_stator_drum, b_stator_rim],
        26, 28,
        O_u, Z_u, X_u,
    )

    # =========================================================================
    # PART 2: Damping_Friction_Ring_1 (高阻尼摩擦环与波形预紧弹簧垫圈)
    # =========================================================================
    # 2a. Main Damping Friction Ring (Z in [38.5, 40.0], R_out=19.4, R_in=6.5):
    #     Compressed between Stator Drum (Z=38.5) and Rotor Disc (Z=40.0)
    b_damping_ring = sb.add_cylinder_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 38.5, 40.0,
        19.4, 6.5,
        STYLE_VIOLET,
        "Primary_Damping_Friction_Pad",
    )
    # 2b. Axial Preload Wave Spring Washer under UZHIJIA_4_2_1 center bore (Z in [28.8, 30.5], R_out=4.2, R_in=3.0)
    b_preload_washer = sb.add_cylinder_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 28.8, 30.5,
        4.2, 3.0,
        STYLE_VIOLET,
        "Axial_Preload_Spring_Washer",
    )
    sb.add_product_and_occurrence(
        "Damping_Friction_Ring_1",
        [b_damping_ring, b_preload_washer],
        26, 28,
        O_u, Z_u, X_u,
    )

    # =========================================================================
    # PART 3: Turntable_Rotor_Disc_1 (360° 阻尼旋转转子盘 - 连接手机夹背部)
    # =========================================================================
    # 3a. Rotor Lower Friction Hub (Z in [40.0, 41.5], R_out=19.4, R_in=3.95):
    #     Rotates inside Stator Outer Rim and presses against Damping_Friction_Ring_1
    b_rotor_hub = sb.add_cylinder_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 40.0, 41.5,
        19.4, 3.95,
        STYLE_BLUE,
        "Turntable_Rotor_Friction_Hub",
    )
    # 3b. Rotor Upper Flange Disc (Z in [41.5, 44.5], R_out=22.0, R_in=6.8 center counterbore):
    b_rotor_flange = sb.add_cylinder_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 41.5, 44.5,
        22.0, 6.8,
        STYLE_BLUE,
        "Turntable_Rotor_Upper_Flange",
    )
    # 3c. 4 x Cylindrical Locking Pins (R=2.0, Z in [44.5, 47.5]) locking into Phone_Holder_Main_Body_1
    rotor_pins_breps = []
    for idx, (px, py) in enumerate(ROTOR_PINS, start=1):
        pin_b = sb.add_cylinder_solid(
            O0, EX, EY, EZ,
            px, py, 44.5, 47.5,
            2.0, None,
            STYLE_BLUE,
            f"Turntable_Rotor_Drive_Pin_{idx}",
        )
        rotor_pins_breps.append(pin_b)

    sb.add_product_and_occurrence(
        "Turntable_Rotor_Disc_1",
        [b_rotor_hub, b_rotor_flange] + rotor_pins_breps,
        26, 28,
        O_u, Z_u, X_u,
    )

    # =========================================================================
    # PART 4: Damping_Center_Shaft_1 (中心阻尼预紧转轴与防松锁紧螺母)
    # =========================================================================
    # 4a. Top Preload Cap Head (Z in [41.5, 44.2], R_out=6.7, R_in=2.0 hex/allen bore)
    b_shaft_head = sb.add_cylinder_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 41.5, 44.2,
        6.7, 2.0,
        STYLE_STEEL,
        "Damping_Shaft_Top_Head",
    )
    # 4b. Center Pivot Shaft Journal (Z in [26.8, 41.5], R_out=3.95, R_in=1.5)
    #     Passes through Rotor Hub, Damping Ring, Stator Base, and UZHIJIA_4_2_1 Ø8.0 center hole
    b_shaft_journal = sb.add_cylinder_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 30.5, 41.5,
        3.95, 1.5,
        STYLE_STEEL,
        "Damping_Shaft_Main_Journal",
    )
    # 4c. Lower Threaded Stem & Preload Locknut Collar (Z in [26.8, 30.5], R_out=2.95 stem + R_out=4.2 nut)
    b_shaft_locknut = sb.add_cylinder_solid(
        O0, EX, EY, EZ,
        0.0, 28.0, 26.8, 28.8,
        4.2, 1.5,
        STYLE_STEEL,
        "Damping_Shaft_Locknut_Collar",
    )
    sb.add_product_and_occurrence(
        "Damping_Center_Shaft_1",
        [b_shaft_head, b_shaft_journal, b_shaft_locknut],
        26, 28,
        O_u, Z_u, X_u,
    )

    # =========================================================================
    # PART 5: Phone_Holder_Main_Body_1 (手机架主体背板、双滑轨腔体与底部防滑托唇)
    #         Shifted by dz = +9.0 mm so its back face (Z=44.5) mates flush onto Turntable_Rotor_Disc_1!
    # =========================================================================
    dz = 9.0  # Base Z goes from 35.5 -> 44.5 mm
    # 5a. Back Spine Plate: X in [-45.0, 45.0], Y in [2.0, 54.0], Z in [44.5, 47.5]
    #     with 4 x R2.05 mating holes for the 4 Rotor Drive Pins + R5.0 center aperture
    spine_holes = [(px, py, 2.05) for (px, py) in ROTOR_PINS] + [(0.0, 28.0, 5.0)]
    b_spine = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(-45.0, 2.0), (45.0, 2.0), (45.0, 54.0), (-45.0, 54.0)],
        35.5 + dz, 38.5 + dz,
        spine_holes,
        STYLE_DARK,
        "Holder_Back_Spine",
    )
    # 5b. Three Rail Guide Blocks (Z in [47.5, 52.5]) creating two horizontal slide channels:
    b_rail_top = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(-45.0, 2.0), (-28.0, 2.0), (-28.0, 54.0), (-45.0, 54.0)],
        38.5 + dz, 43.5 + dz,
        [(-36.5, 16.0, 4.5), (-36.5, 40.0, 4.5)],
        STYLE_DARK,
        "Holder_Top_Rail_Block",
    )
    b_rail_mid = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(-12.0, 2.0), (10.0, 2.0), (10.0, 54.0), (-12.0, 54.0)],
        38.5 + dz, 43.5 + dz,
        [(0.0, 28.0, 5.0)],
        STYLE_DARK,
        "Holder_Center_Rail_Block",
    )
    b_rail_bot = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(26.0, 2.0), (45.0, 2.0), (45.0, 54.0), (26.0, 54.0)],
        38.5 + dz, 43.5 + dz,
        [(35.5, 16.0, 4.5), (35.5, 40.0, 4.5)],
        STYLE_DARK,
        "Holder_Bottom_Rail_Block",
    )
    # 5c. Front Cover Plate (Z in [52.5, 54.5], X in [-45.0, 45.0], Y in [2.0, 54.0])
    b_front_plate = sb.add_extruded_polygon_solid(
        O0, EX, EY, EZ,
        [(-45.0, 2.0), (45.0, 2.0), (45.0, 54.0), (-45.0, 54.0)],
        43.5 + dz, 45.5 + dz,
        [(0.0, 28.0, 6.0), (-36.5, 28.0, 5.0)],
        STYLE_DARK,
        "Holder_Front_Cover_Plate",
    )
    # 5d. Bottom Retention Cradle & Front Anti-Slip Lip (Z in [54.5, 70.5])
    cradle_xz_poly = [
        (40.0, 45.5 + dz),
        (45.0, 45.5 + dz),
        (45.0, 61.5 + dz),
        (35.5, 61.5 + dz),
        (35.5, 57.5 + dz),
        (40.0, 57.5 + dz),
    ]
    b_bot_cradle_left = sb.add_extruded_polygon_solid(
        O0, EX, EZ, EY,
        cradle_xz_poly,
        2.0, 20.0,
        [],
        STYLE_DARK,
        "Bottom_Cradle_Left_Lip",
    )
    b_bot_cradle_right = sb.add_extruded_polygon_solid(
        O0, EX, EZ, EY,
        cradle_xz_poly,
        36.0, 54.0,
        [],
        STYLE_DARK,
        "Bottom_Cradle_Right_Lip",
    )
    sb.add_product_and_occurrence(
        "Phone_Holder_Main_Body_1",
        [
            b_spine,
            b_rail_top,
            b_rail_mid,
            b_rail_bot,
            b_front_plate,
            b_bot_cradle_left,
            b_bot_cradle_right,
        ],
        26, 28,
        O_u, Z_u, X_u,
    )

    # =========================================================================
    # PART 6: Phone_Clamp_Left_Arm_1 (左侧可伸缩夹臂滑块)
    # =========================================================================
    b_left_bar_upper = sb.add_extruded_polygon_solid(
        O0, EX, EZ, EY,
        [(-27.6, 38.7 + dz), (-12.4, 38.7 + dz), (-12.4, 43.3 + dz), (-27.6, 43.3 + dz)],
        -11.0, 25.0,
        [(-20.0, 41.0 + dz, 2.05)],
        STYLE_BLUE,
        "Left_Upper_Slide_Bar",
    )
    b_left_bar_lower = sb.add_extruded_polygon_solid(
        O0, EX, EZ, EY,
        [(10.4, 38.7 + dz), (25.6, 38.7 + dz), (25.6, 43.3 + dz), (10.4, 43.3 + dz)],
        -11.0, 25.0,
        [(18.0, 41.0 + dz, 2.05)],
        STYLE_BLUE,
        "Left_Lower_Slide_Bar",
    )
    left_jaw_yz_poly = [
        (-16.0, 38.5 + dz),
        (-7.5, 38.5 + dz),
        (-7.5, 43.5 + dz),
        (-11.0, 43.5 + dz),
        (-11.0, 58.0 + dz),
        (-6.5, 58.0 + dz),
        (-6.5, 61.5 + dz),
        (-16.0, 61.5 + dz),
    ]
    b_left_jaw = sb.add_extruded_polygon_solid(
        O0, EY, EZ, EX,
        left_jaw_yz_poly,
        -31.0, 29.0,
        [],
        STYLE_BLUE,
        "Left_Clamping_Jaw",
    )
    sb.add_product_and_occurrence(
        "Phone_Clamp_Left_Arm_1",
        [b_left_bar_upper, b_left_bar_lower, b_left_jaw],
        26, 28,
        O_u, Z_u, X_u,
    )

    # =========================================================================
    # PART 7: Phone_Clamp_Right_Arm_1 (右侧可伸缩夹臂滑块)
    # =========================================================================
    b_right_bar_upper = sb.add_extruded_polygon_solid(
        O0, EX, EZ, EY,
        [(-27.6, 38.7 + dz), (-12.4, 38.7 + dz), (-12.4, 43.3 + dz), (-27.6, 43.3 + dz)],
        31.0, 67.0,
        [(-20.0, 41.0 + dz, 2.05)],
        STYLE_BLUE,
        "Right_Upper_Slide_Bar",
    )
    b_right_bar_lower = sb.add_extruded_polygon_solid(
        O0, EX, EZ, EY,
        [(10.4, 38.7 + dz), (25.6, 38.7 + dz), (25.6, 43.3 + dz), (10.4, 43.3 + dz)],
        31.0, 67.0,
        [(18.0, 41.0 + dz, 2.05)],
        STYLE_BLUE,
        "Right_Lower_Slide_Bar",
    )
    right_jaw_yz_poly = [
        (63.5, 38.5 + dz),
        (72.0, 38.5 + dz),
        (72.0, 61.5 + dz),
        (62.5, 61.5 + dz),
        (62.5, 58.0 + dz),
        (67.0, 58.0 + dz),
        (67.0, 43.5 + dz),
        (63.5, 43.5 + dz),
    ]
    b_right_jaw = sb.add_extruded_polygon_solid(
        O0, EY, EZ, EX,
        right_jaw_yz_poly,
        -31.0, 29.0,
        [],
        STYLE_BLUE,
        "Right_Clamping_Jaw",
    )
    sb.add_product_and_occurrence(
        "Phone_Clamp_Right_Arm_1",
        [b_right_bar_upper, b_right_bar_lower, b_right_jaw],
        26, 28,
        O_u, Z_u, X_u,
    )

    # =========================================================================
    # PART 8: Telescopic_Guide_Rods_1 (双不锈钢伸缩导杆与复位弹簧套筒)
    # =========================================================================
    b_rod_upper = sb.add_cylinder_solid(
        O0, EX, EZ, EY,
        -20.0, 41.0 + dz, -11.0, 67.0,
        2.0, None,
        STYLE_STEEL,
        "Upper_Guide_Rod",
    )
    b_rod_lower = sb.add_cylinder_solid(
        O0, EX, EZ, EY,
        18.0, 41.0 + dz, -11.0, 67.0,
        2.0, None,
        STYLE_STEEL,
        "Lower_Guide_Rod",
    )
    b_spring_upper = sb.add_cylinder_solid(
        O0, EX, EZ, EY,
        -20.0, 41.0 + dz, 25.2, 30.8,
        3.1, 2.05,
        STYLE_VIOLET,
        "Upper_Tension_Spring_Sleeve",
    )
    b_spring_lower = sb.add_cylinder_solid(
        O0, EX, EZ, EY,
        18.0, 41.0 + dz, 25.2, 30.8,
        3.1, 2.05,
        STYLE_VIOLET,
        "Lower_Tension_Spring_Sleeve",
    )
    sb.add_product_and_occurrence(
        "Telescopic_Guide_Rods_1",
        [b_rod_upper, b_rod_lower, b_spring_upper, b_spring_lower],
        26, 28,
        O_u, Z_u, X_u,
    )

    # =========================================================================
    # PART 9: 6 x M3x8 Screws (#21844/#21846) & 6 x M3 Nuts (#15422/#15424)
    #         fastening Turntable_Stator_Base_1 to UZHIJIA_4_2_1
    # =========================================================================
    for (hx, hy) in H6:
        s_world = local_to_world(hx, hy, 37.65)
        sb.add_existing_part_occurrence(21844, 21846, 26, 28, s_world, Z_u, X_u)
        n_world = local_to_world(hx, hy, 28.7)
        sb.add_existing_part_occurrence(15422, 15424, 26, 28, n_world, Z_u, X_u)

    all_styled = orig_styled_list + "," + ",".join(f"#{si}" for si in sb.styled_items)
    pres_line = f"#22534=MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',({all_styled}),#5);"

    final_text = (
        prefix_text
        + "\n".join(sb.lines)
        + "\n"
        + pres_line
        + "\nENDSEC;\nEND-ISO-10303-21;\n"
    )

    with open(stp_path, "w", encoding="ascii", newline="\n") as f:
        f.write(final_text)

    print(f"Successfully generated {len(sb.lines)} new STEP entities (up to #{sb.next_id - 1}).")
    validate_step(final_text)


def validate_step(text):
    emap = {}
    for m in re.finditer(r"#(\d+)\s*=\s*([^;]+);", text):
        eid = int(m.group(1))
        assert eid not in emap, f"Duplicate ID #{eid}"
        emap[eid] = m.group(2).strip()

    for eid, val in emap.items():
        for ref in re.findall(r"#(\d+)", val):
            rid = int(ref)
            assert rid in emap, f"Entity #{eid} references missing #{rid}"

    print("All entity IDs unique and all references valid! Total entities:", len(emap))

    new_breps = [
        eid
        for eid, val in emap.items()
        if eid >= 22535 and val.startswith("MANIFOLD_SOLID_BREP")
    ]
    print("New MANIFOLD_SOLID_BREP count:", len(new_breps))

    for bid in new_breps:
        val = emap[bid]
        name, shell_id = re.match(
            r"MANIFOLD_SOLID_BREP\('([^']+)',#(\d+)\)", val
        ).groups()
        shell_id = int(shell_id)
        faces = [int(x) for x in re.findall(r"#(\d+)", emap[shell_id])]
        edge_usage = {}
        for fid in faces:
            fval = emap[fid]
            bounds_str, surf_id = re.match(
                r"ADVANCED_FACE\('',\(([^)]+)\),#(\d+),", fval
            ).groups()
            b_ids = [int(x) for x in re.findall(r"#(\d+)", bounds_str)]
            for b_id in b_ids:
                loop_id = int(re.search(r"#(\d+)", emap[b_id]).group(1))
                oedges = [int(x) for x in re.findall(r"#(\d+)", emap[loop_id])]
                v_chain = []
                for oe_id in oedges:
                    ec_id, oe_sense = re.match(
                        r"ORIENTED_EDGE\('',\*\,\*,#(\d+),(\.[TF]\.)\)", emap[oe_id]
                    ).groups()
                    ec_id = int(ec_id)
                    v1, v2, curve_id, ec_sense = re.match(
                        r"EDGE_CURVE\('',#(\d+),#(\d+),#(\d+),(\.[TF]\.)\)",
                        emap[ec_id],
                    ).groups()
                    v1, v2 = int(v1), int(v2)
                    eff_sense = (oe_sense == ".T.") == (ec_sense == ".T.")
                    sv, ev = (v1, v2) if eff_sense else (v2, v1)
                    v_chain.append((sv, ev))
                    edge_usage.setdefault(ec_id, []).append(eff_sense)
                for i in range(len(v_chain)):
                    assert (
                        v_chain[i][1] == v_chain[(i + 1) % len(v_chain)][0]
                    ), f"Broken loop in brep {name} face #{fid}"
        for ec_id, senses in edge_usage.items():
            assert (
                len(senses) == 2 and (True in senses) and (False in senses)
            ), f"Non-manifold edge #{ec_id} in {name}: {senses}"
        print(
            f"  Verified {name} (#{bid}): {len(faces)} faces, {len(edge_usage)} edges -> 100% valid 2-manifold!"
        )


if __name__ == "__main__":
    build_phone_holder()
