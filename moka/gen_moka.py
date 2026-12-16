#!/usr/bin/env python3
"""Parametric generator for the 3-cup octagonal moka pot -> Sculta-Pipe.

  python3 gen_moka.py [--lid DEG] [--coffee] [--only part,part] > moka.sculta

Built as manufactured (modeling-realistic-construction): pressure-cast aluminium
boiler and collector with real walls, machined male/female threads, deep-drawn
funnel, rubber gasket + perforated filter plate, cast handle tongue with a
phenolic handle held by a stainless screw, hinge pin through cast lugs, knob
screwed through the lid, nickel-plated safety valve threaded through a boss.
Part names are stable across poses: render scripts and audits rely on them.
"""
import argparse
import math
import sys

import materials as M
from geom import f, t3, l2, l3, oct_loft, oct_frustum_sections, rounded_octagon, \
    hex_grid, facet_frame, smooth_closed, ccw
import params as P

PARTS = ["boiler", "valve_body", "valve_pin", "funnel", "gasket", "filter_plate",
         "collector", "hinge_pin", "lid", "knob", "knob_screw", "handle", "handle_screw"]

# material set per part (gate: hollow / machined parts carry several materials)
PART_MATERIALS = {
    "boiler": ["alu_cast_satin", "alu_cast_raw", "alu_machined"],
    "valve_body": ["nickel_plated"],
    "valve_pin": ["steel_stainless"],
    "funnel": ["alu_sheet"],
    "gasket": ["rubber_nbr"],
    "filter_plate": ["alu_sheet"],
    "collector": ["alu_cast_satin", "alu_cast_raw", "alu_machined"],
    "hinge_pin": ["steel_stainless"],
    "lid": ["alu_cast_satin", "alu_cast_raw"],
    "knob": ["phenolic_black"],
    "knob_screw": ["steel_stainless"],
    "handle": ["phenolic_black"],
    "handle_screw": ["steel_stainless"],
    "coffee_upper": ["coffee"],
    "crema_upper": ["crema_foam"],
}

S = P.SEGS


def mat(name):
    return M.sculta(name)


# ------------------------------------------------------------------------- boiler

def boiler():
    out = []
    secs = oct_frustum_sections(0.0, P.B_H, P.B_A0 + (P.B_A0 - P.B_A1) * 0.0, P.B_A1,
                                P.B_RC, P.B_RBOT, P.B_RTOP)
    out.append(f"_b_out = {oct_loft(secs, P.N_ARC)}\n  | {mat('alu_cast_satin')}")
    # neck: machined cylinder + male thread
    neck_h = P.NECK_TOP - (P.B_H - 2.0)
    out.append(f"_b_thread = thread({f(P.NECK_R - 0.05)}, {f(P.NECK_R + P.THREAD_H)}, "
               f"{f(P.THREAD_P)}, {P.THREAD_TURNS}) | move(0, 0, {f(P.THREAD_Z0)})")
    out.append(f"_b_neck = cyl({f(P.NECK_R)}, {f(neck_h)}, segs={S}, z0={f(P.B_H - 2.0)})\n"
               f"  | add(_b_thread)\n  | {mat('alu_machined')}")
    # valve boss, perpendicular to the facet
    p, n = facet_frame(P.VALVE_AZ, P.B_A0, P.B_A1, 0.0, P.B_H, P.VALVE_Z)
    tilt = math.degrees(math.atan2(-n[2], math.hypot(n[0], n[1])))  # facet lean
    boss_len = P.VALVE_BOSS_OUT + P.B_WALL + 1.0
    # build along +X at the origin, lean, turn to azimuth, move onto the facet
    c = [p[i] + n[i] * (P.VALVE_BOSS_OUT - boss_len / 2) for i in range(3)]
    out.append(f"_b_boss = cyl({f(P.VALVE_BOSS_R)}, {f(boss_len)}, segs=64, axis=x)\n"
               f"  | rot(0, {f(tilt)}, 0) | rot(0, 0, {f(P.VALVE_AZ)}) | move({f(c[0])}, {f(c[1])}, {f(c[2])})\n"
               f"  | {mat('alu_cast_satin')}")
    # cavity: octagonal (follows the outside at wall thickness) + neck bore; carries raw
    a_in0 = P.B_A0 - P.B_WALL
    a_in1 = P.B_A1 - P.B_WALL
    z_top = P.B_CAV_TOP
    a_top = a_in0 + (a_in1 - a_in0) * z_top / P.B_H
    cav = [(P.B_FLOOR, a_in0 + (a_in1 - a_in0) * P.B_FLOOR / P.B_H - 1.2, 0.9),
           (P.B_FLOOR + 1.2, a_in0 + (a_in1 - a_in0) * (P.B_FLOOR + 1.2) / P.B_H, 1.4),
           (z_top - 1.5, a_top + (a_in1 - a_in0) * -1.5 / P.B_H, 1.4),
           (z_top, a_top - 1.5, 1.0)]
    out.append(f"_b_cav = {oct_loft(cav, P.N_ARC)}\n"
               f"  | add(cyl({f(P.NECK_BORE)}, 30, segs={S}, z0={f(z_top - 2.0)}))\n"
               f"  | {mat('alu_cast_raw')}")
    # tapped hole for the valve, through boss and wall
    hc = [p[i] - n[i] * 3.0 for i in range(3)]
    out.append(f"_b_vhole = cyl(2.6, 14, segs=48, axis=x)\n"
               f"  | rot(0, {f(tilt)}, 0) | rot(0, 0, {f(P.VALVE_AZ)}) | move({f(hc[0])}, {f(hc[1])}, {f(hc[2])})\n"
               f"  | {mat('alu_machined')}")
    out.append("boiler = _b_out\n  | add(_b_neck)\n  | add(_b_boss)\n  | cut(_b_cav)\n  | cut(_b_vhole)")
    return out



