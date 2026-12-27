#!/usr/bin/env python3
"""
Project AURORA v2.2 Carrier Board — Automated Black-Box Verification Suite (Milestone 3)

Independent stdlib-only verifier for:
  - AutoLayoutRoute_AURORA.PrjScr
  - AutoLayoutRoute_AURORA.pas
  - AURORA_SI_PI_Analysis_Report.md
Cross-checked against ground truth:
  - Principle_Graph.SchDoc
  - Create_AURORA_Footprints.pas
  - AURORA_Carrier PCB ECO log (optional cross-check)

Usage:
  python verify_aurora_pcb.py [--pcb-dir <PCB_Project dir>] [--self-test] [--json]
"""

from __future__ import annotations

import argparse
import configparser
import json
import math
import os
import re
import sys
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple


# ==============================================================================
# 1. Ground-Truth Parsers (Principle_Graph.SchDoc & Create_AURORA_Footprints.pas)
# ==============================================================================

@dataclass
class SchPin:
    designator: str
    name: str
    x: int
    y: int
    tip_x: int
    tip_y: int


@dataclass
class SchComponent:
    designator: str
    footprint: str
    comment: str
    pins: Dict[str, SchPin] = field(default_factory=dict)


def _parse_sch_record(line: str) -> Dict[str, str]:
    fields: Dict[str, str] = {}
    for part in line.rstrip("\r\n").split("|"):
        if "=" in part:
            k, v = part.split("=", 1)
            fields[k] = v
    return fields


def _point_on_axis_seg(px: int, py: int, x1: int, y1: int, x2: int, y2: int) -> bool:
    if x1 == x2 == px:
        return min(y1, y2) <= py <= max(y1, y2)
    if y1 == y2 == py:
        return min(x1, x2) <= px <= max(x1, x2)
    # Fallback collinear check for non-orthogonal schematic wires
    cross = (px - x1) * (y2 - y1) - (py - y1) * (x2 - x1)
    if cross != 0:
        return False
    return min(x1, x2) <= px <= max(x1, x2) and min(y1, y2) <= py <= max(y1, y2)


def parse_schdoc_ground_truth(
    sch_path: Path,
) -> Tuple[Dict[str, SchComponent], Dict[str, Set[Tuple[str, str]]]]:
    """
    Parse Protel ASCII 5.0 Principle_Graph.SchDoc dynamically.
    Returns (components_by_des, nets_to_pin_set).
    """
    raw_lines = [
        ln for ln in sch_path.read_text(encoding="utf-8", errors="replace").splitlines()
        if "|RECORD=" in ln
    ]
    records = [_parse_sch_record(ln) for ln in raw_lines]

    comp_recs: Dict[int, Dict[str, str]] = {}
    comp_des: Dict[int, str] = {}
    comp_comment: Dict[int, str] = {}
    comp_fp: Dict[int, str] = {}
    comp_pins: Dict[int, List[SchPin]] = defaultdict(list)
    owner_rec44: Dict[int, int] = {}

    wires: List[List[Tuple[int, int]]] = []
    net_labels: List[Tuple[int, int, str]] = []
    power_ports: List[Tuple[int, int, str]] = []
    junctions: Set[Tuple[int, int]] = set()
    no_ercs: Set[Tuple[int, int]] = set()

    # Pass 1: identify component records and child records
    for idx, rec in enumerate(records):
        rtype = rec.get("RECORD")
        if rtype == "1":
            comp_recs[idx] = rec
        elif rtype == "44":
            owner_rec44[idx] = int(rec.get("OwnerIndex", -1))

    for idx, rec in enumerate(records):
        rtype = rec.get("RECORD")
        owner = int(rec.get("OwnerIndex", -1)) if "OwnerIndex" in rec else -1
        if rtype == "34" and rec.get("Name") == "Designator" and owner in comp_recs:
            comp_des[owner] = rec.get("Text", "").strip()
        elif rtype == "41" and rec.get("Name") == "Comment" and owner in comp_recs:
            comp_comment[owner] = rec.get("Text", "").strip()
        elif rtype == "41" and rec.get("Name") == "Footprint" and owner in comp_recs:
            comp_fp.setdefault(owner, rec.get("Text", "").strip())
        elif rtype == "45" and owner in owner_rec44:
            comp_idx = owner_rec44[owner]
            if rec.get("IsCurrent") == "T" or comp_idx not in comp_fp:
                model = rec.get("ModelName", "").strip()
                if model:
                    comp_fp[comp_idx] = model
        elif rtype == "2" and owner in comp_recs:
            x = int(rec["Location.X"])
            y = int(rec["Location.Y"])
            plen = int(rec.get("PinLength", "20"))
            cong = int(rec.get("PinConglomerate", "0"))
            orient = cong & 0x03
            dx, dy = {0: (1, 0), 1: (0, 1), 2: (-1, 0), 3: (0, -1)}[orient]
            comp_pins[owner].append(
                SchPin(
                    designator=rec.get("Designator", "").strip(),
                    name=rec.get("Name", "").strip(),
                    x=x,
                    y=y,
                    tip_x=x + dx * plen,
                    tip_y=y + dy * plen,
                )
            )
        elif rtype == "27":
            cnt = int(rec.get("LocationCount", "2"))
            pts = [(int(rec[f"X{i}"]), int(rec[f"Y{i}"])) for i in range(1, cnt + 1)]
            wires.append(pts)
        elif rtype == "25":
            net_labels.append(
                (int(rec["Location.X"]), int(rec["Location.Y"]), rec.get("Text", "").strip())
            )
        elif rtype == "17":
            power_ports.append(
                (int(rec["Location.X"]), int(rec["Location.Y"]), rec.get("Text", "").strip())
            )
        elif rtype == "29":
            junctions.add((int(rec["Location.X"]), int(rec["Location.Y"])))
        elif rtype == "43":
            no_ercs.add((int(rec["Location.X"]), int(rec["Location.Y"])))

    components: Dict[str, SchComponent] = {}
    pin_by_tip: Dict[Tuple[int, int], List[Tuple[str, str]]] = defaultdict(list)

    for idx in comp_recs:
        des = comp_des[idx]
        comp = SchComponent(
            designator=des,
            footprint=comp_fp.get(idx, ""),
            comment=comp_comment.get(idx, ""),
            pins={p.designator: p for p in comp_pins[idx]},
        )
        components[des] = comp
        for p in comp_pins[idx]:
            pin_by_tip[(p.tip_x, p.tip_y)].append((des, p.designator))

    # Build schematic electrical connectivity graph over coordinates
    adj: Dict[Tuple[int, int], Set[Tuple[int, int]]] = defaultdict(set)
    wire_segments: List[Tuple[Tuple[int, int], Tuple[int, int]]] = []
    for pts in wires:
        for a, b in zip(pts, pts[1:]):
            wire_segments.append((a, b))
            adj[a].add(b)
            adj[b].add(a)

    # Connect any pin tip, net label, power port, junction, or wire endpoint sitting on a wire segment
    special_pts: Set[Tuple[int, int]] = set(pin_by_tip.keys()) | junctions
    for x, y, _ in net_labels:
        special_pts.add((x, y))
    for x, y, _ in power_ports:
        special_pts.add((x, y))
    for a, b in wire_segments:
        special_pts.add(a)
        special_pts.add(b)

    for a, b in wire_segments:
        for pt in special_pts:
            if pt != a and pt != b and _point_on_axis_seg(pt[0], pt[1], a[0], a[1], b[0], b[1]):
                # Wire endpoints connect at T-junctions; crossing wires without junction do not connect
                if (
                    pt in pin_by_tip
                    or pt in junctions
                    or any((x, y) == pt for x, y, _ in net_labels)
                    or any((x, y) == pt for x, y, _ in power_ports)
                    or any(pt == w[0] or pt == w[-1] for w in wires)
                ):
                    adj[a].add(pt)
                    adj[pt].add(a)
                    adj[b].add(pt)
                    adj[pt].add(b)

    # Group power ports by net name (global power nets)
    label_at: Dict[Tuple[int, int], Set[str]] = defaultdict(set)
    for x, y, name in net_labels:
        label_at[(x, y)].add(name)
    for x, y, name in power_ports:
        label_at[(x, y)].add(name)

    # BFS connected components of wire nodes
    visited: Set[Tuple[int, int]] = set()
    raw_nets: Dict[str, Set[Tuple[str, str]]] = defaultdict(set)
    unnamed_groups: List[Set[Tuple[str, str]]] = []

    all_nodes = set(adj.keys()) | set(pin_by_tip.keys())
    for start in sorted(all_nodes):
        if start in visited:
            continue
        q = deque([start])
        visited.add(start)
        comp_pins_found: Set[Tuple[str, str]] = set()
        names_found: Set[str] = set()
        while q:
            cur = q.popleft()
            for pin_ref in pin_by_tip.get(cur, []):
                comp_pins_found.add(pin_ref)
            names_found.update(label_at.get(cur, set()))
            for nxt in adj.get(cur, set()):
                if nxt not in visited:
                    visited.add(nxt)
                    q.append(nxt)
        if not comp_pins_found:
            continue
        if len(comp_pins_found) == 1 and not names_found:
            # Single-pin No-ERC / unconnected pin
            continue
        if names_found:
            if len(names_found) != 1:
                raise ValueError(f"Shorted net names on schematic: {names_found} at {comp_pins_found}")
            net_name = next(iter(names_found))
            raw_nets[net_name].update(comp_pins_found)
        else:
            unnamed_groups.append(comp_pins_found)

    # Name unnamed multi-pin nets matching Altium convention (e.g. NetLED1_A)
    for grp in unnamed_groups:
        if len(grp) < 2:
            continue
        # Altium names unlabeled 2-pin nets using the component with 'LED' or sorted first
        preferred = sorted(grp, key=lambda x: (0 if x[0].startswith("LED") else 1, x[0], x[1]))
        net_name = f"Net{preferred[0][0]}_{preferred[0][1]}"
        raw_nets[net_name].update(grp)

    return components, dict(raw_nets)


# ==============================================================================
# 2. Ground-Truth Footprint Parser (Create_AURORA_Footprints.pas)
# ==============================================================================

@dataclass
class PadDef:
    name: str
    x: float
    y: float
    w: float
    h: float
    hole: float
    layer: str  # "TopLayer" or "MultiLayer"
    shape: str  # "rect" or "round"


@dataclass
class FootprintDef:
    name: str
    pads: List[PadDef]
    bbox: Tuple[float, float, float, float]  # (xmin, ymin, xmax, ymax) local mm
    circle_envelope: Optional[Tuple[float, float, float]] = None  # (xc, yc, r) if circular


def _eval_simple_num(expr: str) -> float:
    expr = expr.strip()
    return float(eval(expr, {"__builtins__": {}}, {}))


def parse_footprints_pas(fp_pas_path: Path) -> Dict[str, FootprintDef]:
    """Parse Create_AURORA_Footprints.pas to extract exact pad & body envelopes."""
    text = fp_pas_path.read_text(encoding="utf-8", errors="replace")
    # Strip Pascal { ... } comments
    text_nc = re.sub(r"\{[^}]*\}", "", text)

    footprints: Dict[str, FootprintDef] = {}
    cur_name: Optional[str] = None
    cur_pads: List[PadDef] = []
    cur_pts_x: List[float] = []
    cur_pts_y: List[float] = []
    cur_circle: Optional[Tuple[float, float, float]] = None

    def flush():
        nonlocal cur_name, cur_pads, cur_pts_x, cur_pts_y, cur_circle
        if cur_name is None:
            return
        for p in cur_pads:
            cur_pts_x.extend([p.x - p.w / 2.0, p.x + p.w / 2.0])
            cur_pts_y.extend([p.y - p.h / 2.0, p.y + p.h / 2.0])
        bbox = (min(cur_pts_x), min(cur_pts_y), max(cur_pts_x), max(cur_pts_y))
        footprints[cur_name] = FootprintDef(
            name=cur_name, pads=cur_pads, bbox=bbox, circle_envelope=cur_circle
        )
        cur_name = None
        cur_pads = []
        cur_pts_x = []
        cur_pts_y = []
        cur_circle = None

    # Parse within CreateAURORAFootprints body
    m_main = re.search(r"Procedure\s+CreateAURORAFootprints\s*;(.*)\bEnd\s*\.\s*$|\bProcedure\s+CreateAURORAFootprints\s*;(.*)", text_nc, re.S | re.I)
    body = text_nc[m_main.start():] if m_main else text_nc

    for line in body.splitlines():
        s = line.strip()
        m = re.search(r"BeginFootprint\s*\(\s*\w+\s*,\s*'([^']+)'", s, re.I)
        if m:
            flush()
            cur_name = m.group(1)
            continue
        if cur_name is None:
            continue
        m = re.match(r"AddSmdPad\s*\(\s*Comp\s*,\s*'([^']+)'\s*,\s*([^,]+),\s*([^,]+),\s*([^,]+),\s*([^)]+)\)", s, re.I)
        if m:
            cur_pads.append(PadDef(
                name=m.group(1),
                x=_eval_simple_num(m.group(2)),
                y=_eval_simple_num(m.group(3)),
                w=_eval_simple_num(m.group(4)),
                h=_eval_simple_num(m.group(5)),
                hole=0.0,
                layer="TopLayer",
                shape="rect",
            ))
            continue
        m = re.match(r"AddThtPad\s*\(\s*Comp\s*,\s*'([^']+)'\s*,\s*([^,]+),\s*([^,]+),\s*([^,]+),\s*([^,]+),\s*([^,]+),\s*([^)]+)\)", s, re.I)
        if m:
            is_rect = m.group(7).strip().lower() == "true"
            cur_pads.append(PadDef(
                name=m.group(1),
                x=_eval_simple_num(m.group(2)),
                y=_eval_simple_num(m.group(3)),
                w=_eval_simple_num(m.group(4)),
                h=_eval_simple_num(m.group(5)),
                hole=_eval_simple_num(m.group(6)),
                layer="MultiLayer",
                shape="rect" if is_rect else "round",
            ))
            continue
        m = re.match(r"CreateHeaderPads\s*\(\s*Comp\s*,\s*(\d+)\s*\)", s, re.I)
        if m:
            cnt = int(m.group(1))
            for i in range(1, cnt + 1):
                cur_pads.append(PadDef(
                    name=str(i),
                    x=(i - 1) * 2.54,
                    y=0.0,
                    w=1.7,
                    h=1.7,
                    hole=1.0,
                    layer="MultiLayer",
                    shape="rect" if i == 1 else "round",
                ))
            max_x = (cnt - 1) * 2.54 + 1.27
            cur_pts_x.extend([-1.27, max_x])
            cur_pts_y.extend([-1.4, 1.4])
            continue
        m = re.match(r"AddSilkLine\s*\(\s*Comp\s*,\s*([^,]+),\s*([^,]+),\s*([^,]+),\s*([^,]+),\s*([^)]+)\)", s, re.I)
        if m:
            x1, y1, x2, y2 = (_eval_simple_num(m.group(i)) for i in range(1, 5))
            cur_pts_x.extend([x1, x2])
            cur_pts_y.extend([y1, y2])
            continue
        m = re.match(r"AddSilkRect\s*\(\s*Comp\s*,\s*([^,]+),\s*([^,]+),\s*([^,]+),\s*([^,]+),\s*([^)]+)\)", s, re.I)
        if m:
            x1, y1, x2, y2 = (_eval_simple_num(m.group(i)) for i in range(1, 5))
            cur_pts_x.extend([x1, x2])
            cur_pts_y.extend([y1, y2])
            continue
        m = re.match(r"AddSilkCircle\s*\(\s*Comp\s*,\s*([^,]+),\s*([^,]+),\s*([^,]+),\s*([^)]+)\)", s, re.I)
        if m:
            xc, yc, r = (_eval_simple_num(m.group(i)) for i in range(1, 4))
            cur_circle = (xc, yc, r)
            cur_pts_x.extend([xc - r, xc + r])
            cur_pts_y.extend([yc - r, yc + r])
            continue
        m = re.match(r"AddPlusMark\s*\(\s*Comp\s*,\s*([^,]+),\s*([^,]+),\s*([^)]+)\)", s, re.I)
        if m:
            xc, yc, half = (_eval_simple_num(m.group(i)) for i in range(1, 4))
            cur_pts_x.extend([xc - half, xc + half])
            cur_pts_y.extend([yc - half, yc + half])
            continue
    flush()
    return footprints


# ==============================================================================
# 3. 2D Computational Geometry Helpers
# ==============================================================================

Point = Tuple[float, float]


def transform_pt(x: float, y: float, cx: float, cy: float, rot_deg: float) -> Point:
    rad = math.radians(rot_deg)
    c, s = math.cos(rad), math.sin(rad)
    return (cx + x * c - y * s, cy + x * s + y * c)


def rect_to_poly(xmin: float, ymin: float, xmax: float, ymax: float, cx: float, cy: float, rot_deg: float) -> List[Point]:
    corners = [(xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax)]
    return [transform_pt(x, y, cx, cy, rot_deg) for x, y in corners]


