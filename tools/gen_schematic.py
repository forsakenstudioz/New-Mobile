#!/usr/bin/env python3
"""Generate the first-pass KiCad 7 schematic for the phone.

Every connection is made by a net label placed on a pin's end, so no wires are
drawn. Re-run this script after editing the netlist tables below:

    python3 tools/gen_schematic.py && kicad-cli sch erc hardware/phone/phone.kicad_sch

The SC668S symbol (all 323 pads) is generated into hardware/phone/phone.kicad_sym
from tools/sc668s_pins.py, which transcribes Table 6 of the Quectel
"SC668S&SC696S Series Hardware Design" v1.0.0 (2023-06-20). Circuit values follow
that guide's reference designs where it gives them; anything else is marked
"check" in a Note field or sheet text.
"""
import copy
import os
import sys
import uuid

from kiutils.symbol import SymbolLib

sys.path.insert(0, os.path.dirname(__file__))
from sc668s_pins import GND_PADS, LEFT, RESERVED_PADS, RIGHT  # noqa: E402

LIBDIR = os.environ.get("KICAD_SYMBOL_DIR", "/usr/share/kicad/symbols")
OUT = os.path.join(os.path.dirname(__file__), "..", "hardware", "phone")
PROJECT = "phone"
NS = uuid.UUID("6b1d2f8e-5a2c-4c3e-9a51-0d6f2b7c9e10")


def uid(*parts):
    return str(uuid.uuid5(NS, "/".join(str(p) for p in parts)))


ROOT_UUID = uid("root")
_lib_cache = {}


def load_symbol(lib_id):
    lib, name = lib_id.split(":")
    if lib not in _lib_cache:
        path = os.path.join(OUT, f"{lib}.kicad_sym") if lib == PROJECT else f"{LIBDIR}/{lib}.kicad_sym"
        _lib_cache[lib] = {s.entryName: s for s in SymbolLib.from_file(path).symbols}
    syms = _lib_cache[lib]
    sym = syms[name]
    if sym.extends:  # flatten a derived symbol onto its parent
        flat = copy.deepcopy(syms[sym.extends])
        flat.entryName = name
        flat.extends = None
        flat.properties = copy.deepcopy(sym.properties)
        for u in flat.units:
            u.entryName = name
        sym = flat
    else:
        sym = copy.deepcopy(sym)
    sym.libraryNickname = lib
    return sym


def pins_of(sym):
    out = {}
    for u in sym.units:
        for p in u.pins:
            out.setdefault(p.number, []).append(p)
    return out


def q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


class Sheet:
    def __init__(self, key, title, filename, page):
        self.key, self.title, self.filename, self.page = key, title, filename, page
        self.sheet_uuid = uid("sheet", key)
        self.items = []
        self.libs = {}

    @property
    def path(self):
        return f"/{ROOT_UUID}/{self.sheet_uuid}"

    def label_at(self, net, x, y, pin_angle, local=False):
        ang = (pin_angle + 180) % 360
        justify = "right" if ang == 180 else ("left" if ang == 0 else "left")
        u = uid(self.key, "label", net, x, y)
        if net == "NC":
            self.items.append(f'  (no_connect (at {x:.2f} {y:.2f}) (uuid {u}))')
            return
        if local:
            self.items.append(
                f'  (label {q(net)} (at {x:.2f} {y:.2f} {ang}) (fields_autoplaced)\n'
                f'    (effects (font (size 1.27 1.27)) (justify {justify} bottom)) (uuid {u}))')
        else:
            self.items.append(
                f'  (global_label {q(net)} (shape bidirectional) (at {x:.2f} {y:.2f} {ang}) (fields_autoplaced)\n'
                f'    (effects (font (size 1.27 1.27)) (justify {justify}))\n'
                f'    (uuid {u})\n'
                f'    (property "Intersheetrefs" "${{INTERSHEET_REFS}}" (at {x:.2f} {y:.2f} 0)\n'
                f'      (effects (font (size 1.27 1.27)) hide)))')

    def part(self, ref, lib_id, value, x, y, nets, footprint=None, local=(), note=None):
        """Place a symbol and put a label on every pin listed in nets {pin_number: net}."""
        sym = load_symbol(lib_id)
        self.libs[lib_id] = sym
        pins = pins_of(sym)
        props = {p.key: p.value for p in sym.properties}
        fp = footprint if footprint is not None else props.get("Footprint", "")
        u = uid(self.key, "sym", ref)
        lines = [f'  (symbol (lib_id {q(lib_id)}) (at {x:.2f} {y:.2f} 0) (unit 1)',
                 '    (in_bom yes) (on_board yes) (dnp no)' if not ref.startswith("#") else '    (in_bom no) (on_board yes) (dnp no)',
                 f'    (uuid {u})']
        hide_ref = " hide" if ref.startswith("#") else ""
        fields = [("Reference", ref, 0, -2.54, hide_ref), ("Value", value, 0, 2.54, ""),
                  ("Footprint", fp, 0, 5.08, " hide"), ("Datasheet", props.get("Datasheet", ""), 0, 7.62, " hide")]
        if note:
            fields.append(("Note", note, 0, 10.16, " hide"))
        for k, v, dx, dy, h in fields:
            lines.append(f'    (property {q(k)} {q(v)} (at {x + dx:.2f} {y + dy:.2f} 0)\n'
                         f'      (effects (font (size 1.27 1.27)){h}))')
        for num in pins:
            lines.append(f'    (pin {q(num)} (uuid {uid(self.key, ref, "pin", num)}))')
        lines.append(f'    (instances (project {q(PROJECT)} (path {q(self.path)} (reference {q(ref)}) (unit 1))))')
        lines.append('  )')
        self.items.append("\n".join(lines))
        for num, net in nets.items():
            if num not in pins:
                raise KeyError(f"{ref} ({lib_id}) has no pin {num}")
            p = pins[num][0]
            self.label_at(net, x + p.position.X, y - p.position.Y, p.position.angle or 0, local=net in local)

    def flag(self, n, net, x, y):
        self.part(f"#FLG{n:02d}", "power:PWR_FLAG", "PWR_FLAG", x, y, {"1": net})

    def text(self, s, x, y):
        self.items.append(f'  (text {q(s)} (at {x:.2f} {y:.2f} 0)\n'
                          f'    (effects (font (size 1.5 1.5)) (justify left bottom)) (uuid {uid(self.key, "text", s)}))')

    def render(self):
        libs = "\n".join("    " + "\n    ".join(s.to_sexpr().strip().splitlines()) for s in self.libs.values())
        return (f'(kicad_sch (version 20230121) (generator eeschema)\n  (uuid {uid("file", self.key)})\n  (paper "A3")\n'
                f'  (title_block (title {q(self.title)}) (comment 1 "Generated by tools/gen_schematic.py"))\n'
                f'  (lib_symbols\n{libs}\n  )\n' + "\n".join(self.items) + "\n)\n")