def _valve_frame():
    p, n = facet_frame(P.VALVE_AZ, P.B_A0, P.B_A1, 0.0, P.B_H, P.VALVE_Z)
    tilt = math.degrees(math.atan2(-n[2], math.hypot(n[0], n[1])))
    return p, n, tilt


def _on_valve_axis(expr, s, p, n, tilt):
    """Place a solid built along +X (centred at x=0) at distance s along the valve axis."""
    c = [p[i] + n[i] * s for i in range(3)]
    return (f"{expr}\n  | rot(0, {f(tilt)}, 0) | rot(0, 0, {f(P.VALVE_AZ)})"
            f" | move({f(c[0])}, {f(c[1])}, {f(c[2])})")


def valve():
    """Nickel-plated brass safety valve: shank through the boss, hex, cap; steel pin."""
    p, n, tilt = _valve_frame()
    out = []
    s0 = P.VALVE_BOSS_OUT                       # boss face
    shank_l = s0 + P.B_WALL + P.VALVE_SHANK_IN
    hex_r = P.VALVE_HEX_AF / 2 / math.cos(math.radians(30))
    out.append("_v_shank = " + _on_valve_axis(
        f"cyl(2.4, {f(shank_l)}, segs=48, axis=x)", s0 - shank_l / 2 + 0.1, p, n, tilt))
    out.append("_v_hex = " + _on_valve_axis(
        f"cyl({f(hex_r)}, {f(P.VALVE_HEX_T)}, segs=6, axis=x) | bevel(sharp, 0.35, segs=2)",
        s0 + P.VALVE_HEX_T / 2 - 0.001, p, n, tilt))
    cap_s = s0 + P.VALVE_HEX_T + P.VALVE_CAP_T / 2 - 0.2
    out.append("_v_cap = " + _on_valve_axis(
        f"cyl({f(P.VALVE_CAP_R)}, {f(P.VALVE_CAP_T)}, segs=64, axis=x) | bevel(sharp, 0.6, segs=3)",
        cap_s, p, n, tilt))
    out.append("_v_bore = " + _on_valve_axis(
        f"cyl({f(P.VALVE_PIN_R + 0.2)}, 20, segs=32, axis=x)", s0 + 4.0, p, n, tilt))
    out.append(f"valve_body = _v_shank | add(_v_hex) | add(_v_cap) | cut(_v_bore)\n  | {mat('nickel_plated')}")
    pin_l = P.VALVE_HEX_T + P.VALVE_CAP_T + P.VALVE_PIN_OUT + 1.0
    pin_s = s0 + P.VALVE_HEX_T + P.VALVE_CAP_T + P.VALVE_PIN_OUT - pin_l / 2 - 0.2
    out.append("valve_pin = " + _on_valve_axis(
        f"cyl({f(P.VALVE_PIN_R)}, {f(pin_l)}, segs=32, axis=x) | bevel(sharp, 0.25, segs=2)",
        pin_s, p, n, tilt) + f"\n  | {mat('steel_stainless')}")
    return out


