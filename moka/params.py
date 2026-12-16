"""Every dimension of the moka pot and the glass cup (millimetres, Z-up).

Moka: classic 8-sided cast-aluminium stovetop pot, 3-cup size, unbranded.
Axis at the origin, spout on +X (front), handle on -X (back).
Sources: retailer spec sheets for the 3-cup classic octagonal pot agree on
~160 mm total height and ~90 mm base width (JB Hi-Fi, Maxicoffee, Mydeal).
Everything else is ASSUMED from the standard construction of the class
(see README "Dimensions"), chosen so the parts assemble with real clearances.
"""

SEGS = 128          # revolve / cylinder segments (Sculta max)
N_ARC = 5           # segments per rounded octagon corner
CLR = 0.2           # default assembly clearance between parts

# ---------------------------------------------------------------- boiler (caldera)
B_A0 = 45.0         # apothem at the base -> 90 across flats (source: ~90 mm base)
B_A1 = 34.4         # apothem at the waist (top of the facets)               [assumed]
B_RC = 2.6          # octagon corner radius                                  [assumed]
B_RBOT = 1.8        # bottom edge round                                       [assumed]
B_RTOP = 0.8        # top (waist) edge round                                  [assumed]
B_H = 66.0          # height of the octagonal body (shoulder plane)           [assumed]
B_WALL = 2.6        # cast wall                                               [assumed]
B_FLOOR = 4.0       # cast floor                                              [assumed]
B_CAV_TOP = 61.0    # top of the octagonal cavity (inner shoulder)            [assumed]
NECK_R = 30.8       # neck cylinder = male thread root radius                 [assumed]
NECK_TOP = 78.0     # neck end face; the funnel flange seats on it            [assumed]
NECK_BORE = 27.6    # neck bore radius (funnel basket passes through)         [assumed]
THREAD_P = 2.5      # thread pitch                                            [assumed]
THREAD_STARTS = 1   # single-start (lead = pitch x starts)
THREAD_H = 1.2      # thread depth (crest - root)                             [assumed]
THREAD_Z0 = 67.0    # male thread start
THREAD_TURNS = 4    # male thread length = 10 mm (all of it engaged: explode.py)
# safety valve on the facet whose outward normal points at VALVE_AZ degrees
VALVE_AZ = -90.0    # facet facing -Y                                         [assumed]
VALVE_Z = 40.0      # height of the valve axis on the facet                   [assumed]
VALVE_BOSS_R = 6.5
VALVE_BOSS_OUT = 2.0  # boss protrudes this much from the facet
VALVE_HEX_AF = 10.0   # hex across flats
VALVE_HEX_T = 3.2
VALVE_CAP_R = 3.4
VALVE_CAP_T = 2.6
VALVE_PIN_R = 0.9
VALVE_PIN_OUT = 1.0
# the valve's thread is not modelled (shank 4.8 / hole 5.2 = the minor diameters); its pitch
# only drives the teardown: M6 x 1, the thread a 10 mm hex and those diameters imply [assumed]
VALVE_THREAD_P = 1.0
VALVE_SHANK_IN = 1.6  # shank length past boss + wall; threaded to its end, so (like a bolt
                      # through a nut) it has to come back out through the boss to be free

# ---------------------------------------------------------------- funnel (embudo)
F_T = 0.8           # sheet thickness
F_FLANGE_R = 30.4   # < female thread crest so the collector screws over it
F_BASKET_R = 27.2   # basket outer radius (0.4 clearance in the neck bore)
F_PLATE_Z = 55.2    # underside of the perforated basket floor
F_CONE_Z = 50.0     # where the stem meets the hopper cone
F_STEM_R = 4.8      # stem outer radius
F_STEM_Z0 = 8.0     # stem end, 4 mm above the boiler floor
F_HOLE_R = 0.6      # basket floor holes
F_HOLE_PITCH = 2.7
F_HOLE_RMAX = 24.0

