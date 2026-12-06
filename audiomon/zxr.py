# SPDX-License-Identifier: GPL-2.0-only
"""The Sound Blaster ZxR, registered at run time.

The shared kit (sbae9kit) knows the AE-9 and the AE-7; its vendored copy in
this repo is checked byte for byte by tests/test_kit.py, so the ZxR is added
from the app side instead: a Model appended to boards.MODELS, the kit's name,
driver-name and PCM-device checks widened for it, and the PCM devices mapped
to the ZxR's jacks:

    playback  0 ZxR ACM  (Speakers, Headphones and Direct Stereo)
              1 raw-ALSA Direct Stereo (not a managed PipeWire sink)
              4 Sound Blaster ZxR DBpro Optical Out
    capture   0 ZxR Mic                      2 ZxR What U Hear (2 or 6 ch)
              3 Sound Blaster ZxR DBpro Optical In  6 Sound Blaster ZxR DBpro Rear RCA In

The driver's single-output mode plays every Output Select mode on PCM 0.
PCM 1 remains only a raw-ALSA alternative for players that open the hardware
directly; it is not metered as a second output.

The proper fix belongs in SbAe9-Kit (a zxr Model, and a card_driver field for
the "SB-ZxR" card driver name); this module can go away once that lands.
Nothing here writes to the card or to sysfs.

It is imported by audiomon.core, before any card is looked up, so every app
module sees the registered model too.
"""

import re

from sbae9kit import ae9, boards

ZXR_DRIVER = "SB-ZxR"        # card->driver; the PCI driver module keeps the AE name
ZXR_ID = "ZxR"               # the ALSA card id (mixed case)

# The ZxR's ALSA PCM numbers. The DBpro is three devices of its own, not the
# AE-9's PCM 1/3: optical in is 3, optical out 4 (passthrough 5), rear RCA 6.
ZXR_PCMS = {
    "playback": 0,           # Speakers, Headphones and Direct Stereo
    "direct_raw": 1,         # raw-ALSA alternative, not a managed sink
    "mic": 0,                # capture side of PCM 0
    "what_u_hear": 2,        # 2 ch, or 6 ch (5.1) in the 5.1 duplex profile
    "optical_in": 3,
    "optical_out": 4,
    "optical_passthrough": 5,
    "line_in": 6,            # DBpro rear RCA
}

# Wording and capabilities the controls and PCMs can't say. Controls that
# exist decide themselves: card.has() still hides anything missing.
_FEATURES = {
    "head_unit": False,          # no external head unit
    "optical_in": True,          # capture PCM 3
    "direct_51": False,          # Direct Stereo is stereo only
    "dsd": False,                # no native DSD
    "hp_gain": "software",       # ACM 600 Ohm Gain (a relay, not a gain stage)
    "hp_gain_names": ("Normal (32/300 Ω)", "High (600 Ω)"),
    "dsp_51_analog": True,       # 5.1 analog on PCM 0
    "optical_out": True,         # always PCM 4, no switch
    "optical_out_max": 96000,    # the ZxR optical output tops out at 96 kHz
    "dac_filters": 0,
    "lighting": False,
    # AC-3 / DTS are encoded on the PC to PCM 5 (stereo): the driver's encoder
    # path is unchanged. What U Hear itself now has a 6-channel 5.1 tap (see
    # whu_channels); the user-space DDL bridge reads that, not PCM 5.
    "encoder": True, "encoder_pcm": 5, "encoder_51": False,
    "aux_in": False,
    "line_in": True,             # capture PCM 6 (DBpro rear RCA)
    "input_select": False,
    "front_mic": False,
    "speaker_setup": True,       # levels, distances, bass redirect, full-range
    "scout": True,               # Scout Mode is implemented
    "output_select": True,       # one "Output Select": Headphones/Speakers/Direct Stereo
    "direct_select": True,       # Direct Mode is a value of that control
    "single_output": True,       # one PipeWire sink; PCM 0 plays every output
    "master_step": 1.0,          # Master Playback Volume: 0..90, 1 dB per step
    "master_switch": True,       # Master Playback Switch (DAC mute; off = muted)
    "eq_zero": 0,                # EQ -120..120, 0 = 0 dB
    "eq_step": 0.1,              # 0.1 dB per step
    "fixed_bits": "24-bit",      # 24 msbits in 32-bit words
    "direct_rates": (44100, 48000, 88200, 96000, 192000),
    "dsp_rates": (44100, 48000, 88200, 96000),
    "direct_channels": 2,
    "mic_rates": (16000, 44100, 48000, 88200, 96000),
    "whu_rates": (48000,),       # What U Hear is 48 kHz only
    "whu_channels": (2, 6),      # stereo, or the DSP's 5.1 mix
    "whu_channel_map": ("FL", "FR", "FC", "LFE", "RL", "RR"),   # Windows 5.1 order
    "formats": None,
}

ZXR = boards.Model(
    "zxr", "ZxR", "Sound Blaster ZxR", ZXR_ID, "zxr",
    (0x0033, 0x0010),            # PCI subsystem device IDs seen on ZxRs
    True, provisional=True, pci_devices=(0x0012,), features=_FEATURES)

_OUR_DRIVERS = {boards.DRIVER, ZXR_DRIVER.replace("-", "_")}
_registered = False

def _model_by_name(text):
    """boards.model_by_name(), with the ZxR's name handled explicitly (the
    kit's AE-?N regex can't match "ZxR")."""
    t = (text or "").upper()
    if re.search(r"\bZXR\b", t) or "SOUND BLASTER ZXR" in t:
        return ZXR
    return _real_model_by_name(text)