# ------------------------------------------------------------------------- funnel

def funnel():
    t = P.F_T
    outer = [(0, P.F_STEM_Z0), (P.F_STEM_R, P.F_STEM_Z0), (P.F_STEM_R, P.F_CONE_Z),
             (P.F_BASKET_R, P.F_PLATE_Z - 0.6), (P.F_BASKET_R, P.NECK_TOP),
             (P.F_FLANGE_R, P.NECK_TOP), (P.F_FLANGE_R, P.NECK_TOP + t), (0, P.NECK_TOP + t)]
    up = [(0, P.F_PLATE_Z + t), (P.F_BASKET_R - t, P.F_PLATE_Z + t),
          (P.F_BASKET_R - t, P.NECK_TOP + 10), (0, P.NECK_TOP + 10)]
    low = [(0, P.F_STEM_Z0 - 5), (P.F_STEM_R - t, P.F_STEM_Z0 - 5), (P.F_STEM_R - t, P.F_CONE_Z + 0.4),
           (P.F_BASKET_R - t, P.F_PLATE_Z), (0, P.F_PLATE_Z)]
    holes = hex_grid(P.F_HOLE_PITCH, P.F_HOLE_RMAX)
    at = l3([(x, y, P.F_PLATE_Z + t / 2) for x, y in holes])
    return [
        f"_f_out = revolve({l2(outer)}, segs={S})",
        f"_f_up = revolve({l2(up)}, segs={S})",
        f"_f_low = revolve({l2(low)}, segs={S})",
        f"funnel = _f_out | cut(_f_up) | cut(_f_low)\n  | cut(cyl({f(P.F_HOLE_R)}, 3, segs=12), at={at})\n"
        f"  | {mat('alu_sheet')}",
    ]


# ------------------------------------------------------------------------- gasket + plate

def gasket():
    r0, r1, z0, z1 = P.G_R0, P.G_R1, P.G_Z0, P.G_Z1
    e = 0.6  # moulded edge round
    prof = [(r0 + e, z0), (r1 - e, z0), (r1, z0 + e), (r1, z1 - e), (r1 - e, z1),
            (r0 + e, z1), (r0, z1 - e), (r0, z0 + e)]
    # revolve fills to the axis -> outer solid minus bore
    solid = [(0, z0), (r1 - e, z0), (r1, z0 + e), (r1, z1 - e), (r1 - e, z1), (0, z1)]
    bore = [(0, z0 - 1), (r0, z0 - 1), (r0, z0 + e), (r0 + e, z0 + 0.0001), (r0 + e, z0 - 1)]
    _ = prof
    return [
        f"_g_solid = revolve({l2(solid)}, segs={S})",
        f"_g_bore = revolve({l2([(0, z0 - 1), (r0 + e, z0 - 1), (r0 + e, z0), (r0, z0 + e), (r0, z1 - e), (r0 + e, z1), (r0 + e, z1 + 1), (0, z1 + 1)])}, segs={S})",
        f"gasket = _g_solid | cut(_g_bore)\n  | {mat('rubber_nbr')}",
    ]


def filter_plate():
    holes = hex_grid(P.FP_HOLE_PITCH, P.FP_HOLE_RMAX)
    z0 = P.FP_Z0
    at = l3([(x, y, z0 + P.FP_T / 2) for x, y in holes])
    return [
        f"filter_plate = cyl({f(P.FP_R)}, {f(P.FP_T)}, segs={S}, z0={f(z0)})\n"
        f"  | cut(cyl({f(P.FP_HOLE_R)}, 2, segs=10), at={at})\n  | {mat('alu_sheet')}",
    ]


# ------------------------------------------------------------------------- collector

