"""Super Etendard - every dimension in one place (metres).

Body frame used by the generator (the aircraft is built LEVEL in this frame and
then pitched nose-up by PITCH about the main-wheel axle, see `to_world`):
  x  = distance aft of the radome tip (nose points to -X, tail to +X)
  y  = +Y is the aircraft's STARBOARD (right) side, -Y is PORT (left)
  z  = height; FRL is the fuselage reference line in the level frame.

Source tags:
  [W]  en/fr Wikipedia, aerospaceweb.org data sheet (length, span, height, area)
  [3V] measured on the aerospaceweb.org 3-view (refs/aw_schem_3view.gif):
       side view 17.0 px/m, plan/front view 17.7 px/m (scale set by length/span)
  [P]  measured or read on a photo in refs/ (see refs/SOURCES.md)
  [A]  assumed (no source; proportion or standard practice)
Revision 2 (this file): the first model was built from numbers only and its nose,
cockpit, intakes, fin, tailplane, wing planform, attitude and nose gear did not
match the aircraft. Every row changed in revision 2 says so (`r2`).
"""
import math

# ---- overall ------------------------------------------------------------
LENGTH = 14.31        # [W] radome tip to fin-tip trailing edge (rearmost point, [3V])
SPAN = 9.60           # [W]
HEIGHT = 3.86         # [W] ground to top of fin, in the static attitude
WING_AREA = 28.4      # [W]

# static attitude: the 3-view's ground line runs 4.1 deg nose-up through both
# tyres (long nose leg); photos on deck show the same nose-high stance.     r2
PITCH = 4.0           # [3V,P] deg nose-up, rotation about the main-wheel axle

# ---- fuselage stations: (x, half_width, z_top, z_bottom, z_maxwidth, n) --
# z relative to FRL; n = superellipse exponent.  Profile from the 3-view side
# view; widths from the plan view and the front-view radome diameter.     r2
FUS = [
    (0.000, 0.010, -0.250, -0.270, -0.260, 2.0),   # radome tip [P] r5: blunt parabolic radome r ~ (x/0.80)^0.5, tip 4.5 cm below the base centre
    (0.015, 0.041, -0.217, -0.301, -0.259, 2.0),
    (0.040, 0.067, -0.190, -0.326, -0.258, 2.0),
    (0.080, 0.095, -0.159, -0.352, -0.256, 2.0),
    (0.140, 0.125, -0.125, -0.380, -0.252, 2.0),
    (0.220, 0.157, -0.088, -0.408, -0.248, 2.0),
    (0.320, 0.190, -0.049, -0.435, -0.242, 2.0),
    (0.430, 0.220, -0.012, -0.459, -0.236, 2.0),
    (0.550, 0.249, 0.024, -0.482, -0.229, 2.0),
    (0.680, 0.277, 0.059, -0.503, -0.222, 2.0),
    (0.800, 0.300, 0.090, -0.520, -0.215, 2.0),   # radome base r5: 0.80 m long, 0.61 m tall, same section as the skin behind it (ara: no step)
    (1.000, 0.318, 0.125, -0.545, -0.210, 2.1),   # r5: slow growth behind the radome (ara, parked)
    (1.300, 0.350, 0.190, -0.570, -0.200, 2.2),
    (1.600, 0.375, 0.265, -0.575, -0.185, 2.25),
    (1.850, 0.400, 0.385, -0.580, -0.165, 2.3),    # windscreen base [3V,P]
    (2.450, 0.450, 0.500, -0.585, -0.130, 2.4),
    (3.300, 0.490, 0.545, -0.590, -0.100, 2.5),    # intake lip station [3V,P]
    (4.000, 0.510, 0.580, -0.625, -0.100, 2.5),    # canopy end [3V]
    (5.100, 0.530, 0.700, -0.675, -0.100, 2.5),
    (6.850, 0.550, 0.760, -0.600, -0.100, 2.45),
    (8.600, 0.550, 0.780, -0.530, -0.080, 2.4),
    (10.40, 0.520, 0.760, -0.470, -0.050, 2.3),
    (12.10, 0.470, 0.700, -0.400, 0.020, 2.2),
    (13.00, 0.432, 0.640, -0.300, 0.110, 2.1),
    (13.35, 0.415, 0.585, -0.245, 0.170, 2.05),    # jet-pipe exit [3V]
]
RADOME_END = 0.80     # r5 (ara, exact variant: radome longer and blunt, no shoulder behind it; was 0.70)
                      # [3V,P] black radome: short pointed cone, r ~ x^0.58 (r4; was a blunt dome)
