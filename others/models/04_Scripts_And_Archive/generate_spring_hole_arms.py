"""
Generate Part4 and Part5 variants with integrated Spring Hook Ears (vertical Ø2.2mm
eyelet holes) and longitudinal Ø2.2mm pin/screw holes, saved as separate files in
models/02_3D_Print_STL and models/03_Individual_Part_STP.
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


def build_arm_with_spring_holes(is_left=True):
    part_name = (
        "Part4_Left_Clamp_Arm_With_Spring_Hole"
        if is_left
        else "Part5_Right_Clamp_Arm_With_Spring_Hole"
    )
    sb = StepBuilder(10)
    hdr, styles = make_standalone_step_header_and_styles(sb)
    hdr = hdr.replace("Phone_Holder_Printable_Assembly.stp", f"{part_name}.stp")
    STYLE_BLUE = styles["BLUE"]

    if is_left:
        # Slide bars Y in [-11.0, 21.0] with Ø4.25mm rod bore + Ø2.2mm longitudinal pin hole
        b_bar_u = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EZ,
            EY,
            [(-27.6, 47.7), (-12.4, 47.7), (-12.4, 52.3), (-27.6, 52.3)],
            -11.0,
            21.0,
            [(-20.0, 50.0, 2.125), (-15.0, 50.0, 1.1)],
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
            [(18.0, 50.0, 2.125), (13.0, 50.0, 1.1)],
            STYLE_BLUE,
            "Left_Lower_Slide_Bar",
            part_stl_key=part_name,
        )
        # Spring Hook Ears at inner end Y in [21.0, 25.0] with vertical Ø2.2mm (R=1.1) eyelet holes at Y=22.8
        b_ear_u = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EY,
            EZ,
            [(-17.6, 21.0), (-12.4, 21.0), (-12.4, 25.0), (-17.6, 25.0)],
            47.7,
            52.3,
            [(-15.0, 22.8, 1.1)],
            STYLE_BLUE,
            "Left_Upper_Spring_Hook_Ear",
            part_stl_key=part_name,
        )
        b_ear_l = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EY,
            EZ,
            [(10.4, 21.0), (15.6, 21.0), (15.6, 25.0), (10.4, 25.0)],
            47.7,
            52.3,
            [(13.0, 22.8, 1.1)],
            STYLE_BLUE,
            "Left_Lower_Spring_Hook_Ear",
            part_stl_key=part_name,
        )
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
    else:
        # Slide bars Y in [35.0, 67.0] with Ø4.25mm rod bore + Ø2.2mm longitudinal pin hole
        b_bar_u = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EZ,
            EY,
            [(-27.6, 47.7), (-12.4, 47.7), (-12.4, 52.3), (-27.6, 52.3)],
            35.0,
            67.0,
            [(-20.0, 50.0, 2.125), (-15.0, 50.0, 1.1)],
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
            [(18.0, 50.0, 2.125), (13.0, 50.0, 1.1)],
            STYLE_BLUE,
            "Right_Lower_Slide_Bar",
            part_stl_key=part_name,
        )
        # Spring Hook Ears at inner end Y in [31.0, 35.0] with vertical Ø2.2mm (R=1.1) eyelet holes at Y=33.2
        b_ear_u = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EY,
            EZ,
            [(-17.6, 31.0), (-12.4, 31.0), (-12.4, 35.0), (-17.6, 35.0)],
            47.7,
            52.3,
            [(-15.0, 33.2, 1.1)],
            STYLE_BLUE,
            "Right_Upper_Spring_Hook_Ear",
            part_stl_key=part_name,
        )
        b_ear_l = sb.add_extruded_polygon_solid(
            O0,
            EX,
            EY,
            EZ,
            [(10.4, 31.0), (15.6, 31.0), (15.6, 35.0), (10.4, 35.0)],
            47.7,
            52.3,
            [(13.0, 33.2, 1.1)],
            STYLE_BLUE,
            "Right_Lower_Spring_Hook_Ear",
            part_stl_key=part_name,
        )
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

    sb.add_product_and_occurrence(
        part_name, [b_bar_u, b_bar_l, b_ear_u, b_ear_l, b_jaw], None, None, O0, EZ, EX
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
    build_arm_with_spring_holes(True)
    build_arm_with_spring_holes(False)
