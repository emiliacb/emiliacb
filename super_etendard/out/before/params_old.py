"""Super Etendard - every dimension in one place (metres).

Station frame used by the generator:
  x  = distance aft of the pitot tip (nose points to -X, tail to +X)
  y  = +Y is the aircraft's STARBOARD (right) side, -Y is PORT (left)
  z  = height above the ground; the aircraft rests on its tyres at z = 0.

Every row carries a source:  [W] = en/fr Wikipedia infobox,
[D] = published description (dogtooth, fold halfway along dogtooth, cruciform
tail with the tailplane mid-mounted on the fin, D-intakes with short splitter
plates, retractable nose probe), [A] = assumed from proportions.
"""

# ---- overall ------------------------------------------------------------
LENGTH = 14.31        # [W] pitot tip to rearmost point
SPAN = 9.60           # [W]
HEIGHT = 3.86         # [W] ground to fin tip
WING_AREA = 28.4      # [W] (generator reproduces ~28.5 m2 trapezoid)
SWEEP_QC = 45.0       # [W] quarter-chord sweep, deg

FRL = 1.30            # [A] fuselage reference line height above ground

# ---- fuselage stations: (x, half_width, z_top, z_bottom, z_maxwidth, n) --
# z values are relative to FRL; n = superellipse exponent.            [A]
FUS = [
    (0.30, 0.016, -0.014, -0.046, -0.030, 2.0),
    (0.45, 0.085,  0.045, -0.115, -0.035, 2.0),
    (0.70, 0.165,  0.115, -0.195, -0.040, 2.0),
    (1.10, 0.255,  0.195, -0.290, -0.045, 2.0),
    (1.50, 0.320,  0.255, -0.350, -0.050, 2.05),
    (1.85, 0.362,  0.300, -0.400, -0.052, 2.1),
    (2.40, 0.410,  0.355, -0.462, -0.060, 2.2),
    (3.00, 0.450,  0.405, -0.520, -0.070, 2.25),
    (3.60, 0.482,  0.430, -0.560, -0.080, 2.3),
    (4.20, 0.520,  0.445, -0.590, -0.095, 2.35),
    (5.00, 0.565,  0.455, -0.618, -0.100, 2.4),
    (6.00, 0.598,  0.460, -0.630, -0.100, 2.4),
    (7.20, 0.600,  0.458, -0.622, -0.100, 2.4),
    (8.50, 0.582,  0.442, -0.598, -0.100, 2.35),
    (9.80, 0.552,  0.420, -0.560, -0.100, 2.3),
    (11.00, 0.512, 0.398, -0.518, -0.090, 2.25),
    (12.20, 0.470, 0.378, -0.470, -0.070, 2.2),
    (13.20, 0.432, 0.352, -0.430, -0.050, 2.1),
    (13.90, 0.402, 0.330, -0.402, -0.040, 2.05),
]
# lookdev against the known silhouette: the first pass read as too slender
# ("pencil" profile); deepen the section toward mid-fuselage.            [A]
DEPTH_K = [(0.30, 1.0), (1.85, 1.06), (3.0, 1.13), (5.0, 1.18), (8.5, 1.16), (11.0, 1.10), (13.9, 1.0)]


def _depth_k(x):
    for (x0, k0), (x1, k1) in zip(DEPTH_K, DEPTH_K[1:]):
        if x0 <= x <= x1:
            return k0 + (k1 - k0) * (x - x0) / (x1 - x0)
    return 1.0


FUS = [(x, w, zw + (zt - zw) * _depth_k(x), zw - (zw - zb) * _depth_k(x), zw, n)
       for (x, w, zt, zb, zw, n) in FUS]
RADOME_END = 1.85     # [A] radome / fuselage seam
FUS_END = 13.90       # [A] tail pipe exit plane
# dorsal spine behind the canopy: (x, extra height, half width)          [A]
SPINE = [(5.20, 0.0, 0.40), (5.245, 0.32, 0.40), (5.60, 0.31, 0.34), (6.2, 0.27, 0.30), (7.5, 0.19, 0.28),
         (9.0, 0.13, 0.25), (10.5, 0.09, 0.22), (12.0, 0.06, 0.20), (13.2, 0.03, 0.18),
         (13.9, 0.0, 0.16)]

