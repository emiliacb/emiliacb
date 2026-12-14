"""All dimensions of the assets (mm).  Single source of truth for geometry.

Class of object: Italian aluminium stovetop moka pot, 3-cup (about 130 ml), octagonal body,
black phenolic handle + knob, brass safety valve; plus a small clear-glass coffee cup
("pocillo").  Unbranded: no logo.

Source tags:  [S] retail data sheets (Bialetti-class 3-cup: ~160 mm tall, ~90 mm across the base,
              ~150 mm incl. handle, 130 ml, ~0.5 kg)  [A] assumed from standard construction.
"""
import math

# ------------------------------------------------------------------ pot: global
FLATS_ROT = 22.5            # [A] flats face +-X, +-Y. Handle on +X flat, spout on -X, valve on -Y flat
SEAM = 0.5                  # [A] visible gap boiler/collector (screwed joint, rubber-free)

# ------------------------------------------------------------------ boiler (lower chamber), cast aluminium
B_Z_TOP = 65.8              # [A] top face of the boiler rim
B_A_BOT = 44.74             # [S] apothem at z=0 of the straight taper (the base edge is rounded -> ~89 across flats, base ~90)
B_A_TOP = 34.5              # [A] apothem at the rim -> 69 mm across flats
B_WALL = 3.0                # [A] cast wall
B_FLOOR = 3.5               # [A] floor thickness
B_Z_CAV_TOP = 47.0          # [A] ceiling of the water chamber (underside of the funnel-seat web)
B_Z_SEAT = 50.0             # [A] top of the web = funnel seat
B_R_PASS = 28.0             # [A] passage through the web (funnel basket goes through)
B_R_BORE = 31.2             # [A] threaded counterbore (modelled plain, 0.2 clearance to spigot)
B_BASE_BEVEL = 2.0          # [A] bottom edge rounding
B_CORNER_BEVEL = 1.3        # [A] octagon corner rounding (polished cast)
B_RECESS_R = 33.0           # [A] shallow circular recess under the base
B_RECESS_D = 0.6

# ------------------------------------------------------------------ safety valve (brass)
V_Z = 47.5                  # [A] height on the front (-Y) flat
V_HEX_R = 6.0               # [A] circumradius of the hex flange (~10.4 across flats)
V_HEX_H = 3.0
V_BODY_R = 4.3
V_BODY_H = 6.2              # total protrusion from the facet
V_SINK = 0.6

# ------------------------------------------------------------------ collector (upper chamber), cast aluminium
C_Z_BOT = B_Z_TOP + SEAM    # 66.3
C_Z_TOP = 139.0             # [S] -> with lid and knob ~ 160 total
C_A_BOT = B_A_TOP           # same apothem at the seam
C_A_TOP = 45.0              # [S] ~90 across flats at the rim
C_WALL = 2.4                # [A]
C_Z_FLOOR = 74.0            # [A] floor of the coffee chamber
C_SPIGOT_R = 31.0           # [A] male thread (plain) goes inside B_R_BORE (0.2 clearance)
C_Z_SPIGOT_BOT = 51.8       # [A] bottom face of the spigot
C_R_DISH = 27.6             # [A] underside dish radius
C_Z_DISH_TOP = 64.0
C_Z_DISH_PEAK = 71.0
C_RISER_R = 5.0             # [A] riser tube outer radius
C_RISER_BORE = 2.4
C_RISER_TOP = 106.0
C_RISER_FLARE_R = 6.4
C_R_SEAT = 29.2             # [A] gasket seat recess in the spigot underside
C_Z_SEAT_TOP = 57.4
C_CORNER_BEVEL = 1.3
C_TOP_BEVEL = 0.5

# spout (opposite the handle, -X)
SP_Z0, SP_Z1 = 123.0, 139.0
SP_HALF_W = 13.0            # width of the beak where it leaves the wall (half)
SP_TIP_HALF_W = 5.5
SP_LEN = 13.0               # beyond the top-rim facet
SP_TIP_DROP = 2.2           # the pouring lip is lower than the rim
SP_CHANNEL_R = 5.0          # trough radius