def _spout_sections(x0, x1, inset, n_sec, n_pts, top_extra):
    secs = []
    for j in range(n_sec + 1):
        s = j / n_sec
        x = x0 + (x1 - x0) * s
        x_root = P.C_A1 - 5.0
        so = min(max((x - x_root) / (P.SP_TIP_X - x_root), 0.0), 1.0)
        hw = P.SP_TIP_HW + (P.SP_ROOT_HW - P.SP_TIP_HW) * (1 - so) ** 1.25
        x_rise = P.L_A + 0.6                 # clear of the lid edge
        rise = min(max((x - x_rise) / (P.SP_TIP_X - x_rise), 0.0), 1.0)
        vt = P.C_TOP + (P.SP_TIP_Z - P.C_TOP) * rise ** 1.4
        vb = P.SP_DROP_Z + (P.SP_TIP_Z - 2.4 - P.SP_DROP_Z) * so ** 0.75
        hw_i = max(hw - inset, 0.35)
        vb_i = vb + inset
        pts = []
        for i in range(n_pts + 1):
            u = -1.0 + 2.0 * i / n_pts
            pts.append((u * hw_i, vb_i + (vt - vb_i) * abs(u) ** 1.35))
        pts.append((hw_i, vt + top_extra))
        pts.append((-hw_i, vt + top_extra))
        secs.append((x, pts))
    return secs


def _loft_along_x(secs):
    body = ",".join(f"({f(x)},{l2(pts)})" for x, pts in secs)
    return f"loft([{body}]) | rot(90, 0, 90)"


