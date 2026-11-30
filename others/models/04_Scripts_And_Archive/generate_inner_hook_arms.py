"""
Generate Part4 and Part5 variants with Integral L-Shaped Spring Hooks grown directly
on the INNER CLOSED BOTTOM of each existing Ø4.25mm guide bore (keeping the outer
jaw wall 100% solid/un-pierced, and leaving all original Part4/Part5 files untouched).

Saved as:
  - 02_3D_Print_STL/Part4_Left_Clamp_Arm_InnerHook.stl
  - 02_3D_Print_STL/Part5_Right_Clamp_Arm_InnerHook.stl
  - 03_Individual_Part_STP/Part4_Left_Clamp_Arm_InnerHook.stp
  - 03_Individual_Part_STP/Part5_Right_Clamp_Arm_InnerHook.stp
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


def build_arm_inner_hook(is_left=True):
    part_name = (
        "Part4_Left_Clamp_Arm_InnerHook"
        if is_left
        else "Part5_Right_Clamp_Arm_InnerHook"
    )
    sb = StepBuilder(10)
    hdr, styles = make_standalone_step_header_and_styles(sb)
    hdr = hdr.replace("Phone_Holder_Printable_Assembly.stp", f"{part_name}.stp")
    STYLE_BLUE = styles["BLUE"]

    if is_left:
        # 1. Exact original Slide Bars (Y in [-11.0, 21.0]) with Ø4.25mm bore
        b_bar_u = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EZ,
            EY,
            [(-27.6, 47.7), (-12.4, 47.7), (-12.4, 52.3), (-27.6, 52.3)],
            -11.0,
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
            -11.0,
            21.0,
            [(18.0, 50.0, 2.125)],
            STYLE_BLUE,
            "Left_Lower_Slide_Bar",
            part_stl_key=part_name,
        )
        # 2. Exact original solid Clamping Jaw (Y in [-16.0, -7.5], completely closed bottom!)
        jaw_poly = [
            (-16.0, 47.5),
            (-7.5, 47.5),
            (-7.5, 52.5),
            (-11.0, 52.5),
            (-11.0, 68.0),
            (-6.5, 68.0),
            (-6.5, 71.5),
            (-16.0, 71.5),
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
        # 3. Integral L-shaped spring hooks growing inward from the closed hole bottom (Y=-7.5 -> -2.5)
        hook_u_poly = [
            (-22.8, -8.0),
            (-20.8, -8.0),
            (-20.8, -4.3),
            (-19.4, -4.3),
            (-19.4, -2.5),
            (-22.8, -2.5),
        ]
        hook_l_poly = [
            (15.2, -8.0),
            (17.2, -8.0),
            (17.2, -4.3),
            (18.6, -4.3),
            (18.6, -2.5),
            (15.2, -2.5),
        ]
        b_hook_u = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EY,
            EZ,
            hook_u_poly,
            49.0,
            51.0,
            [],
            STYLE_BLUE,
            "Left_Upper_Bore_Inner_Hook",
            part_stl_key=part_name,
        )
        b_hook_l = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EY,
            EZ,
            hook_l_poly,
            49.0,
            51.0,
            [],
            STYLE_BLUE,
            "Left_Lower_Bore_Inner_Hook",
            part_stl_key=part_name,
        )
    else:
        # 1. Exact original Slide Bars (Y in [35.0, 67.0]) with Ø4.25mm bore
        b_bar_u = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EZ,
            EY,
            [(-27.6, 47.7), (-12.4, 47.7), (-12.4, 52.3), (-27.6, 52.3)],
            35.0,
            67.0,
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
            67.0,
            [(18.0, 50.0, 2.125)],
            STYLE_BLUE,
            "Right_Lower_Slide_Bar",
            part_stl_key=part_name,
        )
        # 2. Exact original solid Clamping Jaw (Y in [63.5, 72.0], completely closed bottom!)
        jaw_poly = [
            (63.5, 47.5),
            (72.0, 47.5),
            (72.0, 71.5),
            (62.5, 71.5),
            (62.5, 68.0),
            (67.0, 68.0),
            (67.0, 52.5),
            (63.5, 52.5),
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
        # 3. Integral L-shaped spring hooks growing inward from the closed hole bottom (Y=63.5 -> 58.5)
        hook_u_poly = [
            (-22.8, 58.5),
            (-19.4, 58.5),
            (-19.4, 60.3),
            (-20.8, 60.3),
            (-20.8, 64.0),
            (-22.8, 64.0),
        ]
        hook_l_poly = [
            (15.2, 58.5),
            (18.6, 58.5),
            (18.6, 60.3),
            (17.2, 60.3),
            (17.2, 64.0),
            (15.2, 64.0),
        ]
        b_hook_u = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EY,
            EZ,
            hook_u_poly,
            49.0,
            51.0,
            [],
            STYLE_BLUE,
            "Right_Upper_Bore_Inner_Hook",
            part_stl_key=part_name,
        )
        b_hook_l = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EY,
            EZ,
            hook_l_poly,
            49.0,
            51.0,
            [],
            STYLE_BLUE,
            "Right_Lower_Bore_Inner_Hook",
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
    build_arm_inner_hook(True)
    build_arm_inner_hook(False)