def _dist_pt_to_seg(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 <= 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    proj_x, proj_y = x1 + t * dx, y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def _orient(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _seg_intersect(a1: Point, a2: Point, b1: Point, b2: Point) -> bool:
    o1 = _orient(a1, a2, b1)
    o2 = _orient(a1, a2, b2)
    o3 = _orient(b1, b2, a1)
    o4 = _orient(b1, b2, a2)
    if (o1 > 1e-10 and o2 < -1e-10 or o1 < -1e-10 and o2 > 1e-10) and (
        o3 > 1e-10 and o4 < -1e-10 or o3 < -1e-10 and o4 > 1e-10
    ):
        return True
    if abs(o1) <= 1e-10 and min(a1[0], a2[0]) - 1e-9 <= b1[0] <= max(a1[0], a2[0]) + 1e-9 and min(a1[1], a2[1]) - 1e-9 <= b1[1] <= max(a1[1], a2[1]) + 1e-9:
        return True
    if abs(o2) <= 1e-10 and min(a1[0], a2[0]) - 1e-9 <= b2[0] <= max(a1[0], a2[0]) + 1e-9 and min(a1[1], a2[1]) - 1e-9 <= b2[1] <= max(a1[1], a2[1]) + 1e-9:
        return True
    if abs(o3) <= 1e-10 and min(b1[0], b2[0]) - 1e-9 <= a1[0] <= max(b1[0], b2[0]) + 1e-9 and min(b1[1], b2[1]) - 1e-9 <= a1[1] <= max(b1[1], b2[1]) + 1e-9:
        return True
    if abs(o4) <= 1e-10 and min(b1[0], b2[0]) - 1e-9 <= a2[0] <= max(b1[0], b2[0]) + 1e-9 and min(b1[1], b2[1]) - 1e-9 <= a2[1] <= max(b1[1], b2[1]) + 1e-9:
        return True
    return False


def dist_seg_to_seg(a1: Point, a2: Point, b1: Point, b2: Point) -> float:
    if _seg_intersect(a1, a2, b1, b2):
        return 0.0
    return min(
        _dist_pt_to_seg(a1[0], a1[1], b1[0], b1[1], b2[0], b2[1]),
        _dist_pt_to_seg(a2[0], a2[1], b1[0], b1[1], b2[0], b2[1]),
        _dist_pt_to_seg(b1[0], b1[1], a1[0], a1[1], a2[0], a2[1]),
        _dist_pt_to_seg(b2[0], b2[1], a1[0], a1[1], a2[0], a2[1]),
    )


def point_in_convex_poly(pt: Point, poly: List[Point]) -> bool:
    pos = neg = False
    n = len(poly)
    for i in range(n):
        o = _orient(poly[i], poly[(i + 1) % n], pt)
        if o > 1e-9:
            pos = True
        elif o < -1e-9:
            neg = True
        if pos and neg:
            return False
    return True


def dist_pt_to_convex_poly(pt: Point, poly: List[Point]) -> float:
    if point_in_convex_poly(pt, poly):
        return 0.0
    n = len(poly)
    return min(_dist_pt_to_seg(pt[0], pt[1], poly[i][0], poly[i][1], poly[(i + 1) % n][0], poly[(i + 1) % n][1]) for i in range(n))


def dist_seg_to_convex_poly(a: Point, b: Point, poly: List[Point]) -> float:
    if point_in_convex_poly(a, poly) or point_in_convex_poly(b, poly):
        return 0.0
    n = len(poly)
    best = float("inf")
    for i in range(n):
        d = dist_seg_to_seg(a, b, poly[i], poly[(i + 1) % n])
        if d < best:
            best = d
            if best <= 0.0:
                return 0.0
    return best


def dist_poly_to_poly(p1: List[Point], p2: List[Point]) -> float:
    for pt in p1:
        if point_in_convex_poly(pt, p2):
            return 0.0
    for pt in p2:
        if point_in_convex_poly(pt, p1):
            return 0.0
    best = float("inf")
    for i in range(len(p1)):
        a1, a2 = p1[i], p1[(i + 1) % len(p1)]
        for j in range(len(p2)):
            b1, b2 = p2[j], p2[(j + 1) % len(p2)]
            d = dist_seg_to_seg(a1, a2, b1, b2)
            if d < best:
                best = d
                if best <= 0.0:
                    return 0.0
    return best


def point_in_polygon(pt: Point, poly: List[Point]) -> bool:
    """General ray-casting point-in-polygon (boundary inclusive)."""
    n = len(poly)
    if n < 3:
        return False
    for i in range(n):
        if _dist_pt_to_seg(pt[0], pt[1], poly[i][0], poly[i][1], poly[(i + 1) % n][0], poly[(i + 1) % n][1]) <= 1e-6:
            return True
    inside = False
    x, y = pt
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-18) + xi):
            inside = not inside
        j = i
    return inside


# ==============================================================================
# 4. DelphiScript Lexer, Parser, Static Auditor & AD26 Sandbox Interpreter
# ==============================================================================

@dataclass
class Token:
    kind: str  # IDENT, NUM, STR, OP, EOF
    val: str
    line: int


KEYWORDS = {
    "procedure", "function", "var", "const", "type", "begin", "end",
    "if", "then", "else", "for", "to", "downto", "do", "while", "repeat",
    "until", "case", "of", "try", "finally", "except", "with", "array",
    "record", "and", "or", "xor", "not", "div", "mod", "shl", "shr", "in",
    "uses", "unit", "interface", "implementation", "program",
}


def tokenize_pascal(src: str) -> List[Token]:
    tokens: List[Token] = []
    i = 0
    n = len(src)
    line = 1
    while i < n:
        ch = src[i]
        if ch == "\n":
            line += 1
            i += 1
            continue
        if ch in " \t\r":
            i += 1
            continue
        # Comments
        if ch == "{":
            end = src.find("}", i + 1)
            if end == -1:
                raise SyntaxError(f"Unclosed '{{' comment at line {line}")
            line += src[i:end].count("\n")
            i = end + 1
            continue
        if ch == "(" and i + 1 < n and src[i + 1] == "*":
            end = src.find("*)", i + 2)
            if end == -1:
                raise SyntaxError(f"Unclosed '(*' comment at line {line}")
            line += src[i:end].count("\n")
            i = end + 2
            continue
        if ch == "/" and i + 1 < n and src[i + 1] == "/":
            end = src.find("\n", i + 2)
            if end == -1:
                break
            i = end
            continue
        # String literal
        if ch == "'":
            j = i + 1
            buf = []
            while j < n:
                if src[j] == "'":
                    if j + 1 < n and src[j + 1] == "'":
                        buf.append("'")
                        j += 2
                        continue
                    break
                if src[j] == "\n":
                    raise SyntaxError(f"Unterminated string literal at line {line}")
                buf.append(src[j])
                j += 1
            if j >= n or src[j] != "'":
                raise SyntaxError(f"Unterminated string literal at line {line}")
            tokens.append(Token("STR", "".join(buf), line))
            i = j + 1
            continue
        # Hex number
        if ch == "$":
            j = i + 1
            while j < n and src[j] in "0123456789abcdefABCDEF":
                j += 1
            tokens.append(Token("NUM", str(int(src[i + 1:j], 16)), line))
            i = j
            continue
        # Number
        if ch.isdigit():
            j = i
            while j < n and src[j].isdigit():
                j += 1
            if j < n and src[j] == "." and j + 1 < n and src[j + 1].isdigit():
                j += 1
                while j < n and src[j].isdigit():
                    j += 1
            if j < n and src[j] in "eE":
                k = j + 1
                if k < n and src[k] in "+-":
                    k += 1
                if k < n and src[k].isdigit():
                    j = k
                    while j < n and src[j].isdigit():
                        j += 1
            tokens.append(Token("NUM", src[i:j], line))
            i = j
            continue
        # Identifier / Keyword
        if ch.isalpha() or ch == "_":
            j = i + 1
            while j < n and (src[j].isalnum() or src[j] == "_"):
                j += 1
            word = src[i:j]
            tokens.append(Token("IDENT", word, line))
            i = j
            continue
        # Multi-char operators
        two = src[i:i + 2]
        if two in (":=", "<=", ">=", "<>", ".."):
            tokens.append(Token("OP", two, line))
            i += 2
            continue
        if ch in "+-*/=<>()[].,:;":
            tokens.append(Token("OP", ch, line))
            i += 1
            continue
        raise SyntaxError(f"Unexpected character {ch!r} at line {line}")
    tokens.append(Token("EOF", "", line))
    return tokens


# --- AST Nodes ---
class Stmt:
    pass

@dataclass
class BlockStmt(Stmt):
    stmts: List[Stmt]

@dataclass
class AssignStmt(Stmt):
    target: Any
    expr: Any
    line: int

@dataclass
class CallStmt(Stmt):
    expr: Any
    line: int

@dataclass
class IfStmt(Stmt):
    cond: Any
    then_b: Stmt
    else_b: Optional[Stmt]

@dataclass
class ForStmt(Stmt):
    var: str
    start: Any
    stop: Any
    downto: bool
    body: Stmt

@dataclass
class WhileStmt(Stmt):
    cond: Any
    body: Stmt

@dataclass
class RepeatStmt(Stmt):
    stmts: List[Stmt]
    cond: Any

@dataclass
class CaseStmt(Stmt):
    expr: Any
    arms: List[Tuple[List[Any], Stmt]]
    else_b: Optional[Stmt]

@dataclass
class TryStmt(Stmt):
    try_stmts: List[Stmt]
    fin_stmts: List[Stmt]
    kind: str  # "finally" or "except"

@dataclass
class WithStmt(Stmt):
    obj: Any
    body: Stmt

@dataclass
class FlowStmt(Stmt):
    kind: str  # "exit", "break", "continue"

@dataclass
class VarDecl:
    name: str
    vtype: str
    init: Any = None
    is_array: bool = False

@dataclass
class ProcDecl:
    name: str
    is_func: bool
    params: List[Tuple[str, bool]]  # (name_lower, is_var)
    consts: List[Tuple[str, Any]]
    vars: List[VarDecl]
    body: BlockStmt
    line: int


class PascalParser:
    def __init__(self, tokens: List[Token]):
        self.toks = tokens
        self.pos = 0

    def cur(self) -> Token:
        return self.toks[self.pos]

    def peek(self, off: int = 1) -> Token:
        idx = min(self.pos + off, len(self.toks) - 1)
        return self.toks[idx]

    def match_kw(self, kw: str) -> bool:
        t = self.cur()
        if t.kind == "IDENT" and t.val.lower() == kw:
            self.pos += 1
            return True
        return False

    def is_kw(self, kw: str) -> bool:
        t = self.cur()
        return t.kind == "IDENT" and t.val.lower() == kw

    def match_op(self, op: str) -> bool:
        t = self.cur()
        if t.kind == "OP" and t.val == op:
            self.pos += 1
            return True
        return False

    def expect_op(self, op: str) -> None:
        if not self.match_op(op):
            t = self.cur()
            raise SyntaxError(f"Expected '{op}' at line {t.line}, got {t.val!r}")

    def expect_kw(self, kw: str) -> None:
        if not self.match_kw(kw):
            t = self.cur()
            raise SyntaxError(f"Expected '{kw}' at line {t.line}, got {t.val!r}")

    def expect_ident(self) -> str:
        t = self.cur()
        if t.kind != "IDENT":
            raise SyntaxError(f"Expected identifier at line {t.line}, got {t.val!r}")
        self.pos += 1
        return t.val

    def parse_program(self) -> Dict[str, Any]:
        consts: List[Tuple[str, Any]] = []
        gvars: List[VarDecl] = []
        procs: Dict[str, ProcDecl] = {}
        main_block: Optional[BlockStmt] = None

        while self.cur().kind != "EOF":
            if self.match_kw("unit") or self.match_kw("program"):
                self.expect_ident()
                self.expect_op(";")
            elif self.match_kw("interface") or self.match_kw("implementation"):
                continue
            elif self.match_kw("uses"):
                while not self.match_op(";"):
                    self.pos += 1
            elif self.is_kw("const"):
                consts.extend(self.parse_const_section())
            elif self.is_kw("var"):
                gvars.extend(self.parse_var_section())
            elif self.is_kw("type"):
                self.skip_type_section()
            elif self.is_kw("procedure") or self.is_kw("function"):
                p = self.parse_proc()
                procs[p.name.lower()] = p
            elif self.is_kw("begin"):
                main_block = self.parse_block()
                self.match_op(".")
            elif self.match_op(".") or self.match_op(";"):
                continue
            else:
                t = self.cur()
                raise SyntaxError(f"Unexpected top-level token {t.val!r} at line {t.line}")
        return {"consts": consts, "vars": gvars, "procs": procs, "main": main_block}

    def skip_type_section(self) -> None:
        self.expect_kw("type")
        while self.cur().kind == "IDENT" and self.cur().val.lower() not in (
            "const", "var", "type", "procedure", "function", "begin", "implementation"
        ):
            self.expect_ident()
            self.expect_op("=")
            if self.match_kw("record"):
                while not self.match_kw("end"):
                    self.pos += 1
                self.expect_op(";")
            else:
                while not self.match_op(";"):
                    self.pos += 1

    def parse_const_section(self) -> List[Tuple[str, Any]]:
        self.expect_kw("const")
        res: List[Tuple[str, Any]] = []
        while self.cur().kind == "IDENT" and self.cur().val.lower() not in (
            "const", "var", "type", "procedure", "function", "begin"
        ):
            name = self.expect_ident()
            if self.match_op(":"):
                self.parse_type_str()
            self.expect_op("=")
            if self.match_op("("):
                # Array const (a, b, ...)
                vals = []
                while not self.match_op(")"):
                    vals.append(self.parse_expr())
                    self.match_op(",")
                expr = ("ARRAY_LIT", vals)
            else:
                expr = self.parse_expr()
            self.expect_op(";")
            res.append((name, expr))
        return res

    def parse_type_str(self) -> Tuple[str, bool]:
        is_arr = False
        if self.match_kw("array"):
            is_arr = True
            if self.match_op("["):
                depth = 1
                while depth > 0:
                    if self.match_op("["):
                        depth += 1
                    elif self.match_op("]"):
                        depth -= 1
                    else:
                        self.pos += 1
            self.expect_kw("of")
        tname = self.expect_ident()
        return tname, is_arr

    def parse_var_section(self) -> List[VarDecl]:
        self.expect_kw("var")
        res: List[VarDecl] = []
        while self.cur().kind == "IDENT" and self.cur().val.lower() not in (
            "const", "var", "type", "procedure", "function", "begin"
        ):
            names = [self.expect_ident()]
            while self.match_op(","):
                names.append(self.expect_ident())
            self.expect_op(":")
            vtype, is_arr = self.parse_type_str()
            init = None
            if self.match_op("="):
                init = self.parse_expr()
            self.expect_op(";")
            for nm in names:
                res.append(VarDecl(nm, vtype, init, is_arr))
        return res

    def parse_proc(self) -> ProcDecl:
        line = self.cur().line
        is_func = self.match_kw("function")
        if not is_func:
            self.expect_kw("procedure")
        name = self.expect_ident()
        params: List[Tuple[str, bool]] = []
        if self.match_op("("):
            if not self.match_op(")"):
                while True:
                    is_var = self.match_kw("var") or self.match_kw("const")
                    pnames = [self.expect_ident()]
                    while self.match_op(","):
                        pnames.append(self.expect_ident())
                    if self.match_op(":"):
                        self.parse_type_str()
                    for pn in pnames:
                        params.append((pn.lower(), is_var))
                    if self.match_op(";"):
                        continue
                    self.expect_op(")")
                    break
        if is_func and self.match_op(":"):
            self.parse_type_str()
        self.expect_op(";")

        if self.match_kw("forward"):
            self.expect_op(";")
            return ProcDecl(name, is_func, params, consts, lvars, BlockStmt([]), line)

        consts: List[Tuple[str, Any]] = []
        lvars: List[VarDecl] = []
        while self.is_kw("const") or self.is_kw("var") or self.is_kw("type"):
            if self.is_kw("const"):
                consts.extend(self.parse_const_section())
            elif self.is_kw("var"):
                lvars.extend(self.parse_var_section())
            else:
                self.skip_type_section()
        body = self.parse_block()
        self.expect_op(";")
        return ProcDecl(name, is_func, params, consts, lvars, body, line)

    def parse_block(self) -> BlockStmt:
        self.expect_kw("begin")
        stmts = self.parse_stmt_list({"end"})
        self.expect_kw("end")
        return BlockStmt(stmts)

    def parse_stmt_list(self, terminators: Set[str]) -> List[Stmt]:
        stmts: List[Stmt] = []
        while self.cur().kind != "EOF":
            if self.cur().kind == "IDENT" and self.cur().val.lower() in terminators:
                break
            if self.match_op(";"):
                continue
            stmts.append(self.parse_stmt())
            self.match_op(";")
        return stmts

    def parse_stmt(self) -> Stmt:
        t = self.cur()
        if self.is_kw("begin"):
            return self.parse_block()
        if self.match_kw("if"):
            cond = self.parse_expr()
            self.expect_kw("then")
            then_b = self.parse_stmt()
            else_b = self.parse_stmt() if self.match_kw("else") else None
            return IfStmt(cond, then_b, else_b)
        if self.match_kw("for"):
            var = self.expect_ident()
            self.expect_op(":=")
            start = self.parse_expr()
            downto = self.match_kw("downto")
            if not downto:
                self.expect_kw("to")
            stop = self.parse_expr()
            self.expect_kw("do")
            body = self.parse_stmt()
            return ForStmt(var, start, stop, downto, body)
        if self.match_kw("while"):
            cond = self.parse_expr()
            self.expect_kw("do")
            body = self.parse_stmt()
            return WhileStmt(cond, body)
        if self.match_kw("repeat"):
            stmts = self.parse_stmt_list({"until"})
            self.expect_kw("until")
            cond = self.parse_expr()
            return RepeatStmt(stmts, cond)
        if self.match_kw("case"):
            expr = self.parse_expr()
            self.expect_kw("of")
            arms: List[Tuple[List[Any], Stmt]] = []
            else_b: Optional[Stmt] = None
            while not self.is_kw("end"):
                if self.match_kw("else"):
                    else_b = BlockStmt(self.parse_stmt_list({"end"}))
                    break
                labels = [self.parse_expr()]
                while self.match_op(","):
                    labels.append(self.parse_expr())
                self.expect_op(":")
                arm_stmt = self.parse_stmt()
                self.match_op(";")
                arms.append((labels, arm_stmt))
            self.expect_kw("end")
            return CaseStmt(expr, arms, else_b)
        if self.match_kw("try"):
            try_stmts = self.parse_stmt_list({"finally", "except"})
            kind = "finally" if self.match_kw("finally") else "except"
            if kind == "except":
                self.expect_kw("except")
            fin_stmts = self.parse_stmt_list({"end"})
            self.expect_kw("end")
            return TryStmt(try_stmts, fin_stmts, kind)
        if self.match_kw("with"):
            obj = self.parse_expr()
            self.expect_kw("do")
            body = self.parse_stmt()
            return WithStmt(obj, body)
        if self.match_kw("exit"):
            if self.match_op("("):
                self.parse_expr()
                self.expect_op(")")
            return FlowStmt("exit")
        if self.match_kw("break"):
            return FlowStmt("break")
        if self.match_kw("continue"):
            return FlowStmt("continue")

        lhs = self.parse_designator()
        if self.match_op(":="):
            rhs = self.parse_expr()
            return AssignStmt(lhs, rhs, t.line)
        return CallStmt(lhs, t.line)

    def parse_expr(self) -> Any:
        left = self.parse_simple_expr()
        if self.cur().kind == "OP" and self.cur().val in ("=", "<>", "<", "<=", ">", ">="):
            op = self.cur().val
            self.pos += 1
            right = self.parse_simple_expr()
            return ("BIN", op, left, right)
        if self.match_kw("in"):
            right = self.parse_simple_expr()
            return ("BIN", "in", left, right)
        return left

    def parse_simple_expr(self) -> Any:
        left = self.parse_term()
        while (self.cur().kind == "OP" and self.cur().val in ("+", "-")) or (
            self.cur().kind == "IDENT" and self.cur().val.lower() in ("or", "xor")
        ):
            op = self.cur().val.lower()
            self.pos += 1
            right = self.parse_term()
            left = ("BIN", op, left, right)
        return left

    def parse_term(self) -> Any:
        left = self.parse_factor()
        while (self.cur().kind == "OP" and self.cur().val in ("*", "/")) or (
            self.cur().kind == "IDENT" and self.cur().val.lower() in ("div", "mod", "and", "shl", "shr")
        ):
            op = self.cur().val.lower()
            self.pos += 1
            right = self.parse_factor()
            left = ("BIN", op, left, right)
        return left

    def parse_factor(self) -> Any:
        t = self.cur()
        if t.kind == "OP" and t.val in ("+", "-"):
            self.pos += 1
            return ("UNARY", t.val, self.parse_factor())
        if self.match_kw("not"):
            return ("UNARY", "not", self.parse_factor())
        if self.match_op("("):
            e = self.parse_expr()
            self.expect_op(")")
            return e
        if self.match_op("["):
            items = []
            if not self.match_op("]"):
                while True:
                    items.append(self.parse_expr())
                    if self.match_op(","):
                        continue
                    self.expect_op("]")
                    break
            return ("SET_LIT", items)
        if t.kind == "NUM":
            self.pos += 1
            return ("NUM", float(t.val) if ("." in t.val or "e" in t.val.lower()) else int(t.val))
        if t.kind == "STR":
            self.pos += 1
            return ("STR", t.val)
        return self.parse_designator()

    def parse_designator(self) -> Any:
        t = self.cur()
        name = self.expect_ident()
        node: Any = ("VAR", name, t.line)
        while True:
            if self.match_op("."):
                attr = self.expect_ident()
                node = ("ATTR", node, attr)
            elif self.match_op("["):
                idxs = [self.parse_expr()]
                while self.match_op(","):
                    idxs.append(self.parse_expr())
                self.expect_op("]")
                node = ("INDEX", node, idxs)
            elif self.match_op("("):
                args = []
                if not self.match_op(")"):
                    while True:
                        args.append(self.parse_expr())
                        if self.match_op(","):
                            continue
                        self.expect_op(")")
                        break
                node = ("CALL", node, args, t.line)
            else:
                break
        return node