G = 2.54
R = "Device:R_Small"
C = "Device:C_Small"
R0402 = "Resistor_SMD:R_0402_1005Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"
HD = "SC668S Hardware Design v1.0.0"


def rc(sh, ref, lib, value, x, y, top, bottom, fp, local=(), note=None):
    sh.part(ref, lib, value, x, y, {"1": top, "2": bottom}, footprint=fp, local=local, note=note)


# ------------------------------------------------------------------ SC668S symbol
def write_module_symbol():
    rows_l = sum(len(p) + 1 for _, p in LEFT)
    rows_r = sum(len(p) + 1 for _, p in RIGHT)
    top = (max(rows_l, rows_r) // 2) * G
    pins = []

    def side(groups, x, ang):
        y = top
        for _, plist in groups:
            for name, nums, typ in plist:
                for k, n in enumerate(nums):
                    pins.append((name, n, typ, x, y, ang, k > 0))
                y -= G
            y -= G
        return y

    yl = side(LEFT, -30 * G, 0)
    yr = side(RIGHT, 30 * G, 180)
    bottom = min(yl, yr) - G
    for k, n in enumerate(GND_PADS):
        pins.append(("GND", n, "power_in", 0, bottom - G, 90, k > 0))
    for n in RESERVED_PADS:
        pins.append(("RESERVED", n, "no_connect", 4 * G, bottom - G, 90, True))
    pl = "\n".join(
        f'      (pin {t} line (at {x:.2f} {y:.2f} {a}) (length 2.54){" hide" if h else ""}\n'
        f'        (name {q(nm)} (effects (font (size 1.016 1.016)))) (number "{n}" (effects (font (size 1.016 1.016)))))'
        for nm, n, t, x, y, a, h in pins)
    txt = f"""(kicad_symbol_lib (version 20220914) (generator gen_schematic)
  (symbol "SC668S" (in_bom yes) (on_board yes)
    (property "Reference" "U" (at -73.66 {top + 5.08:.2f} 0) (effects (font (size 1.27 1.27)) (justify left)))
    (property "Value" "SC668S" (at -73.66 {top + 2.54:.2f} 0) (effects (font (size 1.27 1.27)) (justify left)))
    (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
    (property "Datasheet" "Quectel SC668S&SC696S Series Hardware Design v1.0.0" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
    (property "ki_description" "Quectel SC668S LTE Cat 4 Android smart module, 43 x 44 mm LCC+LGA, 323 pads" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
    (symbol "SC668S_0_1"
      (rectangle (start -73.66 {top + G:.2f}) (end 73.66 {bottom:.2f}) (stroke (width 0.254) (type default)) (fill (type background)))
    )
    (symbol "SC668S_1_1"
{pl}
    )
  )
)
"""
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "phone.kicad_sym"), "w") as f:
        f.write(txt)


write_module_symbol()
sheets = []

