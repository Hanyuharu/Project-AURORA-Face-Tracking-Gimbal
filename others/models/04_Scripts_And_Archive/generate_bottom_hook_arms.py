"""
Generate Part4 and Part5 variants with Coaxial Bore-Bottom Spring Anchor Pockets
(keeping original Part4 and Part5 files completely untouched).

Design at the bottom of each existing Ø4.25mm guide rod bore (X=-20.0 & X=+18.0, Z=50.0):
  1. Guide rod bore (Ø4.25mm) stops at Y=-7.5mm (Left) / Y=+63.5mm (Right), forming
     a shoulder seat for a Ø4.0 x Ø3.0 mm hollow stainless tube (L=54~55 mm).
  2. Coaxial Ø3.2mm spring passage hole continues through the 6.0mm jaw web
     (Y=-13.5..-7.5 on Left; Y=63.5..69.5 on Right).
  3. On the outer jaw surface (Y=-16.0..-13.5 on Left; Y=69.5..72.0 on Right),
     an 8.0 x 2.5 x 2.5 mm recessed pin-anchor pocket seats a Ø2.0 x 7.5 mm pin
     flush below the outer surface, holding a 0.3 x 2.5 x 60 mm coaxial tension spring
     running inside the hollow guide tube!
"""

import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from add_telescopic_phone_holder_to_stp import validate_step
from generate_printable_phone_holder import (
    StepBuilder,
    make_standalone_step_header_and_styles,
    orient_stl_for_printing,
    write_binary_stl,
)

dir_stl = r"d:\Desktop\phoneholder_project\others\models\02_3D_Print_STL"
dir_stp = r"d:\Desktop\phoneholder_project\others\models\03_Individual_Part_STP"

O0 = (0.0, 0.0, 0.0)
EX = (1.0, 0.0, 0.0)
EY = (0.0, 1.0, 0.0)
EZ = (0.0, 0.0, 1.0)