# --- Static Auditor ---

AD26_BUILTINS = {
    # Standard Pascal / DelphiScript RTL
    "true", "false", "nil", "result", "exit", "break", "continue",
    "inttostr", "floattostr", "strtoint", "strtofloat", "strtofloatdef",
    "uppercase", "lowercase", "sametext", "trim", "length", "pos", "copy",
    "format", "sqrt", "sqr", "abs", "round", "trunc", "sin", "cos", "tan",
    "arctan2", "min", "max", "inc", "dec", "ord", "chr", "assigned",
    "tlist", "tstringlist", "tinterfacelist", "tpolysegment", "tstring", "double", "integer",
    "boolean", "string", "variant", "pointer",
    # AD26 Globals & Helpers
    "pcbserver", "client", "workspace", "schserver",
    "mmstocoord", "coordtomms", "milstocoord", "coordtomils",
    "mkset", "showmessage", "showerror", "showwarning", "showconfirmation",
    "runprocess", "writeln",
    # AD26 Object Interfaces
    "ipcb_board", "ipcb_component", "ipcb_pad", "ipcb_track", "ipcb_via",
    "ipcb_arc", "ipcb_polygon", "ipcb_net", "ipcb_rule", "ipcb_objectclass",
    "ipcb_boarditerator", "ipcb_primitive", "ipcb_text", "ipcb_fill", "ipcb_region",
    # AD26 Constants & Enums
    "enoDimension".lower(), "ecreate_default",
    "etoplayer", "ebottomlayer", "emultilayer", "ekeepoutlayer", "etopoverlay",
    "ebottomoverlay", "etopsolder", "ebottomsolder", "emidlayer1",
    "emechanical1", "emechanical2", "emechanical3", "emechanical4", "emechanical5",
    "emechanical6", "emechanical7", "emechanical8", "emechanical9", "emechanical10",
    "emechanical11", "emechanical12", "emechanical13", "emechanical14", "emechanical15", "emechanical16",
    "etrackobject", "eviaobject", "epadobject", "ecomponentobject", "enetobject",
    "epolyobject", "earcobject", "efillobject", "eregionobject", "eruleobject",
    "eclassobject", "eboardoutlineobject",
    "erule_clearance", "erule_maxminwidth", "erule_routingviastyle",
    "erule_polygonconnectstyle", "erule_boardoutlineclearance",
    "erule_minimumsoldermasksliver", "erule_silktosoldermaskclearance",
    "erule_silktosilkclearance", "erule_holetoholeclearance", "erule_maxminholesize",
    "erule_componentclearance", "erule_shortcircuit", "erule_brokennets",
    "eclassmemberkind_net", "pcbclassfactorybyclassmember", "alllayers",
    "epolysolid", "epolyhatched", "epolyhatch90", "epolyhatch45",
    "epolyhatchhorizontal", "epolyhatchvertical",
    "epolygonpourover_samenet", "epolygonpourover_none", "epolygonpourover_all",
    "epolysegmentline", "epolysegmentarc",
    "ereliefconnect", "ereliefconnecttoplane", "edirectconnect", "enoconnect",
    "eautopos_manual",
    "epadmode_simple", "epadmode_localstack", "erectangular", "erounded",
    "eoctagonal", "eroundedrectangular",
    "enetscope_differentnetsonly", "enetscope_samenetonly", "enetscope_anynet", "enonetscope",
    "eprocessall", "eprocesscomponents", "eprocessfree",
    "etoptobottom", "c_broadcast", "pcbm_endmodify", "c_noeventdata",
}


def static_audit_delphiscript(src: str, ast: Dict[str, Any]) -> List[str]:
    """Return list of error strings (empty = pass)."""
    errors: List[str] = []

    # 1. No duplicated footprint generation from Create_AURORA_Footprints.pas
    for forbidden_fp in ("CreateAURORAFootprints", "CreatePCBLibComp", "GetCurrentPCBLibrary", "BeginFootprint"):
        if re.search(rf"\b{forbidden_fp}\b", src, re.I):
            errors.append(f"Duplicates footprint-library generation symbol: {forbidden_fp}")

    # 2. Banned / non-existent AD26 API checks (on comment-stripped code)
    src_nc = re.sub(r"\{[^}]*\}|\(\*.*?\*\)|//[^\n]*", "", src, flags=re.S)
    if re.search(r"\bBoard\.FindNet\b", src_nc, re.I):
        errors.append("Banned AD26 API used: Board.FindNet")
    if re.search(r"\bPCBClassFactory\s*\(", src_nc, re.I) or re.search(r"\beClass_Net\b", src_nc, re.I):
        errors.append("Banned AD26 26.12.2.9 API: use PCBClassFactoryByClassMember(eClassMemberKind_Net), not PCBClassFactory/eClass_Net")
    if re.search(r"\.HoleWidth\b", src_nc, re.I):
        errors.append("Banned AD26 26.12.2.9 API: use Rule.PreferedHoleWidth on eRule_RoutingViaStyle, not Rule.HoleWidth")
    if re.search(r"\.PolygonConnectStyle\b", src_nc, re.I):
        errors.append("Banned AD26 26.12.2.9 API: use Rule.ConnectStyle on eRule_PolygonConnectStyle, not Rule.PolygonConnectStyle")
    if re.search(r"\.(MinWidth|FavoredWidth|MaxWidth)\s*\(", src_nc, re.I):
        errors.append("Invalid AD26 syntax: .MinWidth/.FavoredWidth/.MaxWidth must use [layer] brackets, not (...)")
    if re.search(r"RunProcess\s*\(\s*'PCB:RepourAllPolygons'", src_nc, re.I):
        errors.append("Banned AD26 API used: RunProcess('PCB:RepourAllPolygons')")
    if re.search(r"BoardOutline\.Segments\s*\[[^\]]+\]\s*\.\s*(vx|vy|Kind)\s*:=", src_nc, re.I):
        errors.append("Banned AD26 mutation: bare BoardOutline.Segments[i].vx/vy/Kind := (must assign local TPolySegment record)")
    if re.search(r"\.PourOver\s*:=\s*(True|False)\b", src_nc, re.I) or re.search(r"\bePolygonPourOver_SameNet\s*:=", src_nc, re.I):
        errors.append("Banned AD26 PourOver usage: PourOver must use ePolygonPourOver_SameNet enum, not boolean")

    # 3. PreProcess / PostProcess & BoardIterator_Create / Destroy pairing
    if len(re.findall(r"\bPCBServer\.PreProcess\b", src_nc, re.I)) < 1:
        errors.append("Missing PCBServer.PreProcess")
    if len(re.findall(r"\bPCBServer\.PostProcess\b", src_nc, re.I)) < 1:
        errors.append("Missing PCBServer.PostProcess")
    it_create = len(re.findall(r"\bBoardIterator_Create\b", src_nc, re.I))
    it_destroy = len(re.findall(r"\bBoardIterator_Destroy\b", src_nc, re.I))
    if it_create == 0 or it_create != it_destroy:
        errors.append(f"BoardIterator_Create ({it_create}) / BoardIterator_Destroy ({it_destroy}) mismatch")

    # 4. Entry procedure check
    if "runauroraautolayoutandroute" not in ast["procs"]:
        errors.append("Missing required entry procedure: RunAURORAAutoLayoutAndRoute")

    # 5. Undefined identifier check across AST
    global_syms = set(AD26_BUILTINS)
    for cname, _ in ast["consts"]:
        global_syms.add(cname.lower())
    for vd in ast["vars"]:
        global_syms.add(vd.name.lower())
    for pname in ast["procs"]:
        global_syms.add(pname.lower())

    def check_expr(node: Any, local_syms: Set[str]) -> None:
        if not isinstance(node, tuple):
            return
        tag = node[0]
        if tag == "VAR":
            nm = node[1].lower()
            if nm not in local_syms and nm not in global_syms:
                errors.append(f"Undefined identifier '{node[1]}' at line {node[2]}")
        elif tag == "ATTR":
            check_expr(node[1], local_syms)
        elif tag == "INDEX":
            check_expr(node[1], local_syms)
            for idx in node[2]:
                check_expr(idx, local_syms)
        elif tag == "CALL":
            check_expr(node[1], local_syms)
            for a in node[2]:
                check_expr(a, local_syms)
        elif tag in ("BIN",):
            check_expr(node[2], local_syms)
            check_expr(node[3], local_syms)
        elif tag == "UNARY":
            check_expr(node[2], local_syms)
        elif tag in ("SET_LIT", "ARRAY_LIT"):
            for it in node[1]:
                check_expr(it, local_syms)

    def check_stmt(st: Stmt, local_syms: Set[str]) -> None:
        if isinstance(st, BlockStmt):
            for s in st.stmts:
                check_stmt(s, local_syms)
        elif isinstance(st, AssignStmt):
            check_expr(st.target, local_syms)
            check_expr(st.expr, local_syms)
        elif isinstance(st, CallStmt):
            check_expr(st.expr, local_syms)
        elif isinstance(st, IfStmt):
            check_expr(st.cond, local_syms)
            check_stmt(st.then_b, local_syms)
            if st.else_b:
                check_stmt(st.else_b, local_syms)
        elif isinstance(st, ForStmt):
            if st.var.lower() not in local_syms and st.var.lower() not in global_syms:
                errors.append(f"Undefined loop variable '{st.var}'")
            check_expr(st.start, local_syms)
            check_expr(st.stop, local_syms)
            check_stmt(st.body, local_syms)
        elif isinstance(st, WhileStmt):
            check_expr(st.cond, local_syms)
            check_stmt(st.body, local_syms)
        elif isinstance(st, RepeatStmt):
            for s in st.stmts:
                check_stmt(s, local_syms)
            check_expr(st.cond, local_syms)
        elif isinstance(st, CaseStmt):
            check_expr(st.expr, local_syms)
            for labels, arm_s in st.arms:
                for lb in labels:
                    check_expr(lb, local_syms)
                check_stmt(arm_s, local_syms)
            if st.else_b:
                check_stmt(st.else_b, local_syms)
        elif isinstance(st, TryStmt):
            for s in st.try_stmts:
                check_stmt(s, local_syms)
            for s in st.fin_stmts:
                check_stmt(s, local_syms)
        elif isinstance(st, WithStmt):
            check_expr(st.obj, local_syms)
            check_stmt(st.body, local_syms)

    for p in ast["procs"].values():
        lsyms = {pn for pn, _ in p.params}
        for cname, _ in p.consts:
            lsyms.add(cname.lower())
        for vd in p.vars:
            lsyms.add(vd.name.lower())
        check_stmt(p.body, lsyms)

    return errors


# --- AD26 Sandbox Mock Objects & Interpreter ---

COORD_PER_MM = 10000.0 / 0.0254  # 393700.7874015748


def mms_to_coord(mm: float) -> int:
    return int(round(mm * COORD_PER_MM))


def coord_to_mms(c: float) -> float:
    return float(c) / COORD_PER_MM


class MockPropObj:
    def __init__(self, kind: str, **kwargs: Any):
        self._kind = kind
        self.__dict__.update(kwargs)

    def __getattr__(self, name: str) -> Any:
        # Case-insensitive lookup fallback
        low = name.lower()
        for k, v in self.__dict__.items():
            if k.lower() == low:
                return v
        return None


class MockIndexedMap(dict):
    def __getitem__(self, key):
        return self.get(key, 0)


RULE_COMMON_ATTRS = {
    "name", "rulekind", "enabled", "priority", "scope1expression", "scope2expression",
    "netscope", "layer", "comment", "uniqueid", "_is_default", "_kind",
}

RULE_KIND_ATTRS: Dict[str, Set[str]] = {
    "erule_clearance": {"gap", "allowshortcircuit"},
    "erule_maxminwidth": {"minwidth", "favoredwidth", "maxwidth"},
    "erule_routingviastyle": {"minwidth", "maxwidth", "preferedwidth", "minholewidth", "maxholewidth", "preferedholewidth"},
    "erule_polygonconnectstyle": {"connectstyle", "reliefconductorwidth", "reliefairgap", "reliefentries", "powerplaneconnectstyle", "powerplanereliefexpansion", "powerplaneclearance"},
    "erule_boardoutlineclearance": {"gap"},
    "erule_minimumsoldermasksliver": {"minsoldermasksliver"},
    "erule_silktosoldermaskclearance": {"minsilkscreenclearance", "gap"},
    "erule_silktosilkclearance": {"silktosilkclearance"},
    "erule_holetoholeclearance": {"gap"},
    "erule_maxminholesize": {"minlimit", "maxlimit"},
    "erule_componentclearance": {"gap", "verticalgap"},
    "erule_shortcircuit": {"allowed"},
    "erule_brokennets": {"checkmode"},
}


class MockRule(MockPropObj):
    def __init__(self, name: str = "", rule_kind: str = ""):
        super().__init__(
            "Rule",
            Name=name,
            RuleKind=rule_kind,
            Enabled=True,
            Priority=10,
            Scope1Expression="All",
            Scope2Expression="All",
            NetScope="eNetScope_DifferentNetsOnly",
            Layer="eTopLayer",
            Gap=0,
            MinWidth=MockIndexedMap(),
            FavoredWidth=MockIndexedMap(),
            MaxWidth=MockIndexedMap(),
            MinLimit=0,
            MaxLimit=0,
            PreferedWidth=0,
            MinHoleWidth=0,
            MaxHoleWidth=0,
            PreferedHoleWidth=0,
            ConnectStyle="eReliefConnect",
            ReliefConductorWidth=0,
            ReliefAirGap=0,
            ReliefEntries=4,
            PowerPlaneConnectStyle="eReliefConnect",
            PowerPlaneReliefExpansion=0,
            PowerPlaneClearance=0,
            MinSolderMaskSliver=0,
            SilkToSilkClearance=0,
            Comment="",
            UniqueId="",
            _is_default=False,
        )

    def is_valid_attr(self, attr: str) -> bool:
        low = attr.lower()
        if low in RULE_COMMON_ATTRS:
            return True
        rk = str(self.RuleKind).lower()
        allowed = RULE_KIND_ATTRS.get(rk)
        if allowed is None:
            return False
        return low in allowed


class MockOutline:
    def __init__(self):
        self.PointCount = 4
        # Default template 1000..7000 mil x 1000..5000 mil
        self._segs = [
            {"Kind": "ePolySegmentLine", "vx": mms_to_coord(25.4), "vy": mms_to_coord(25.4)},
            {"Kind": "ePolySegmentLine", "vx": mms_to_coord(177.8), "vy": mms_to_coord(25.4)},
            {"Kind": "ePolySegmentLine", "vx": mms_to_coord(177.8), "vy": mms_to_coord(127.0)},
            {"Kind": "ePolySegmentLine", "vx": mms_to_coord(25.4), "vy": mms_to_coord(127.0)},
        ]

    def get_seg(self, i: int) -> Dict[str, Any]:
        while len(self._segs) <= i:
            self._segs.append({"Kind": "ePolySegmentLine", "vx": 0, "vy": 0})
        return dict(self._segs[i])

    def set_seg(self, i: int, val: Dict[str, Any]) -> None:
        while len(self._segs) <= i:
            self._segs.append({"Kind": "ePolySegmentLine", "vx": 0, "vy": 0})
        self._segs[i] = dict(val)


class MockPoly(MockPropObj):
    def __init__(self):
        super().__init__(
            "Poly",
            Name="",
            Layer="eTopLayer",
            Net=None,
            PolyHatchStyle="ePolySolid",
            PourOver="ePolygonPourOver_SameNet",
            RemoveDead=True,
            RemoveIslandsByArea=True,
            ArcApproximation=0,
            PointCount=0,
            _segs=[],
            _rebuilt=False,
        )

    def get_seg(self, i: int) -> Dict[str, Any]:
        while len(self._segs) <= i:
            self._segs.append({"Kind": "ePolySegmentLine", "vx": 0, "vy": 0})
        return dict(self._segs[i])

    def set_seg(self, i: int, val: Dict[str, Any]) -> None:
        while len(self._segs) <= i:
            self._segs.append({"Kind": "ePolySegmentLine", "vx": 0, "vy": 0})
        self._segs[i] = dict(val)


