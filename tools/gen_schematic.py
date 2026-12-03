#!/usr/bin/env python3
"""Generate the first-pass KiCad 7 schematic for the phone.

Every connection is made by a net label placed on a pin's end, so no wires are
drawn. Re-run this script after editing the netlist tables below:

    python3 tools/gen_schematic.py && kicad-cli sch erc hardware/phone/phone.kicad_sch

The SC668S module itself is not in the schematic yet: its pinout comes from the
SC668S hardware design guide. Until then, the "Module placeholder" sheet holds
PWR_FLAG markers for the rails the module will supply, so ERC can run.
"""
import copy
import os
import uuid

from kiutils.symbol import SymbolLib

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
        _lib_cache[lib] = {s.entryName: s for s in SymbolLib.from_file(f"{LIBDIR}/{lib}.kicad_sym").symbols}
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


R = "Device:R_Small"
C = "Device:C_Small"
R0402 = "Resistor_SMD:R_0402_1005Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"
CHECK = "Confirm against the SC668S hardware design guide"


def rc(sh, ref, lib, value, x, y, top, bottom, fp, local=()):
    sh.part(ref, lib, value, x, y, {"1": top, "2": bottom}, footprint=fp, local=local)


sheets = []

# ---------------------------------------------------------------- USB-C and battery
s = Sheet("usb_power", "USB-C, ESD and battery", "usb_power.kicad_sch", 2)
s.text("USB-C input (sink only, USB 2.0) and battery connector. The SC668S charger and fuel gauge are expected inside the module.", 20, 20)
s.text("If the module handles Type-C CC detection itself, remove R1/R2 and route USB_CC1/USB_CC2 to the module.", 20, 26)
s.part("J1", "Connector:USB_C_Receptacle_USB2.0_14P", "USB-C 2.0 receptacle", 60, 80,
       {"A1": "GND", "A4": "VBUS", "A5": "USB_CC1", "B5": "USB_CC2", "A6": "USB_DP", "B6": "USB_DP",
        "A7": "USB_DM", "B7": "USB_DM", "S1": "GND"}, footprint="")
s.part("U1", "Power_Protection:USBLC6-2P6", "USBLC6-2P6", 160, 70,
       {"1": "USB_DP", "6": "USB_DP", "3": "USB_DM", "4": "USB_DM", "5": "VBUS", "2": "GND"})
s.part("D1", "Device:D_TVS", "SMF5.0A (VBUS TVS)", 160, 110, {"1": "VBUS", "2": "GND"},
       footprint="Diode_SMD:D_SOD-123F")
rc(s, "R1", R, "5.1k", 120, 140, "USB_CC1", "GND", R0402)
rc(s, "R2", R, "5.1k", 140, 140, "USB_CC2", "GND", R0402)
rc(s, "C1", C, "10uF 10V", 180, 140, "VBUS", "GND", C0603)
s.part("J2", "Connector_Generic:Conn_01x04", "Battery 5,000 mAh", 260, 80,
       {"1": "VBAT", "2": "BAT_THERM", "3": "BAT_ID", "4": "GND"}, footprint="")
rc(s, "C2", C, "100uF 6.3V", 240, 140, "VBAT", "GND", C1206)
rc(s, "C3", C, "100nF", 260, 140, "VBAT", "GND", C0402)
rc(s, "C4", C, "33pF", 280, 140, "VBAT", "GND", C0402)
s.text("VBAT caps: values follow common Quectel practice for 2-3 A transmit bursts. " + CHECK + ".", 20, 190)
sheets.append(s)

# ---------------------------------------------------------------- SIM and microSD
s = Sheet("sim_sd", "Hybrid SIM tray: SIM1, and SIM2 or microSD", "sim_sd.kicad_sch", 3)
s.text("Hybrid tray: slot 1 = nano-SIM, slot 2 = nano-SIM or microSD. J3/J4/J5 are drawn separately; one hybrid tray connector replaces them at layout.", 20, 20)
s.text("22R series + 33pF to GND on RST/CLK/DATA and 100nF on VDD: common Quectel SIM practice. " + CHECK + ". Add a TVS array per SIM at layout.", 20, 26)
for i, (sim, x0) in enumerate((("SIM1", 40), ("SIM2", 200))):
    j = f"J{3 + i}"
    s.part(j, "Connector:SIM_Card", f"nano-SIM ({sim})", x0 + 20, 70,
           {"1": f"{sim}_VDD", "2": f"{sim}_RST_C", "3": f"{sim}_CLK_C", "5": "GND", "6": "NC",
            "7": f"{sim}_DATA_C"}, footprint="",
           local=(f"{sim}_RST_C", f"{sim}_CLK_C", f"{sim}_DATA_C"))
    base = 10 * i
    for k, sig in enumerate(("RST", "CLK", "DATA")):
        rc(s, f"R{10 + base + k}", R, "22R", x0 + 20 * k, 120, f"{sim}_{sig}", f"{sim}_{sig}_C", R0402,
           local=(f"{sim}_{sig}_C",))
        rc(s, f"C{10 + base + k}", C, "33pF", x0 + 20 * k, 150, f"{sim}_{sig}_C", "GND", C0402,
           local=(f"{sim}_{sig}_C",))
    rc(s, f"C{13 + base}", C, "100nF", x0 + 60, 150, f"{sim}_VDD", "GND", C0402)
s.part("J5", "Connector:Micro_SD_Card", "microSD (slot 2)", 360, 80,
       {"1": "SD_DATA2", "2": "SD_DATA3", "3": "SD_CMD", "4": "SD_VDD", "5": "SD_CLK", "6": "GND",
        "7": "SD_DATA0", "8": "SD_DATA1", "9": "GND"}, footprint="")
