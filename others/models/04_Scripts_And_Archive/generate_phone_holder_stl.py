"""
Generate a 3D-printable Phone Holder STL specifically matching the WHEELTEC 2-DOF Gimbal top U-bracket.
Top U-bracket hole pattern from WHEELTEC mechanical drawing:
- Top plate outer size: 29.0 mm x 29.4 mm
- 4 x M3 holes (Ø3.2 mm -> modeled as Ø3.4 mm for 3D print clearance): 24.0 mm (X) x 21.0 mm (Y)
- 4 x M2 holes (Ø2.2 mm -> modeled as Ø2.4 mm for 3D print clearance): 17.5 mm (X) x 10.0 mm (Y)
"""

import math
import struct
import os

# ==================== 可调尺寸参数 (单位: mm) ====================
PHONE_INNER_WIDTH = 80.0     # 手机槽内部净宽 (默认 80mm, 兼容绝大多数带壳手机)
PHONE_INNER_DEPTH = 13.0     # 手机槽内部净厚 (默认 13mm, 兼容带镜头凸起/厚壳手机)
WALL_THICK = 5.0             # 侧壁与背板厚度 (5mm 高刚度)
BASE_THICK = 6.0             # 底部安装座厚度 (6mm)
TOTAL_HEIGHT = 95.0          # 支架总高度 (95mm)
CENTER_WINDOW_W = 34.0       # 中间螺丝刀/充电口镂空宽度 (34mm, 完整露出 24x21mm 安装孔)
LIP_WIDTH = 7.0              # 正面左右防掉卡扣内伸宽度 (7mm)
BOTTOM_STOPPER_H = 20.0      # 底部防滑落前挡墙高度 (20mm)
TOP_BRIDGE_Z_MIN = 72.0      # 顶部横梁起始高度 (72~95mm, 下方留出 72mm 高螺丝刀操作空间)

# WHEELTEC 云台顶部支架精确安装孔距 (单位: mm)
M3_DX = 24.0                 # 4x Ø3.2mm 安装孔水平中心距
M3_DY = 21.0                 # 4x Ø3.2mm 安装孔前后中心距
M3_RADIUS = 1.75             # Ø3.5mm 打印通孔半径 (预留 0.3mm FDM 公差)

M2_DX = 17.5                 # 4x Ø2.2mm 安装孔水平中心距
M2_DY = 10.0                 # 4x Ø2.2mm 安装孔前后中心距
M2_RADIUS = 1.25             # Ø2.5mm 打印通孔半径


def make_box(x0, x1, y0, y1, z0, z1):
    """Return 12 triangles (each is (n, v0, v1, v2)) for an axis-aligned box."""
    v = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    faces = [
        ((0, 0, -1), v[0], v[2], v[1]), ((0, 0, -1), v[0], v[3], v[2]),  # Bottom
        ((0, 0,  1), v[4], v[5], v[6]), ((0, 0,  1), v[4], v[6], v[7]),  # Top
        ((0, -1, 0), v[0], v[1], v[5]), ((0, -1, 0), v[0], v[5], v[4]),  # Front (y0)
        ((0,  1, 0), v[2], v[3], v[7]), ((0,  1, 0), v[2], v[7], v[6]),  # Back (y1)
        ((-1, 0, 0), v[0], v[4], v[7]), ((-1, 0, 0), v[0], v[7], v[3]),  # Left (x0)
        (( 1, 0, 0), v[1], v[2], v[6]), (( 1, 0, 0), v[1], v[6], v[5]),  # Right (x1)
    ]
    return faces


def point_in_hole(x, y, holes):
    for hx, hy, r in holes:
        if (x - hx) ** 2 + (y - hy) ** 2 < (r - 1e-4) ** 2:
            return True
    return False