class MockBoard:
    def __init__(self, sch_comps: Dict[str, SchComponent], sch_nets: Dict[str, Set[Tuple[str, str]]]):
        self.XOrigin = 0
        self.YOrigin = 0
        self.BoardOutline = MockOutline()
        self.nets: Dict[str, MockPropObj] = {}
        self.components: Dict[str, MockPropObj] = {}
        self.tracks: List[MockPropObj] = []
        self.vias: List[MockPropObj] = []
        self.free_pads: List[MockPropObj] = []
        self.polys: List[MockPoly] = []
        self.rules: List[MockRule] = []
        self.classes: List[MockPropObj] = []
        self.preprocess_count = 0
        self.postprocess_count = 0
        self.messages: List[str] = []
        self.errors: List[str] = []

        for net_name in sch_nets:
            self.nets[net_name] = MockPropObj("Net", Name=net_name, I_ObjectAddress=id(net_name))

        for des, sc in sch_comps.items():
            name_obj = MockPropObj("Text", Text=des, Size=mms_to_coord(1.0), Width=mms_to_coord(0.15), XLocation=0, YLocation=0, Rotation=0.0)
            comp_obj = MockPropObj(
                "Component",
                Name=name_obj,
                Designator=des,
                Layer="eTopLayer",
                x=0,
                y=0,
                Rotation=0.0,
                NameOn=True,
                CommentOn=False,
                NameAutoposition="eAutoPos_TopLeft",
                I_ObjectAddress=len(self.components) + 1000,
                _placed=False,
            )
            self.components[des] = comp_obj

        # Pre-populate default AD26 rules from AURORA_Carrier.PcbDoc ECO state
        for rname, rkind in [
            ("Clearance", "eRule_Clearance"),
            ("Width", "eRule_MaxMinWidth"),
            ("RoutingVias", "eRule_RoutingViaStyle"),
            ("PolygonConnect", "eRule_PolygonConnectStyle"),
            ("HoleSize", "eRule_MaxMinHoleSize"),
            ("SilkToSolderMaskClearance", "eRule_SilkToSolderMaskClearance"),
            ("SilkToSilkClearance", "eRule_SilkToSilkClearance"),
            ("MinimumSolderMaskSliver", "eRule_MinimumSolderMaskSliver"),
            ("HoleToHoleClearance", "eRule_HoleToHoleClearance"),
            ("BoardOutlineClearance", "eRule_BoardOutlineClearance"),
        ]:
            r = MockRule(name=rname, rule_kind=rkind)
            r._is_default = True
            self.rules.append(r)

    def get_component(self, des: str) -> Optional[MockPropObj]:
        return self.components.get(des)

    def add_object(self, obj: Any) -> None:
        if isinstance(obj, MockPoly):
            self.polys.append(obj)
        elif isinstance(obj, MockRule):
            self.rules.append(obj)
        elif isinstance(obj, MockPropObj):
            if obj._kind == "Track":
                self.tracks.append(obj)
            elif obj._kind == "Via":
                self.vias.append(obj)
            elif obj._kind == "Pad":
                self.free_pads.append(obj)
            elif obj._kind == "ObjectClass":
                self.classes.append(obj)

    def remove_object(self, obj: Any) -> None:
        for lst in (self.tracks, self.vias, self.free_pads, self.polys, self.rules, self.classes):
            if obj in lst:
                lst.remove(obj)


class _ExitSignal(Exception):
    pass

class _BreakSignal(Exception):
    pass

class _ContinueSignal(Exception):
    pass


class DelphiInterpreter:
    def __init__(self, ast: Dict[str, Any], board: MockBoard):
        self.ast = ast
        self.board = board
        self.globals: Dict[str, Any] = {}
        self.const_names: Set[str] = set()
        self.procs: Dict[str, ProcDecl] = ast["procs"]

        # Seed AD26 enum/builtin values
        for b in AD26_BUILTINS:
            self.globals[b] = b
        self.globals["true"] = True
        self.globals["false"] = False
        self.globals["nil"] = None
        self.globals["pcbserver"] = MockPropObj("PCBServer")
        self.globals["client"] = MockPropObj("Client", CurrentView=MockPropObj("View"))

        for cname, cexpr in ast["consts"]:
            val = self.eval_expr(cexpr, [self.globals])
            self.globals[cname.lower()] = val
            self.const_names.add(cname.lower())
        for vd in ast["vars"]:
            val = self.eval_expr(vd.init, [self.globals]) if vd.init is not None else ([] if vd.is_array else 0)
            self.globals[vd.name.lower()] = val

    def _lookup(self, name: str, scopes: List[Dict[str, Any]]) -> Any:
        low = name.lower()
        for sc in reversed(scopes):
            if low in sc:
                return sc[low]
        return low

    def _assign_var(self, name: str, val: Any, scopes: List[Dict[str, Any]]) -> None:
        low = name.lower()
        for sc in reversed(scopes):
            if low in sc:
                sc[low] = val
                return
        scopes[-1][low] = val

    def run_entry(self, proc_name: str = "runauroraautolayoutandroute") -> None:
        p = self.procs[proc_name.lower()]
        self.call_proc(p, [], [self.globals])

    def call_proc(self, p: ProcDecl, arg_vals: List[Any], caller_scopes: List[Dict[str, Any]]) -> Any:
        local: Dict[str, Any] = {}
        if p.is_func:
            local["result"] = None
        for idx, (pname, _) in enumerate(p.params):
            local[pname] = arg_vals[idx] if idx < len(arg_vals) else None
        for cname, cexpr in p.consts:
            local[cname.lower()] = self.eval_expr(cexpr, [self.globals, local])
        for vd in p.vars:
            if vd.init is not None:
                local[vd.name.lower()] = self.eval_expr(vd.init, [self.globals, local])
            elif vd.vtype.lower() == "tpolysegment":
                local[vd.name.lower()] = {"Kind": "ePolySegmentLine", "vx": 0, "vy": 0}
            elif vd.is_array:
                local[vd.name.lower()] = {}
            else:
                local[vd.name.lower()] = 0
        scopes = [self.globals, local]
        try:
            self.exec_stmt(p.body, scopes)
        except _ExitSignal:
            pass
        return local.get("result")

    def exec_stmt(self, st: Stmt, scopes: List[Dict[str, Any]]) -> None:
        if isinstance(st, BlockStmt):
            for s in st.stmts:
                self.exec_stmt(s, scopes)
        elif isinstance(st, FlowStmt):
            if st.kind == "exit":
                raise _ExitSignal()
            if st.kind == "break":
                raise _BreakSignal()
            if st.kind == "continue":
                raise _ContinueSignal()
        elif isinstance(st, AssignStmt):
            val = self.eval_expr(st.expr, scopes)
            self._assign_target(st.target, val, scopes)
        elif isinstance(st, CallStmt):
            self.eval_expr(st.expr, scopes)
        elif isinstance(st, IfStmt):
            if self.eval_expr(st.cond, scopes):
                self.exec_stmt(st.then_b, scopes)
            elif st.else_b:
                self.exec_stmt(st.else_b, scopes)
        elif isinstance(st, ForStmt):
            s_val = int(self.eval_expr(st.start, scopes))
            e_val = int(self.eval_expr(st.stop, scopes))
            step = -1 if st.downto else 1
            rng = range(s_val, e_val + step, step)
            for v in rng:
                self._assign_var(st.var, v, scopes)
                try:
                    self.exec_stmt(st.body, scopes)
                except _ContinueSignal:
                    continue
                except _BreakSignal:
                    break
        elif isinstance(st, WhileStmt):
            guard = 0
            while self.eval_expr(st.cond, scopes):
                guard += 1
                if guard > 50000:
                    raise RuntimeError("While loop iteration limit exceeded")
                try:
                    self.exec_stmt(st.body, scopes)
                except _ContinueSignal:
                    continue
                except _BreakSignal:
                    break
        elif isinstance(st, RepeatStmt):
            guard = 0
            while True:
                guard += 1
                if guard > 50000:
                    raise RuntimeError("Repeat loop iteration limit exceeded")
                try:
                    for s in st.stmts:
                        self.exec_stmt(s, scopes)
                except _ContinueSignal:
                    pass
                except _BreakSignal:
                    break
                if self.eval_expr(st.cond, scopes):
                    break
        elif isinstance(st, CaseStmt):
            val = self.eval_expr(st.expr, scopes)
            matched = False
            for labels, arm_s in st.arms:
                if any(self.eval_expr(lb, scopes) == val for lb in labels):
                    self.exec_stmt(arm_s, scopes)
                    matched = True
                    break
            if not matched and st.else_b:
                self.exec_stmt(st.else_b, scopes)
        elif isinstance(st, TryStmt):
            try:
                for s in st.try_stmts:
                    self.exec_stmt(s, scopes)
            finally:
                if st.kind == "finally":
                    for s in st.fin_stmts:
                        self.exec_stmt(s, scopes)
        elif isinstance(st, WithStmt):
            obj = self.eval_expr(st.obj, scopes)
            with_scope = obj.__dict__ if hasattr(obj, "__dict__") else (obj if isinstance(obj, dict) else {})
            self.exec_stmt(st.body, scopes + [with_scope])

    def _assign_target(self, target: Any, val: Any, scopes: List[Dict[str, Any]]) -> None:
        tag = target[0]
        if tag == "VAR":
            self._assign_var(target[1], val, scopes)
        elif tag == "ATTR":
            obj = self.eval_expr(target[1], scopes)
            attr = target[2]
            if obj is self.board:
                if attr.lower() == "xorigin":
                    self.board.XOrigin = val
                elif attr.lower() == "yorigin":
                    self.board.YOrigin = val
                return
            if isinstance(obj, MockRule):
                if not obj.is_valid_attr(attr):
                    self.board.errors.append(
                        f"Invalid AD26 26.12.2.9 RTTI write '{attr}' on rule '{obj.Name}' (RuleKind={obj.RuleKind})"
                    )
                    return
            if isinstance(obj, MockPropObj):
                # Match case-insensitive existing attr if present
                low = attr.lower()
                for k in list(obj.__dict__.keys()):
                    if k.lower() == low:
                        attr = k
                        break
                setattr(obj, attr, val)
                if obj._kind == "Component" and attr.lower() in ("x", "y", "rotation"):
                    obj._placed = True
            elif isinstance(obj, dict):
                obj[attr] = val
        elif tag == "INDEX":
            obj = self.eval_expr(target[1], scopes)
            idxs = [self.eval_expr(x, scopes) for x in target[2]]
            if isinstance(target[1], tuple) and target[1][0] == "ATTR":
                parent = self.eval_expr(target[1][1], scopes)
                aname = target[1][2].lower()
                if aname == "segments" and isinstance(parent, (MockOutline, MockPoly)):
                    parent.set_seg(int(idxs[0]), val)
                    return
            if isinstance(obj, dict):
                key = idxs[0] if len(idxs) == 1 else tuple(idxs)
                obj[key] = val
            elif isinstance(obj, list):
                obj[int(idxs[0])] = val

    def eval_expr(self, node: Any, scopes: List[Dict[str, Any]]) -> Any:
        if node is None or not isinstance(node, tuple):
            return node
        tag = node[0]
        if tag == "NUM":
            return node[1]
        if tag == "STR":
            return node[1]
        if tag == "VAR":
            return self._lookup(node[1], scopes)
        if tag == "SET_LIT":
            return {self.eval_expr(x, scopes) for x in node[1]}
        if tag == "ARRAY_LIT":
            return [self.eval_expr(x, scopes) for x in node[1]]
        if tag == "UNARY":
            op, v = node[1], self.eval_expr(node[2], scopes)
            if op == "-":
                return -v
            if op == "+":
                return +v
            if op == "not":
                return not v
        if tag == "BIN":
            op = node[1]
            if op == "and":
                l = self.eval_expr(node[2], scopes)
                if isinstance(l, bool) and not l:
                    return False
                r = self.eval_expr(node[3], scopes)
                if isinstance(l, int) and isinstance(r, int) and not isinstance(l, bool) and not isinstance(r, bool):
                    return l & r
                return bool(l) and bool(r)
            if op == "or":
                l = self.eval_expr(node[2], scopes)
                if isinstance(l, bool) and l:
                    return True
                r = self.eval_expr(node[3], scopes)
                if isinstance(l, int) and isinstance(r, int) and not isinstance(l, bool) and not isinstance(r, bool):
                    return l | r
                return bool(l) or bool(r)
            l = self.eval_expr(node[2], scopes)
            r = self.eval_expr(node[3], scopes)
            if op == "+":
                return str(l) + str(r) if isinstance(l, str) or isinstance(r, str) else l + r
            if op == "-":
                return l - r
            if op == "*":
                return l * r
            if op == "/":
                return l / r
            if op == "div":
                return int(l) // int(r)
            if op == "mod":
                return int(l) % int(r)
            if op == "xor":
                return bool(l) ^ bool(r)
            if op == "=":
                if isinstance(l, str) and isinstance(r, str):
                    return l.lower() == r.lower() if (l.startswith("e") and r.startswith("e")) else l == r
                return l == r
            if op == "<>":
                if isinstance(l, str) and isinstance(r, str):
                    return l.lower() != r.lower() if (l.startswith("e") and r.startswith("e")) else l != r
                return l != r
            if op == "<":
                return l < r
            if op == "<=":
                return l <= r
            if op == ">":
                return l > r
            if op == ">=":
                return l >= r
            if op == "in":
                return l in r
        if tag == "ATTR":
            obj = self.eval_expr(node[1], scopes)
            attr = node[2]
            low = attr.lower()
            if obj in ("tlist", "tstringlist", "tinterfacelist") and low == "create":
                return MockPropObj("TList", _items=[])
            if isinstance(obj, MockPropObj) and obj._kind == "PCBServer":
                if low == "getcurrentpcbboard":
                    return self.board
                if low == "preprocess":
                    self.board.preprocess_count += 1
                    return None
                if low == "postprocess":
                    self.board.postprocess_count += 1
                    return None
            if obj is self.board:
                if low == "xorigin":
                    return self.board.XOrigin
                if low == "yorigin":
                    return self.board.YOrigin
                if low == "boardoutline":
                    return self.board.BoardOutline
                if low == "viewmanager_fullupdate" or low == "updateboardoutline":
                    return None
                if low == "boarditerator_create":
                    return self._make_iterator()
            if isinstance(obj, MockOutline):
                if low == "pointcount":
                    return obj.PointCount
                if low in ("invalidate", "rebuild", "validate"):
                    return None
            if isinstance(obj, MockPoly):
                if low == "rebuild":
                    obj._rebuilt = True
                    return None
            if isinstance(obj, MockRule):
                if not obj.is_valid_attr(attr):
                    self.board.errors.append(
                        f"Invalid AD26 26.12.2.9 RTTI read '{attr}' on rule '{obj.Name}' (RuleKind={obj.RuleKind})"
                    )
                    return None
            if isinstance(obj, MockPropObj):
                if obj._kind == "Iterator":
                    if low == "firstpcbobject":
                        return obj._first()
                    if low == "nextpcbobject":
                        return obj._next()
                if obj._kind == "TList":
                    if low == "count":
                        return len(obj._items)
                    if low == "clear":
                        obj._items.clear()
                        return None
                    if low == "free":
                        return None
                return getattr(obj, attr)
            if isinstance(obj, dict):
                return obj.get(attr, obj.get(low))
            return None
        if tag == "INDEX":
            if isinstance(node[1], tuple) and node[1][0] == "ATTR":
                parent = self.eval_expr(node[1][1], scopes)
                aname = node[1][2].lower()
                idxs = [self.eval_expr(x, scopes) for x in node[2]]
                if aname == "segments" and isinstance(parent, (MockOutline, MockPoly)):
                    return parent.get_seg(int(idxs[0]))
            obj = self.eval_expr(node[1], scopes)
            idxs = [self.eval_expr(x, scopes) for x in node[2]]
            if isinstance(obj, MockPropObj) and obj._kind == "TList":
                return obj._items[int(idxs[0])]
            if isinstance(obj, MockIndexedMap):
                return obj[idxs[0]]
            if isinstance(obj, (dict, list)):
                key = idxs[0] if len(idxs) == 1 else tuple(idxs)
                return obj[key]
            return None
        if tag == "CALL":
            fn_node = node[1]
            raw_args = node[2]
            if isinstance(fn_node, tuple) and fn_node[0] == "VAR":
                fname = fn_node[1].lower()
                if fname in self.procs:
                    p = self.procs[fname]
                    arg_vals = [self.eval_expr(a, scopes) for a in raw_args]
                    res = self.call_proc(p, arg_vals, scopes)
                    # Copy back var params
                    for idx, (_, is_var) in enumerate(p.params):
                        if is_var and idx < len(raw_args) and isinstance(raw_args[idx], tuple) and raw_args[idx][0] == "VAR":
                            pass  # var ref mutation for primitives rarely needed here
                    return res
                return self._call_builtin(fname, raw_args, scopes)
            if isinstance(fn_node, tuple) and fn_node[0] == "ATTR":
                obj = self.eval_expr(fn_node[1], scopes)
                mname = fn_node[2].lower()
                args = [self.eval_expr(a, scopes) for a in raw_args]
                return self._call_method(obj, mname, args)
        return None

    def _make_iterator(self) -> MockPropObj:
        it = MockPropObj("Iterator", _objs=set(), _layers=None, _list=[], _idx=0)

        def add_filter_obj(s):
            if isinstance(s, set):
                it._objs.update(x.lower() if isinstance(x, str) else x for x in s)
            else:
                it._objs.add(s.lower() if isinstance(s, str) else s)

        def add_filter_layer(s):
            it._layers = s

        def first():
            pool: List[Any] = []
            want = it._objs
            non_layer = {"enetobject", "eruleobject", "eclassobject"}
            if want & non_layer:
                if str(it._layers).lower() != "alllayers":
                    self.board.errors.append(
                        f"BoardIterator for non-layer object(s) {sorted(want & non_layer)} must call AddFilter_LayerSet(AllLayers), got {it._layers!r}"
                    )
            if not want or "enetobject" in want:
                pool.extend(self.board.nets.values())
            if not want or "ecomponentobject" in want:
                pool.extend(self.board.components.values())
            if not want or "etrackobject" in want:
                pool.extend(self.board.tracks)
            if not want or "eviaobject" in want:
                pool.extend(self.board.vias)
            if not want or "epadobject" in want:
                pool.extend(self.board.free_pads)
            if not want or "epolyobject" in want:
                pool.extend(self.board.polys)
            if not want or "eruleobject" in want:
                pool.extend(self.board.rules)
            if not want or "eclassobject" in want:
                pool.extend(self.board.classes)
            it._list = pool
            it._idx = 0
            return pool[0] if pool else None

        def nxt():
            it._idx += 1
            return it._list[it._idx] if it._idx < len(it._list) else None

        it.AddFilter_ObjectSet = add_filter_obj
        it.AddFilter_LayerSet = add_filter_layer
        it.AddFilter_Method = lambda m: None
        it._first = first
        it._next = nxt
        return it

    def _call_builtin(self, fname: str, raw_args: List[Any], scopes: List[Dict[str, Any]]) -> Any:
        if fname == "inc":
            v = self.eval_expr(raw_args[0], scopes)
            delta = self.eval_expr(raw_args[1], scopes) if len(raw_args) > 1 else 1
            self._assign_target(raw_args[0], v + delta, scopes)
            return None
        if fname == "dec":
            v = self.eval_expr(raw_args[0], scopes)
            delta = self.eval_expr(raw_args[1], scopes) if len(raw_args) > 1 else 1
            self._assign_target(raw_args[0], v - delta, scopes)
            return None
        args = [self.eval_expr(a, scopes) for a in raw_args]
        if fname == "mmstocoord":
            return mms_to_coord(float(args[0]))
        if fname == "coordtomms":
            return coord_to_mms(float(args[0]))
        if fname == "milstocoord":
            return mms_to_coord(float(args[0]) * 0.0254)
        if fname == "coordtomils":
            return coord_to_mms(float(args[0])) / 0.0254
        if fname == "mkset":
            return set(args)
        if fname == "inttostr":
            return str(int(args[0]))
        if fname == "floattostr":
            return str(float(args[0]))
        if fname == "strtoint":
            return int(args[0])
        if fname == "strtofloat":
            return float(args[0])
        if fname == "uppercase":
            return str(args[0]).upper()
        if fname == "lowercase":
            return str(args[0]).lower()
        if fname == "sametext":
            return str(args[0]).lower() == str(args[1]).lower()
        if fname == "trim":
            return str(args[0]).strip()
        if fname == "length":
            return len(args[0])
        if fname == "sqrt":
            return math.sqrt(float(args[0]))
        if fname == "sqr":
            return float(args[0]) ** 2
        if fname == "abs":
            return abs(args[0])
        if fname == "round":
            return round(args[0])
        if fname == "trunc":
            return int(args[0])
        if fname == "sin":
            return math.sin(float(args[0]))
        if fname == "cos":
            return math.cos(float(args[0]))
        if fname == "min":
            return min(args[0], args[1])
        if fname == "max":
            return max(args[0], args[1])
        if fname == "showmessage":
            self.board.messages.append(str(args[0]))
            return None
        if fname == "showerror":
            self.board.errors.append(str(args[0]))
            return None
        if fname in ("showwarning", "writeln", "runprocess"):
            return None
        return None

    def _call_method(self, obj: Any, mname: str, args: List[Any]) -> Any:
        if obj in ("tlist", "tstringlist", "tinterfacelist") and mname == "create":
            return MockPropObj("TList", _items=[])
        if isinstance(obj, MockPropObj) and obj._kind == "TList":
            if mname == "add":
                obj._items.append(args[0])
                return len(obj._items) - 1
            if mname == "indexof":
                return obj._items.index(args[0]) if args[0] in obj._items else -1
            if mname in ("clear",):
                obj._items.clear()
                return None
            if mname in ("free",):
                return None
        if isinstance(obj, MockPropObj) and obj._kind == "PCBServer":
            if mname == "getcurrentpcbboard":
                return self.board
            if mname in ("preprocess",):
                self.board.preprocess_count += 1
                return None
            if mname in ("postprocess",):
                self.board.postprocess_count += 1
                return None
            if mname in ("sendmessagetorobots",):
                return None
            if mname == "pcbobjectfactory":
                otype = str(args[0]).lower()
                if otype == "etrackobject":
                    return MockPropObj("Track", X1=0, Y1=0, X2=0, Y2=0, Width=0, Layer="eTopLayer", Net=None, InComponent=False)
                if otype == "eviaobject":
                    return MockPropObj("Via", X=0, Y=0, Size=0, HoleSize=0, LowLayer="eTopLayer", HighLayer="eBottomLayer", Net=None)
                if otype == "epadobject":
                    return MockPropObj(
                        "Pad", Name="", X=0, Y=0, Mode="ePadMode_Simple", TopShape="eRounded",
                        TopXSize=0, TopYSize=0, HoleSize=0, Plated=True, Layer="eMultiLayer", Net=None, InComponent=False
                    )
                if otype == "epolyobject":
                    return MockPoly()
                return MockPropObj(otype)
            if mname == "pcbrulefactory":
                return MockRule(rule_kind=str(args[0]))
            if mname == "pcbclassfactory":
                self.board.errors.append("Banned AD26 26.12.2.9 API: PCBClassFactory (use PCBClassFactoryByClassMember)")
                return MockPropObj("ObjectClass", MemberKind=args[0], Name="", _members=[])
            if mname == "pcbclassfactorybyclassmember":
                if str(args[0]).lower() != "eclassmemberkind_net":
                    self.board.errors.append(f"PCBClassFactoryByClassMember expected eClassMemberKind_Net, got {args[0]!r}")
                return MockPropObj("ObjectClass", MemberKind=args[0], Name="", _members=[])
            if mname == "destroypcbobject":
                self.board.remove_object(args[0])
                return None
        if isinstance(obj, MockPropObj) and obj._kind == "ObjectClass":
            if mname == "addmemberbyname":
                obj._members.append(args[0])
                return None
        if obj is self.board:
            if mname == "getpcbcomponentbyrefdes":
                return self.board.get_component(str(args[0]))
            if mname == "addpcbobject":
                self.board.add_object(args[0])
                return None
            if mname == "removepcbobject":
                self.board.remove_object(args[0])
                return None
            if mname == "boarditerator_create":
                return self._make_iterator()
            if mname in ("boarditerator_destroy", "updateboardoutline", "viewmanager_fullupdate"):
                return None
        if isinstance(obj, MockPropObj) and obj._kind in ("Component", "Text"):
            if mname == "movetoxy":
                obj.x, obj.y = args[0], args[1]
                obj._placed = True
                return None
            if mname in ("beginmodify", "endmodify"):
                return None
        if isinstance(obj, MockPropObj) and obj._kind == "Iterator":
            if mname == "addfilter_objectset":
                obj.AddFilter_ObjectSet(args[0])
            elif mname == "addfilter_layerset":
                obj.AddFilter_LayerSet(args[0])
            elif mname == "firstpcbobject":
                return obj._first()
            elif mname == "nextpcbobject":
                return obj._next()
        if isinstance(obj, MockPoly) and mname == "rebuild":
            obj._rebuilt = True
        return None