# ---------------------------------------------------------------- collector (colector)
C_Z0 = B_H + 0.6    # skirt bottom: 0.6 mm visible seam above the boiler shoulder
C_A0 = 34.4         # apothem at the skirt bottom (= boiler waist)
C_A1 = 42.6         # apothem at the rim (85 across flats)                     [assumed]
C_RC = 2.6
C_RBOT = 0.8
C_RTOP = 0.7
C_TOP = 138.0       # rim height                                              [assumed]
C_WALL = 2.4
C_BORE_R = 31.0     # female thread crest (bore) radius = gasket seat bore
C_THREAD_R = 32.2   # female thread root (0.2 clearance over the male crest)
C_FLOOR_Z0 = 83.8   # floor underside (top of gasket recess)
C_FLOOR_Z1 = 87.0   # floor top (inside the coffee chamber)
C_PLENUM_Z = 85.2   # conical plenum under the floor rises to this at the column inlet
COL_R = 6.0         # central column outer radius
COL_BORE = 4.2
COL_TOP = 121.0     # column top                                              [assumed]
# spout on +X: tip position and channel
SP_TIP_X = 55.5     # spout tip x (12.9 mm beyond the rim facet)              [assumed]
SP_TIP_Z = 145.0    # spout tip height (7 mm above the rim)                   [assumed]
SP_ROOT_HW = 15.5   # half width of the spout where it leaves the facet
SP_TIP_HW = 1.6     # half width at the tip
SP_DROP_Z = 117.0   # lowest point of the spout V on the facet                [assumed]
# handle tongue (cast) on -X
TG_HW = 5.2         # half width of the tongue (Y) = outer faces of the hinge lugs
TG_Z0 = 92.0
TG_Z1 = 137.0
TG_X = -48.6        # outer face of the tongue
# lid hinge (pin axis along Y)
HG_X = -46.8
HG_Z = 141.2
HG_PIN_R = 1.1
HG_KNUCKLE_R = 2.9
HG_LUG_Y0 = 1.6     # inner faces of the two cast lugs (|y|)
HG_LUG_Y1 = 5.2     # outer faces
HG_PIN_L = 11.6

# ---------------------------------------------------------------- gasket + filter plate
G_R0 = 26.0
G_R1 = C_BORE_R - CLR
G_Z0 = NECK_TOP + F_T + CLR          # 79.0: on the funnel flange
G_Z1 = C_FLOOR_Z0 - 0.4 - 2 * CLR    # leaves room for the plate under the floor
FP_R = 27.0
FP_T = 0.4
FP_Z0 = G_Z1 + CLR
FP_HOLE_R = 0.42
FP_HOLE_PITCH = 1.9
FP_HOLE_RMAX = 21.5

# ---------------------------------------------------------------- lid + knob
L_A = C_A1 + 0.6    # lid edge apothem (0.6 overhang)
L_T = 1.8           # lid thickness
L_Z0 = C_TOP + CLR  # lid underside at the edge
L_DOME = 4.4        # pyramidal rise to the knob seat                          [assumed]
L_LIP_A = C_A1 - C_WALL - 0.4   # locating lip apothem
L_LIP_H = 2.6
L_RC = 3.0
KN_A0 = 8.6         # knob apothem at the base (octagonal knob)               [assumed]
KN_A1 = 9.6         # at the top
KN_H = 13.0
KN_CH = 2.2         # top chamfer
KS_SHANK_L = 9.4    # knob screw: M4 shank from under the lid, 7.5 mm of it threaded in the knob
LID_OPEN_DEG = 0.0  # pose; render shots override with --lid

# ---------------------------------------------------------------- handle (phenolic)
H_W = 12.0          # handle width (Y)
H_CH = 2.1          # edge chamfer -> faceted octagonal section
H_SCREW_Z = 133.3   # screw axis height (radial screw into the tongue, mid top arm)
H_SCREW_R = 1.9     # M4 shank (r 2.0 -> 1.9 to keep a clearance in the hole)
H_SCREW_TIP = 1.6   # screw tip stops this far short of the collector's inner wall
# M4 coarse pitch of the knob screw and the handle screw (threads not modelled; drives
# the teardown only)                                                            [assumed]
SCREW_P = 0.7

# ---------------------------------------------------------------- glass cup (pocillo)
P_R0 = 24.0         # outer radius at the base                               [assumed]
P_R1 = 33.0         # outer radius at the rim                                [assumed]
P_H = 62.0          # height                                                  [assumed]
P_WALL = 2.4        # wall                                                    [assumed]
P_BASE = 8.0        # thick pressed base                                      [assumed]
P_FOOT_CH = 1.2     # foot chamfer
P_PUNT = 0.8        # slight concave underside
P_RIM_R = 1.2       # rounded rim (half the wall)
P_FILL = 46.0       # coffee level (~80 ml)                                    [assumed]
P_GAP = 0.15        # coffee-glass gap (renders as wetting, avoids coplanar faces)
P_HANDLE_R = 3.4    # handle rod radius