FUS_END = 13.35       # [3V] tail pipe exit plane (fin tip overhangs it ~1 m)  r2
# dorsal spine: fairs the canopy back into the fuselage top (x, extra, half w) r2
SPINE = [(3.990, 0.0, 0.40), (4.035, 0.265, 0.40), (4.50, 0.215, 0.37), (5.10, 0.165, 0.34),
         (6.00, 0.090, 0.31), (6.85, 0.035, 0.29), (7.60, 0.0, 0.27)]

# ---- cockpit and canopy (whole cockpit moved 1.21 m forward)              r2
CK_DX = -1.21         # [3V] shift of the cockpit vs revision 1 (windscreen 3.06 -> 1.85)
SILL_Z = 0.36         # [3V,A] canopy sill above FRL
WS_X0 = 1.85          # [3V,P] windscreen base front
CK_X0, CK_X1 = 1.91, 4.03   # [3V] cockpit opening (open-top cut)
CK_TUB_X0, CK_TUB_X1 = 1.99, 3.71   # [A] tub front / aft bulkhead
CANOPY_GLASS_X1 = 3.74  # [A] glass ends; opaque canopy aft fairing to CK_X1
# canopy outer height above the sill at x (top at FRL+0.93, [3V])         r2
# r4f: windscreen front panel is FLAT, so its profile is a straight rake from the base to
# the bow (photos): 2.04 / 2.29 moved onto the line (was 0.20 / 0.37)
CANOPY = [(1.912, 0.085), (2.04, 0.174), (2.29, 0.348), (2.54, 0.455), (2.89, 0.495),
          (3.29, 0.505), (3.64, 0.500), (3.89, 0.49), (4.03, 0.485)]
WS_BOW_X = 2.35       # [P] windscreen / canopy arch
CANOPY_GLASS_T = 0.008  # [A] stretched acrylic

# ---- intakes (D-type, side) ---------------------------------------------  r2
INT_X0 = 3.20         # [P] lip station (r4: landing/parked/ara solved cameras give 3.1-3.3)
INT_X1 = 7.60         # [3V] trunk fairing blends into the fuselage over the wing root
INT_Z0, INT_Z1 = -0.29, 0.51    # [P] lip bottom/top (FRL), 0.80 m (r4: landing -0.29/+0.51, parked -0.30/+0.46, ara -0.25/+0.53)
INT_DEPTH = 0.33      # [3V,P,A] (r3, unused in r4: see INT_OUT)
INT_OUT = 0.46        # [P] r4: outer lip apex beyond the fuselage max half-width at the lip
                      # (landing photo, solved camera held out at 0.9 px); the lip is the
                      # WIDEST point of the cowl, which narrows behind it
INT_LIP_T = 0.030     # [P,A] lip thickness: a thin, crisp lip around a black opening
SPLITTER_GAP = 0.05   # [A] boundary-layer gap
SPLITTER_LEN = 0.16   # [P] plate runs only a little ahead of the lip
DUCT_X1 = 5.50        # [A] r4: deeper blind duct (was 4.75): the photos read black inside the lip