# ------------------------------------------------------------------ module sheet
s = Sheet("module", "SC668S module", "module.kicad_sch", 2)
s.text("SC668S smart module. Pin names and support parts follow " + HD + ". Unused pins carry no-connect flags.", 20, 15)
s.text("VBAT is the charger's SYS output, not the raw cell: the module needs 3.55-4.4 V and up to 3 A peaks.", 20, 21)
M = {  # pin name -> net
    "VBAT": "VBAT", "VRTC": "VRTC", "LDO9A_1V8": "VDD_PU_1V8", "LDO12A_1V8": "VDD_IO_1V8",
    "ELDO1_2V8": "VDD_SENS_2V8", "ELDO2_2V85": "VDD_LCM_2V85", "LDO1C_1V2": "CAM_DVDD_1V2",
    "LDO2C_1V1": "CAM_DVDD_1V1", "LDO3C_2V8": "CAM_AVDD_2V8",
    "PWRKEY": "PWRKEY", "VOL_UP": "VOL_UP", "VOL_DOWN": "VOL_DOWN", "USB_BOOT": "USB_BOOT",
    "USB_VBUS": "VBUS", "USB_DP": "USB_DP", "USB_DM": "USB_DM", "USB_CC1": "USB_CC1", "USB_CC2": "USB_CC2",
    "USIM1_VDD": "SIM1_VDD", "USIM1_DATA": "SIM1_DATA", "USIM1_CLK": "SIM1_CLK", "USIM1_RST": "SIM1_RST",
    "USIM2_VDD": "SIM2_VDD", "USIM2_DATA": "SIM2_DATA", "USIM2_CLK": "SIM2_CLK", "USIM2_RST": "SIM2_RST",
    "SD_VDD": "SD_VDD", "SD_CLK": "SD_CLK", "SD_CMD": "SD_CMD", "SD_DATA0": "SD_DATA0", "SD_DATA1": "SD_DATA1",
    "SD_DATA2": "SD_DATA2", "SD_DATA3": "SD_DATA3", "SD_DET": "SD_DET",
    "DBG_TXD": "DBG_TXD", "DBG_RXD": "DBG_RXD", "I2C11_SCL": "I2C_PM_SCL", "I2C11_SDA": "I2C_PM_SDA",
    "ANT_MAIN": "ANT_MAIN", "ANT_DRX": "ANT_DRX", "ANT_GNSS": "ANT_GNSS", "ANT_WIFI/BT": "ANT_WIFI",
    "DSI_CLK_P": "DSI_CLK_P", "DSI_CLK_N": "DSI_CLK_N", "DSI_LN0_P": "DSI_D0_P", "DSI_LN0_N": "DSI_D0_N",
    "DSI_LN1_P": "DSI_D1_P", "DSI_LN1_N": "DSI_D1_N", "DSI_LN2_P": "DSI_D2_P", "DSI_LN2_N": "DSI_D2_N",
    "DSI_LN3_P": "DSI_D3_P", "DSI_LN3_N": "DSI_D3_N", "LCD_TE": "LCD_TE", "LCD_RST": "LCD_RST",
    "TP_RST": "TP_RST", "TP_INT": "TP_INT", "TP_I2C_SCL": "TP_SCL", "TP_I2C_SDA": "TP_SDA",
    "MCAM_MCLK": "RCAM_MCLK", "SCAM_MCLK": "FCAM_MCLK", "MCAM_RST": "RCAM_RST", "SCAM_RST": "FCAM_RST",
    "MCAM_PWDN": "RCAM_PWDN", "SCAM_PWDN": "FCAM_PWDN", "CAM_I2C_SCL": "CAM_SCL", "CAM_I2C_SDA": "CAM_SDA",
    "MIC1_P": "MIC1_P", "MIC1_M": "MIC1_M", "MIC2_P": "HS_MIC", "MIC3_P": "MIC3_P", "MIC_GND": "GND",
    "MIC_BIAS3": "MIC_BIAS3", "HS_DET": "HS_DET", "HPH_L": "HPH_L", "HPH_R": "HPH_R", "HPH_GND": "HPH_GND",
    "EAR_P": "EAR_P", "EAR_M": "EAR_M", "SPK_P": "SPK_P", "SPK_M": "SPK_M",
    "SENSOR_I2C_SCL": "I2C_SENS_SCL", "SENSOR_I2C_SDA": "I2C_SENS_SDA", "ACCL_INT": "IMU_INT1",
    "GYRO_INT": "IMU_INT2", "ALPS_INT": "ALPS_INT",
    "GPIO_9": "CHG_INT", "GPIO_85": "FG_INT", "GPIO_26": "HAPTIC_EN", "GPIO_27": "DISP_PWR_EN",
}
for i in range(4):  # CSI0 = front camera, CSI1 = rear camera (module defaults)
    for pre, cam in (("CSI0", "FCAM"), ("CSI1", "RCAM")):
        M[f"{pre}_LN{i}_P"] = f"{cam}_D{i}_P"
        M[f"{pre}_LN{i}_N"] = f"{cam}_D{i}_N"
for pre, cam in (("CSI0", "FCAM"), ("CSI1", "RCAM")):
    M[f"{pre}_CLK_P"] = f"{cam}_CLK_P"
    M[f"{pre}_CLK_N"] = f"{cam}_CLK_N"
mod_nets = {}
for _, plist in LEFT + RIGHT:
    for name, nums, _ in plist:
        mod_nets[str(nums[0])] = M.get(name, "NC")
mod_nets[str(GND_PADS[0])] = "GND"
s.part("U1", "phone:SC668S", "SC668S-EM", 120 * G, 100 * G, mod_nets, footprint="",
       note="Footprint to draw from the guide's recommended land pattern (step 4)")
# VBAT: 100uF low-ESR + 4.7uF + 100nF + 33pF + 10pF + TVS, close to pins 36-38 (guide 3.1.3)
for k, (v, fp) in enumerate((("100uF low ESR", C1206), ("4.7uF", C0603), ("100nF", C0402), ("33pF", C0402),
                             ("10pF", C0402))):
    rc(s, f"C{1 + k}", C, v, (10 + 6 * k) * G, 30 * G, "VBAT", "GND", fp)
s.part("D1", "Device:D_TVS", "VBAT TVS (5 V)", 46 * G, 30 * G, {"1": "VBAT", "2": "GND"},
       footprint="Diode_SMD:D_SOD-523")
rc(s, "C6", C, "4.7uF", 52 * G, 30 * G, "VRTC", "GND", C0603, note="No RTC cell: guide asks for 4.7 uF on VRTC")
# LDO outputs: 1-4.7 uF each if used (guide table 6)
for k, net in enumerate(("VDD_IO_1V8", "VDD_SENS_2V8", "VDD_LCM_2V85", "CAM_DVDD_1V2", "CAM_DVDD_1V1",
                         "CAM_AVDD_2V8")):
    rc(s, f"C{10 + k}", C, "2.2uF", (10 + 6 * k) * G, 40 * G, net, "GND", C0402)
