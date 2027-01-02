"""FreePDK45 stream map and dimensions shared by generation and readback."""

GRID_NM = 2.5
DBU_UM = 0.0005  # um per database unit

# GDS layer numbers used by the FreePDK45 KLayout DRC/LVS decks.
LAYERS = {
    "active": (1, 0), "pwell": (2, 0), "nwell": (3, 0),
    "nplus": (4, 0), "pplus": (5, 0), "vtg": (6, 0),
    "poly": (9, 0), "cont": (10, 0),
    "m1": (11, 0), "v1": (12, 0), "m2": (13, 0), "v2": (14, 0),
    "m3": (15, 0), "v3": (16, 0), "m4": (17, 0), "v4": (18, 0),
    "m5": (19, 0), "v5": (20, 0), "m6": (21, 0),
    "v6": (22, 0), "m7": (23, 0),
    "v7": (24, 0), "m8": (25, 0),
    "v8": (26, 0), "m9": (27, 0),
    "v9": (28, 0), "m10": (29, 0),
    "bnd": (235, 0),
}

# Rule values (nm) from the FreePDK45 Calibre/KLayout decks.
CONT = 65.0      # contact size (exact)
VIA = 70.0       # via1..via3 size (KLayout deck requires exactly 70)
VIA4 = 140.0
RAIL_WIDTH_NM = {"m2": 70., "m3": 70., "m4": 140.}
