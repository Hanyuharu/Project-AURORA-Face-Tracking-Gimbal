"""
Generate Part4 and Part5 variants with Integral U-Shaped Spring Barb Hooks grown
inside the closed bottom of each Ø4.25mm guide bore (one long leg rooted in the
closed bore bottom, U-bend facing the bore mouth, and one short return leg preventing
the spring loop from slipping off during motion).

Original Part4/Part5 files are completely untouched. Saved as:
  - 02_3D_Print_STL/Part4_Left_Clamp_Arm_UHook.stl
  - 02_3D_Print_STL/Part5_Right_Clamp_Arm_UHook.stl
  - 03_Individual_Part_STP/Part4_Left_Clamp_Arm_UHook.stp
  - 03_Individual_Part_STP/Part5_Right_Clamp_Arm_UHook.stp
"""

import os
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


def build_arm_u_hook(is_left=True):
    part_name = (
        "Part4_Left_Clamp_Arm_UHook" if is_left else "Part5_Right_Clamp_Arm_UHook"
    )
    sb = StepBuilder(10)
    hdr, styles = make_standalone_step_header_and_styles(sb)
    hdr = hdr.replace("Phone_Holder_Printable_Assembly.stp", f"{part_name}.stp")
    STYLE_BLUE = styles["BLUE"]

    # Base U-hook polygon in (X, Y) for Left Upper bore (X_center=-20.0):
    # - Long leg extends all the way to Y=-13.0 (past both Y=-7.5 jaw shoulder and Y=-11.0 slide-bar hole bottom,
    #   leaving 3.0mm solid outer jaw skin at Y=-16.0..-13.0), while staying embedded in the bore side wall (X=-22.8..-21.2).
    # - U-bend at Y=-2.9..-1.5 (X=-21.2..-18.9)
    # - Short anti-slip return leg at Y=-5.3..-2.9 (X=-20.0..-18.9), leaving 2.2mm entry gap to Y=-7.5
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

    if is_left:
        b_bar_u = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EZ,
            EY,
            [(-27.6, 47.7), (-12.4, 47.7), (-12.4, 54.3), (-27.6, 54.3)],
            -11.0,
            21.0,
            [(-20.0, 51.0, 2.125)],
            STYLE_BLUE,
            "Left_Upper_Slide_Bar",
            part_stl_key=part_name,
        )
        b_bar_l = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EZ,
            EY,
            [(10.4, 47.7), (25.6, 47.7), (25.6, 54.3), (10.4, 54.3)],
            -11.0,
            21.0,
            [(18.0, 51.0, 2.125)],
            STYLE_BLUE,
            "Left_Lower_Slide_Bar",
            part_stl_key=part_name,
        )
        jaw_poly = [
            (-16.0, 47.5),
            (-7.5, 47.5),
            (-7.5, 54.5),
            (-11.0, 54.5),
            (-11.0, 70.0),
            (-6.5, 70.0),
            (-6.5, 73.5),
            (-16.0, 73.5),
        ]
        b_jaw = sb.add_extruded_polygon_solid(
            O0,
            EY,
            EZ,
            EX,
            jaw_poly,
            -31.0,
            29.0,
            [],
            STYLE_BLUE,
            "Left_Clamping_Jaw",
            part_stl_key=part_name,
        )
        b_hook_u = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EY,
            EZ,
            u_hook_left_upper,
            50.1,
            51.9,
            [],
            STYLE_BLUE,
            "Left_Upper_U_Barb_Hook",
            part_stl_key=part_name,
        )
        b_hook_l = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EY,
            EZ,
            u_hook_left_lower,
            50.1,
            51.9,
            [],
            STYLE_BLUE,
            "Left_Lower_U_Barb_Hook",
            part_stl_key=part_name,
        )
    else:
        b_bar_u = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EZ,
            EY,
            [(-27.6, 47.7), (-12.4, 47.7), (-12.4, 54.3), (-27.6, 54.3)],
            35.0,
            67.0,
            [(-20.0, 51.0, 2.125)],
            STYLE_BLUE,
            "Right_Upper_Slide_Bar",
            part_stl_key=part_name,
        )
        b_bar_l = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EZ,
            EY,
            [(10.4, 47.7), (25.6, 47.7), (25.6, 54.3), (10.4, 54.3)],
            35.0,
            67.0,
            [(18.0, 51.0, 2.125)],
            STYLE_BLUE,
            "Right_Lower_Slide_Bar",
            part_stl_key=part_name,
        )
        jaw_poly = [
            (63.5, 47.5),
            (72.0, 47.5),
            (72.0, 73.5),
            (62.5, 73.5),
            (62.5, 70.0),
            (67.0, 70.0),
            (67.0, 54.5),
            (63.5, 54.5),
        ]
        b_jaw = sb.add_extruded_polygon_solid(
            O0,
            EY,
            EZ,
            EX,
            jaw_poly,
            -31.0,
            29.0,
            [],
            STYLE_BLUE,
            "Right_Clamping_Jaw",
            part_stl_key=part_name,
        )
        u_hook_right_upper = list(
            reversed([(x, 56.0 - y) for (x, y) in u_hook_left_upper])
        )
        u_hook_right_lower = list(
            reversed([(x, 56.0 - y) for (x, y) in u_hook_left_lower])
        )
        b_hook_u = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EY,
            EZ,
            u_hook_right_upper,
            50.1,
            51.9,
            [],
            STYLE_BLUE,
            "Right_Upper_U_Barb_Hook",
            part_stl_key=part_name,
        )
        b_hook_l = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EY,
            EZ,
            u_hook_right_lower,
            50.1,
            51.9,
            [],
            STYLE_BLUE,
            "Right_Lower_U_Barb_Hook",
            part_stl_key=part_name,
        )

    sb.add_product_and_occurrence(
        part_name,
        [b_bar_u, b_bar_l, b_jaw, b_hook_u, b_hook_l],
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


if __name__ == "__main__":
    build_arm_u_hook(True)
    build_arm_u_hook(False)