# I2C pull-ups: 1.8 V domain
pulls = [("R1", "I2C_PM_SCL"), ("R2", "I2C_PM_SDA"), ("R3", "TP_SCL"), ("R4", "TP_SDA"), ("R5", "CAM_SCL"),
         ("R6", "CAM_SDA")]
for k, (ref, net) in enumerate(pulls):
    rc(s, ref, R, "2.2k", (10 + 6 * k) * G, 50 * G, "VDD_PU_1V8", net, R0402)
rc(s, "R7", R, "100k", 46 * G, 50 * G, "VDD_PU_1V8", "SD_DET", R0402,
   note="SD_DET needs an external pull-up to LDO9A_1V8; the tray's detect switch pulls it low")
rc(s, "R8", R, "10k", 52 * G, 50 * G, "USB_BOOT", "GND", R0402,
   note="Keeps USB_BOOT low; a test pad on USB_BOOT lets you short it to 1.8 V for emergency download")
sheets.append(s)

# ------------------------------------------------------------------ USB-C, charger, fuel gauge, battery
s = Sheet("power", "USB-C, charger, fuel gauge and battery", "power.kicad_sch", 3)
s.text("The SC668S has no battery charger (guide: VBAT is an input only), so a BQ25895 charges the cell and its SYS output powers the module.", 20, 15)
s.text("Set SYS_MIN to 3.7 V in software so VBAT never drops below the module's 3.55 V minimum. BQ27441 measures the cell.", 20, 21)
s.text("USB-C CC1/CC2 go straight to the module, which does Type-C detection. USB 3.1 and OTG are not used.", 20, 27)
s.part("J1", "Connector:USB_C_Receptacle_USB2.0_14P", "USB-C 2.0 receptacle", 16 * G, 40 * G,
       {"A1": "GND", "A4": "VBUS", "A5": "USB_CC1", "B5": "USB_CC2", "A6": "USB_DP", "B6": "USB_DP",
        "A7": "USB_DM", "B7": "USB_DM", "S1": "GND"}, footprint="")
s.part("U2", "Power_Protection:USBLC6-2P6", "USBLC6-2P6", 36 * G, 36 * G,
       {"1": "USB_DP", "6": "USB_DP", "3": "USB_DM", "4": "USB_DM", "5": "VBUS", "2": "GND"})
s.part("D2", "Device:D_TVS", "VBUS TVS (SMF5.0A)", 36 * G, 50 * G, {"1": "VBUS", "2": "GND"},
       footprint="Diode_SMD:D_SOD-123F")
rc(s, "C20", C, "1uF 25V", 44 * G, 50 * G, "VBUS", "GND", C0603)
s.part("U3", "Battery_Management:BQ25895RTW", "BQ25895", 70 * G, 40 * G,
       {"1": "VBUS", "2": "USB_DP", "3": "USB_DM", "4": "NC", "5": "I2C_PM_SCL", "6": "I2C_PM_SDA",
        "7": "CHG_INT", "8": "GND", "9": "GND", "10": "CHG_ILIM", "11": "CHG_TS", "12": "NC", "13": "BATT+",
        "15": "VBAT", "17": "GND", "19": "CHG_SW", "21": "CHG_BTST", "22": "CHG_REGN", "23": "CHG_PMID",
        "24": "NC"},
       local=("CHG_ILIM", "CHG_TS", "CHG_SW", "CHG_BTST", "CHG_REGN", "CHG_PMID"),
       note="D+/D- in parallel with the module for BC1.2 adapter detection; check DSEL use with TI app note")
rc(s, "C21", C, "10uF 10V", 84 * G, 26 * G, "CHG_PMID", "GND", C0603, local=("CHG_PMID",))
rc(s, "C22", C, "47nF", 90 * G, 26 * G, "CHG_BTST", "CHG_SW", C0402, local=("CHG_BTST", "CHG_SW"))
s.part("L1", "Device:L_Small", "1uH 6A", 96 * G, 30 * G, {"1": "CHG_SW", "2": "VBAT"},
       footprint="Inductor_SMD:L_Taiyo-Yuden_MD-4040", local=("CHG_SW",))
rc(s, "C23", C, "4.7uF", 84 * G, 56 * G, "CHG_REGN", "GND", C0603, local=("CHG_REGN",))
rc(s, "C24", C, "22uF 10V", 102 * G, 30 * G, "VBAT", "GND", C0805)
rc(s, "C25", C, "22uF 10V", 108 * G, 30 * G, "VBAT", "GND", C0805)
rc(s, "C26", C, "10uF 10V", 102 * G, 44 * G, "BATT+", "GND", C0603)
rc(s, "R20", R, "120R 1%", 56 * G, 56 * G, "CHG_ILIM", "GND", R0402, local=("CHG_ILIM",),
   note="ILIM = 355 / 120 R = about 3 A input limit")
rc(s, "R21", R, "5.23k 1%", 90 * G, 56 * G, "CHG_REGN", "CHG_TS", R0402, local=("CHG_REGN", "CHG_TS"))
rc(s, "R22", R, "30.1k 1%", 96 * G, 56 * G, "CHG_TS", "GND", R0402, local=("CHG_TS",),
   note="TS divider for a 10k NTC (TI datasheet values for JEITA)")
s.part("R23", "Device:R_Small", "0R (NTC link)", 96 * G, 64 * G, {"1": "CHG_TS", "2": "BAT_THERM"},
       footprint=R0402, local=("CHG_TS",))