# ==============================================================================
# 5. Verification Checks (1 .. 5)
# ==============================================================================

@dataclass
class PadInstance:
    comp_des: str
    pad_name: str
    net: Optional[str]
    cx: float
    cy: float
    w: float
    h: float
    hole: float
    layer: str  # "TopLayer" or "MultiLayer"
    shape: str  # "rect" or "round"
    poly: List[Point]


@dataclass
class TrackInstance:
    x1: float
    y1: float
    x2: float
    y2: float
    width: float
    layer: str  # "TopLayer" or "BottomLayer" or overlay/keepout
    net: str


@dataclass
class ViaInstance:
    x: float
    y: float
    size: float
    hole: float
    net: str


def _norm_layer(layer: Any) -> str:
    s = str(layer).lower()
    if "top" in s and "overlay" not in s and "solder" not in s:
        return "TopLayer"
    if "bottom" in s and "overlay" not in s and "solder" not in s:
        return "BottomLayer"
    if "multi" in s:
        return "MultiLayer"
    if "keepout" in s:
        return "KeepOutLayer"
    if "mech" in s:
        return "Mechanical"
    return str(layer)


def _pad_to_pad_dist(a: PadInstance, b: PadInstance) -> float:
    if a.shape == "round" and b.shape == "round":
        return max(0.0, math.hypot(a.cx - b.cx, a.cy - b.cy) - (a.w + b.w) / 2.0)
    if a.shape == "round":
        return max(0.0, dist_pt_to_convex_poly((a.cx, a.cy), b.poly) - a.w / 2.0)
    if b.shape == "round":
        return max(0.0, dist_pt_to_convex_poly((b.cx, b.cy), a.poly) - b.w / 2.0)
    return dist_poly_to_poly(a.poly, b.poly)


def _track_to_pad_dist(tr: TrackInstance, pad: PadInstance) -> float:
    if pad.shape == "round":
        d = _dist_pt_to_seg(pad.cx, pad.cy, tr.x1, tr.y1, tr.x2, tr.y2) - (tr.width / 2.0 + pad.w / 2.0)
    else:
        d = dist_seg_to_convex_poly((tr.x1, tr.y1), (tr.x2, tr.y2), pad.poly) - tr.width / 2.0
    return max(0.0, d)


def _via_to_pad_dist(via: ViaInstance, pad: PadInstance) -> float:
    if pad.shape == "round":
        d = math.hypot(via.x - pad.cx, via.y - pad.cy) - (via.size + pad.w) / 2.0
    else:
        d = dist_pt_to_convex_poly((via.x, via.y), pad.poly) - via.size / 2.0
    return max(0.0, d)


def _track_to_track_dist(t1: TrackInstance, t2: TrackInstance) -> float:
    d = dist_seg_to_seg((t1.x1, t1.y1), (t1.x2, t1.y2), (t2.x1, t2.y1), (t2.x2, t2.y2))
    return max(0.0, d - (t1.width + t2.width) / 2.0)


def _track_to_via_dist(tr: TrackInstance, via: ViaInstance) -> float:
    d = _dist_pt_to_seg(via.x, via.y, tr.x1, tr.y1, tr.x2, tr.y2)
    return max(0.0, d - (tr.width + via.size) / 2.0)


def _via_to_via_dist(v1: ViaInstance, v2: ViaInstance) -> float:
    return max(0.0, math.hypot(v1.x - v2.x, v1.y - v2.y) - (v1.size + v2.size) / 2.0)


def check_prjscr_and_script(
    pcb_dir: Path, sch_comps: Dict[str, SchComponent], sch_nets: Dict[str, Set[Tuple[str, str]]]
) -> Tuple[List[str], Dict[str, Any], MockBoard]:
    errors: List[str] = []
    prjscr_path = pcb_dir / "AutoLayoutRoute_AURORA.PrjScr"
    pas_path = pcb_dir / "AutoLayoutRoute_AURORA.pas"

    if not prjscr_path.exists():
        errors.append(f"Missing {prjscr_path}")
    else:
        cp = configparser.ConfigParser()
        cp.read(prjscr_path, encoding="utf-8-sig")
        if cp.get("Design", "Version", fallback="") != "1.0":
            errors.append("PrjScr [Design] Version must be 1.0")
        doc1 = cp.get("Document1", "DocumentPath", fallback="")
        if doc1 != "AutoLayoutRoute_AURORA.pas":
            errors.append(f"PrjScr Document1 DocumentPath expected AutoLayoutRoute_AURORA.pas, got {doc1!r}")
        for sec in cp.sections():
            if "create_aurora_footprints" in cp.get(sec, "DocumentPath", fallback="").lower():
                errors.append("PrjScr must not duplicate/reference Create_AURORA_Footprints.pas")

    fp_prjscr = pcb_dir / "Create_AURORA_Footprints.PrjScr"
    if not fp_prjscr.exists():
        errors.append(f"Missing {fp_prjscr}")
    else:
        cp2 = configparser.ConfigParser()
        cp2.read(fp_prjscr, encoding="utf-8-sig")
        if cp2.get("Document1", "DocumentPath", fallback="") != "Create_AURORA_Footprints.pas":
            errors.append("Create_AURORA_Footprints.PrjScr Document1 must reference Create_AURORA_Footprints.pas")

    if not pas_path.exists():
        errors.append(f"Missing {pas_path}")
        return errors, {}, MockBoard(sch_comps, sch_nets)

    src = pas_path.read_text(encoding="utf-8", errors="replace")
    tokens = tokenize_pascal(src)
    ast = PascalParser(tokens).parse_program()
    errors.extend(static_audit_delphiscript(src, ast))

    # Execute in sandbox (and re-run once to verify idempotency!)
    board1 = MockBoard(sch_comps, sch_nets)
    interp1 = DelphiInterpreter(ast, board1)
    interp1.run_entry()
    if board1.errors:
        errors.extend([f"Runtime ShowError: {e}" for e in board1.errors])
    if board1.preprocess_count == 0 or board1.preprocess_count != board1.postprocess_count:
        errors.append(f"Unbalanced runtime PreProcess ({board1.preprocess_count}) / PostProcess ({board1.postprocess_count})")

    # Idempotency second run on same board
    interp2 = DelphiInterpreter(ast, board1)
    t_cnt1, v_cnt1, fp_cnt1, p_cnt1, r_cnt1 = len(board1.tracks), len(board1.vias), len(board1.free_pads), len(board1.polys), len(board1.rules)
    interp2.run_entry()
    t_cnt2, v_cnt2, fp_cnt2, p_cnt2, r_cnt2 = len(board1.tracks), len(board1.vias), len(board1.free_pads), len(board1.polys), len(board1.rules)
    if (t_cnt1, v_cnt1, fp_cnt1, p_cnt1, r_cnt1) != (t_cnt2, v_cnt2, fp_cnt2, p_cnt2, r_cnt2):
        errors.append(
            f"Script not idempotent on re-run: run1=(tracks={t_cnt1}, vias={v_cnt1}, free_pads={fp_cnt1}, polys={p_cnt1}, rules={r_cnt1}) "
            f"vs run2=(tracks={t_cnt2}, vias={v_cnt2}, free_pads={fp_cnt2}, polys={p_cnt2}, rules={r_cnt2})"
        )

    return errors, ast, board1


def extract_board_geometry(
    board: MockBoard,
    sch_comps: Dict[str, SchComponent],
    sch_nets: Dict[str, Set[Tuple[str, str]]],
    fp_defs: Dict[str, FootprintDef],
) -> Tuple[Tuple[float, float, float, float], Dict[str, PadInstance], List[PadInstance], List[TrackInstance], List[ViaInstance], List[Dict[str, Any]]]:
    # Board outline bounding box
    ox = coord_to_mms(board.XOrigin)
    oy = coord_to_mms(board.YOrigin)
    pts = [
        (coord_to_mms(board.BoardOutline.get_seg(i)["vx"]) - ox, coord_to_mms(board.BoardOutline.get_seg(i)["vy"]) - oy)
        for i in range(int(board.BoardOutline.PointCount))
    ]
    b_xmin = min(p[0] for p in pts)
    b_ymin = min(p[1] for p in pts)
    b_xmax = max(p[0] for p in pts)
    b_ymax = max(p[1] for p in pts)

    # Pin-to-net lookup
    pin_net: Dict[Tuple[str, str], str] = {}
    for net_name, pins in sch_nets.items():
        for des, pdes in pins:
            pin_net[(des, pdes)] = net_name

    # Pad instances
    pads: List[PadInstance] = []
    for des, sc in sch_comps.items():
        mc = board.components[des]
        cx = coord_to_mms(mc.x) - ox
        cy = coord_to_mms(mc.y) - oy
        rot = float(mc.Rotation)
        fp = fp_defs[sc.footprint]
        for pdef in fp.pads:
            px, py = transform_pt(pdef.x, pdef.y, cx, cy, rot)
            poly = rect_to_poly(
                pdef.x - pdef.w / 2.0, pdef.y - pdef.h / 2.0,
                pdef.x + pdef.w / 2.0, pdef.y + pdef.h / 2.0,
                cx, cy, rot,
            )
            pads.append(
                PadInstance(
                    comp_des=des,
                    pad_name=pdef.name,
                    net=pin_net.get((des, pdef.name)),
                    cx=px,
                    cy=py,
                    w=pdef.w,
                    h=pdef.h,
                    hole=pdef.hole,
                    layer=pdef.layer,
                    shape=pdef.shape,
                    poly=poly,
                )
            )

    tracks: List[TrackInstance] = []
    for tr in board.tracks:
        layer = _norm_layer(tr.Layer)
        if layer not in ("TopLayer", "BottomLayer"):
            continue
        net_name = tr.Net.Name if tr.Net is not None else ""
        tracks.append(
            TrackInstance(
                x1=coord_to_mms(tr.X1) - ox,
                y1=coord_to_mms(tr.Y1) - oy,
                x2=coord_to_mms(tr.X2) - ox,
                y2=coord_to_mms(tr.Y2) - oy,
                width=coord_to_mms(tr.Width),
                layer=layer,
                net=net_name,
            )
        )

    vias: List[ViaInstance] = []
    for v in board.vias:
        net_name = v.Net.Name if v.Net is not None else ""
        vias.append(
            ViaInstance(
                x=coord_to_mms(v.X) - ox,
                y=coord_to_mms(v.Y) - oy,
                size=coord_to_mms(v.Size),
                hole=coord_to_mms(v.HoleSize),
                net=net_name,
            )
        )

    polys: List[Dict[str, Any]] = []
    for p in board.polys:
        p_pts = [
            (coord_to_mms(p.get_seg(i)["vx"]) - ox, coord_to_mms(p.get_seg(i)["vy"]) - oy)
            for i in range(int(p.PointCount))
        ]
        polys.append(
            {
                "name": p.Name,
                "layer": _norm_layer(p.Layer),
                "net": p.Net.Name if p.Net is not None else "",
                "hatch": str(p.PolyHatchStyle),
                "pour_over": str(p.PourOver),
                "rebuilt": bool(p._rebuilt),
                "pts": p_pts,
            }
        )

    return (b_xmin, b_ymin, b_xmax, b_ymax), {}, pads, tracks, vias, polys