# ---- wing -----------------------------------------------------------------  r2
WING_Z = -0.10        # [3V] root chord plane (FRL): mid-low wing
W_ROOT_LE = 5.15      # [3V] LE at the centreline (plan view: 5.88 at the fuselage side)
W_ROOT_C = 4.07       # [3V,W] centreline chord (trapezoid area 28.4 m2)
W_TIP_C = 1.85        # [3V] streamwise tip chord (was 1.54)
W_SEMI = SPAN / 2
W_LE_SWEEP = 45.0     # [W,3V] leading-edge sweep (3-view 43.8 deg; was 49 deg)
W_TIP_LE = W_ROOT_LE + W_SEMI * math.tan(math.radians(W_LE_SWEEP))
W_FOLD_Y = 3.90       # [W] fold; folded span 7.8 m
W_FOLD_DEG = 100.0    # [P] r4d: folded outer panel, deg up from the wing plane (commons/c13); only with --folded
W_FOLD_HZ = 0.0       # hinge height above the chord plane
W_DT_Y = 3.10         # [3V] dogtooth (3-view notch at 3.16 m)
W_DT_EXT = 0.12       # [A] dogtooth chord extension
W_TC_ROOT, W_TC_TIP = 0.060, 0.050  # [A]
W_DIHEDRAL = -3.0     # [3V,P] anhedral (front view 3.4 deg; photos droop)   r2
SLAT_F = 0.13         # [A] LE droop flap chord fraction
FLAP_F = 0.715        # [A] double-slotted flap hinge fraction
FLAP_Y = (0.62, 2.55) # [A]
AIL_Y = (2.62, 3.86)  # [A]
W_GAP = 0.008         # [A] control-surface gap

# ---- fin and tailplane ----------------------------------------------------  r2
FIN_ROOT_Z = 0.78     # [3V] fuselage top line under the fin (FRL)
FIN_ROOT_LE = 9.22    # [P] r4c: measured fin-LE edge angles in ara, landing, parked, rear34, c04, underside (65 deg sweep); 3-view 10.0
FIN_ROOT_TE = 13.30   # [3V] TE meets the fuselage just ahead of the jet pipe
FIN_TIP_Z = FIN_ROOT_Z + 1.95   # [3V] 1.95 m above the fuselage top
FIN_TIP_C = 0.96      # [3V,P] (tip LE 13.35, tip TE 14.31)
FIN_TIP_LE = LENGTH - FIN_TIP_C
FIN_TIP_RISE = 0.10   # [P] r4c: tip line rises aft (TE top corner above the LE corner): ara, landing, underside,
                      # parked, top c09 put the TE corner 0.03-0.23 m above the r4 model, the LE corner -0.02
FIN_FILLET = [(0.55, 8.40), (0.70, 9.20), (0.80, 9.75), (0.92, 10.20)]   # [3V,A] (z, x)
FIN_TC = 0.055        # [A]
RUDDER_F = 0.70       # [A]
TP_Z = FIN_ROOT_Z + 0.45   # [3V,P] tailplane ~23 % up the fin (3-view 26 %, photos 16-20 %; was 35 %)
TP_ROOT_LE, TP_ROOT_C = 11.30, 1.45     # [3V]
TP_SEMI = 1.92        # [3V] tailplane span 3.84 m
TP_TIP_C = 0.95       # [3V] (tip TE ~14.2, almost the rearmost point)
TP_LE_SWEEP = 45.0    # [3V]
TP_TC = 0.050         # [A]
ELEV_F = 0.74         # [A]

# ---- engine exhaust -------------------------------------------------------
NOZZLE_R = 0.330      # [3V] Atar 8K-50 convergent nozzle exit radius        r2
NOZZLE_Z = 0.170      # [3V] (FRL)
PIPE_EXT = 0.40       # [P] r4f: the jet pipe protrudes 0.40 m aft of the rear-fuselage skin as a
                      # separate tube (underside photo of 3-A-209: pipe exit 24 px = 0.36 m aft of
                      # the model's at a camera error of 4-6 px near it; c04 side photo agrees, 0.28 m;
                      # after 0.30 the underside still left 12.6 px aft, so 0.40)

