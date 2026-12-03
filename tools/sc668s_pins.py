"""SC668S pad list, from Quectel "SC668S&SC696S Series Hardware Design" v1.0.0 (2023-06-20), Table 6.

Each group is (group name, side, [(pin name, [pad numbers], kicad electrical type)]).
"""


def rng(a, b):
    return list(range(a, b + 1))


GND_PADS = [3, 4, 18, 20, 31, 34, 35, 40, 43, 47, 56, 62, 87, 98, 101, 112, 125, 128, 130, 133, 135, 148, 150,
            159, 163, 170, 173, 176, 182, 193, 195, 219, 225, 243] + rng(257, 323)
RESERVED_PADS = [1, 2, 17] + rng(21, 27) + [29] + rng(102, 111) + [157, 160, 166, 214, 218] + rng(220, 222) + \
                [235, 239, 244]

PI, PO, IN, OUT, IO, OC, PAS = "power_in", "power_out", "input", "output", "bidirectional", "open_collector", "passive"


def csi(n, first):
    names = ["CLK_P", "CLK_N", "LN0_P", "LN0_N", "LN1_P", "LN1_N", "LN2_P", "LN2_N", "LN3_P", "LN3_N"]
    return [(f"CSI{n}_{s}", [first + i], IN) for i, s in enumerate(names)]


LEFT = [
    ("Power", [("VBAT", [36, 37, 38], PI), ("VRTC", [16], PAS), ("LDO9A_1V8", [9], PO), ("LDO12A_1V8", [10], PO),
               ("LDO14A_1V8", [158], PO), ("ELDO1_2V8", [11], PO), ("ELDO2_2V85", [12], PO),
               ("LDO1C_1V2", [15], PO), ("LDO2C_1V1", [13], PO), ("LDO3C_2V8", [14], PO)]),
    ("Keys", [("PWRKEY", [39], IN), ("VOL_UP", [146], IN), ("VOL_DOWN", [147], IN), ("CBL_PWR_N", [240], IN),
              ("USB_BOOT", [57], IN)]),
    ("USB", [("USB_VBUS", [41, 42], IN), ("USB_DP", [32], IO), ("USB_DM", [33], IO), ("USB_CC1", [224], IO),
             ("USB_CC2", [223], IO), ("USB_SS_SEL", [226], OUT), ("USB_ID", [30], OUT), ("GPIO_130", [247], IO),
             ("USB_SS1_RX_P", [171], IN), ("USB_SS1_RX_M", [172], IN), ("USB_SS1_TX_P", [174], OUT),
             ("USB_SS1_TX_M", [175], OUT), ("USB_SS2_RX_P", [162], IN), ("USB_SS2_RX_M", [161], IN),
             ("USB_SS2_TX_P", [165], OUT), ("USB_SS2_TX_M", [164], OUT), ("DP_AUX_P", [216], IO),
             ("DP_AUX_N", [215], IO), ("DP_HPD", [217], IN)]),
    ("SIM", [("USIM1_VDD", [141], PO), ("USIM1_DATA", [142], IO), ("USIM1_CLK", [143], OUT),
             ("USIM1_RST", [144], OUT), ("USIM1_DET", [145], IN), ("USIM2_VDD", [210], PO),
             ("USIM2_DATA", [209], IO), ("USIM2_CLK", [208], OUT), ("USIM2_RST", [207], OUT),
             ("USIM2_DET", [256], IN)]),
    ("SD", [("SD_VDD", [63], PO), ("SD_PU_VDD", [179], PO), ("SD_CLK", [70], OUT), ("SD_CMD", [69], IO),
            ("SD_DATA0", [68], IO), ("SD_DATA1", [67], IO), ("SD_DATA2", [66], IO), ("SD_DATA3", [65], IO),
            ("SD_DET", [64], IN)]),
    ("UART/SPI/I2C/I2S", [("DBG_TXD", [5], OUT), ("DBG_RXD", [6], IN), ("UART03_TXD", [7], OUT),
                          ("UART03_RXD", [8], IN), ("UART00_TXD", [199], OUT), ("UART00_RXD", [198], IN),
                          ("UART00_RTS", [245], OUT), ("UART00_CTS", [246], IN), ("I2C11_SCL", [205], OC),
                          ("I2C11_SDA", [204], OC), ("SPI10_CS", [58], OUT), ("SPI10_CLK", [59], OUT),
                          ("SPI10_MOSI", [60], OUT), ("SPI10_MISO", [61], IN), ("SPI13_CS", [203], OUT),
                          ("SPI13_CLK", [250], OUT), ("SPI13_MOSI", [249], OUT), ("SPI13_MISO", [251], IN),
                          ("MI2S_DATA0", [154], IO), ("MI2S_DATA1", [155], IO), ("MI2S_WS", [156], OUT),
                          ("MI2S_SCLK", [212], OUT)]),
    ("RF/misc", [("ANT_MAIN", [19], IO), ("ANT_DRX", [149], IN), ("ANT_GNSS", [134], IN),
                 ("ANT_WIFI/BT", [129], IO), ("GNSS_LNA_EN", [202], OUT), ("GRFC_33", [241], IO),
                 ("GRFC_36", [242], IO), ("ADC0", [151], IN), ("ADC1", [153], IN), ("S2A", [211], PAS),
                 ("S2B", [233], PAS)]),
]