def make_perforated_plate(x0, x1, y0, y1, z0, z1, holes, nx=80, ny=60, n_circle=32):
    """
    Create a solid base plate with smooth cylindrical through-holes.
    Uses a 2D grid + circular hole boundary triangulation for clean, slicer-friendly STL output.
    """
    tris = []
    dx = (x1 - x0) / nx
    dy = (y1 - y0) / ny

    # 1. Grid cells for top & bottom surfaces (skipping cells whose center is inside a hole,
    #    and snapping near-boundary vertices onto the hole circle for smooth cylinders)
    def snap_vertex(px, py):
        for hx, hy, r in holes:
            dist = math.hypot(px - hx, py - hy)
            if dist < r + 0.45 * min(dx, dy) and dist > 1e-6:
                return (hx + r * (px - hx) / dist, hy + r * (py - hy) / dist)
        return (px, py)

    grid = [[snap_vertex(x0 + i * dx, y0 + j * dy) for j in range(ny + 1)] for i in range(nx + 1)]

    for i in range(nx):
        for j in range(ny):
            p00 = grid[i][j]
            p10 = grid[i + 1][j]
            p11 = grid[i + 1][j + 1]
            p01 = grid[i][j + 1]
            cx = 0.25 * (p00[0] + p10[0] + p11[0] + p01[0])
            cy = 0.25 * (p00[1] + p10[1] + p11[1] + p01[1])
            if point_in_hole(cx, cy, holes):
                continue
            # Top face (z1)
            tris.append(((0, 0, 1), (p00[0], p00[1], z1), (p10[0], p10[1], z1), (p11[0], p11[1], z1)))
            tris.append(((0, 0, 1), (p00[0], p00[1], z1), (p11[0], p11[1], z1), (p01[0], p01[1], z1)))
            # Bottom face (z0)
            tris.append(((0, 0, -1), (p00[0], p00[1], z0), (p11[0], p11[1], z0), (p10[0], p10[1], z0)))
            tris.append(((0, 0, -1), (p00[0], p00[1], z0), (p01[0], p01[1], z0), (p11[0], p11[1], z0)))

    # 2. Outer perimeter walls of the base plate
    for i in range(nx):
        # Front wall (j = 0)
        a, b = grid[i][0], grid[i + 1][0]
        tris.append(((0, -1, 0), (a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1)))
        tris.append(((0, -1, 0), (a[0], a[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)))
        # Back wall (j = ny)
        a, b = grid[i + 1][ny], grid[i][ny]
        tris.append(((0, 1, 0), (a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1)))
        tris.append(((0, 1, 0), (a[0], a[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)))

    for j in range(ny):
        # Left wall (i = 0)
        a, b = grid[0][j + 1], grid[0][j]
        tris.append(((-1, 0, 0), (a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1)))
        tris.append(((-1, 0, 0), (a[0], a[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)))
        # Right wall (i = nx)
        a, b = grid[nx][j], grid[nx][j + 1]
        tris.append(((1, 0, 0), (a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1)))
        tris.append(((1, 0, 0), (a[0], a[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)))

    # 3. Inner cylindrical walls for each mounting hole
    for hx, hy, r in holes:
        for k in range(n_circle):
            t0 = 2.0 * math.pi * k / n_circle
            t1 = 2.0 * math.pi * (k + 1) / n_circle
            x_a, y_a = hx + r * math.cos(t0), hy + r * math.sin(t0)
            x_b, y_b = hx + r * math.cos(t1), hy + r * math.sin(t1)
            nx_in, ny_in = -math.cos(0.5 * (t0 + t1)), -math.sin(0.5 * (t0 + t1))
            tris.append(((nx_in, ny_in, 0), (x_a, y_a, z1), (x_b, y_b, z1), (x_b, y_b, z0)))
            tris.append(((nx_in, ny_in, 0), (x_a, y_a, z1), (x_b, y_b, z0), (x_a, y_a, z0)))

    return tris


def build_phone_holder():
    triangles = []

    half_inner_w = PHONE_INNER_WIDTH / 2.0        # 40.0
    half_outer_w = half_inner_w + WALL_THICK      # 45.0
    half_win_w = CENTER_WINDOW_W / 2.0            # 17.0

    y_inner_front = -PHONE_INNER_DEPTH / 2.0      # -6.5
    y_inner_back = PHONE_INNER_DEPTH / 2.0        # +6.5
    y_outer_front = y_inner_front - WALL_THICK    # -11.5
    y_outer_back = y_inner_back + WALL_THICK      # +11.5

    # Mounting base plate covers both the phone bottom and the full 29x29.4mm WHEELTEC top plate
    base_y0 = -16.0
    base_y1 = 16.0

    holes = [
        # 4 x M3 holes (24.0 x 21.0 mm)
        (-M3_DX / 2.0, -M3_DY / 2.0, M3_RADIUS),
        ( M3_DX / 2.0, -M3_DY / 2.0, M3_RADIUS),
        (-M3_DX / 2.0,  M3_DY / 2.0, M3_RADIUS),
        ( M3_DX / 2.0,  M3_DY / 2.0, M3_RADIUS),
        # 4 x M2 holes (17.5 x 10.0 mm)
        (-M2_DX / 2.0, -M2_DY / 2.0, M2_RADIUS),
        ( M2_DX / 2.0, -M2_DY / 2.0, M2_RADIUS),
        (-M2_DX / 2.0,  M2_DY / 2.0, M2_RADIUS),
        ( M2_DX / 2.0,  M2_DY / 2.0, M2_RADIUS),
    ]

    # 1. Central perforated mounting base plate (X: -half_outer_w to +half_outer_w, Y: -16 to +16, Z: 0 to BASE_THICK)
    triangles.extend(
        make_perforated_plate(-half_outer_w, half_outer_w, base_y0, base_y1, 0.0, BASE_THICK, holes)
    )

    # 2. Left & Right Phone Bottom Support Pads (elevated by 2mm at Z: BASE_THICK to BASE_THICK+2 so phone sits above screw heads!)
    pad_z1 = BASE_THICK + 2.0
    triangles.extend(make_box(-half_outer_w, -half_win_w, y_outer_front, y_outer_back, BASE_THICK, pad_z1))
    triangles.extend(make_box( half_win_w,  half_outer_w, y_outer_front, y_outer_back, BASE_THICK, pad_z1))

    # 3. Left & Right Outer Side Walls (Z: pad_z1 to TOTAL_HEIGHT)
    triangles.extend(make_box(-half_outer_w, -half_inner_w, y_outer_front, y_outer_back, pad_z1, TOTAL_HEIGHT))
    triangles.extend(make_box( half_inner_w,  half_outer_w, y_outer_front, y_outer_back, pad_z1, TOTAL_HEIGHT))

    # 4. Left & Right Backrest Pillars (X: ±half_win_w to ±half_inner_w, Y: y_inner_back to y_outer_back, Z: pad_z1 to TOTAL_HEIGHT)
    triangles.extend(make_box(-half_inner_w, -half_win_w, y_inner_back, y_outer_back, pad_z1, TOTAL_HEIGHT))
    triangles.extend(make_box( half_win_w,  half_inner_w, y_inner_back, y_outer_back, pad_z1, TOTAL_HEIGHT))

    # 5. Upper Backrest Crossbar Bridge (connects Left & Right pillars at Z: TOP_BRIDGE_Z_MIN to TOTAL_HEIGHT)
    triangles.extend(make_box(-half_win_w, half_win_w, y_inner_back, y_outer_back, TOP_BRIDGE_Z_MIN, TOTAL_HEIGHT))

    # 6. Front Clamping Lips (C-channel retention rails on Left & Right, Z: pad_z1 to TOTAL_HEIGHT)
    triangles.extend(make_box(-half_inner_w, -half_inner_w + LIP_WIDTH, y_outer_front, y_inner_front, pad_z1, TOTAL_HEIGHT))
    triangles.extend(make_box( half_inner_w - LIP_WIDTH,  half_inner_w, y_outer_front, y_inner_front, pad_z1, TOTAL_HEIGHT))

    # 7. Bottom Front Stoppers (prevent phone from sliding down out of the cradle, Z: pad_z1 to pad_z1 + BOTTOM_STOPPER_H)
    triangles.extend(make_box(-half_inner_w + LIP_WIDTH, -half_win_w, y_outer_front, y_inner_front, pad_z1, pad_z1 + BOTTOM_STOPPER_H))
    triangles.extend(make_box( half_win_w,  half_inner_w - LIP_WIDTH, y_outer_front, y_inner_front, pad_z1, pad_z1 + BOTTOM_STOPPER_H))

    return triangles


def write_binary_stl(filepath, triangles):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    header = b"Project AURORA - WHEELTEC 2DOF Phone Holder (mm)".ljust(80, b"\x00")
    with open(filepath, "wb") as f:
        f.write(header)
        f.write(struct.pack("<I", len(triangles)))
        for normal, v0, v1, v2 in triangles:
            f.write(struct.pack("<3f3f3f3fH",
                                normal[0], normal[1], normal[2],
                                v0[0], v0[1], v0[2],
                                v1[0], v1[1], v1[2],
                                v2[0], v2[1], v2[2],
                                0))


if __name__ == "__main__":
    out_path = os.path.join(os.path.dirname(__file__), "phone_holder_wheeltec.stl")
    tris = build_phone_holder()
    write_binary_stl(out_path, tris)
    print(f"Generated {out_path} successfully with {len(tris)} triangles.")