def build_arm_bottom_hook(is_left=True):
    part_name = (
        "Part4_Left_Clamp_Arm_BottomHook"
        if is_left
        else "Part5_Right_Clamp_Arm_BottomHook"
    )
    sb = StepBuilder(10)
    hdr, styles = make_standalone_step_header_and_styles(sb)
    hdr = hdr.replace("Phone_Holder_Printable_Assembly.stp", f"{part_name}.stp")
    STYLE_BLUE = styles["BLUE"]

    # Recessed pin pockets on outer jaw layer: 8.0 mm (X) x 2.5 mm (Z), centered at (-20, 50) & (+18, 50)
    pin_pocket_upper = [
        (-24.0, 48.75),
        (-16.0, 48.75),
        (-16.0, 51.25),
        (-24.0, 51.25),
    ]
    pin_pocket_lower = [
        (14.0, 48.75),
        (22.0, 48.75),
        (22.0, 51.25),
        (14.0, 51.25),
    ]

    if is_left:
        # 1. Outer jaw layer (Y in [-16.0, -13.5], Z in [47.5, 52.5]) with 2 recessed pin pockets
        b_outer_layer = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EZ,
            EY,
            [(-31.0, 47.5), (29.0, 47.5), (29.0, 52.5), (-31.0, 52.5)],
            -16.0,
            -13.5,
            [],
            STYLE_BLUE,
            "Left_Jaw_Outer_Pin_Pocket_Layer",
            part_stl_key=part_name,
            poly_holes=[pin_pocket_upper, pin_pocket_lower],
        )
        # 2. Inner jaw shoulder web (Y in [-13.5, -7.5], Z in [47.5, 52.5]) with 2 x Ø3.2mm (R=1.6) spring holes
        b_shoulder_web = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EZ,
            EY,
            [(-31.0, 47.5), (29.0, 47.5), (29.0, 52.5), (-31.0, 52.5)],
            -13.5,
            -7.5,
            [(-20.0, 50.0, 1.6), (18.0, 50.0, 1.6)],
            STYLE_BLUE,
            "Left_Jaw_Spring_Shoulder_Web",
            part_stl_key=part_name,
        )
        # 3. Upper jaw wall & front retention lip (Z in [52.5, 71.5], extruded along X in [-31.0, 29.0])
        jaw_upper_yz = [
            (-16.0, 52.5),
            (-11.0, 52.5),
            (-11.0, 68.0),
            (-6.5, 68.0),
            (-6.5, 71.5),
            (-16.0, 71.5),
        ]
        b_jaw_upper = sb.add_extruded_polygon_solid(
            O0,
            EY,
            EZ,
            EX,
            jaw_upper_yz,
            -31.0,
            29.0,
            [],
            STYLE_BLUE,
            "Left_Clamping_Jaw_Wall",
            part_stl_key=part_name,
        )
        # 4. Upper & Lower slide bars (Y in [-7.5, 21.0]) with Ø4.25mm (R=2.125) guide bores
        b_bar_u = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EZ,
            EY,
            [(-27.6, 47.7), (-12.4, 47.7), (-12.4, 52.3), (-27.6, 52.3)],
            -7.5,
            21.0,
            [(-20.0, 50.0, 2.125)],
            STYLE_BLUE,
            "Left_Upper_Slide_Bar",
            part_stl_key=part_name,
        )
        b_bar_l = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EZ,
            EY,
            [(10.4, 47.7), (25.6, 47.7), (25.6, 52.3), (10.4, 52.3)],
            -7.5,
            21.0,
            [(18.0, 50.0, 2.125)],
            STYLE_BLUE,
            "Left_Lower_Slide_Bar",
            part_stl_key=part_name,
        )
    else:
        # 1. Outer jaw layer (Y in [69.5, 72.0], Z in [47.5, 52.5]) with 2 recessed pin pockets
        b_outer_layer = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EZ,
            EY,
            [(-31.0, 47.5), (29.0, 47.5), (29.0, 52.5), (-31.0, 52.5)],
            69.5,
            72.0,
            [],
            STYLE_BLUE,
            "Right_Jaw_Outer_Pin_Pocket_Layer",
            part_stl_key=part_name,
            poly_holes=[pin_pocket_upper, pin_pocket_lower],
        )
        # 2. Inner jaw shoulder web (Y in [63.5, 69.5], Z in [47.5, 52.5]) with 2 x Ø3.2mm (R=1.6) spring holes
        b_shoulder_web = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EZ,
            EY,
            [(-31.0, 47.5), (29.0, 47.5), (29.0, 52.5), (-31.0, 52.5)],
            63.5,
            69.5,
            [(-20.0, 50.0, 1.6), (18.0, 50.0, 1.6)],
            STYLE_BLUE,
            "Right_Jaw_Spring_Shoulder_Web",
            part_stl_key=part_name,
        )
        # 3. Upper jaw wall & front retention lip (Z in [52.5, 71.5], extruded along X in [-31.0, 29.0])
        jaw_upper_yz = [
            (67.0, 52.5),
            (72.0, 52.5),
            (72.0, 71.5),
            (62.5, 71.5),
            (62.5, 68.0),
            (67.0, 68.0),
        ]
        b_jaw_upper = sb.add_extruded_polygon_solid(
            O0,
            EY,
            EZ,
            EX,
            jaw_upper_yz,
            -31.0,
            29.0,
            [],
            STYLE_BLUE,
            "Right_Clamping_Jaw_Wall",
            part_stl_key=part_name,
        )
        # 4. Upper & Lower slide bars (Y in [35.0, 63.5]) with Ø4.25mm (R=2.125) guide bores
        b_bar_u = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EZ,
            EY,
            [(-27.6, 47.7), (-12.4, 47.7), (-12.4, 52.3), (-27.6, 52.3)],
            35.0,
            63.5,
            [(-20.0, 50.0, 2.125)],
            STYLE_BLUE,
            "Right_Upper_Slide_Bar",
            part_stl_key=part_name,
        )
        b_bar_l = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EZ,
            EY,
            [(10.4, 47.7), (25.6, 47.7), (25.6, 52.3), (10.4, 52.3)],
            35.0,
            63.5,
            [(18.0, 50.0, 2.125)],
            STYLE_BLUE,
            "Right_Lower_Slide_Bar",
            part_stl_key=part_name,
        )

    sb.add_product_and_occurrence(
        part_name,
        [b_outer_layer, b_shoulder_web, b_jaw_upper, b_bar_u, b_bar_l],
        None,
        None,
        O0,
        EZ,
        EX,
    )
    styled = ",".join(f"#{si}" for si in sb.styled_items)
    sb.add(
        f"MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',({styled}),#5)"
    )
    full_stp = hdr + "\n".join(sb.lines) + "\nENDSEC;\nEND-ISO-10303-21;\n"
    validate_step(full_stp)

    stp_out = os.path.join(dir_stp, f"{part_name}.stp")
    with open(stp_out, "w", encoding="ascii", newline="\n") as f:
        f.write(full_stp)

    tris = orient_stl_for_printing(sb.stl_triangles_by_part[part_name], "X_UP")
    stl_out = os.path.join(dir_stl, f"{part_name}.stl")
    write_binary_stl(stl_out, tris, header_name=part_name)
    all_pts = [v for (_, v0, v1, v2) in tris for v in (v0, v1, v2)]
    dx = max(p[0] for p in all_pts) - min(p[0] for p in all_pts)
    dy = max(p[1] for p in all_pts) - min(p[1] for p in all_pts)
    dz = max(p[2] for p in all_pts) - min(p[2] for p in all_pts)
    print(
        f"Saved {part_name}: STL ({len(tris)} tris, {dx:.1f}x{dy:.1f}x{dz:.1f} mm) & STP ({os.path.getsize(stp_out)} bytes)"
    )

    # Verify coaxial bores are 100% open end-to-end (0 blocking triangles along X_stl!)
    def pt_in_tri_2d(px, py, x1, y1, x2, y2, x3, y3):
        c1 = (x2 - x1) * (py - y1) - (y2 - y1) * (px - x1)
        c2 = (x3 - x2) * (py - y2) - (y3 - y2) * (px - x2)
        c3 = (x1 - x3) * (py - y3) - (y1 - y3) * (px - x3)
        return (c1 >= -1e-5 and c2 >= -1e-5 and c3 >= -1e-5) or (
            c1 <= 1e-5 and c2 <= 1e-5 and c3 <= 1e-5
        )

    x_caps = [t for t in tris if abs(abs(t[0][0]) - 1.0) < 1e-3]
    for label, py, pz in [("Upper_Coaxial_Bore", -9.5, 11.0), ("Lower_Coaxial_Bore", -9.5, 49.0)]:
        hits = [
            round(t[1][0], 2)
            for t in x_caps
            if pt_in_tri_2d(py, pz, t[1][1], t[1][2], t[2][1], t[2][2], t[3][1], t[3][2])
        ]
        assert len(hits) == 0, f"ERROR: {part_name} {label} blocked at X_stl={hits}!"
        print(f"  [PASS] {part_name} | {label} -> 100% OPEN coaxial bore (0 blocking tris)!")


if __name__ == "__main__":
    build_arm_bottom_hook(True)
    build_arm_bottom_hook(False)