def check_placement_and_domains(
    board: MockBoard,
    bbox: Tuple[float, float, float, float],
    sch_comps: Dict[str, SchComponent],
    fp_defs: Dict[str, FootprintDef],
    pads: List[PadInstance],
) -> List[str]:
    errors: List[str] = []
    b_xmin, b_ymin, b_xmax, b_ymax = bbox
    bw, bh = b_xmax - b_xmin, b_ymax - b_ymin

    # Board envelope <= 100 x 100 mm
    if bw > 100.0 + 1e-4 or bh > 100.0 + 1e-4 or bw < 20.0 or bh < 20.0:
        errors.append(f"Board outline {bw:.3f} x {bh:.3f} mm exceeds 100.0 x 100.0 mm or is invalid")

    # 100% component placement
    unplaced = [des for des, mc in board.components.items() if not mc._placed]
    if unplaced:
        errors.append(f"Unplaced components ({len(unplaced)}): {unplaced}")
        return errors

    ox = coord_to_mms(board.XOrigin)
    oy = coord_to_mms(board.YOrigin)

    # Edge margin & body containment
    comp_bodies: Dict[str, Tuple[List[Point], Optional[Tuple[float, float, float]]]] = {}
    for des, sc in sch_comps.items():
        mc = board.components[des]
        cx = coord_to_mms(mc.x) - ox
        cy = coord_to_mms(mc.y) - oy
        rot = float(mc.Rotation)
        fp = fp_defs[sc.footprint]
        xmin, ymin, xmax, ymax = fp.bbox
        if sc.footprint == "DC-005_THT":
            # Include pad 3 extent (6.4 mm) per SPEC 2.1
            xmax = max(xmax, 6.4)
        poly = rect_to_poly(xmin, ymin, xmax, ymax, cx, cy, rot)
        circ = None
        if fp.circle_envelope is not None:
            cxc, cyc = transform_pt(fp.circle_envelope[0], fp.circle_envelope[1], cx, cy, rot)
            circ = (cxc, cyc, fp.circle_envelope[2])
        comp_bodies[des] = (poly, circ)

        # Body inside board outline
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        if min(xs) < b_xmin - 1e-4 or max(xs) > b_xmax + 1e-4 or min(ys) < b_ymin - 1e-4 or max(ys) > b_ymax + 1e-4:
            errors.append(f"Component {des} body [{min(xs):.2f}..{max(xs):.2f}, {min(ys):.2f}..{max(ys):.2f}] outside board [{b_xmin:.2f}..{b_xmax:.2f}, {b_ymin:.2f}..{b_ymax:.2f}]")

    # Pad edge margins (>= 1.50 mm for non-edge pads; J1 copper >= 0.50 mm)
    for p in pads:
        xs = [pt[0] for pt in p.poly]
        ys = [pt[1] for pt in p.poly]
        margin = min(min(xs) - b_xmin, b_xmax - max(xs), min(ys) - b_ymin, b_ymax - max(ys))
        req = 0.50 if p.comp_des == "J1" else 1.50
        if margin < req - 1e-4:
            errors.append(f"Pad {p.comp_des}-{p.pad_name} edge margin {margin:.3f} mm < {req:.2f} mm")

    # Zero component body/courtyard or pad collisions
    des_list = sorted(sch_comps.keys())
    pads_by_comp: Dict[str, List[PadInstance]] = defaultdict(list)
    for p in pads:
        pads_by_comp[p.comp_des].append(p)

    for i in range(len(des_list)):
        d1 = des_list[i]
        p1, c1 = comp_bodies[d1]
        for j in range(i + 1, len(des_list)):
            d2 = des_list[j]
            p2, c2 = comp_bodies[d2]
            if c1 and c2:
                gap = math.hypot(c1[0] - c2[0], c1[1] - c2[1]) - (c1[2] + c2[2])
            elif c1:
                gap = dist_pt_to_convex_poly((c1[0], c1[1]), p2) - c1[2]
            elif c2:
                gap = dist_pt_to_convex_poly((c2[0], c2[1]), p1) - c2[2]
            else:
                gap = dist_poly_to_poly(p1, p2)
            if gap <= 1e-4:
                errors.append(f"Component body/courtyard overlap between {d1} and {d2} (gap={gap:.4f} mm)")

            for pa in pads_by_comp[d1]:
                for pb in pads_by_comp[d2]:
                    pd = _pad_to_pad_dist(pa, pb)
                    if pd < 0.25 - 1e-4:
                        errors.append(f"Pad collision/clearance violation {d1}-{pa.pad_name} vs {d2}-{pb.pad_name} (gap={pd:.3f} mm)")

    # STM32F401CCU6 19-pin U1_L / U1_R exact 17.78 mm spacing, right-handed chirality,
    # full 59.30 x 24.30 mm body keep-clear, and >= 12.0 mm SWD tail cable clearance below
    u1l = board.components["U1_L"]
    u1r = board.components["U1_R"]
    lx, ly, lrot = coord_to_mms(u1l.x) - ox, coord_to_mms(u1l.y) - oy, float(u1l.Rotation) % 360.0
    rx, ry, rrot = coord_to_mms(u1r.x) - ox, coord_to_mms(u1r.y) - oy, float(u1r.Rotation) % 360.0

    if abs((lrot - rrot + 180) % 360 - 180) > 0.01:
        errors.append(f"U1_L rot ({lrot}) and U1_R rot ({rrot}) are not parallel")
    dist_u1 = math.hypot(rx - lx, ry - ly)
    if abs(dist_u1 - 17.78) > 0.002:
        errors.append(f"U1_L to U1_R spacing {dist_u1:.4f} mm != 17.78 mm (700 mil)")

    theta = math.radians(lrot)
    exp_vx = -17.78 * math.sin(theta)
    exp_vy = -17.78 * math.cos(theta)
    if math.hypot((rx - lx) - exp_vx, (ry - ly) - exp_vy) > 0.01:
        errors.append(
            f"U1_L/U1_R chirality mismatch for Rot={lrot:.1f}deg: got delta=({rx-lx:.3f}, {ry-ly:.3f}), "
            f"expected ({exp_vx:.3f}, {exp_vy:.3f})"
        )

    # Full STM32 59.30 x 24.38 mm body keep-clear & >= 12.0 mm SWD tail clear zone (for Rot=270 Micro-USB UP)
    y_bot_pin = ly - 18 * 2.54  # Pin 19
    stm_body_poly = rect_to_poly(lx - 3.30, y_bot_pin - 7.58, rx + 3.30, ly + 6.00, 0.0, 0.0, 0.0)
    stm_swd_poly = rect_to_poly(lx - 3.30, y_bot_pin - 7.58 - 12.00, rx + 3.30, y_bot_pin - 7.58, 0.0, 0.0, 0.0)
    for des in des_list:
        if des in ("U1_L", "U1_R"):
            continue
        p_other, c_other = comp_bodies[des]
        g_body = (dist_pt_to_convex_poly((c_other[0], c_other[1]), stm_body_poly) - c_other[2]) if c_other else dist_poly_to_poly(p_other, stm_body_poly)
        if g_body <= 1e-4:
            errors.append(f"Component {des} intrudes into STM32 59.3x24.3 mm body keep-clear (gap={g_body:.3f} mm)")
        g_swd = (dist_pt_to_convex_poly((c_other[0], c_other[1]), stm_swd_poly) - c_other[2]) if c_other else dist_poly_to_poly(p_other, stm_swd_poly)
        if g_swd <= 1e-4:
            errors.append(f"Component {des} intrudes into >=12.0 mm STM32 horizontal SWD cable clearance zone (gap={g_swd:.3f} mm)")

    # 4 corner M3 NPTH mounting holes (3.20 mm drill, Plated=False, >= 3.50 mm center-to-courtyard clearance + Keep-Out rings)
    expected_m3 = [(4.50, 4.50), (95.50, 4.50), (4.50, 85.50), (95.50, 85.50)]
    m3_holes: List[Tuple[float, float, float]] = []
    for fp_pad in board.free_pads:
        hx = coord_to_mms(fp_pad.X) - ox
        hy = coord_to_mms(fp_pad.Y) - oy
        hd = coord_to_mms(fp_pad.HoleSize)
        if fp_pad.Plated:
            errors.append(f"Free M3 mounting hole at ({hx:.2f},{hy:.2f}) must be non-plated (Plated=False)")
        if abs(hd - 3.20) > 0.05:
            errors.append(f"Free M3 mounting hole at ({hx:.2f},{hy:.2f}) drill={hd:.2f} mm != 3.20 mm")
        m3_holes.append((hx, hy, hd))
    if len(m3_holes) != 4:
        errors.append(f"Expected 4 corner M3 NPTH mounting holes, found {len(m3_holes)}")
    else:
        for ex, ey in expected_m3:
            if not any(math.hypot(hx - ex, hy - ey) <= 0.05 for hx, hy, _ in m3_holes):
                errors.append(f"Missing expected corner M3 NPTH hole at ({ex:.2f}, {ey:.2f})")
        for hx, hy, _ in m3_holes:
            # Check >= 3.50 mm clearance to all component courtyards and STM32 body
            for des in des_list:
                p_other, c_other = comp_bodies[des]
                d_m3 = (math.hypot(hx - c_other[0], hy - c_other[1]) - c_other[2]) if c_other else dist_pt_to_convex_poly((hx, hy), p_other)
                if d_m3 < 3.50 - 1e-4:
                    errors.append(f"M3 hole ({hx:.2f},{hy:.2f}) too close to {des} courtyard: {d_m3:.3f} mm < 3.50 mm")
            d_stm = dist_pt_to_convex_poly((hx, hy), stm_body_poly)
            if d_stm < 3.50 - 1e-4:
                errors.append(f"M3 hole ({hx:.2f},{hy:.2f}) too close to STM32 body: {d_stm:.3f} mm < 3.50 mm")
            # Verify octagonal Keep-Out ring exists around this M3 hole
            ko_near = [
                tr for tr in board.tracks
                if _norm_layer(tr.Layer) == "KeepOutLayer"
                and abs(math.hypot((coord_to_mms(tr.X1) - ox) - hx, (coord_to_mms(tr.Y1) - oy) - hy) - 3.55) < 0.15
                and abs(math.hypot((coord_to_mms(tr.X2) - ox) - hx, (coord_to_mms(tr.Y2) - oy) - hy) - 3.55) < 0.15
            ]
            if len(ko_near) < 8:
                errors.append(f"M3 hole ({hx:.2f},{hy:.2f}) missing 8-segment R=3.55 mm Keep-Out ring (found {len(ko_near)})")

    # Dual power domain physical isolation (>= 5.0 mm between high-current core and logic core / STM32 body)
    hc_core = {"J1", "D1", "R9", "LED1", "U2", "C3", "C4", "C1", "C12", "C13", "C5", "C6", "J2", "J3"}
    logic_core = {"U1_L", "U1_R", "C9", "C11", "R5", "R6", "J4", "C8", "R4", "LED3", "J6"}
    min_domain_gap = float("inf")
    min_pair = ("", "")
    for d1 in hc_core:
        p1, c1 = comp_bodies[d1]
        for d2 in logic_core:
            p2, c2 = comp_bodies[d2]
            if c1 and c2:
                gap = math.hypot(c1[0] - c2[0], c1[1] - c2[1]) - (c1[2] + c2[2])
            elif c1:
                gap = dist_pt_to_convex_poly((c1[0], c1[1]), p2) - c1[2]
            elif c2:
                gap = dist_pt_to_convex_poly((c2[0], c2[1]), p1) - c2[2]
            else:
                gap = dist_poly_to_poly(p1, p2)
            if gap < min_domain_gap:
                min_domain_gap = gap
                min_pair = (d1, d2)
        g_stm_hc = (dist_pt_to_convex_poly((c1[0], c1[1]), stm_body_poly) - c1[2]) if c1 else dist_poly_to_poly(p1, stm_body_poly)
        if g_stm_hc < min_domain_gap:
            min_domain_gap = g_stm_hc
            min_pair = (d1, "STM32_BODY")
    if min_domain_gap < 5.0 - 1e-4:
        errors.append(
            f"Dual power domain separation violation: {min_pair[0]} (HC) to {min_pair[1]} (Logic) "
            f"gap={min_domain_gap:.3f} mm < 5.00 mm"
        )

    # Decoupling cap Pad 1 proximity (<= 5.0 mm to target power pin)
    pad_lookup = {(p.comp_des, p.pad_name): p for p in pads}
    decouple_targets = [
        ("C3", "U2", "1"), ("C4", "U2", "3"), ("C5", "J2", "2"), ("C6", "J3", "2"),
        ("C8", "J4", "5"), ("C9", "U1_L", "1"), ("C11", "U4", "1"),
    ]
    for cap_des, tgt_des, tgt_pin in decouple_targets:
        pc = pad_lookup[(cap_des, "1")]
        pt = pad_lookup[(tgt_des, tgt_pin)]
        dd = math.hypot(pc.cx - pt.cx, pc.cy - pt.cy)
        if dd > 5.0 + 1e-4:
            errors.append(f"Decoupling cap {cap_des}-1 too far from {tgt_des}-{tgt_pin}: {dd:.3f} mm > 5.00 mm")

    # SilkToSilkClearance (>= 0.15 mm) for all 28 designator .Name labels vs other labels & component silkscreen primitives
    name_boxes: Dict[str, List[Point]] = {}
    for des in des_list:
        mc = board.components[des]
        txt = mc.Name
        if not mc.NameOn or txt is None:
            continue
        tx = coord_to_mms(txt.XLocation) - ox
        ty = coord_to_mms(txt.YLocation) - oy
        tsize = coord_to_mms(txt.Size)
        tstroke = coord_to_mms(txt.Width) if getattr(txt, "Width", 0) else 0.15
        tw = len(des) * tsize * 0.75 + tstroke
        nbox = rect_to_poly(tx, ty - tstroke / 2.0, tx + tw, ty + tsize + tstroke / 2.0, 0.0, 0.0, 0.0)
        name_boxes[des] = nbox
        # Check inside board outline
        nxs = [pt[0] for pt in nbox]
        nys = [pt[1] for pt in nbox]
        if min(nxs) < b_xmin + 0.15 or max(nxs) > b_xmax - 0.15 or min(nys) < b_ymin + 0.15 or max(nys) > b_ymax - 0.15:
            errors.append(f"Designator '{des}' text near/outside board edge: [{min(nxs):.2f}..{max(nxs):.2f}, {min(nys):.2f}..{max(nys):.2f}]")
        # Check against M3 holes
        for hx, hy, hd in m3_holes:
            if dist_pt_to_convex_poly((hx, hy), nbox) < (hd / 2.0 + 0.50):
                errors.append(f"Designator '{des}' too close to M3 hole ({hx:.2f},{hy:.2f})")

    for i in range(len(des_list)):
        d1 = des_list[i]
        b1 = name_boxes.get(d1)
        if not b1:
            continue
        for j in range(i + 1, len(des_list)):
            d2 = des_list[j]
            b2 = name_boxes.get(d2)
            if b2:
                sg = dist_poly_to_poly(b1, b2)
                if sg < 0.15 - 1e-4:
                    errors.append(f"SilkToSilk violation between designator '{d1}' and '{d2}' (gap={sg:.3f} mm < 0.15 mm)")
        # Check designator text vs every component's silkscreen outline (perimeter segments for hollow U2/U4, filled bbox for small parts)
        for d_comp in des_list:
            p_c, c_c = comp_bodies[d_comp]
            if d_comp in ("U2", "U4"):
                # Large open-frame modules: check clearance to the 4 perimeter silkscreen edges & pads
                segs = [(p_c[k], p_c[(k + 1) % len(p_c)]) for k in range(len(p_c))]
                sg = min(dist_seg_to_convex_poly(a, b, b1) - 0.075 for a, b in segs)
            elif c_c is not None:
                sg = dist_pt_to_convex_poly((c_c[0], c_c[1]), b1) - (c_c[2] + 0.075)
            else:
                sg = dist_poly_to_poly(b1, p_c) - 0.075
            if sg < 0.15 - 1e-4:
                errors.append(f"SilkToSilk violation: designator '{d1}' overlaps/too close to {d_comp} silkscreen (gap={sg:.3f} mm < 0.15 mm)")

    return errors


def _scope_matches_net(scope_expr: str, net_name: str, net_classes: Dict[str, Set[str]]) -> bool:
    expr = (scope_expr or "").strip()
    if not expr:
        return False
    if expr.lower() == "all":
        return True
    # Split top-level OR clauses (AD26 scope expressions used here are ORs of InNet / InNetClass)
    for clause in re.split(r"\bOr\b", expr, flags=re.I):
        c = clause.strip()
        if c.lower() == "all":
            return True
        m_net = re.match(r"^\(?\s*InNet\s*\(\s*'([^']+)'\s*\)\s*\)?$", c, re.I)
        if m_net and m_net.group(1) == net_name:
            return True
        m_cls = re.match(r"^\(?\s*InNetClass\s*\(\s*'([^']+)'\s*\)\s*\)?$", c, re.I)
        if m_cls and net_name in net_classes.get(m_cls.group(1).lower(), set()):
            return True
    return False


