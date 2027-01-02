"""FreePDK45 stream map and dimensions shared by generation and readback."""
import re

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
MINW = {'m1': 65., 'm2': 70., 'm3': 70., 'm4': 140., 'm5': 140., 'm6': 140.,
        'm7': 400., 'm8': 400., 'm9': 800., 'm10': 800.}
SPACE = MINW.copy()


def check_metal_rules(deck: str) -> None:
    """Check the FreePDK45 layer numbers and simple metal width and spacing rules."""
    for key in MINW:
        layer = 'metal' + key[1:]
        numbers = re.findall(rf'(?im)^layer\s+{layer}\s+(\d+)\s*$', deck)
        if numbers != [str(LAYERS[key][0])]:
            raise ValueError(f'Unexpected stream layer for {layer}')
        for op, expected in [('INTERNAL', MINW[key]), ('EXTERNAL', SPACE[key])]:
            limits = re.findall(rf'(?im)^{op}\s+{layer}\s+<\s+([\d.]+)\s*$', deck)
            if len(limits) != 1 or float(limits[0])*1000 != expected:
                raise ValueError(f'Unexpected {op} limit for {layer}')