def collector():
    out = []
    secs = oct_frustum_sections(P.C_Z0, P.C_TOP, P.C_A0, P.C_A1, P.C_RC, P.C_RBOT, P.C_RTOP)
    out.append(f"_c_out = {oct_loft(secs, P.N_ARC)}\n  | {mat('alu_cast_satin')}")
    # spout: V-section beak lofted along +X, merged into the front facet
    out.append(f"_c_spout = {_loft_along_x(_spout_sections(P.C_A1 - 6.6, P.SP_TIP_X, 0.0, 14, 16, 0.0))}\n"
               f"  | {mat('alu_cast_satin')}")
    # handle tongue + two hinge lugs (cast with the body)
    x_in = -36.5
    tg_len = -P.TG_X + x_in
    out.append(f"_c_tongue = box({f(-P.TG_X + x_in)}, {f(2 * P.TG_HW)}, {f(P.TG_Z1 - P.TG_Z0)}, "
               f"at=({f((P.TG_X - x_in) / 2 + x_in)}, 0, {f((P.TG_Z0 + P.TG_Z1) / 2)}))\n"
               f"  | bevel(vertical, 1.2, segs=2)")
    _ = tg_len
    lug_top = P.HG_Z
    lug_in = -(P.L_A + 0.6)              # 0.6 clear of the lid edge (lid swings past it)
    out.append(f"_c_lugblock = box({f(lug_in - P.TG_X)}, {f(2 * P.TG_HW)}, {f(lug_top - P.TG_Z1 + 1.0)}, "
               f"at=({f((P.TG_X + lug_in) / 2)}, 0, {f((lug_top + P.TG_Z1 - 1.0) / 2)}))")
    out.append(f"_c_lugcyl = cyl({f(P.HG_KNUCKLE_R)}, {f(2 * P.TG_HW)}, segs=64, axis=y, "
               f"at=({f(P.HG_X)}, 0, {f(P.HG_Z)}))")
    out.append(f"_c_bracket = _c_tongue | add(_c_lugblock) | add(_c_lugcyl)\n  | {mat('alu_cast_satin')}")
    # interior of the coffee chamber (+ spout channel), as-cast
    a_in0 = P.C_A0 - P.C_WALL
    a_in1 = P.C_A1 - P.C_WALL
    zf = P.C_FLOOR_Z1

    def a_in(z):
        return a_in0 + (a_in1 - a_in0) * (z - P.C_Z0) / (P.C_TOP - P.C_Z0)
    cav = [(zf, a_in(zf) - 1.4, 0.8), (zf + 1.4, a_in(zf + 1.4), 1.4),
           (P.C_TOP + 8.0, a_in(P.C_TOP + 8.0), 1.4)]
    out.append(f"_c_cav = {oct_loft(cav, P.N_ARC)}\n"
               f"  | add({_loft_along_x(_spout_sections(P.C_A1 - 12.6, P.SP_TIP_X + 1.5, 1.9, 14, 16, 16.0))})\n"
               f"  | {mat('alu_cast_raw')}")
    # central column (cast), its bore through the floor
    col = [(0, zf - 0.5), (P.COL_R + 1.6, zf - 0.5), (P.COL_R + 1.6, zf), (P.COL_R, zf + 1.6),
           (P.COL_R, P.COL_TOP - 0.6), (P.COL_R - 0.6, P.COL_TOP), (0, P.COL_TOP)]
    out.append(f"_c_col = revolve({l2(col)}, segs=64)\n  | {mat('alu_cast_raw')}")
    bore = [(0, P.C_PLENUM_Z - 2.0), (P.COL_BORE, P.C_PLENUM_Z - 2.0), (P.COL_BORE, P.COL_TOP - 0.9),
            (P.COL_BORE + 0.9, P.COL_TOP + 0.001), (P.COL_BORE + 0.9, P.COL_TOP + 3), (0, P.COL_TOP + 3)]
    out.append(f"_c_colbore = revolve({l2(bore)}, segs=64)\n  | {mat('alu_cast_raw')}")
    # skirt bore (gasket seat) with the conical plenum under the floor; machined
    low = [(0, P.C_Z0 - 3.0), (P.C_BORE_R, P.C_Z0 - 3.0), (P.C_BORE_R, P.C_FLOOR_Z0),
           (P.FP_R + 0.6, P.C_FLOOR_Z0), (P.COL_BORE + 1.0, P.C_PLENUM_Z), (0, P.C_PLENUM_Z)]
    out.append(f"_c_low = revolve({l2(low)}, segs={S})\n  | {mat('alu_machined')}")
    z_start = P.THREAD_Z0 - P.THREAD_P           # same helix phase as the male thread
    turns = (P.NECK_TOP + 0.5 - z_start) / P.THREAD_P
    out.append(f"_c_thread = thread({f(P.C_BORE_R - 0.05)}, {f(P.C_THREAD_R)}, {f(P.THREAD_P)}, {f(turns)})"
               f" | move(0, 0, {f(z_start)})\n  | {mat('alu_machined')}")
    # hinge: slot for the lid knuckle, pin hole; tapped hole for the handle screw
    slot_w = 2 * P.HG_LUG_Y0
    slot_x1 = -(P.L_A + 0.3)
    slot_x0 = P.HG_X - 4.5
    out.append(f"_c_slot = box({f(slot_x1 - slot_x0)}, {f(slot_w)}, 10, "
               f"at=({f((slot_x0 + slot_x1) / 2)}, 0, {f(P.C_TOP - 0.4 + 5)}))\n"
               f"  | {mat('alu_cast_raw')}")
    out.append(f"_c_pinhole = cyl({f(P.HG_PIN_R + 0.12)}, 14, segs=32, axis=y, at=({f(P.HG_X)}, 0, {f(P.HG_Z)}))\n"
               f"  | {mat('alu_machined')}")
    hole_end = -(P.C_A0 + (P.C_A1 - P.C_A0) * (P.H_SCREW_Z - P.C_Z0) / (P.C_TOP - P.C_Z0)) + P.C_WALL - 1.2
    out.append(f"_c_screwhole = cyl(2.0, {f(hole_end - P.TG_X + 2.0)}, segs=32, axis=x, "
               f"at=({f((hole_end + P.TG_X - 2.0) / 2)}, 0, {f(P.H_SCREW_Z)}))\n"
               f"  | {mat('alu_machined')}")
    out.append(f"_c_toothslot = box(4.2, 5.2, 5.4, at=({f(P.TG_X + 1.6)}, 0, {f(P.TG_Z0 + 5.5)}))\n"
               f"  | {mat('alu_cast_raw')}")
    out.append("collector = _c_out\n  | add(_c_spout)\n  | add(_c_bracket)\n  | cut(_c_cav)\n"
               "  | add(_c_col)\n  | cut(_c_colbore)\n  | cut(_c_low)\n  | cut(_c_thread)\n"
               "  | cut(_c_slot)\n  | cut(_c_pinhole)\n  | cut(_c_screwhole)\n  | cut(_c_toothslot)")
    return out


def hinge_pin():
    return [f"hinge_pin = cyl({f(P.HG_PIN_R)}, {f(P.HG_PIN_L)}, segs=32, axis=y, at=({f(P.HG_X)}, 0, {f(P.HG_Z)}))\n"
            f"  | bevel(sharp, 0.35, segs=2)\n  | {mat('steel_stainless')}"]


# ------------------------------------------------------------------------- lid, knob

def _lid_pose(deg):
    if abs(deg) < 1e-9:
        return ""
    return (f"\n  | move({f(-P.HG_X)}, 0, {f(-P.HG_Z)}) | rot(0, {f(-deg)}, 0)"
            f" | move({f(P.HG_X)}, 0, {f(P.HG_Z)})")