RIGHT = [
    ("LCM", [("DSI_CLK_P", [115], OUT), ("DSI_CLK_N", [116], OUT), ("DSI_LN0_P", [117], OUT),
             ("DSI_LN0_N", [118], OUT), ("DSI_LN1_P", [119], OUT), ("DSI_LN1_N", [120], OUT),
             ("DSI_LN2_P", [121], OUT), ("DSI_LN2_N", [122], OUT), ("DSI_LN3_P", [123], OUT),
             ("DSI_LN3_N", [124], OUT), ("LCD_TE", [126], IN), ("LCD_RST", [127], OUT), ("PWM", [152], OUT)]),
    ("Touch", [("TP_RST", [138], OUT), ("TP_INT", [139], IN), ("TP_I2C_SCL", [140], OC),
               ("TP_I2C_SDA", [206], OC)]),
    ("Cameras", csi(0, 77) + csi(1, 88) + csi(2, 183) + [
        ("MCAM_MCLK", [99], OUT), ("SCAM_MCLK", [100], OUT), ("DCAM_MCLK", [194], OUT), ("CAM4_MCLK", [236], OUT),
        ("MCAM_RST", [74], OUT), ("SCAM_RST", [72], OUT), ("DCAM_RST", [180], OUT), ("MCAM_PWDN", [73], OUT),
        ("SCAM_PWDN", [71], OUT), ("DCAM_PWDN", [181], OUT), ("CAM_I2C_SCL", [75], OC),
        ("CAM_I2C_SDA", [76], OC), ("DCAM_I2C_SCL", [196], OC), ("DCAM_I2C_SDA", [197], OC)]),
    ("Audio", [("MIC1_P", [44], IN), ("MIC1_M", [45], IN), ("MIC2_P", [46], IN), ("MIC3_P", [169], IN),
               ("MIC_GND", [168], PAS), ("MIC_BIAS1", [167], OUT), ("MIC_BIAS3", [28], OUT), ("HS_DET", [48], IN),
               ("HPH_L", [49], OUT), ("HPH_R", [51], OUT), ("HPH_GND", [50], PAS), ("EAR_P", [53], OUT),
               ("EAR_M", [52], OUT), ("SPK_P", [55], OUT), ("SPK_M", [54], OUT)]),
    ("Sensors", [("SENSOR_I2C_SCL", [131], OC), ("SENSOR_I2C_SDA", [132], OC), ("ACCL_INT", [252], IN),
                 ("GYRO_INT", [255], IN), ("MAG_INT", [254], IN), ("ALPS_INT", [253], IN)]),
    ("GPIO", [(f"GPIO_{g}", [p], IO) for g, p in [(8, 227), (9, 228), (26, 136), (27, 137), (43, 238), (83, 200),
                                                  (84, 201), (85, 237), (95, 113), (97, 114), (117, 213),
                                                  (119, 234), (123, 230), (124, 229), (125, 232), (126, 231),
                                                  (127, 178), (128, 177), (131, 248)]]),
]


def all_pads():
    pads = list(GND_PADS) + list(RESERVED_PADS)
    for _, pins in LEFT + RIGHT:
        for _, nums, _ in pins:
            pads += nums
    return pads


if __name__ == "__main__":
    pads = all_pads()
    dup = sorted({p for p in pads if pads.count(p) > 1})
    missing = sorted(set(range(1, 324)) - set(pads))
    print(len(pads), "pads; duplicates:", dup, "missing:", missing)