# ---- cockpit and canopy -------------------------------------------------
SILL_Z = 0.32         # [A] canopy sill above FRL
CK_X0, CK_X1 = 3.12, 5.24   # [A] cockpit opening (open-top cut)
CK_TUB_X1 = 4.92      # [A] aft cockpit bulkhead
CANOPY_GLASS_X1 = 4.95  # [A] glass ends; opaque canopy aft fairing to CK_X1
WS_X0 = 3.06          # [A] windscreen base front
# canopy outer height above the sill at x                               [A]
CANOPY = [(3.122, 0.15), (3.25, 0.30), (3.50, 0.46), (3.75, 0.56), (4.10, 0.61),
          (4.50, 0.615), (4.85, 0.60), (5.10, 0.57), (5.24, 0.555)]
WS_BOW_X = 3.56       # [A] windscreen / canopy arch
CANOPY_GLASS_T = 0.008  # [A] stretched acrylic

# ---- intakes (D-type, side) ---------------------------------------------
INT_X0 = 4.30         # [A] lip station
INT_X1 = 7.40         # [A] fairing blends into fuselage
INT_Z0, INT_Z1 = -0.36, 0.20   # [A] bottom/top of the intake lip (FRL)
INT_DEPTH = 0.36      # [A] how far the lip stands off the fuselage side
SPLITTER_GAP = 0.05   # [A] boundary-layer gap
SPLITTER_LEN = 0.34   # [D,A] "short splitter plates forward"

# ---- wing -----------------------------------------------------------------
WING_Z = -0.14        # [A] mid wing (FRL)
W_ROOT_LE = 5.40      # [A] LE at the centreline
W_ROOT_C = 4.40       # [A] centreline chord   (area check -> 28.5 m2)
W_TIP_C = 1.54        # [A]
W_SEMI = SPAN / 2
W_FOLD_Y = 3.90       # [D] fold halfway along the dogtooth; folded span 7.8 m
W_DT_Y = 3.00         # [A] dogtooth start
W_DT_EXT = 0.13       # [A] dogtooth chord extension
W_TC_ROOT, W_TC_TIP = 0.060, 0.050  # [A]
W_DIHEDRAL = 0.0      # [A] wing looks flat in front views; not confirmed
SLAT_F = 0.13         # [A] LE droop flap chord fraction
FLAP_F = 0.715        # [D,A] double-slotted flap hinge fraction
FLAP_Y = (0.62, 2.55) # [A]
AIL_Y = (2.60, 3.86)  # [A]
W_GAP = 0.008         # [A] control-surface gap

# ---- fin and tailplane ----------------------------------------------------
FIN_ROOT_Z = 0.36     # [A] (FRL) fin root on the spine
FIN_TIP_Z = HEIGHT - FRL - 0.06   # tip fairing adds the last 6 cm
FIN_ROOT_LE, FIN_ROOT_C = 10.35, 3.15   # [A]
FIN_TIP_LE, FIN_TIP_C = 13.12, 1.08     # [A]
FIN_FILLET = [(0.20, 9.10), (0.46, 10.05)]   # [A] dorsal fillet LE (z, x)
FIN_TC = 0.055        # [A]
RUDDER_F = 0.70       # [A]
TP_Z = 1.10           # [D,A] tailplane mid-mounted on the fin (FRL)
TP_ROOT_LE, TP_ROOT_C = 11.32, 1.78     # [A]
TP_SEMI = 2.05        # [A]
TP_TIP_C = 0.70       # [A]
TP_LE_SWEEP = 45.0    # [A]
TP_TC = 0.050         # [A]
ELEV_F = 0.74         # [D] all-moving tailplane that still has elevators

# ---- engine exhaust -------------------------------------------------------
NOZZLE_R = 0.315      # [A] Atar 8K-50 convergent nozzle exit radius
NOZZLE_Z = -0.04      # [A]

# ---- landing gear (parked, oleos at static compression) -------------------
MAIN_X = 8.65         # [A]
MAIN_Y = 1.72         # [A] half track (track 3.44 m)
MAIN_R, MAIN_W = 0.325, 0.19   # [A] main tyre radius/width
NOSE_X = 3.05         # [A]
NOSE_R, NOSE_W = 0.235, 0.15   # [A] single nose wheel (not confirmed)

# ---- small items ----------------------------------------------------------
PITOT_X1 = 0.32
PROBE = (2.05, 2.95)  # [D,A] retracted in-flight refuelling probe fairing
HOOK_X = (11.0, 13.35)  # [A] stowed tail hook
PYLON_Y = 2.05        # [A] inner wing pylons
GUN_X = 5.05          # [A] 2 x DEFA 552 muzzles under the intakes