# ------------------------------------------------------------------ funnel / filter plate / gasket
F_FLANGE_R = 29.8
F_FLANGE_T = 0.8
F_TOP_IN_R = 26.8           # funnel opening
F_CONE_BOT_R = 17.5
F_DEPTH = 24.0
F_WALL = 0.8
F_STEM_R, F_STEM_BORE = 4.6, 3.6
F_STEM_BOT = 9.0            # stem foot well above the boiler floor
P_R = 28.6                  # filter plate radius
P_T = 0.5
G_R_OUT, G_R_IN = 29.05, 26.1  # silicone gasket (0.15 clearance in its seat)
G_T = 5.9

# ------------------------------------------------------------------ lid + knob + hinge
L_Z0 = C_Z_TOP + 0.4        # skirt bottom (0.4 mm seam above the rim)
L_SKIRT_H = 4.2
L_DOME_H = 4.0              # dome rise over the skirt top
L_A = C_A_TOP + 0.25        # skirt apothem (slight overhang)
L_WALL = 1.3
L_LIP_DEPTH = 3.0           # locating lip under the lid
K_R_BASE, K_R_HEAD, K_H = 6.0, 10.5, 15.0     # knob (phenolic)
HINGE_X = 50.5
HINGE_Z = C_Z_TOP + 5.5
HINGE_PIN_R = 1.55
HINGE_HOLE_R = 1.8
EAR_T = 3.0                 # bracket ear thickness
LUG_T = 2.4                 # lid lug thickness
HINGE_GAP = 0.3

# ------------------------------------------------------------------ handle bracket + handle
BR_Z0, BR_Z1 = 104.0, 142.5   # strap along the +X facet
BR_HALF_W = 10.5
BR_T = 2.2
BR_OFFSET = 0.0                # strap touches facet (boss pad below)
PAD_T = 1.2
RIVET_R = 2.3
RIVET_ETA = 32.0               # strap rivets, along the facet from BR_Z0
HD_Z0, HD_Z1 = 100.0, 133.0    # head (phenolic sleeve over the strap)
HD_HALF_W = 12.5
HD_T = 15.0                    # head thickness measured from the facet
HANDLE_PATH = [(52.0, 116.0), (62.0, 120.0), (74.0, 118.0), (82.0, 108.0), (84.5, 93.0)]
HANDLE_PROFILE_HALF = (8.5, 12.0)   # (half thickness Y, half width in-plane) at the root
HANDLE_SCALE_END = 0.66
HRIVET_ETA = 26.0              # handle rivet position along the facet (eta from BR_Z0)
HRIVET_R = 2.0

# ------------------------------------------------------------------ glass cup (pocillo)
CUP_H = 62.0
CUP_R_RIM = 32.0
CUP_R_FOOT = 19.0
CUP_WALL = 2.2
CUP_BASE = 7.0              # thick glass base
CUP_RIM_R = 1.0
CUP_HANDLE_R = 3.4          # handle section radius (round)
CUP_HANDLE_Z = (49.0, 21.0)  # attach heights (upper, lower)
CUP_HANDLE_OUT = 21.0       # reach beyond the body
COFFEE_LEVEL = 51.0         # surface height of the coffee
CREMA_T = 1.4

# ------------------------------------------------------------------ derived helpers
def a_boiler(z):
    """apothem of the boiler skin at height z (straight taper)."""
    return B_A_BOT + (B_A_TOP - B_A_BOT) * z / B_Z_TOP


def a_collector(z):
    return C_A_BOT + (C_A_TOP - C_A_BOT) * (z - C_Z_BOT) / (C_Z_TOP - C_Z_BOT)


def facet_tilt_deg(a0, a1, dz):
    return math.degrees(math.atan2(a1 - a0, dz))