s.part("J2", "Connector_Generic:Conn_01x04", "Battery 5,000 mAh (with 10k NTC)", 130 * G, 40 * G,
       {"1": "BATT+", "2": "BAT_THERM", "3": "NC", "4": "BATT-"}, footprint="")
s.part("U4", "Battery_Management:BQ27441-G1", "BQ27441-G1", 130 * G, 70 * G,
       {"6": "BATT+", "1": "I2C_PM_SDA", "2": "I2C_PM_SCL", "12": "FG_INT", "5": "FG_VDD", "3": "GND",
        "13": "GND", "8": "BATT-", "7": "GND", "10": "FG_BIN"}, local=("FG_VDD", "FG_BIN"))
s.part("R24", "Device:R_Small", "10m 1% (sense)", 150 * G, 80 * G, {"1": "BATT-", "2": "GND"},
       footprint="Resistor_SMD:R_0805_2012Metric")
rc(s, "C27", C, "0.47uF", 150 * G, 66 * G, "FG_VDD", "GND", C0402, local=("FG_VDD",))
rc(s, "R25", R, "10k", 116 * G, 80 * G, "FG_BIN", "GND", R0402, local=("FG_BIN",),
   note="BIN tied low: battery is fixed inside the phone")
rc(s, "R26", R, "10k", 116 * G, 90 * G, "VDD_PU_1V8", "CHG_INT", R0402)
rc(s, "R27", R, "10k", 122 * G, 90 * G, "VDD_PU_1V8", "FG_INT", R0402)
for n, net in enumerate(("VBUS", "BATT+", "GND")):
    s.flag(n + 1, net, (20 + 10 * n) * G, 90 * G)
sheets.append(s)

# ------------------------------------------------------------------ SIM and microSD
s = Sheet("sim_sd", "Hybrid SIM tray: SIM1, and SIM2 or microSD", "sim_sd.kicad_sch", 4)
s.text("Per " + HD + " fig. 15: 22R in series, 22pF to GND and a TVS array near the connector, 100nF on VDD, 10k DATA pull-up to VDD.", 20, 15)
s.text("Hybrid tray: J3 = SIM1, J4/J5 share slot 2 (SIM2 or microSD). One hybrid tray connector replaces them at layout.", 20, 21)
for i, (sim, x0) in enumerate((("SIM1", 10), ("SIM2", 70))):
    j = f"J{3 + i}"
    loc = (f"{sim}_RST_C", f"{sim}_CLK_C", f"{sim}_DATA_C")
    s.part(j, "Connector:SIM_Card", f"nano-SIM ({sim})", (x0 + 30) * G, 40 * G,
           {"1": f"{sim}_VDD", "2": f"{sim}_RST_C", "3": f"{sim}_CLK_C", "5": "GND", "6": "NC",
            "7": f"{sim}_DATA_C"}, footprint="", local=loc)
    b = 30 + 10 * i
    for k, sig in enumerate(("RST", "CLK", "DATA")):
        rc(s, f"R{b + k}", R, "22R", (x0 + 6 * k) * G, 56 * G, f"{sim}_{sig}", f"{sim}_{sig}_C", R0402,
           local=(f"{sim}_{sig}_C",))
        rc(s, f"C{b + k}", C, "22pF", (x0 + 6 * k) * G, 66 * G, f"{sim}_{sig}_C", "GND", C0402,
           local=(f"{sim}_{sig}_C",))
    rc(s, f"C{b + 3}", C, "100nF", (x0 + 18) * G, 66 * G, f"{sim}_VDD", "GND", C0402)
    rc(s, f"R{b + 3}", R, "10k", (x0 + 24) * G, 56 * G, f"{sim}_VDD", f"{sim}_DATA_C", R0402,
       local=(f"{sim}_DATA_C",))
    s.part(f"U{5 + i}", "Power_Protection:TPD4E05U06DQA", "TPD4E05U06 (SIM ESD)", (x0 + 30) * G, 76 * G,
           {"1": f"{sim}_RST_C", "2": f"{sim}_CLK_C", "4": f"{sim}_DATA_C", "5": f"{sim}_VDD", "3": "GND",
            "6": "NC", "7": "NC", "9": "NC", "10": "NC"}, local=loc)
sd = ("CLK", "CMD", "DATA0", "DATA1", "DATA2", "DATA3")
for k, sig in enumerate(sd):
    rc(s, f"R{50 + k}", R, "33R", (130 + 6 * k) * G, 56 * G, f"SD_{sig}", f"SD_{sig}_C", R0402,
       local=(f"SD_{sig}_C",))
s.part("J5", "Connector:Micro_SD_Card", "microSD (slot 2)", 160 * G, 36 * G,
       {"1": "SD_DATA2_C", "2": "SD_DATA3_C", "3": "SD_CMD_C", "4": "SD_VDD", "5": "SD_CLK_C", "6": "GND",
        "7": "SD_DATA0_C", "8": "SD_DATA1_C", "9": "GND"}, footprint="",
       local=tuple(f"SD_{x}_C" for x in sd))
rc(s, "C50", C, "4.7uF", 172 * G, 66 * G, "SD_VDD", "GND", C0603)
rc(s, "C51", C, "33pF", 178 * G, 66 * G, "SD_VDD", "GND", C0402)
s.part("U7", "Power_Protection:ESDA6V1-5SC6", "ESDA6V1-5SC6 (SD ESD)", 150 * G, 76 * G,
       {"1": "SD_CLK_C", "3": "SD_CMD_C", "4": "SD_DATA0_C", "5": "SD_DATA1_C", "6": "SD_DATA2_C", "2": "GND"},
       local=tuple(f"SD_{x}_C" for x in sd))