rc(s, "C30", C, "100nF", 340, 150, "SD_VDD", "GND", C0402)
rc(s, "C31", C, "4.7uF", 360, 150, "SD_VDD", "GND", C0402)
s.text("Card detect: the hybrid tray connector's detect switch goes to a module GPIO (SD_DET). Not drawn until the connector is chosen.", 20, 200)
sheets.append(s)

# ---------------------------------------------------------------- audio jack, buttons, haptics
s = Sheet("audio_controls", "3.5 mm jack, buttons and vibration", "audio_controls.kicad_sch", 4)
s.text("3.5 mm jack wired CTIA (tip L, ring 1 R, ring 2 GND, sleeve mic). Headset detect needs a jack with a switch pin; pick the part at layout.", 20, 20)
s.part("J6", "Connector_Audio:AudioJack4", "3.5 mm CTIA jack", 40, 70,
       {"T": "HPH_L", "R1": "HPH_R", "R2": "GND", "S": "HS_MIC"}, footprint="")
s.part("SW1", "Switch:SW_Push", "Power key", 40, 120, {"1": "PWRKEY_N", "2": "GND"}, footprint="")
s.part("SW2", "Switch:SW_Push", "Volume up", 40, 140, {"1": "VOL_UP_N", "2": "GND"}, footprint="")
s.part("SW3", "Switch:SW_Push", "Volume down", 40, 160, {"1": "VOL_DOWN_N", "2": "GND"}, footprint="")
s.part("U2", "Driver_Haptic:DRV2605LDGS", "DRV2605L", 180, 90,
       {"10": "VBAT", "6": "VBAT", "2": "I2C_SENS_SCL", "3": "I2C_SENS_SDA", "4": "HAPTIC_TRIG",
        "5": "HAPTIC_EN", "8": "GND", "1": "HAPTIC_REG", "7": "MOTOR_P", "9": "MOTOR_N"},
       local=("HAPTIC_REG", "MOTOR_P", "MOTOR_N"))
rc(s, "C40", C, "1uF", 160, 140, "HAPTIC_REG", "GND", C0402, local=("HAPTIC_REG",))
rc(s, "C41", C, "1uF", 180, 140, "VBAT", "GND", C0402)
s.part("M1", "Motor:Motor_DC", "Coin vibration motor (ERM)", 240, 90, {"1": "MOTOR_P", "2": "MOTOR_N"},
       footprint="", local=("MOTOR_P", "MOTOR_N"))
sheets.append(s)

# ---------------------------------------------------------------- sensors
s = Sheet("sensors", "Motion and compass sensors", "sensors.kicad_sch", 5)
s.text("All sensors share one 1.8 V I2C bus (I2C_SENS). Proximity/ambient light sensor still to choose: it needs 1.8 V I/O.", 20, 20)
s.part("U3", "Sensor_Motion:LSM6DSL", "LSM6DSL accel + gyro", 60, 80,
       {"8": "VDD_1V8", "5": "VDD_1V8", "6": "GND", "13": "I2C_SENS_SCL", "14": "I2C_SENS_SDA",
        "12": "VDD_1V8", "1": "GND", "2": "GND", "3": "GND", "4": "IMU_INT1", "9": "IMU_INT2"})
rc(s, "C50", C, "100nF", 40, 130, "VDD_1V8", "GND", C0402)
rc(s, "C51", C, "100nF", 60, 130, "VDD_1V8", "GND", C0402)
s.part("U4", "Sensor_Magnetic:MMC5633NJL", "MMC5633NJL compass", 180, 80,
       {"B1": "VDD_1V8", "A1": "GND", "A2": "I2C_SENS_SCL", "B2": "I2C_SENS_SDA"})
rc(s, "C52", C, "1uF", 180, 130, "VDD_1V8", "GND", C0402)
rc(s, "R50", R, "2.2k", 260, 80, "VDD_1V8", "I2C_SENS_SCL", R0402)
rc(s, "R51", R, "2.2k", 280, 80, "VDD_1V8", "I2C_SENS_SDA", R0402)
sheets.append(s)

# ---------------------------------------------------------------- module placeholder
s = Sheet("module", "SC668S module (placeholder)", "module.kicad_sch", 6)
s.text("PLACEHOLDER. The SC668S symbol goes here once we have its hardware design guide. Every global label on the other sheets", 20, 20)
s.text("(USB_DP, SIM1_DATA, SD_CMD, I2C_SENS_SDA, HPH_L, PWRKEY_N ...) connects to a module pin.", 20, 26)
s.text("These PWR_FLAGs stand in for rails the module or battery will drive, so ERC can run today. Delete them when the module is added.", 20, 32)
for n, net in enumerate(("GND", "VBAT", "VBUS", "VDD_1V8", "SIM1_VDD", "SIM2_VDD", "SD_VDD")):
    s.flag(n + 1, net, 40 + 30 * n, 80)
sheets.append(s)

# ---------------------------------------------------------------- root sheet
os.makedirs(OUT, exist_ok=True)
root = [f'(kicad_sch (version 20230121) (generator eeschema)\n  (uuid {ROOT_UUID})\n  (paper "A3")\n'
        f'  (title_block (title "N9-size Android phone") (comment 1 "v1 first-pass schematic, generated by tools/gen_schematic.py"))\n'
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
        f.write(sh.render())
root.append('  (sheet_instances (path "/" (page "1")))\n)\n')
with open(os.path.join(OUT, f"{PROJECT}.kicad_sch"), "w") as f:
    f.write("\n".join(root))
print("wrote", len(sheets) + 1, "schematic files to", os.path.normpath(OUT))