def lid(deg):
    z0, t = P.L_Z0, P.L_T
    ztop = z0 + t + P.L_DOME
    top = [(z0, P.L_A - 0.5, P.L_RC - 0.5), (z0 + 0.5, P.L_A, P.L_RC),
           (z0 + t - 0.45, P.L_A, P.L_RC), (z0 + t, P.L_A - 0.55, P.L_RC - 0.4),
           (ztop - 0.25, 11.2, 1.6), (ztop, 10.6, 1.2)]
    lip = [(z0 - P.L_LIP_H, P.L_LIP_A - 0.4, 2.0), (z0 - P.L_LIP_H + 0.4, P.L_LIP_A, 2.4),
           (z0 + 0.3, P.L_LIP_A, 2.4)]
    under = [(z0 - P.L_LIP_H - 1.0, P.L_LIP_A - 1.4, 1.2), (z0 + 0.4, P.L_LIP_A - 1.4, 1.2),
             (ztop - t, 10.0, 1.0)]
    knuckle_x0 = -P.L_A + 0.6
    out = [
        f"_l_top = {oct_loft(top, P.N_ARC)}",
        f"_l_lip = {oct_loft(lip, P.N_ARC)}",
        f"_l_tab = box({f(abs(P.HG_X - knuckle_x0))}, {f(2 * P.HG_LUG_Y0 - 2 * 0.3)}, {f(t)}, "
        f"at=({f((P.HG_X + knuckle_x0) / 2)}, 0, {f(z0 + t / 2)}))",
        f"_l_knuckle = cyl({f(P.HG_KNUCKLE_R - 0.2)}, {f(2 * P.HG_LUG_Y0 - 0.6)}, segs=64, axis=y, "
        f"at=({f(P.HG_X)}, 0, {f(P.HG_Z)}))",
        f"_l_under = {oct_loft(under, P.N_ARC)}\n  | {mat('alu_cast_raw')}",
        f"_l_pinhole = cyl({f(P.HG_PIN_R + 0.2)}, 8, segs=32, axis=y, at=({f(P.HG_X)}, 0, {f(P.HG_Z)}))\n"
        f"  | {mat('alu_cast_raw')}",
        f"_l_screwhole = cyl(2.1, 12, segs=32, at=(0, 0, {f(ztop)}))\n  | {mat('alu_cast_raw')}",
        f"lid = _l_top | add(_l_lip) | add(_l_tab) | add(_l_knuckle)\n  | {mat('alu_cast_satin')}\n"
        f"  | cut(_l_under) | cut(_l_pinhole) | cut(_l_screwhole)" + _lid_pose(deg),
    ]
    return out


def knob(deg):
    ztop = P.L_Z0 + P.L_T + P.L_DOME
    z0 = ztop - 0.001
    h, ch = P.KN_H, P.KN_CH
    secs = [(z0, P.KN_A0 - 0.6, 1.2), (z0 + 0.6, P.KN_A0, 1.8),
            (z0 + h - ch, P.KN_A1, 2.0), (z0 + h - ch * 0.35, P.KN_A1 - ch * 0.55, 1.6),
            (z0 + h, P.KN_A1 - ch, 1.0)]
    return [
        f"_k_body = {oct_loft(secs, P.N_ARC, 0.0)}",
        f"knob = _k_body | cut(cyl(2.0, 9.0, segs=32, z0={f(z0 - 1)}))\n  | {mat('phenolic_black')}"
        + _lid_pose(deg),
        # M4 pan-head screw from under the lid into the knob
        f"_ks_head = cyl(3.5, 2.4, segs=48, z0={f(ztop - P.L_T - 2.4 + 0.001)}) | bevel(bottom_rim, 0.8, segs=3)",
        f"knob_screw = _ks_head | add(cyl(1.9, {f(P.KS_SHANK_L)}, segs=32, z0={f(ztop - P.L_T - 0.1)}))\n"
        f"  | {mat('steel_stainless')}" + _lid_pose(deg),
    ]


# ------------------------------------------------------------------------- handle