s.part("D3", "Power_Protection:TPD1E05U06DPY", "TPD1E05U06 (SD DAT3 ESD)", 162 * G, 76 * G,
       {"1": "SD_DATA3_C", "2": "GND"}, local=("SD_DATA3_C",))
s.text("SD_DET: wire the hybrid tray's card-detect switch to SD_DET (pulled up on the module sheet) once the connector is chosen.", 20, 230)
sheets.append(s)

# ------------------------------------------------------------------ audio, keys, haptics
s = Sheet("audio_controls", "Audio, keys and vibration", "audio_controls.kicad_sch", 5)
s.text("The module's codec drives the earpiece, loudspeaker and headphones directly (" + HD + " 4.15). No external amplifier.", 20, 15)
s.text("Jack wired CTIA: tip L, ring 1 R, ring 2 ground (HPH_GND), sleeve mic. The tip-normal switch gives HS_DET.", 20, 21)
s.part("J6", "Connector_Audio:AudioJack4_SwitchTR1", "3.5 mm CTIA jack with detect", 16 * G, 40 * G,
       {"T": "HPH_L", "R1": "HPH_R", "R2": "HPH_GND", "S": "HS_MIC", "TN": "HS_DET", "R1N": "NC"},
       footprint="", note="Add a TVS array and 33pF caps on the jack lines at layout (guide fig. 26)")
s.part("LS1", "Device:Speaker", "Earpiece", 50 * G, 36 * G, {"1": "EAR_P", "2": "EAR_M"}, footprint="")
s.part("LS2", "Device:Speaker", "Loudspeaker", 50 * G, 50 * G, {"1": "SPK_P", "2": "SPK_M"}, footprint="")
for k, net in enumerate(("EAR_P", "EAR_M", "SPK_P", "SPK_M")):
    rc(s, f"C{60 + k}", C, "33pF", (60 + 6 * k) * G, 44 * G, net, "GND", C0402)
s.part("MK1", "Device:Microphone", "Main mic (dual-cap electret)", 16 * G, 70 * G,
       {"2": "MIC1_P", "1": "MIC1_M"}, footprint="", note="MIC1 has internal bias")
s.part("MK2", "Device:Microphone", "Noise-cancel mic", 40 * G, 70 * G, {"2": "MIC3_P", "1": "GND"},
       footprint="")
rc(s, "R60", R, "2.2k", 34 * G, 62 * G, "MIC_BIAS3", "MIC3_P", R0402,
   note="MIC3 has no internal bias: feed it from MIC_BIAS3 (check value)")
s.part("SW1", "Switch:SW_Push", "Power key", 16 * G, 96 * G, {"1": "PWRKEY_BTN", "2": "GND"}, footprint="",
       local=("PWRKEY_BTN",))
s.part("R61", "Device:R_Small", "1k", 30 * G, 92 * G, {"1": "PWRKEY_BTN", "2": "PWRKEY"}, footprint=R0402,
       local=("PWRKEY_BTN",), note="Guide fig. 6: 1k in series and a TVS at the button")
s.part("D4", "Power_Protection:TPD1E05U06DPY", "TPD1E05U06", 24 * G, 104 * G, {"1": "PWRKEY_BTN", "2": "GND"},
       local=("PWRKEY_BTN",))
s.part("SW2", "Switch:SW_Push", "Volume up", 16 * G, 112 * G, {"1": "VOL_UP", "2": "GND"}, footprint="")
s.part("SW3", "Switch:SW_Push", "Volume down", 16 * G, 122 * G, {"1": "VOL_DOWN", "2": "GND"}, footprint="")
s.part("U8", "Driver_Haptic:DRV2605LDGS", "DRV2605L", 90 * G, 90 * G,
       {"10": "VBAT", "6": "VBAT", "2": "I2C_PM_SCL", "3": "I2C_PM_SDA", "4": "GND", "5": "HAPTIC_EN",
        "8": "GND", "1": "HAPTIC_REG", "7": "MOTOR_P", "9": "MOTOR_N"},
       local=("HAPTIC_REG", "MOTOR_P", "MOTOR_N"), note="I2C trigger mode (IN/TRIG tied low)")
rc(s, "C64", C, "1uF", 80 * G, 104 * G, "HAPTIC_REG", "GND", C0402, local=("HAPTIC_REG",))
rc(s, "C65", C, "1uF", 86 * G, 104 * G, "VBAT", "GND", C0402)
s.part("M1", "Motor:Motor_DC", "Coin vibration motor (ERM)", 110 * G, 90 * G, {"1": "MOTOR_P", "2": "MOTOR_N"},
       footprint="", local=("MOTOR_P", "MOTOR_N"))
sheets.append(s)

# ------------------------------------------------------------------ sensors
s = Sheet("sensors", "Motion and compass sensors", "sensors.kicad_sch", 6)
s.text("SENSOR_I2C (pins 131/132) is dedicated to sensors. Sensor power from ELDO1_2V8, I/O from LDO12A_1V8 (guide table 6).", 20, 15)
s.text("Proximity/ambient light sensor still to choose (interrupt ALPS_INT is reserved on the module sheet).", 20, 21)
s.part("U9", "Sensor_Motion:LSM6DSL", "LSM6DSL accel + gyro", 30 * G, 40 * G,
       {"8": "VDD_SENS_2V8", "5": "VDD_IO_1V8", "6": "GND", "13": "I2C_SENS_SCL", "14": "I2C_SENS_SDA",
        "12": "VDD_IO_1V8", "1": "GND", "2": "GND", "3": "GND", "4": "IMU_INT1", "9": "IMU_INT2"})