def check_routing_connectivity_and_clearances(
    board: MockBoard,
    bbox: Tuple[float, float, float, float],
    sch_nets: Dict[str, Set[Tuple[str, str]]],
    pads: List[PadInstance],
    tracks: List[TrackInstance],
    vias: List[ViaInstance],
    polys: List[Dict[str, Any]],
) -> List[str]:
    errors: List[str] = []
    b_xmin, b_ymin, b_xmax, b_ymax = bbox

    # 1. Dual-layer GND polygons
    for layer in ("TopLayer", "BottomLayer"):
        matches = [p for p in polys if p["layer"] == layer and p["net"] == "GND"]
        if not matches:
            errors.append(f"Missing GND polygon on {layer}")
            continue
        gp = matches[0]
        if "samenet" not in gp["pour_over"].lower():
            errors.append(f"GND polygon on {layer} PourOver={gp['pour_over']} != ePolygonPourOver_SameNet")
        if "solid" not in gp["hatch"].lower():
            errors.append(f"GND polygon on {layer} PolyHatchStyle={gp['hatch']} != ePolySolid")
        if not gp["rebuilt"]:
            errors.append(f"GND polygon on {layer} was not rebuilt via Poly.Rebuild")
        xs = [pt[0] for pt in gp["pts"]]
        ys = [pt[1] for pt in gp["pts"]]
        if not xs or (
            abs(min(xs) - (b_xmin + 0.50)) > 0.05
            or abs(max(xs) - (b_xmax - 0.50)) > 0.05
            or abs(min(ys) - (b_ymin + 0.50)) > 0.05
            or abs(max(ys) - (b_ymax - 0.50)) > 0.05
        ):
            errors.append(f"GND polygon on {layer} inset != 0.50 mm from board outline")

    # 2. Board outline clearance (>= 0.50 mm) for all tracks and vias
    for i, tr in enumerate(tracks):
        hw = tr.width / 2.0
        margin = min(
            min(tr.x1, tr.x2) - hw - b_xmin,
            b_xmax - (max(tr.x1, tr.x2) + hw),
            min(tr.y1, tr.y2) - hw - b_ymin,
            b_ymax - (max(tr.y1, tr.y2) + hw),
        )
        if margin < 0.50 - 1e-4:
            errors.append(f"Track #{i} ({tr.net}, {tr.layer}) board edge clearance {margin:.3f} mm < 0.50 mm")
    for i, v in enumerate(vias):
        r = v.size / 2.0
        margin = min(v.x - r - b_xmin, b_xmax - (v.x + r), v.y - r - b_ymin, b_ymax - (v.y + r))
        if margin < 0.50 - 1e-4:
            errors.append(f"Via #{i} ({v.net}) board edge clearance {margin:.3f} mm < 0.50 mm")

    # 3. Clearances between different nets on same layer (INCLUDING ALL 103 pads / 27 NC pads), M3 holes & hole-to-hole
    hc_nets = {"12V_RAW", "12V_IN", "6V_RAW", "6V_SERVO"}
    ox = coord_to_mms(board.XOrigin)
    oy = coord_to_mms(board.YOrigin)
    m3_centers = [(coord_to_mms(p.X) - ox, coord_to_mms(p.Y) - oy, coord_to_mms(p.HoleSize)) for p in board.free_pads]
    for hx, hy, _ in m3_centers:
        for i, tr in enumerate(tracks):
            d_m3 = _dist_pt_to_seg(hx, hy, tr.x1, tr.y1, tr.x2, tr.y2) - tr.width / 2.0
            if d_m3 < 3.50 - 1e-4:
                errors.append(f"M3 clearance violation: Track #{i} ({tr.net}, {tr.layer}) is {d_m3:.3f} mm from M3 ({hx:.2f},{hy:.2f}) (< 3.50 mm)")
        for i, v in enumerate(vias):
            d_m3 = math.hypot(v.x - hx, v.y - hy) - v.size / 2.0
            if d_m3 < 3.50 - 1e-4:
                errors.append(f"M3 clearance violation: Via #{i} ({v.net}) is {d_m3:.3f} mm from M3 ({hx:.2f},{hy:.2f}) (< 3.50 mm)")
    # Build layer primitive buckets for pads, tracks, vias
    for layer in ("TopLayer", "BottomLayer"):
        lpads = [p for p in pads if (p.layer == layer or p.layer == "MultiLayer")]
        ltracks = [t for t in tracks if t.layer == layer]

        # Track vs Track
        for i in range(len(ltracks)):
            t1 = ltracks[i]
            for j in range(i + 1, len(ltracks)):
                t2 = ltracks[j]
                if t1.net == t2.net:
                    continue
                req = 0.40 if (t1.net in hc_nets or t2.net in hc_nets) else 0.25
                d = _track_to_track_dist(t1, t2)
                if d < req - 1e-4:
                    errors.append(f"Clearance/short {layer}: Track({t1.net}) vs Track({t2.net}) gap={d:.3f} mm < {req:.2f} mm")

        # Track vs Pad (including NC pads where p.net is None)
        for t in ltracks:
            for p in lpads:
                if t.net == p.net:
                    continue
                req = 0.40 if (t.net in hc_nets or p.net in hc_nets) else 0.25
                d = _track_to_pad_dist(t, p)
                if d < req - 1e-4:
                    errors.append(f"Clearance/short {layer}: Track({t.net}) vs Pad({p.comp_des}-{p.pad_name}:{p.net or 'NC'}) gap={d:.3f} mm < {req:.2f} mm")

        # Track vs Via
        for t in ltracks:
            for v in vias:
                if t.net == v.net:
                    continue
                req = 0.40 if (t.net in hc_nets or v.net in hc_nets) else 0.25
                d = _track_to_via_dist(t, v)
                if d < req - 1e-4:
                    errors.append(f"Clearance/short {layer}: Track({t.net}) vs Via({v.net}) gap={d:.3f} mm < {req:.2f} mm")

        # Via vs Pad (including NC pads where p.net is None)
        for v in vias:
            for p in lpads:
                if v.net == p.net:
                    continue
                req = 0.40 if (v.net in hc_nets or p.net in hc_nets) else 0.25
                d = _via_to_pad_dist(v, p)
                if d < req - 1e-4:
                    errors.append(f"Clearance/short {layer}: Via({v.net}) vs Pad({p.comp_des}-{p.pad_name}:{p.net or 'NC'}) gap={d:.3f} mm < {req:.2f} mm")

    # Via vs Via clearance (different nets)
    for i in range(len(vias)):
        for j in range(i + 1, len(vias)):
            if vias[i].net == vias[j].net:
                continue
            req = 0.40 if (vias[i].net in hc_nets or vias[j].net in hc_nets) else 0.25
            d = _via_to_via_dist(vias[i], vias[j])
            if d < req - 1e-4:
                errors.append(f"Clearance/short: Via({vias[i].net}) vs Via({vias[j].net}) gap={d:.3f} mm < {req:.2f} mm")

    # Hole-to-hole clearance (>= 0.50 mm across ALL drilled holes incl. M3)
    holes: List[Tuple[str, float, float, float]] = [
        (f"Pad:{p.comp_des}-{p.pad_name}", p.cx, p.cy, p.hole) for p in pads if p.hole > 0
    ] + [(f"Via:{i}({v.net})", v.x, v.y, v.hole) for i, v in enumerate(vias) if v.hole > 0] + [
        (f"M3:({hx:.1f},{hy:.1f})", hx, hy, hd) for hx, hy, hd in m3_centers if hd > 0
    ]
    for i in range(len(holes)):
        n1, x1, y1, h1 = holes[i]
        for j in range(i + 1, len(holes)):
            n2, x2, y2, h2 = holes[j]
            hd = math.hypot(x1 - x2, y1 - y2) - (h1 + h2) / 2.0
            if hd < 0.50 - 1e-4:
                errors.append(f"Hole-to-hole violation: {n1} vs {n2} gap={hd:.3f} mm < 0.50 mm")

    # 3b. Per-track width validation against active AD26 eRule_MaxMinWidth rules (priority-ordered)
    net_classes: Dict[str, Set[str]] = {
        str(c.Name).lower(): set(str(m) for m in getattr(c, "_members", []))
        for c in board.classes
    }
    width_rules = sorted(
        [
            (int(getattr(r, "Priority", 10)), idx, r)
            for idx, r in enumerate(board.rules)
            if getattr(r, "Enabled", True) and "maxminwidth" in str(getattr(r, "RuleKind", "")).lower()
        ],
        key=lambda x: (x[0], x[1]),
    )
    for ti, tr in enumerate(tracks):
        if not tr.net:
            errors.append(f"Track #{ti} ({tr.layer}) has no Net assigned")
            continue
        matched_rule = None
        for _, _, wr in width_rules:
            if _scope_matches_net(str(wr.Scope1Expression), tr.net, net_classes):
                matched_rule = wr
                break
        if matched_rule is None:
            errors.append(f"Track #{ti} ({tr.net}, {tr.layer}) width={tr.width:.3f} mm matches no enabled eRule_MaxMinWidth rule")
            continue
        lkey = "etoplayer" if tr.layer == "TopLayer" else "ebottomlayer"
        wmin = coord_to_mms(matched_rule.MinWidth[lkey])
        wmax = coord_to_mms(matched_rule.MaxWidth[lkey])
        if wmax <= 0 or tr.width < wmin - 1e-4 or tr.width > wmax + 1e-4:
            errors.append(
                f"Width DRC violation on Track #{ti} ({tr.net}, {tr.layer}): width={tr.width:.3f} mm "
                f"outside rule '{matched_rule.Name}' [{wmin:.3f}, {wmax:.3f}] mm"
            )

    # 3c. Pad centering rule for all connected non-GND pads (track endpoint or via <= 0.10 mm of pad center)
    for p in pads:
        if not p.net or p.net == "GND":
            continue
        p_layers = ("TopLayer", "BottomLayer") if p.layer == "MultiLayer" else (p.layer,)
        best_d = float("inf")
        for t in tracks:
            if t.net == p.net and t.layer in p_layers:
                best_d = min(best_d, math.hypot(t.x1 - p.cx, t.y1 - p.cy), math.hypot(t.x2 - p.cx, t.y2 - p.cy))
        for v in vias:
            if v.net == p.net:
                best_d = min(best_d, math.hypot(v.x - p.cx, v.y - p.cy))
        if best_d > 0.10 + 1e-4:
            errors.append(
                f"Off-center pad entry on {p.comp_des}-{p.pad_name} ({p.net}): nearest track endpoint/via is "
                f"{best_d:.3f} mm from pad center (> 0.10 mm)"
            )

    # 4. 2D Spatial Connectivity Graph per Net (all 26 nets, 115 physical pads)
    gnd_polys_by_layer = {p["layer"]: p["pts"] for p in polys if p["net"] == "GND"}
    gnd_vias = [v for v in vias if v.net == "GND"]

    def check_net_connected(
        net_name: str,
        explicit_only: bool = False,
        min_width: float = 0.0,
        subset_pads: Optional[List[PadInstance]] = None,
        neckdown_pads: Optional[List[PadInstance]] = None,
    ) -> Tuple[bool, str]:
        npads = subset_pads if subset_pads is not None else [p for p in pads if p.net == net_name]
        ntracks = []
        for t in tracks:
            if t.net != net_name:
                continue
            if t.width >= min_width - 1e-4:
                ntracks.append(t)
            elif neckdown_pads and t.width >= 1.70 - 1e-4:
                seg_len = math.hypot(t.x2 - t.x1, t.y2 - t.y1)
                if seg_len <= 3.00 + 1e-4 and any(
                    min(math.hypot(t.x1 - npd.cx, t.y1 - npd.cy), math.hypot(t.x2 - npd.cx, t.y2 - npd.cy)) <= 0.10 + 1e-4
                    for npd in neckdown_pads
                ):
                    ntracks.append(t)
        nvias = [v for v in vias if v.net == net_name]
        if not npads:
            return False, "no pads found"

        # Graph nodes: ("pad", idx), ("trk", idx), ("via", idx), ("poly", layer)
        n_count = len(npads) + len(ntracks) + len(nvias)
        adj: Dict[Any, List[Any]] = defaultdict(list)

        def link(a: Any, b: Any) -> None:
            adj[a].append(b)
            adj[b].append(a)

        # Pad <-> Track (same layer)
        for pi, p in enumerate(npads):
            p_layers = ("TopLayer", "BottomLayer") if p.layer == "MultiLayer" else (p.layer,)
            for ti, t in enumerate(ntracks):
                if t.layer in p_layers and _track_to_pad_dist(t, p) <= 0.01:
                    link(("pad", pi), ("trk", ti))
            for vi, v in enumerate(nvias):
                if _via_to_pad_dist(v, p) <= 0.01:
                    link(("pad", pi), ("via", vi))

        # Track <-> Track (same layer)
        for i in range(len(ntracks)):
            t1 = ntracks[i]
            for j in range(i + 1, len(ntracks)):
                t2 = ntracks[j]
                if t1.layer == t2.layer and _track_to_track_dist(t1, t2) <= 0.01:
                    link(("trk", i), ("trk", j))

        # Track <-> Via
        for ti, t in enumerate(ntracks):
            for vi, v in enumerate(nvias):
                if _track_to_via_dist(t, v) <= 0.01:
                    link(("trk", ti), ("via", vi))

        # Via <-> Via
        for i in range(len(nvias)):
            for j in range(i + 1, len(nvias)):
                if _via_to_via_dist(nvias[i], nvias[j]) <= 0.01:
                    link(("via", i), ("via", j))

        # For GND with polygons (non-explicit mode), pads & vias inside GND polygon connect to ("poly", layer)
        if net_name == "GND" and not explicit_only:
            for layer, ppts in gnd_polys_by_layer.items():
                for pi, p in enumerate(npads):
                    if (p.layer == layer or p.layer == "MultiLayer") and point_in_polygon((p.cx, p.cy), ppts):
                        link(("pad", pi), ("poly", layer))
                for ti, t in enumerate(ntracks):
                    if t.layer == layer and (point_in_polygon((t.x1, t.y1), ppts) or point_in_polygon((t.x2, t.y2), ppts)):
                        link(("trk", ti), ("poly", layer))
                for vi, v in enumerate(nvias):
                    if point_in_polygon((v.x, v.y), ppts):
                        link(("via", vi), ("poly", layer))

        # BFS from ("pad", 0)
        start = ("pad", 0)
        seen = {start}
        q = deque([start])
        while q:
            cur = q.popleft()
            for nxt in adj[cur]:
                if nxt not in seen:
                    seen.add(nxt)
                    q.append(nxt)
        unreached = [f"{npads[i].comp_des}-{npads[i].pad_name}" for i in range(len(npads)) if ("pad", i) not in seen]
        if unreached:
            return False, f"unreached pads: {unreached}"
        return True, "ok"

    for net_name in sorted(sch_nets.keys()):
        ok, msg = check_net_connected(net_name)
        if not ok:
            errors.append(f"Unrouted net {net_name}: {msg}")

    # 5. High-current >= 2.50 mm explicit trunk verification (allowing <= 3.0 mm >= 1.70 mm neck-down at U4-5/U4-6) & >= 3 parallel vias on HC layer hops
    def check_hc_trunk(net_name: str, target_pins: Set[Tuple[str, str]], neck_pins: Set[Tuple[str, str]] = set()) -> None:
        sub_pads = [p for p in pads if p.net == net_name and (p.comp_des, p.pad_name) in target_pins]
        neck_pads = [p for p in pads if p.net == net_name and (p.comp_des, p.pad_name) in neck_pins] if neck_pins else []
        ok, msg = check_net_connected(net_name, explicit_only=True, min_width=2.50, subset_pads=sub_pads, neckdown_pads=neck_pads)
        if not ok:
            errors.append(f"High-current >= 2.50 mm trunk incomplete on {net_name} ({sorted(target_pins)}): {msg}")
        # If tracks of this net exist on BOTH TopLayer and BottomLayer among >= 2.50 mm trunks, check >= 3 vias
        hc_tracks = [t for t in tracks if t.net == net_name and t.width >= 2.50 - 1e-4]
        layers_used = {t.layer for t in hc_tracks}
        if len(layers_used) > 1:
            nv = [v for v in vias if v.net == net_name]
            if len(nv) < 3:
                errors.append(f"High-current net {net_name} hops layers with only {len(nv)} vias (< 3 parallel vias)")

    check_hc_trunk("12V_RAW", {("J1", "1"), ("D1", "A")})
    check_hc_trunk("12V_IN", {("D1", "K"), ("U2", "1")})
    check_hc_trunk("6V_RAW", {("U2", "3"), ("U4", "6")}, neck_pins={("U4", "6")})
    check_hc_trunk("6V_SERVO", {("U4", "5"), ("C1", "1"), ("J2", "2"), ("J3", "2")}, neck_pins={("U4", "5")})
    check_hc_trunk("GND", {("J1", "2"), ("U2", "2"), ("U2", "4"), ("C1", "2"), ("J2", "3"), ("J3", "3")})

    if len(gnd_vias) < 4:
        errors.append(f"Insufficient GND stitching vias ({len(gnd_vias)} < 4)")

    return errors