def offset_poly(pts, d):
    """Offset a closed CCW polygon by d (positive = outward), mitred."""
    n = len(pts)
    out = []
    for i in range(n):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
        e0 = (p1[0] - p0[0], p1[1] - p0[1])
        e1 = (p2[0] - p1[0], p2[1] - p1[1])
        n0 = (e0[1], -e0[0])
        n1 = (e1[1], -e1[0])
        l0 = math.hypot(*n0) or 1.0
        l1 = math.hypot(*n1) or 1.0
        n0 = (n0[0] / l0, n0[1] / l0)
        n1 = (n1[0] / l1, n1[1] / l1)
        b = (n0[0] + n1[0], n0[1] + n1[1])
        lb = math.hypot(*b) or 1.0
        b = (b[0] / lb, b[1] / lb)
        c = max(b[0] * n0[0] + b[1] * n0[1], 0.35)
        out.append((p1[0] + b[0] * d / c, p1[1] + b[1] * d / c))
    return out


def handle_outline():
    """Side silhouette (x, z) of the phenolic handle and its finger opening."""
    xa = P.TG_X - P.CLR                 # attach face, 0.2 off the tongue
    top = P.TG_Z1 - 0.4
    bot = P.TG_Z0 + 0.6
    outer = [(xa, bot + 4.5), (xa, top - 4.0), (xa - 0.9, top - 1.0), (xa - 3.2, top + 0.8),
             (xa - 8.0, top + 1.6), (xa - 16, top + 2.0), (xa - 23.5, top + 1.3), (xa - 28.6, top - 2.2),
             (xa - 31.4, top - 11.0), (xa - 32.2, top - 26.0), (xa - 31.0, top - 37.0),
             (xa - 27.4, bot - 2.2), (xa - 20.0, bot - 4.0), (xa - 11.0, bot - 3.6),
             (xa - 4.6, bot - 2.2), (xa - 1.2, bot + 0.6)]
    hole = [(xa - 7.2, top - 8.6), (xa - 15.5, top - 7.4), (xa - 22.4, top - 9.8),
            (xa - 24.6, top - 18.0), (xa - 24.2, top - 29.5), (xa - 21.4, top - 36.2),
            (xa - 13.5, top - 37.8), (xa - 8.4, top - 36.2), (xa - 7.2, top - 28.0),
            (xa - 7.2, top - 16.0)]
    o = ccw(smooth_closed(outer, 3))
    h = ccw(smooth_closed(hole, 3))
    for poly, d in ((o, -P.H_CH), (h, P.H_CH + 1.0)):
        assert_simple(offset_poly(poly, d), "handle chamfer offset")
    return o, h, xa, top, bot