def _model_by_card_id(card_id):
    """boards.model_by_card_id(), case-insensitively for the ZxR's mixed-case
    ALSA id ("ZxR")."""
    if card_id and str(card_id).upper() == ZXR.card_id.upper():
        return ZXR
    return _real_model_by_card_id(card_id)


def _is_our_card(props, card=None):
    """ae9.is_our_card(), accepting the ZxR's "SB-ZxR" card driver too."""
    if ae9.is_app_node(props) or ae9._true(props.get("node.virtual")):
        return False
    drv = str(props.get("alsa.driver_name", "")).replace("-", "_")
    if drv and drv not in _OUR_DRIVERS:
        return False
    if card is None:
        return bool(drv) or boards.model_for_props(props) is not None
    if str(props.get("alsa.id", "")).upper() == card.id.upper():
        return True
    path = str(props.get("api.alsa.path", "")).upper()
    if path.startswith(f"HW:{card.id.upper()},"):
        return True
    if drv and path.startswith(f"HW:{card.index},"):
        return True
    if f".{card.model.node_prefix}_" in str(props.get("node.name", "")).lower():
        return True
    return bool(drv) and str(props.get("alsa.card", "")) == str(card.index)


def _our_dev(props):
    """ae9._our_dev(), accepting the ZxR's "SB-ZxR" card driver too."""
    path = str(props.get("api.alsa.path", ""))
    m = _OUR_HW.match(path)
    if m:
        return int(m.group(2))
    m = ae9._NUM_HW.match(path)
    if m and str(props.get("alsa.driver_name", "")).replace("-", "_") in _OUR_DRIVERS:
        return int(m.group(1))
    return None


def _zxr_dev(props):
    """A ZxR node's PCM device number: from alsa.device (what pw-dump lists),
    else hw:ZxR,N / hw:<index>,N."""
    dev = props.get("alsa.device")
    try:
        return int(dev)
    except (TypeError, ValueError):
        return _our_dev(props)


def _is_zxr(props):
    """Whether these props are one of the ZxR's nodes (by id, path, card name
    or the "SB-ZxR" card driver)."""
    path = str(props.get("api.alsa.path", "")).upper()
    return (str(props.get("alsa.id", "")).upper() == ZXR_ID.upper()
            or path.startswith(f"HW:{ZXR_ID.upper()},")
            or ZXR_ID.upper() in str(props.get("alsa.card_name", "")).upper()
            or ZXR_ID.upper() in str(props.get("api.alsa.card.name", "")).upper()
            or str(props.get("alsa.driver_name", "")) == ZXR_DRIVER)


def _output_kind(props):
    """ae9.output_kind(), with the ZxR's PCMs: 4 is the optical output and 0
    is the one managed output, whatever Output Select says (Speakers,
    Headphones or Direct Stereo). PCM 1 is a raw-ALSA alternative, never a
    managed PipeWire sink."""
    if _is_zxr(props):
        name = str(props.get("node.name", "")).lower()
        desc = str(props.get("node.description", "")).lower()
        dev = _zxr_dev(props)
        if dev == 4 or "optical" in name or "iec958" in name or "optical out" in desc:
            return "optical_out"
        if dev == 1:
            return "raw_alt"
        return "main"
    return _real_output_kind(props)


def _input_kind(props):
    """ae9.input_kind(), with the ZxR's PCMs: 0 mic, 2 What U Hear (stereo or
    the 5.1 profile's six-channel what_u_hear_51), 3 optical in, 6 line in."""
    if _is_zxr(props):
        name = str(props.get("node.name", "")).lower()
        desc = str(props.get("node.description", "")).lower()
        dev = _zxr_dev(props)
        if dev == 2 or "what_u_hear" in name or "what u hear" in desc:
            return "what_u_hear"
        if dev == 3 or "optical" in name or "optical" in desc or "iec958" in name:
            return "optical_in"
        if dev == 6 or "line_in" in name or "line in" in name or "rear rca" in desc:
            return "line_in"
        return "mic"
    return _real_input_kind(props)


def register():
    """Add the ZxR to the kit's model table and PipeWire checks (idempotent)."""
    global _registered, _real_model_by_name, _real_model_by_card_id, _OUR_HW
    global _real_output_kind, _real_input_kind
    if _registered:
        return ZXR
    boards.MODELS.setdefault("zxr", ZXR)

    _real_model_by_name = boards.model_by_name
    boards.model_by_name = _model_by_name
    _real_model_by_card_id = boards.model_by_card_id
    boards.model_by_card_id = _model_by_card_id

    # The kit builds this regex at import from MODELS: rebuild it with ZxR.
    _OUR_HW = re.compile(r"^hw:(%s),(\d+)$" % "|".join(
        re.escape(m.card_id) for m in boards.MODELS.values()), re.I)

    _real_output_kind = ae9.output_kind
    _real_input_kind = ae9.input_kind
    ae9.output_kind = _output_kind
    ae9.input_kind = _input_kind
    ae9.is_our_card = _is_our_card
    ae9._our_dev = _our_dev
    ae9._OUR_HW = _OUR_HW
    _registered = True
    return ZXR


def is_zxr(card=None):
    """The card (or the detected one) is a Sound Blaster ZxR."""
    card = core_card() if card is None else card
    return card is not None and card.key == ZXR.key


def core_card():
    """The detected card, without importing audiomon.core (avoids a cycle)."""
    from . import core
    return core.card()