rc(s, "C70", C, "100nF", 22 * G, 60 * G, "VDD_SENS_2V8", "GND", C0402)
rc(s, "C71", C, "100nF", 28 * G, 60 * G, "VDD_IO_1V8", "GND", C0402)
s.part("U10", "Sensor_Magnetic:MMC5633NJL", "MMC5633NJL compass", 70 * G, 40 * G,
       {"B1": "VDD_IO_1V8", "A1": "GND", "A2": "I2C_SENS_SCL", "B2": "I2C_SENS_SDA"},
       note="Powered from 1.8 V so its I2C levels match the module")
rc(s, "C72", C, "1uF", 70 * G, 60 * G, "VDD_IO_1V8", "GND", C0402)
rc(s, "R70", R, "2.2k", 100 * G, 40 * G, "VDD_IO_1V8", "I2C_SENS_SCL", R0402)
rc(s, "R71", R, "2.2k", 106 * G, 40 * G, "VDD_IO_1V8", "I2C_SENS_SDA", R0402)
sheets.append(s)

# ------------------------------------------------------------------ antennas
s = Sheet("rf", "Antenna connectors", "rf.kicad_sch", 7)
s.text("Each RF pad gets a 50 ohm line, a pi matching network (0R series, shunts not mounted) and a U.FL connector for a flex antenna.", 20, 15)
for k, ant in enumerate(("ANT_MAIN", "ANT_DRX", "ANT_GNSS", "ANT_WIFI")):
    x = (20 + 40 * k) * G
    m = f"{ant}_M"
    rc(s, f"C{80 + 3 * k}", C, "NM", x, 50 * G, ant, "GND", C0402)
    s.part(f"R{80 + k}", "Device:R_Small", "0R", x + 8 * G, 44 * G, {"1": ant, "2": m}, footprint=R0402,
           local=(m,))
    rc(s, f"C{81 + 3 * k}", C, "NM", x + 16 * G, 50 * G, m, "GND", C0402, local=(m,))
    s.part(f"J{10 + k}", "Connector:Conn_Coaxial", f"U.FL ({ant[4:].lower()})", x + 26 * G, 44 * G,
           {"1": m, "2": "GND"}, footprint="Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical", local=(m,))
s.text("GNSS: passive antenna only. The guide's active-antenna option (GNSS_LNA_EN) is not used.", 20, 110)
sheets.append(s)

# ------------------------------------------------------------------ prototype display
s = Sheet("display", "Prototype display: Raspberry Pi style 22-pin DSI", "display.kicad_sch", 8)
s.text("Prototype only: takes an off-the-shelf Raspberry Pi DSI panel (tested target: Waveshare 4-DSI-TOUCH-A, 4 in 480x800, ST7701S + GT911).", 20, 15)
s.text("J20 pinout follows the Raspberry Pi 22-pin camera/display connector (GND 1/4/7/10/13/16/19, I2C 20/21, 3V3 22). Two DSI lanes are used.", 20, 21)
s.text("Check before ordering: the pinout comes from Pi CSI tables (Pi 5 connectors are shared CSI/DSI); confirm on a Pi 5 or the panel's schematic.", 20, 27)
s.text("The panel takes 5 V (180 mA min) on a separate 2-wire cable: J21, fed by U12 boost from VBAT.", 20, 33)
J20 = {"1": "GND", "2": "DSI_D0_N", "3": "DSI_D0_P", "4": "GND", "5": "DSI_D1_N", "6": "DSI_D1_P", "7": "GND",
       "8": "DSI_CLK_N", "9": "DSI_CLK_P", "10": "GND", "11": "NC", "12": "NC", "13": "GND", "14": "NC", "15": "NC",
       "16": "GND", "17": "NC", "18": "NC", "19": "GND", "20": "DISP_SCL_3V3", "21": "DISP_SDA_3V3", "22": "DISP_3V3"}
s.part("J20", "Connector_Generic:Conn_01x22", "22-pin 0.5 mm FFC (RPi DSI)", 40 * G, 60 * G, J20,
       footprint="Connector_FFC-FPC:Hirose_FH12-22S-0.5SH_1x22-1MP_P0.50mm_Horizontal",
       local=("DISP_SCL_3V3", "DISP_SDA_3V3", "DISP_3V3"),
       note="Lanes 2-3 and pins 17/18 (camera/display GPIOs on a Pi) unused; DSI_D2/D3 stay free for the final AMOLED")
# I2C level shift: module TP_I2C is 1.8 V, the Pi panel expects 3.3 V
s.part("U11", "Interface:PCA9306", "PCA9306 I2C level shifter", 80 * G, 50 * G,
       {"1": "GND", "2": "VDD_PU_1V8", "3": "TP_SCL", "4": "TP_SDA", "5": "DISP_SDA_3V3", "6": "DISP_SCL_3V3",
        "7": "DISP_I2C_EN", "8": "DISP_I2C_EN"},
       footprint="Package_SO:VSSOP-8_2.3x2mm_P0.5mm", local=("DISP_SCL_3V3", "DISP_SDA_3V3", "DISP_I2C_EN"),
       note="EN tied to VREF2, 200k to 3.3 V (PCA9306 datasheet typical circuit); 1.8 V side uses the module sheet pull-ups R3/R4")