def assert_simple(pts, what):
    """Fail in the generator, not in Sculta, if an offset outline crosses itself."""
    n = len(pts)

    def cross(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        for j in range(i + 2, n):
            if (j + 1) % n == i:
                continue
            c, d = pts[j], pts[(j + 1) % n]
            if (cross(a, b, c) * cross(a, b, d) < 0) and (cross(c, d, a) * cross(c, d, b) < 0):
                raise SystemExit(f"{what}: outline self-intersects near {a} / {c}")


def _loft_along_y(secs):
    """Loft sections given as (y, [(x, z), ...]); local z -> world -y."""
    body = ",".join(f"({f(-y)},{l2(pts)})" for y, pts in sorted(secs, key=lambda t: -t[0]))
    return f"loft([{body}]) | rot(90, 0, 0)"


def handle():
    o, h, xa, top, bot = handle_outline()
    w, ch = P.H_W, P.H_CH
    outer = [(-w / 2, offset_poly(o, -ch)), (-w / 2 + ch, o), (w / 2 - ch, o), (w / 2, offset_poly(o, -ch))]
    e = 1.0
    hole = [(-w / 2 - e, offset_poly(h, ch + e)), (-w / 2 + ch, h), (w / 2 - ch, h),
            (w / 2 + e, offset_poly(h, ch + e))]
    # where the screw axis leaves the back of the top arm
    zs = P.H_SCREW_Z
    back = min(x for x, z in o if abs(z - zs) < 2.5)
    seat = back + 4.2                    # counterbore depth 4.2
    hole_end = -(P.C_A0 + (P.C_A1 - P.C_A0) * (zs - P.C_Z0) / (P.C_TOP - P.C_Z0)) + P.C_WALL - P.H_SCREW_TIP
    out = [
        f"_h_body = {_loft_along_y(outer)}",
        f"_h_hole = {_loft_along_y(hole)}",
        # locating tooth into the tongue slot (bottom joint, hidden)
        f"_h_tooth = box(3.6, 4.6, 4.8, at=({f(xa + 0.2 - 1.6)}, 0, {f(P.TG_Z0 + 5.5)}))",
        f"_h_cbore = cyl(4.0, 14, segs=48, axis=x, at=({f(seat - 7.0)}, 0, {f(zs)}))",
        f"_h_shankhole = cyl(2.15, {f(xa - seat + 2.0)}, segs=32, axis=x, at=({f((xa + seat) / 2)}, 0, {f(zs)}))",
        f"handle = _h_body | cut(_h_hole) | add(_h_tooth) | cut(_h_cbore) | cut(_h_shankhole)\n"
        f"  | {mat('phenolic_black')}",
        # M4 pan-head screw: head in the counterbore, shank through the handle into the tongue
        f"_hs_head = cyl(3.5, 2.6, segs=48, axis=x, at=({f(seat - 1.3 + 0.001)}, 0, {f(zs)}))"
        f" | bevel(sharp, 0.7, segs=3)",
        f"handle_screw = _hs_head | add(cyl({f(P.H_SCREW_R)}, {f(hole_end - seat + 1.0)}, segs=32, axis=x, "
        f"at=({f((hole_end + seat - 1.0) / 2)}, 0, {f(zs)})))\n  | {mat('steel_stainless')}",
    ]
    return out


# ------------------------------------------------------------------------- brewed coffee

def coffee_upper(level=P.C_FLOOR_Z1 + 24.0):   # ~90 ml brewed, column top still dry
    zf = P.C_FLOOR_Z1
    a_in0 = P.C_A0 - P.C_WALL
    a_in1 = P.C_A1 - P.C_WALL

    def a_in(z):
        return a_in0 + (a_in1 - a_in0) * (z - P.C_Z0) / (P.C_TOP - P.C_Z0)
    g = 0.15
    secs = [(zf + g, a_in(zf) - 1.4 - g, 0.8), (zf + 1.4, a_in(zf + 1.4) - g, 1.3),
            (level, a_in(level) - g, 1.3)]
    # light moka "crema": a foam film over the whole surface, 0.1 mm above the liquid
    z0, z1 = level + 0.1, level + 1.3
    foam = [(z0, a_in(z0) - g, 1.3), (z1, a_in(z1) - g, 1.3)]
    return [f"coffee_upper = {oct_loft(secs, P.N_ARC)}\n"
            f"  | cut(cyl({f(P.COL_R + 1.6 + g)}, 10, segs=64, z0={f(zf - 2)}))\n"
            f"  | cut(cyl({f(P.COL_R + g)}, 40, segs=64, z0={f(zf)}))\n  | {mat('coffee')}",
            f"crema_upper = {oct_loft(foam, P.N_ARC)}\n"
            f"  | cut(cyl({f(P.COL_R + g)}, 10, segs=64, z0={f(z0 - 1)}))\n  | {mat('crema_foam')}"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lid", type=float, default=P.LID_OPEN_DEG, help="lid opening angle (deg)")
    ap.add_argument("--coffee", action="store_true", help="brewed coffee in the collector")
    ap.add_argument("--only", default="", help="comma list of part builders")
    ap.add_argument("--explode", type=float, default=None,
                    help="disassembly pose at this time (s) of explode.py's timeline")
    a = ap.parse_args()
    lines = ['units("mm")', "# generated by gen_moka.py -- do not edit"]
    builders = {"boiler": boiler, "valve": valve, "funnel": funnel, "gasket": gasket,
                "filter_plate": filter_plate, "collector": collector, "hinge_pin": hinge_pin,
                "lid": lambda: lid(a.lid), "knob": lambda: knob(a.lid), "handle": handle}
    if a.coffee:
        builders["coffee_upper"] = coffee_upper
    only = [s for s in a.only.split(",") if s] or list(builders)
    for name in only:
        lines.append(f"# ---- {name}")
        lines += builders[name]()
    if a.explode is not None:
        lines = explode_pose(lines, a.explode)
    sys.stdout.write("\n".join(lines) + "\n")


def explode_pose(lines, t):
    """Append each part's disassembly ops (explode.py, the same ones the video uses) to
    the statement that defines the part."""
    import explode as X
    out = []
    for stmt in lines:
        name = stmt.split(" = ", 1)[0] if " = " in stmt else ""
        if name in PARTS:
            ops = X.pose(name, t)
            if ops:
                stmt += "\n  | " + X.fmt_ops(ops)
        out.append(stmt)
    return out


if __name__ == "__main__":
    main()