def check_report_consistency_and_jlcpcb(pcb_dir: Path, board: MockBoard, bbox: Tuple[float, float, float, float]) -> List[str]:
    errors: List[str] = []
    rep_path = pcb_dir / "AURORA_SI_PI_Analysis_Report.md"
    if not rep_path.exists():
        errors.append(f"Missing {rep_path}")
        return errors

    rep_text = rep_path.read_text(encoding="utf-8", errors="replace")

    # Extract key rule values from board.rules (exact name or RuleKind+keyword fallback)
    rules_by_name = {r.Name.lower(): r for r in board.rules}

    def find_rule(exact_names: List[str], kind_substr: str = "", name_substr: str = "") -> Optional[MockRule]:
        for nm in exact_names:
            if nm.lower() in rules_by_name:
                return rules_by_name[nm.lower()]
        if kind_substr:
            for r in board.rules:
                if kind_substr in str(r.RuleKind).lower() and (not name_substr or name_substr in str(r.Name).lower()):
                    return r
        return None

    def get_rule_mms(r: Optional[MockRule], attr: str, layer: Optional[str] = None) -> Optional[float]:
        if not r:
            return None
        val = getattr(r, attr)
        if isinstance(val, MockIndexedMap) and layer is not None:
            val = val.get(layer, 0)
        return coord_to_mms(val) if val else 0.0

    bw = bbox[2] - bbox[0]
    bh = bbox[3] - bbox[1]

    r_w_sig = find_rule(["Width"], "maxminwidth")
    r_w_hc = find_rule(["Width_Power_HighCurrent", "Width_HighCurrent"], "maxminwidth", "high")
    r_w_gnd = find_rule(["Width_Power_GND", "Width_GND"], "maxminwidth", "gnd")
    r_w_lg = find_rule(["Width_Power_Logic", "Width_Logic"], "maxminwidth", "logic")
    r_clr = find_rule(["Clearance"], "rule_clearance")
    r_clr_hc = find_rule(["Clearance_HighCurrent_Domain", "Clearance_HighCurrent"], "rule_clearance", "high")
    r_via = find_rule(["RoutingVias"], "routingviastyle")
    r_hole = find_rule(["HoleSize"], "maxminholesize")
    r_edge = find_rule(["BoardOutlineClearance_JLCPCB", "BoardOutlineClearance"], "boardoutlineclearance")
    r_poly = find_rule(["PolygonConnect"], "polygonconnectstyle")

    sig_min = get_rule_mms(r_w_sig, "MinWidth", "etoplayer")
    sig_pref = get_rule_mms(r_w_sig, "FavoredWidth", "etoplayer")
    hc_min = get_rule_mms(r_w_hc, "MinWidth", "etoplayer")
    hc_pref = get_rule_mms(r_w_hc, "FavoredWidth", "etoplayer")
    hc_max = get_rule_mms(r_w_hc, "MaxWidth", "etoplayer")
    gnd_min = get_rule_mms(r_w_gnd, "MinWidth", "etoplayer")
    gnd_pref = get_rule_mms(r_w_gnd, "FavoredWidth", "etoplayer")
    gnd_max = get_rule_mms(r_w_gnd, "MaxWidth", "etoplayer")
    lg_min = get_rule_mms(r_w_lg, "MinWidth", "etoplayer")
    lg_pref = get_rule_mms(r_w_lg, "FavoredWidth", "etoplayer")
    lg_max = get_rule_mms(r_w_lg, "MaxWidth", "etoplayer")
    clr_gen = get_rule_mms(r_clr, "Gap")
    clr_hc = get_rule_mms(r_clr_hc, "Gap")
    via_pad = get_rule_mms(r_via, "PreferedWidth")
    via_hole = get_rule_mms(r_via, "PreferedHoleWidth")
    hole_min = get_rule_mms(r_hole, "MinLimit")
    hole_max = get_rule_mms(r_hole, "MaxLimit")
    edge_clr = get_rule_mms(r_edge, "Gap")
    therm_w = get_rule_mms(r_poly, "ReliefConductorWidth")
    therm_g = get_rule_mms(r_poly, "ReliefAirGap")

    if (gnd_max or 0) < 2.50 - 1e-4:
        errors.append(f"Width_Power_GND MaxWidth={gnd_max} mm < 2.50 mm required for high-current GND trunks")

    # JLCPCB 2-layer compliance assertions
    if bw > 100.0 + 1e-4 or bh > 100.0 + 1e-4:
        errors.append(f"JLCPCB board size violation: {bw:.2f} x {bh:.2f} mm > 100 x 100 mm")
    if (sig_min or 0) < 0.127 - 1e-4:
        errors.append(f"JLCPCB signal min width violation: {sig_min} < 0.127 mm")
    if (clr_gen or 0) < 0.127 - 1e-4:
        errors.append(f"JLCPCB min clearance violation: {clr_gen} < 0.127 mm")
    if (via_hole or 0) < 0.30 - 1e-4 or (via_pad or 0) < 0.60 - 1e-4:
        errors.append(f"JLCPCB via violation: hole={via_hole}, pad={via_pad} (min 0.30/0.60 mm)")
    if (via_pad or 0) - (via_hole or 0) < 0.26 - 1e-4:
        errors.append(f"JLCPCB annular ring violation: pad-hole={(via_pad or 0)-(via_hole or 0):.3f} < 0.26 mm")
    if (hole_min or 0) < 0.30 - 1e-4 or (hole_max or 0) < 3.20 - 1e-4:
        errors.append(f"HoleSize rule invalid for M3 NPTH (3.20 mm): min={hole_min}, max={hole_max}")
    if r_edge is None or not getattr(r_edge, "Enabled", False):
        errors.append("Missing or disabled BoardOutlineClearance_JLCPCB rule")
    edge_clr = 0.50  # BoardOutlineClearance.Gap is read-only in AD26 SDK; 0.50 mm enforced by POLY_INSET_MM & Keep-Out perimeter
    ko_perim = [tr for tr in board.tracks if _norm_layer(tr.Layer) == "KeepOutLayer"]
    if len(ko_perim) < 4:
        errors.append("Missing eKeepOutLayer board outline perimeter tracks")

    # Verify numerical presence in AURORA_SI_PI_Analysis_Report.md
    checks = [
        ("board_w", bw),
        ("board_h", bh),
        ("sig_min", sig_min),
        ("sig_pref", sig_pref),
        ("hc_min", hc_min),
        ("hc_pref", hc_pref),
        ("hc_max", hc_max),
        ("gnd_min", gnd_min),
        ("gnd_pref", gnd_pref),
        ("gnd_max", gnd_max),
        ("lg_min", lg_min),
        ("lg_pref", lg_pref),
        ("lg_max", lg_max),
        ("clr_gen", clr_gen),
        ("clr_hc", clr_hc),
        ("via_pad", via_pad),
        ("via_hole", via_hole),
        ("hole_min", hole_min),
        ("hole_max", hole_max),
        ("edge_clr", edge_clr),
        ("therm_w", therm_w),
        ("therm_g", therm_g),
    ]
    for label, val in checks:
        if val is None or val <= 0:
            errors.append(f"Missing or zero rule parameter in script: {label}")
            continue
        v_2 = f"{val:.2f}"
        v_1 = f"{val:.1f}" if abs(val - round(val, 1)) < 1e-4 else None
        v_0 = f"{int(round(val))}" if abs(val - round(val)) < 1e-4 else None
        pats = [re.escape(v_2)]
        if v_1:
            pats.append(re.escape(v_1))
        if v_0:
            pats.append(re.escape(v_0))
        if not re.search(r"(?<![0-9.])(?:" + "|".join(pats) + r")(?![0-9])", rep_text):
            errors.append(f"Report consistency mismatch: script {label}={val:.2f} mm not found in AURORA_SI_PI_Analysis_Report.md")

    # JLCPCB SMT BOM.csv & CPL.csv parity check
    import csv as _csv
    smt_dir = pcb_dir.parent / "JLCPCB_SMT"
    bom_path = smt_dir / "BOM.csv"
    cpl_path = smt_dir / "CPL.csv"
    expected_smd = {"D1", "R1", "R2", "R4", "R5", "R6", "R9", "C3", "C4", "C5", "C6", "C8", "C9", "C11", "C12", "C13", "LED1", "LED3"}
    if not bom_path.exists():
        errors.append(f"Missing JLCPCB SMT {bom_path}")
    else:
        bom_des: Set[str] = set()
        with bom_path.open("r", encoding="utf-8-sig", newline="") as f:
            for row in _csv.DictReader(f):
                lcsc = (row.get("LCSC Part #") or "").strip()
                if not re.match(r"^C\d{4,}$", lcsc):
                    errors.append(f"Invalid LCSC Part # '{lcsc}' in BOM.csv for {row.get('Designator')}")
                for d in (row.get("Designator") or "").split(","):
                    d = d.strip()
                    if d:
                        bom_des.add(d)
        if bom_des != expected_smd:
            errors.append(f"BOM.csv SMD designators mismatch: got {sorted(bom_des)}, expected {sorted(expected_smd)}")

    if not cpl_path.exists():
        errors.append(f"Missing JLCPCB SMT {cpl_path}")
    else:
        ox = coord_to_mms(board.XOrigin)
        oy = coord_to_mms(board.YOrigin)
        cpl_des: Set[str] = set()
        with cpl_path.open("r", encoding="utf-8-sig", newline="") as f:
            for row in _csv.DictReader(f):
                d = (row.get("Designator") or "").strip()
                cpl_des.add(d)
                mc = board.components.get(d)
                if mc is None:
                    errors.append(f"CPL.csv unknown designator: {d}")
                    continue
                mx = float((row.get("Mid X") or "0").replace("mm", "").strip())
                my = float((row.get("Mid Y") or "0").replace("mm", "").strip())
                rot = float((row.get("Rotation") or "0").strip()) % 360.0
                lay = (row.get("Layer") or "").strip()
                bx = coord_to_mms(mc.x) - ox
                by = coord_to_mms(mc.y) - oy
                brot = float(mc.Rotation) % 360.0
                if lay != "Top":
                    errors.append(f"CPL.csv {d} Layer='{lay}' != 'Top'")
                if abs(mx - bx) > 0.02 or abs(my - by) > 0.02 or abs((rot - brot + 180) % 360 - 180) > 0.05:
                    errors.append(f"CPL.csv mismatch for {d}: CPL=({mx},{my},{rot}) vs script=({bx:.2f},{by:.2f},{brot:.1f})")
        if cpl_des != expected_smd:
            errors.append(f"CPL.csv SMD designators mismatch: got {sorted(cpl_des)}, expected {sorted(expected_smd)}")

    return errors


# ==============================================================================
# 6. Runner & Self-Test
# ==============================================================================

def run_full_verification(pcb_dir: Path) -> Dict[str, Any]:
    sch_path = pcb_dir / "Principle_Graph.SchDoc"
    fp_path = pcb_dir / "Create_AURORA_Footprints.pas"

    sch_comps, sch_nets = parse_schdoc_ground_truth(sch_path)
    fp_defs = parse_footprints_pas(fp_path)

    # Sanity check ground truth
    phys_pad_count = sum(len(fp_defs[c.footprint].pads) for c in sch_comps.values())
    conn_phys_pads = sum(
        sum(len([p for p in fp_defs[sch_comps[d].footprint].pads if p.name == pin]) for d, pin in pins)
        for pins in sch_nets.values()
    )

    s1_errs, _, board = check_prjscr_and_script(pcb_dir, sch_comps, sch_nets)
    bbox, _, pads, tracks, vias, polys = extract_board_geometry(board, sch_comps, sch_nets, fp_defs)
    s3_errs = check_placement_and_domains(board, bbox, sch_comps, fp_defs, pads)
    s4_errs = check_routing_connectivity_and_clearances(board, bbox, sch_nets, pads, tracks, vias, polys)
    s5_errs = check_report_consistency_and_jlcpcb(pcb_dir, board, bbox)

    return {
        "ground_truth": {
            "components": len(sch_comps),
            "nets": len(sch_nets),
            "footprints": len(fp_defs),
            "physical_pads_total": phys_pad_count,
            "connected_physical_pads": conn_phys_pads,
        },
        "board_bbox_mm": [round(x, 3) for x in bbox],
        "counts": {
            "placed_components": sum(1 for c in board.components.values() if c._placed),
            "m3_mounting_holes": len(board.free_pads),
            "tracks": len(tracks),
            "vias": len(vias),
            "polygons": len(polys),
            "rules": len(board.rules),
        },
        "checks": {
            "1_prjscr_and_delphiscript": s1_errs,
            "2_netlist_and_component_parity": (
                [] if (len(sch_comps) == 28 and len(sch_nets) == 20 and conn_phys_pads == 76 and len(pads) == 103)
                else [f"Ground truth mismatch: comps={len(sch_comps)}, nets={len(sch_nets)}, conn_pads={conn_phys_pads}, total_pads={len(pads)}"]
            ),
            "3_placement_geometry_and_domains": s3_errs,
            "4_routing_connectivity_and_clearances": s4_errs,
            "5_report_consistency_and_jlcpcb": s5_errs,
        },
    }


def run_self_test(pcb_dir: Path) -> None:
    """Validate ground-truth parsers and DelphiScript sandbox independent of deliverables."""
    sch_comps, sch_nets = parse_schdoc_ground_truth(pcb_dir / "Principle_Graph.SchDoc")
    fp_defs = parse_footprints_pas(pcb_dir / "Create_AURORA_Footprints.pas")
    assert len(sch_comps) == 28, f"Expected 28 components, got {len(sch_comps)}"
    assert len(sch_nets) == 20, f"Expected 20 nets, got {len(sch_nets)}: {sorted(sch_nets)}"
    assert len(fp_defs) == 18, f"Expected 18 footprints, got {len(fp_defs)}"
    total_phys = sum(len(fp_defs[c.footprint].pads) for c in sch_comps.values())
    conn_phys = sum(
        sum(len([p for p in fp_defs[sch_comps[d].footprint].pads if p.name == pin]) for d, pin in pins)
        for pins in sch_nets.values()
    )
    assert total_phys == 103, f"Expected 103 physical pads, got {total_phys}"
    assert conn_phys == 76, f"Expected 76 connected physical pads, got {conn_phys}"

    # Verify DelphiScript parser + static audit catches banned APIs and executes valid Pascal
    bad_pas = """
    Procedure RunAURORAAutoLayoutAndRoute;
    Var Board : IPCB_Board; Net : IPCB_Net; R : IPCB_Rule; C : IPCB_ObjectClass;
    Begin
        Board := PCBServer.GetCurrentPCBBoard;
        Net := Board.FindNet('GND');
        C := PCBServer.PCBClassFactory(eClass_Net);
        R := PCBServer.PCBRuleFactory(eRule_RoutingViaStyle);
        R.HoleWidth := MMsToCoord(0.4);
        R := PCBServer.PCBRuleFactory(eRule_PolygonConnectStyle);
        R.PolygonConnectStyle := eReliefConnect;
        R.MinWidth(eTopLayer) := MMsToCoord(0.25);
        RunProcess('PCB:RepourAllPolygons', '');
        Board.BoardOutline.Segments[0].vx := 0;
    End;
    """
    ast_bad = PascalParser(tokenize_pascal(bad_pas)).parse_program()
    errs_bad = static_audit_delphiscript(bad_pas, ast_bad)
    assert len(errs_bad) >= 8, f"Expected >=8 banned API errors, got {errs_bad}"

    # Verify strict MockRule RTTI & BoardIterator AllLayers checks
    bad_rtti_pas = """
    Procedure RunAURORAAutoLayoutAndRoute;
    Var Board : IPCB_Board; It : IPCB_BoardIterator; R1, R2 : IPCB_Rule; N : IPCB_Net;
    Begin
        Board := PCBServer.GetCurrentPCBBoard;
        It := Board.BoardIterator_Create;
        It.AddFilter_ObjectSet(MkSet(eNetObject));
        It.AddFilter_LayerSet(MkSet(eTopLayer));
        N := It.FirstPCBObject;
        Board.BoardIterator_Destroy(It);
        R1 := PCBServer.PCBRuleFactory(eRule_MinimumSolderMaskSliver);
        R1.MinLimit := MMsToCoord(0.1);
        R2 := PCBServer.PCBRuleFactory(eRule_SilkToSilkClearance);
        R2.Gap := MMsToCoord(0.15);
    End;
    """
    ast_rtti = PascalParser(tokenize_pascal(bad_rtti_pas)).parse_program()
    b_rtti = MockBoard(sch_comps, sch_nets)
    DelphiInterpreter(ast_rtti, b_rtti).run_entry()
    assert len(b_rtti.errors) >= 3, f"Expected >=3 RTTI/AllLayers errors, got {b_rtti.errors}"

    # Verify NC pad clearance, per-track width rule, and off-center pad entry checks
    b_geom = MockBoard(sch_comps, sch_nets)
    for idx, (des, mc) in enumerate(b_geom.components.items()):
        mc.x = mms_to_coord(10.0 + (idx % 5) * 18.0)
        mc.y = mms_to_coord(10.0 + (idx // 5) * 10.0)
        mc._placed = True
    b_geom.rules[1].MinWidth["etoplayer"] = mms_to_coord(0.25)
    b_geom.rules[1].MaxWidth["etoplayer"] = mms_to_coord(0.50)
    _, _, g_pads, _, _, _ = extract_board_geometry(b_geom, sch_comps, sch_nets, fp_defs)
    u1l_nc = [p for p in g_pads if p.comp_des == "U1_L" and p.pad_name == "10"][0]
    u4_5 = [p for p in g_pads if p.comp_des == "U4" and p.pad_name == "5"][0]
    test_tracks = [
        # Hits NC pad U1_L-10
        TrackInstance(u1l_nc.cx - 1.0, u1l_nc.cy, u1l_nc.cx + 1.0, u1l_nc.cy, 0.30, "TopLayer", "I2C1_SCL"),
        # GND track violating Width MaxWidth=0.50
        TrackInstance(5.0, 5.0, 15.0, 5.0, 2.50, "TopLayer", "GND"),
        # Off-center entry on U4-5 (0.45 mm from center)
        TrackInstance(u4_5.cx + 0.45, u4_5.cy, u4_5.cx + 3.0, u4_5.cy, 0.30, "TopLayer", "6V_SERVO"),
    ]
    geom_errs = check_routing_connectivity_and_clearances(b_geom, (0.0, 0.0, 100.0, 90.0), sch_nets, g_pads, test_tracks, [], [])
    assert any("U1_L-10:NC" in e for e in geom_errs), "Failed to catch NC pad clearance violation"
    assert any("Width DRC violation" in e and "GND" in e for e in geom_errs), "Failed to catch GND width rule violation"
    assert any("Off-center pad entry on U4-5" in e for e in geom_errs), "Failed to catch off-center pad entry"

    # Verify mini-interpreter handles loops, TPolySegment, PreProcess/PostProcess, Track/Via/Poly
    ok_pas = """
    Const BOARD_W = 100.0; BOARD_H = 90.0;
    Procedure RunAURORAAutoLayoutAndRoute;
    Var
        Board : IPCB_Board;
        Seg : TPolySegment;
        Trk : IPCB_Track;
        i : Integer;
    Begin
        Board := PCBServer.GetCurrentPCBBoard;
        PCBServer.PreProcess;
        Try
            Board.BoardOutline.PointCount := 4;
            Seg.Kind := ePolySegmentLine;
            Seg.vx := MMsToCoord(0); Seg.vy := MMsToCoord(0); Board.BoardOutline.Segments[0] := Seg;
            Seg.vx := MMsToCoord(BOARD_W); Seg.vy := MMsToCoord(0); Board.BoardOutline.Segments[1] := Seg;
            Seg.vx := MMsToCoord(BOARD_W); Seg.vy := MMsToCoord(BOARD_H); Board.BoardOutline.Segments[2] := Seg;
            Seg.vx := MMsToCoord(0); Seg.vy := MMsToCoord(BOARD_H); Board.BoardOutline.Segments[3] := Seg;
            For i := 1 To 2 Do
            Begin
                Trk := PCBServer.PCBObjectFactory(eTrackObject, eNoDimension, eCreate_Default);
                Trk.X1 := MMsToCoord(10 * i); Trk.Y1 := MMsToCoord(10);
                Trk.X2 := MMsToCoord(10 * i + 5); Trk.Y2 := MMsToCoord(10);
                Trk.Width := MMsToCoord(0.30);
                Trk.Layer := eTopLayer;
                Board.AddPCBObject(Trk);
            End;
        Finally
            PCBServer.PostProcess;
        End;
    End;
    """
    ast_ok = PascalParser(tokenize_pascal(ok_pas)).parse_program()
    b = MockBoard(sch_comps, sch_nets)
    DelphiInterpreter(ast_ok, b).run_entry()
    assert len(b.tracks) == 2 and abs(coord_to_mms(b.tracks[1].X2) - 25.0) < 1e-4

    print("SELF-TEST PASSED: 28 components, 20 nets, 18 footprints, 103 total / 76 connected pads, static & sandbox engines verified.")


def main() -> int:
    default_pcb_dir = Path(__file__).resolve().parent.parent / "PCB_Project"
    ap = argparse.ArgumentParser(description="Project AURORA PCB Automated Verification Suite")
    ap.add_argument("--pcb-dir", type=Path, default=default_pcb_dir)
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        run_self_test(args.pcb_dir)
        return 0

    report = run_full_verification(args.pcb_dir)
    all_errors = [e for errs in report["checks"].values() for e in errs]
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print("=== Project AURORA Automated PCB Verification ===")
        print(f"Ground Truth : {report['ground_truth']}")
        print(f"Board BBox   : {report['board_bbox_mm']} mm")
        print(f"Extracted    : {report['counts']}")
        for cname, cerrs in report["checks"].items():
            status = "PASS" if not cerrs else f"FAIL ({len(cerrs)})"
            print(f"  [{status}] {cname}")
            for e in cerrs[:25]:
                print(f"      - {e}")
            if len(cerrs) > 25:
                print(f"      ... and {len(cerrs) - 25} more")
        print(f"OVERALL: {'PASS' if not all_errors else f'FAIL ({len(all_errors)} errors)'}")
    return 0 if not all_errors else 1


if __name__ == "__main__":
    sys.exit(main())