# ---- landing gear (parked, oleos at static compression) -------------------
MAIN_X = 8.35         # [P,A] main axle (photo 7.6-8.1, 3-view 8.85)
MAIN_Y = 1.75         # [3V] half track (track 3.50 m)
MAIN_R, MAIN_W = 0.330, 0.19   # [A] main tyre radius/width
NOSE_X = 2.85         # [P] nose axle
NOSE_R, NOSE_W = 0.205, 0.125  # [P,A] TWIN nose wheels on a trailing link     r2
NOSE_TRACK = 0.20     # [P] nose wheel centre-to-centre (r4: wheels almost touch, one hides the other in both 3/4 photos)
NOSE_LINK = 0.40      # [P] trailing link: leg axis this far ahead of the axle (r4: wheel clearly aft of the leg)

# ---- small items ----------------------------------------------------------  r2
PROBE = (0.76, 1.95)  # [P] r4: refuelling probe housing, a tube on the nose top whose rounded
                      # front stands just over the radome base ring (sem_04, user_photo_4, landing)
PROBE_R = 0.070       # [P] tube radius (~0.14 m dia.)
PROBE_Z = (0.150, 0.300)  # [P] tube axis above FRL at the front / rear end (r4b: front lowered 5 cm, parked + landing crops); the profile photo's
                      # top line rises 0.28 -> 0.32 -> 0.39 at x = 1.16 / 1.45 / 1.74 m
HOOK_X = (10.70, 12.95)  # [A] stowed tail hook
PYLON_Y = 2.50        # [P] inner wing pylons (r4: top camera c09 puts the tank axes at +-2.5 m; was 2.05 [A])
TANK_X0, TANK_L = 5.60, 4.50   # [P] drop-tank nose station and length (r4: ara 5.65, parked 5.6, underside 5.95, top c09 5.0; tail ara 10.2)
TANK_R = 0.25         # [P] tank max radius (user_photo_4 near tank about 0.5 m; c09/user_photo_5 0.3-0.45 m)
TANK_DZ = -0.45       # [P,A] tank axis below the wing chord plane at the pylon (parked -0.35, top c09 -0.75 +-0.2)
GUN_X = 3.95          # [P,A] 2 x DEFA 552 troughs below / behind the intakes

# ---- derived: level-frame heights and the world transform ------------------
# FRL is chosen so that the fin tip reaches HEIGHT after the nose-up pitch.
_A = math.radians(PITCH)
_TIP_X = FIN_TIP_LE + 0.5 * FIN_TIP_C
_TIP_TOP = FIN_TIP_Z + 0.055 + FIN_TIP_RISE / 2   # tip fairing radius above the (tilted) fin tip, mid-chord
FRL = (HEIGHT - MAIN_R + (_TIP_X - MAIN_X) * math.sin(_A)) / math.cos(_A) + MAIN_R - _TIP_TOP


def to_world(x, y, z):
    """level body frame -> world (nose-up PITCH about the main axle)."""
    ca, sa = math.cos(_A), math.sin(_A)
    dx, dz = x - MAIN_X, z - MAIN_R
    return (MAIN_X + dx * ca + dz * sa, y, MAIN_R - dx * sa + dz * ca)


def to_body(x, y, z):
    ca, sa = math.cos(_A), math.sin(_A)
    dx, dz = x - MAIN_X, z - MAIN_R
    return (MAIN_X + dx * ca - dz * sa, y, MAIN_R + dx * sa + dz * ca)


def dir_world(v):
    ca, sa = math.cos(_A), math.sin(_A)
    return (v[0] * ca + v[2] * sa, v[1], -v[0] * sa + v[2] * ca)


# body-frame axle heights so that every tyre touches z=0 after the pitch
MAIN_ZC = MAIN_R


def _nose_axle():
    # find body z such that world z of the axle = NOSE_R with body x = NOSE_X
    ca, sa = math.cos(_A), math.sin(_A)
    return MAIN_R + (NOSE_R - MAIN_R + (NOSE_X - MAIN_X) * sa) / ca


NOSE_ZC = _nose_axle()