rc(s, "R90", R, "200k", 92 * G, 40 * G, "DISP_3V3", "DISP_I2C_EN", R0402, local=("DISP_3V3", "DISP_I2C_EN"))
rc(s, "C90", C, "100nF", 98 * G, 40 * G, "DISP_I2C_EN", "GND", C0402, local=("DISP_I2C_EN",))
rc(s, "R91", R, "2.2k", 104 * G, 40 * G, "DISP_3V3", "DISP_SCL_3V3", R0402, local=("DISP_3V3", "DISP_SCL_3V3"))
rc(s, "R92", R, "2.2k", 110 * G, 40 * G, "DISP_3V3", "DISP_SDA_3V3", R0402, local=("DISP_3V3", "DISP_SDA_3V3"))
# 3.3 V for the connector's pin 22
s.part("U13", "Regulator_Linear:AP2112K-3.3", "AP2112K-3.3", 80 * G, 80 * G,
       {"1": "VBAT", "2": "GND", "3": "DISP_PWR_EN", "4": "NC", "5": "DISP_3V3"},
       footprint="Package_TO_SOT_SMD:SOT-23-5", local=("DISP_3V3",))
rc(s, "C91", C, "1uF", 70 * G, 90 * G, "VBAT", "GND", C0402)
rc(s, "C92", C, "1uF", 90 * G, 90 * G, "DISP_3V3", "GND", C0402, local=("DISP_3V3",))
# 5 V boost for the panel's power cable
s.part("U12", "Converter_DCDC:TPS61022", "TPS61022 5 V boost", 130 * G, 80 * G,
       {"1": "GND", "2": "BST_SW", "3": "DISP_5V", "4": "BST_FB", "5": "DISP_PWR_EN", "6": "GND", "7": "VBAT"},
       footprint="Package_DFN_QFN:Texas_RWU0007A_VQFN-7_2x2mm_P0.5mm", local=("BST_SW", "DISP_5V", "BST_FB"),
       note="MODE low = auto PFM for light-load efficiency")
s.part("L2", "Device:L_Small", "1uH 3A", 120 * G, 70 * G, {"1": "VBAT", "2": "BST_SW"},
       footprint="Inductor_SMD:L_Coilcraft_XAL4020-XXX", local=("BST_SW",))
rc(s, "C93", C, "10uF", 116 * G, 90 * G, "VBAT", "GND", C0603)
rc(s, "R93", R, "732k 1%", 146 * G, 74 * G, "DISP_5V", "BST_FB", R0402, local=("DISP_5V", "BST_FB"),
   note="VOUT = 0.6 V x (1 + R93/R94) = 5.0 V; check VREF in the TPS61022 datasheet")
rc(s, "R94", R, "100k 1%", 146 * G, 86 * G, "BST_FB", "GND", R0402, local=("BST_FB",))
for k in range(2):
    rc(s, f"C{94 + k}", C, "22uF", (154 + 6 * k) * G, 86 * G, "DISP_5V", "GND", C0805, local=("DISP_5V",))
s.part("J21", "Connector_Generic:Conn_01x02", "Panel 5 V cable", 175 * G, 80 * G, {"1": "DISP_5V", "2": "GND"},
       footprint="Connector_JST:JST_SH_SM02B-SRSS-TB_1x02-1MP_P1.00mm_Horizontal", local=("DISP_5V",),
       note="Pin 1 = 5 V, pin 2 = GND; make a lead to the panel's 5 V/GND header")
sheets.append(s)

# ------------------------------------------------------------------ root sheet
for old in ("usb_power.kicad_sch",):
    p = os.path.join(OUT, old)
    if os.path.exists(p):
        os.remove(p)
os.makedirs(OUT, exist_ok=True)
root = [f'(kicad_sch (version 20230121) (generator eeschema)\n  (uuid {ROOT_UUID})\n  (paper "A3")\n'
        f'  (title_block (title "N9-size Android phone") (comment 1 "v1 schematic, generated by tools/gen_schematic.py"))\n'
        f'  (lib_symbols)']
for i, sh in enumerate(sheets):
    x, y = 30 + (i % 3) * 120, 50 + (i // 3) * 70
    root.append(
        f'  (sheet (at {x} {y}) (size 90 40) (fields_autoplaced)\n'
        f'    (stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0.0000))\n'
        f'    (uuid {sh.sheet_uuid})\n'
        f'    (property "Sheetname" {q(sh.title)} (at {x} {y - 0.7} 0)\n'
        f'      (effects (font (size 1.27 1.27)) (justify left bottom)))\n'
        f'    (property "Sheetfile" {q(sh.filename)} (at {x} {y + 40.6} 0)\n'
        f'      (effects (font (size 1.27 1.27)) (justify left top)))\n'
        f'    (instances (project {q(PROJECT)} (path "/{ROOT_UUID}" (page "{sh.page}"))))\n  )')
    with open(os.path.join(OUT, sh.filename), "w") as f:
        f.write(sh.render().replace('(paper "A3")', '(paper "A2")' if sh.key == "module" else '(paper "A3")'))
root.append('  (sheet_instances (path "/" (page "1")))\n)\n')
with open(os.path.join(OUT, f"{PROJECT}.kicad_sch"), "w") as f:
    f.write("\n".join(root))
with open(os.path.join(OUT, "sym-lib-table"), "w") as f:
    f.write('(sym_lib_table\n  (lib (name "phone")(type "KiCad")(uri "${KIPRJMOD}/phone.kicad_sym")(options "")(descr "SC668S module"))\n)\n')
print("wrote", len(sheets) + 1, "schematic files to", os.path.normpath(OUT))
