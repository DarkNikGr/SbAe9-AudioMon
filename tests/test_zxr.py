# SPDX-License-Identifier: GPL-2.0-only
"""The Sound Blaster ZxR: detection, its PCMs, PipeWire nodes and the card
selector.

The card is registered at run time (audiomon/zxr.py), so the vendored kit
stays byte-for-byte unchanged. Its fake card lives in tests/support.py."""

import json
import time
import unittest

import support  # noqa: E402

support.setup()

from sbae9kit import ae9, boards, testing  # noqa: E402
from audiomon import core, driverstate, monitor, pipewire, zxr  # noqa: E402
from test_ae9_monitor import MonitorTest, process, wait_until  # noqa: E402

ZXR_TAPS = ["monitor", "optical_out", "wuh", "mic", "optical", "line_in"]


def node(i, media_class, name, dev, desc="", path=None, driver="SB-ZxR",
         card_name="Sound Blaster ZxR"):
    """A pw-dump Node object as the real ZxR reports it (alsa.device set)."""
    props = {"node.name": name, "node.description": desc or name,
             "media.class": media_class,
             "api.alsa.path": path or f"hw:ZxR,{dev}",
             "alsa.id": "ZxR", "alsa.device": str(dev),
             "alsa.driver_name": driver, "alsa.card_name": card_name}
    return {"id": i, "type": "PipeWire:Interface:Node",
            "info": {"state": "idle", "props": props, "params": {}}}


class Detection(unittest.TestCase):
    def tearDown(self):
        core.select_card("")
        support.reset()

    def test_card_id_driver_and_subsystem(self):
        support.sound_tree(testing.HDMI_CARD, testing.AE9_CARD, support.ZXR_CARD)
        self.assertEqual([c.id for c in core.cards()], ["AE9", "ZxR"])
        core.select_card("zxr")
        card = core.card()
        self.assertEqual((card.id, card.key, card.short, card.name),
                         ("ZxR", "zxr", "ZxR", "Sound Blaster ZxR"))
        self.assertEqual(card.source, "card_id")
        self.assertEqual(card.subsystem, 0x0033)
        self.assertEqual(core.card_id(), "ZxR")
        self.assertEqual(core.card_name(), "Sound Blaster ZxR")
        self.assertEqual(driverstate.card_proc(), "/proc/asound/ZxR")

    def test_card_model_names_it(self):
        # a renamed ALSA id: only the driver's "Card Model" names the ZxR
        renamed = ("Studio", "SB-ZxR", "Creative Labs Sound Blaster ZxR at 0xfbf04000 irq 46",
                   (0x1102, 0x0033), "snd-hda-codec-creative",
                   ("0p", "0c", "1p", "2c", "3c", "4p", "6c"))
        support.CARD_MODELS[1] = "Sound Blaster ZxR"
        support.sound_tree(testing.HDMI_CARD, renamed)
        self.assertEqual((core.card().id, core.card().short, core.card().source),
                         ("Studio", "ZxR", "card_model"))

    def test_longname_and_subsystem_fall_back(self):
        for card in (support.ZXR_CARD,
                     ("Generic", "SB-ZxR", "Creative Labs Sound Blaster ZxR at 0xfbf04000 irq 46",
                      (0x1102, 0x0033), "snd-hda-codec-creative", ("0p", "0c"))):
            support.sound_tree(card)
            self.assertEqual(core.card().short, "ZxR")


class Model(unittest.TestCase):
    """The ZxR's own PCM numbers and feature map, not the AE-9's."""

    def setUp(self):
        support.sound_tree(support.ZXR_CARD)
        core.select_card("zxr")

    def tearDown(self):
        core.select_card("")
        support.reset()

    def test_pcm_numbers_are_the_zxrs(self):
        self.assertEqual(zxr.ZXR_PCMS, {
            "playback": 0, "direct_raw": 1, "mic": 0, "what_u_hear": 2,
            "optical_in": 3, "optical_out": 4, "optical_passthrough": 5, "line_in": 6})
        self.assertEqual(monitor.TAP_PCMS["zxr"], {
            "optical_out": "4p", "mic": "0c", "optical": "3c", "line_in": "6c"})

    def test_features_match_the_card(self):
        f = core.card().features
        self.assertTrue(f["encoder"])                 # stereo AC-3/DTS on PCM 5
        self.assertEqual((f["encoder_pcm"], f["encoder_51"]), (5, False))
        self.assertTrue(f["optical_out"])
        self.assertEqual(f["optical_out_max"], 96000)
        self.assertEqual(f["whu_rates"], (48000,))    # What U Hear is 48 kHz only
        self.assertEqual(f["whu_channels"], (2, 6))   # stereo or the DSP's 5.1 mix
        self.assertEqual(f["whu_channel_map"], ("FL", "FR", "FC", "LFE", "RL", "RR"))
        self.assertEqual(list(f["whu_channel_map"]), core.CHANNEL_MAPS[6])
        self.assertEqual(f["line_in"], True)
        self.assertEqual(f["aux_in"], False)
        self.assertNotIn(384000, f["direct_rates"])
        self.assertNotIn(176400, f["direct_rates"])
        self.assertNotIn(384000, f["dsp_rates"])
        self.assertNotIn(176400, f["dsp_rates"])
        self.assertEqual(f["hp_gain_names"], ("Normal (32/300 Ω)", "High (600 Ω)"))
        self.assertEqual(f["master_step"], 1.0)
        self.assertTrue(f["master_switch"])           # Master Playback Switch (DAC mute)

    def test_the_zxr_has_no_ae9_only_controls(self):
        watch = set(driverstate.ZXR_WATCH)
        for name in ("Direct Mode Switch", "PCM Bit Depth", "Headphone Profile",
                     "Head Unit Output", "Voice Clarity Capture Switch",
                     "Mic EQ Capture Enum", "Voice Morphing Capture Enum",
                     "Headphone Virtualization Switch",
                     "Line Out Virtualization Switch", "Optical Out Mirror Switch",
                     "Mic Monitor Used Since Power-up"):
            self.assertNotIn(name, watch, name)
        for name in ("Output Select", "Direct Output", "ACM 600 Ohm Gain",
                     "Full-Range Front Speakers", "Full-Range Rear Speakers",
                     "Rear RCA In Mute Switch", "Voice Focus Capture Switch",
                     "Voice Morphing Capture Switch", "Voice Morphing Preset Capture Enum"):
            self.assertIn(name, watch, name)
        # wave-4 controls that the driver really exposes
        for name in ("Headphone Jack", "Mic Monitor Playback Volume",
                     "Bass Redirect Sub Boost Switch", "Speaker EQ Switch"):
            self.assertIn(name, watch, name)
        # the Windows Master mute and the volume it leaves untouched
        for name in ("Master Playback Switch", "Master Playback Volume"):
            self.assertIn(name, watch, name)
        # still unproven: no Mic EQ / PMR1 / polarity / speaker-type presets
        for name in ("PMR1", "Polarity Invert", "Speaker EQ Preset", "Fine-tuned for"):
            self.assertNotIn(name, watch, name)
        self.assertEqual(set(driverstate.watch_for(zxr.ZXR)), watch)
        ae9_watch = set(driverstate.watch_for(boards.MODELS["ae9"]))
        self.assertEqual(ae9_watch, set(driverstate.WATCH))   # the AE-9 path is unchanged
        # the ZxR's Master mute status is not part of the AE-9's watch
        for name in ("Master Playback Switch", "Master Playback Volume"):
            self.assertNotIn(name, ae9_watch, name)
        self.assertFalse(driverstate.health_for(zxr.ZXR))
        self.assertTrue(driverstate.health_for(boards.MODELS["ae9"]))

    def test_wave4_state_helpers(self):
        ds = {"Output Select": "Speakers", "Speaker Config": "5.1",
              "Bass Redirect Switch": "on", "Bass Redirect Sub Boost Switch": "on",
              "Speaker EQ Switch": "on", "Headphone Jack": "on"}
        self.assertTrue(driverstate.sub_boost_active(ds))
        self.assertFalse(driverstate.sub_boost_active(
            dict(ds, **{"Bass Redirect Switch": "off"})))
        self.assertFalse(driverstate.sub_boost_active(
            dict(ds, **{"Speaker Config": "2.0"})))
        self.assertTrue(driverstate.speaker_eq_on(ds))
        self.assertFalse(driverstate.speaker_eq_on(
            dict(ds, **{"Speaker EQ Switch": "off"})))
        self.assertTrue(driverstate.headphone_jack(ds))
        self.assertFalse(driverstate.headphone_jack({"Headphone Jack": "off"}))
        self.assertIsNone(driverstate.headphone_jack({}))   # older driver / other card
        # Master Playback Switch: on = sound, off = muted, absent = unknown
        self.assertFalse(driverstate.master_mute({"Master Playback Switch": "on"}))
        self.assertTrue(driverstate.master_mute({"Master Playback Switch": "off"}))
        self.assertIsNone(driverstate.master_mute({}))      # older driver / other card

    def test_zxr_rules_use_output_select(self):
        ds = {"Output Select": "Speakers", "Direct Output": "Speakers",
              "SBX Switch": "on", "Speaker Config": "5.1", "Bass Redirect Switch": "on",
              "ACM 600 Ohm Gain": "off"}
        self.assertTrue(driverstate.in_dsp_mode(ds, zxr.ZXR))
        self.assertFalse(driverstate.headphone_mode(ds, zxr.ZXR))
        self.assertEqual(driverstate.output_jack(ds, zxr.ZXR), "RCA out")
        self.assertTrue(driverstate.bass_redirect_no_lows(ds))
        self.assertTrue(driverstate.in_dsp_mode(
            dict(ds, **{"Output Select": "Headphones"}), zxr.ZXR))
        self.assertTrue(driverstate.headphone_mode(
            dict(ds, **{"Output Select": "Headphones"}), zxr.ZXR))
        self.assertEqual(driverstate.output_jack(
            dict(ds, **{"Output Select": "Headphones"}), zxr.ZXR), "headphones")
        direct = dict(ds, **{"Output Select": "Direct Stereo", "Direct Output": "Headphones"})
        self.assertFalse(driverstate.in_dsp_mode(direct, zxr.ZXR))
        self.assertEqual(driverstate.output_jack(direct, zxr.ZXR), "headphones (Direct)")
        direct["Direct Output"] = "Speakers"
        self.assertEqual(driverstate.output_jack(direct, zxr.ZXR), "RCA out (Direct)")

    def test_the_ae9_rules_are_unchanged(self):
        ae9_model = boards.MODELS["ae9"]
        ds = {"Head Unit Output": "Headphones", "Direct Mode Switch": "off",
              "Headphone Virtualization Switch": "on"}
        self.assertTrue(driverstate.in_dsp_mode(ds, ae9_model))
        self.assertTrue(driverstate.headphone_mode(ds, ae9_model))
        self.assertEqual(driverstate.output_jack(ds, ae9_model), "headphones")
        self.assertFalse(driverstate.in_dsp_mode(
            dict(ds, **{"Direct Mode Switch": "on"}), ae9_model))


class Taps(unittest.TestCase):
    def tearDown(self):
        core.select_card("")
        support.reset()

    def taps(self, card=support.ZXR_CARD):
        support.sound_tree(card)
        core.select_card("zxr")
        return {key: title for key, title, _, _ in monitor.card_taps(core.card())}

    def test_all_the_zxr_pcms(self):
        taps = self.taps()
        self.assertEqual(list(taps), ZXR_TAPS)
        self.assertEqual(taps["monitor"], "ZxR Output (monitor)")
        self.assertNotIn("direct", taps)          # Direct Stereo plays on PCM 0
        self.assertEqual(taps["optical_out"], "Sound Blaster ZxR DBpro Optical Out (monitor)")
        self.assertEqual(taps["wuh"], "ZxR What U Hear")
        self.assertEqual(taps["mic"], "ZxR Mic")          # no head unit
        self.assertEqual(taps["optical"], "Sound Blaster ZxR DBpro Optical In")
        self.assertEqual(taps["line_in"], "Sound Blaster ZxR DBpro Rear RCA In")
        for key in ("optical", "wuh", "line_in"):
            self.assertNotIn("AE-9", monitor.details(key, core.card()), key)
        self.assertIn("hw:ZxR,3", monitor.details("optical", core.card()))
        self.assertIn("48 kHz", monitor.details("optical", core.card()))
        self.assertIn("hw:ZxR,6", monitor.details("line_in", core.card()))
        self.assertIn("DBpro", monitor.details("line_in", core.card()))
        wuh = monitor.details("wuh", core.card())
        self.assertIn("hw:ZxR,2", wuh)
        self.assertIn("48 kHz", wuh)
        self.assertIn("5.1", wuh)
        for channel in ("FL", "FR", "FC", "LFE", "RL", "RR"):
            self.assertIn(channel, wuh)
        # read-only jack status, and Windows' default policy, are on the Output meter
        output = monitor.details("monitor", core.card())
        self.assertIn("headphone jack", output.lower())
        self.assertIn("does not auto-mute", output)
        self.assertIn("Output Select stays in charge", output)

    def test_missing_pcms_hide_their_meters(self):
        taps = self.taps(support.ZXR_CARD_FEW)
        self.assertEqual(list(taps), ["monitor", "wuh", "mic"])

    def test_meter_nodes_use_the_zxr_prefix(self):
        support.sound_tree(support.ZXR_CARD)
        core.select_card("zxr")
        names = [name for _, _, name, _ in monitor.card_taps(core.card())]
        self.assertTrue(all(n.startswith("sbae9-audiomon.zxr.") for n in names))


class PipeWireNodes(unittest.TestCase):
    def tearDown(self):
        core.select_card("")
        support.reset()

    def setUp(self):
        support.sound_tree(testing.AE9_CARD, support.ZXR_CARD)
        core.select_card("zxr")
        self.card = core.card()

    def found(self, objs):
        return pipewire.find_ae9(pipewire.Snapshot(objs), self.card)

    def test_every_pcm_gets_a_node(self):
        found = self.found([
            node(1, "Audio/Sink", "alsa_output.pci-x.analog-stereo", 0, "ZxR ACM"),
            node(2, "Audio/Sink", "alsa_output.pci-x.direct-stereo", 1, "ZxR Direct Stereo"),
            node(3, "Audio/Sink", "alsa_output.pci-x.optical_out", 4, "Sound Blaster ZxR DBpro Optical Out"),
            node(4, "Audio/Source", "alsa_input.pci-x.analog-stereo", 0, "ZxR Mic"),
            node(5, "Audio/Source", "alsa_input.pci-x.what_u_hear", 2, "ZxR What U Hear"),
            node(6, "Audio/Source", "alsa_input.pci-x.optical_in", 3, "Sound Blaster ZxR DBpro Optical In"),
            node(7, "Audio/Source", "alsa_input.pci-x.line_in", 6, "Sound Blaster ZxR DBpro Rear RCA In"),
        ])
        self.assertEqual({k: v.id if v else None for k, v in found.items()},
                         {"monitor": 1, "optical_out": 3, "wuh": 5,
                          "mic": 4, "optical": 6, "rear_rca": None, "line_in": 7})
        self.assertNotIn("direct", found)   # PCM 1 is raw-ALSA only

    def test_the_six_channel_wuh_is_the_same_source(self):
        # the 5.1 duplex profile names PCM 2's six-channel tap what_u_hear_51
        found = self.found([
            node(5, "Audio/Source", "alsa_input.pci-x.what_u_hear_51", 2,
                 "ZxR What U Hear 5.1"),
        ])
        self.assertEqual(found["wuh"].id, 5)
        self.assertEqual(ae9.input_kind(found["wuh"].props), "what_u_hear")
        self.assertEqual(zxr.ZXR_PCMS["what_u_hear"], 2)

    def test_direct_stereo_plays_on_pcm0(self):
        found = self.found([
            node(1, "Audio/Sink", "alsa_output.pci-x.direct-stereo", 0,
                 "ZxR Direct Stereo", path="hw:ZxR,0"),
        ])
        self.assertEqual(found["monitor"].id, 1)
        self.assertEqual(ae9.output_kind(found["monitor"].props), "main")

    def test_pcm1_is_not_the_managed_sink(self):
        found = self.found([
            node(1, "Audio/Sink", "alsa_output.pci-x.direct-stereo", 1,
                 "ZxR Direct Stereo", path="hw:ZxR,1"),
        ])
        self.assertIsNone(found["monitor"])

    def test_numeric_paths_with_the_sb_zxr_driver(self):
        found = self.found([
            node(1, "Audio/Sink", "alsa_output.pci-x.analog-stereo", 0,
                 path="hw:4,0", driver="SB-ZxR"),
            node(2, "Audio/Sink", "alsa_output.pci-x.direct-stereo", 1,
                 path="hw:4,1", driver="SB-ZxR"),
        ])
        self.assertEqual(found["monitor"].id, 1)   # PCM 1 never takes over

    def test_the_kit_accepts_sb_zxr(self):
        props = {"api.alsa.path": "hw:ZxR,1", "alsa.id": "ZxR",
                 "alsa.driver_name": "SB-ZxR", "alsa.card_name": "Sound Blaster ZxR"}
        self.assertTrue(ae9.is_our_card(props, self.card))
        self.assertEqual(ae9._our_dev(props), 1)
        self.assertEqual(ae9.output_kind(props), "raw_alt")
        props.update({"api.alsa.path": "hw:ZxR,0", "node.description": "ZxR Direct Stereo"})
        self.assertEqual(ae9.output_kind(props), "main")

    def test_an_ae9_node_is_not_a_zxr_node(self):
        props = {"api.alsa.path": "hw:AE9,1", "alsa.id": "AE9",
                 "alsa.driver_name": "snd_hda_codec_creative",
                 "alsa.card_name": "Sound Blaster AE-9"}
        self.assertFalse(ae9.is_our_card(props, self.card))
        self.assertEqual(ae9.input_kind(props), "optical_in")


class OnZxR(MonitorTest):
    """The ZxR window: only its controls, names and rules; no AE-9 text."""

    cards = (support.ZXR_CARD,)

    def tearDown(self):
        super().tearDown()
        core.select_card("")
        support.reset()

    def test_meter_names_are_the_zxrs(self):
        self.assertEqual(self.view.fixed["mic"].title_lbl.text(), "Mic")
        self.assertEqual(self.view.fixed["optical"].title_lbl.text(), "Optical In")
        self.assertEqual(self.view.fixed["line_in"].title_lbl.text(), "Rear RCA In")

    def test_health_and_fault_flags_follow_the_card(self):
        self.assertFalse(self.view.health_ok)
        self.assertFalse(self.view.health_lbl.isVisibleTo(self.win))
        self.assertTrue(self.view.faults)       # ONE-SIDED uses Output Select now
        self.assertFalse(self.view.gated_faults)   # the AE-9 0.10.x fault

    def test_watch_list_fills_the_first_state_without_the_timeout(self):
        watch = driverstate.watch_for(core.card())
        self.assertEqual(len(watch), len(set(watch)))
        # The fake ZxR exposes every watched control, so the first poll fills
        # first_state and the line is logged at once. A watched name the card
        # does not have would leave first_state short and the line would wait
        # out the 1 s timeout (the fake now yields only the watch set).
        self.assertNotIn("Voice Morphing Capture Enum", watch)   # AE-9-only name
        self.assertIn("Voice Focus Capture Switch", watch)
        self.assertIn("Voice Morphing Capture Switch", watch)
        self.assertIn("Voice Morphing Preset Capture Enum", watch)
        self.assertIn("Voice Morphing Capture Enum", driverstate.WATCH)
        self.assertEqual(self.view.first_expected, len(watch))
        log = self.log_text()
        self.assertIn("Driver state:", log)
        self.assertEqual(self.view.first_state, {})     # not left waiting for the timeout
        line = log.split("Driver state: ", 1)[1].splitlines()[0]
        for name in watch:
            self.assertIn(f"{driverstate.short(name)} ", line)

    def test_settings_name_the_card_not_the_ae9(self):
        texts = [self.win.settings.auto_cb.text(), self.win.settings.idle_cb.text(),
                 self.win.settings.auto_hint.text(), self.win.settings.idle_hint.text(),
                 self.win.settings.capture_hint.text(), self.win.q_auto.toolTip(),
                 self.win.q_idle.toolTip(), self.win.q_capture.toolTip()]
        for text in texts:
            self.assertNotIn("AE-9", text)
            self.assertNotIn("hw:AE9", text)
        self.assertIn("ZxR", self.win.settings.auto_hint.text())
        self.assertIn("What U Hear, Mic, Optical In, Rear RCA In",
                      self.win.settings.auto_hint.text())
        # the AE-9's native-DSD hint is not a ZxR feature
        self.assertNotIn("DSD", self.win.q_idle.toolTip())

    def test_output_select_is_logged_and_settles(self):
        support.CONTROLS.set("Output Select", "Headphones")
        self.assertTrue(wait_until(
            lambda: self.view.driver_state.get("Output Select") == "Headphones"))
        support.CONTROLS.set("Output Select", "Direct Stereo")
        self.assertTrue(wait_until(
            lambda: "Driver: Output Headphones → Direct Stereo" in self.log_text()))
        self.assertTrue(self.view._settling(time.monotonic(), "both"))

    def test_output_note_names_the_jack_and_600_ohm(self):
        self.view.driver_state.update({"Output Select": "Headphones", "ACM 600 Ohm Gain": "on"})
        self.assertEqual(self.view._format_notes("monitor")[:2], ["→ headphones", "600 Ω"])
        self.view.driver_state.update({"Output Select": "Direct Stereo", "Direct Output": "Speakers"})
        self.assertEqual(self.view._format_notes("monitor")[:1], ["→ RCA out (Direct)"])

    def test_headphone_jack_is_read_only_status(self):
        support.CONTROLS.set("Output Select", "Speakers")
        self.assertTrue(wait_until(
            lambda: self.view.driver_state.get("Output Select") == "Speakers"))
        support.CONTROLS.set("Headphone Jack", "on")
        self.assertTrue(wait_until(
            lambda: self.view.driver_state.get("Headphone Jack") == "on"))
        # plugging headphones reports presence only: Output Select did not move
        self.assertEqual(self.view.driver_state.get("Output Select"), "Speakers")
        notes = self.view._format_notes("monitor")
        self.assertIn("→ RCA out", notes)
        self.assertIn("Headphone Jack: plugged", notes)
        support.CONTROLS.set("Headphone Jack", "off")
        self.assertTrue(wait_until(
            lambda: self.view.driver_state.get("Headphone Jack") == "off"))
        self.assertIn("Headphone Jack: empty", self.view._format_notes("monitor"))
        self.assertIn("Driver: Headphone jack on → off", self.log_text())

    def test_master_mute_is_read_only_status(self):
        support.CONTROLS.set("Output Select", "Speakers")
        support.CONTROLS.set("Master Playback Volume", "-23 dB")
        support.CONTROLS.set("Master Playback Switch", "on")
        self.assertTrue(wait_until(
            lambda: self.view.driver_state.get("Master Playback Switch") == "on"))
        notes = self.view._format_notes("monitor")
        self.assertIn("Master -23 dB", notes)
        self.assertNotIn("Muted", notes)

        support.CONTROLS.set("Master Playback Switch", "off")
        self.assertTrue(wait_until(
            lambda: self.view.driver_state.get("Master Playback Switch") == "off"))
        notes = self.view._format_notes("monitor")
        self.assertIn("Muted", notes)
        self.assertIn("Master -23 dB", notes)     # the mute leaves the volume visible
        # read-only status: muting (or unmuting) never moves the output
        self.assertEqual(self.view.driver_state.get("Output Select"), "Speakers")
        self.assertIn("Driver: Master mute on → off", self.log_text())

        # Direct Stereo bypasses the Master DACs: say so rather than imply silence
        self.view.driver_state["Output Select"] = "Direct Stereo"
        self.assertIn("Muted (Direct unaffected)", self.view._format_notes("monitor"))

        support.CONTROLS.set("Master Playback Switch", "on")
        self.assertTrue(wait_until(
            lambda: self.view.driver_state.get("Master Playback Switch") == "on"))
        self.assertNotIn("Muted", self.view._format_notes("monitor"))

    def test_wave4_controls_show_on_the_monitor(self):
        support.CONTROLS.set("Output Select", "Speakers")
        support.CONTROLS.set("Speaker Config", "5.1")
        support.CONTROLS.set("Bass Redirect Switch", "on")
        support.CONTROLS.set("Bass Redirect Sub Boost Switch", "on")
        support.CONTROLS.set("Speaker EQ Switch", "on")
        support.CONTROLS.set("Mic Monitor Playback Switch", "on")
        support.CONTROLS.set("Mic Monitor Playback Volume", "60")
        self.assertTrue(wait_until(lambda: all(
            self.view.driver_state.get(name) == value
            for name, value in (("Bass Redirect Sub Boost Switch", "on"),
                                ("Speaker EQ Switch", "on"),
                                ("Mic Monitor Playback Volume", "60")))))
        monitor_notes = self.view._format_notes("monitor")
        self.assertIn("sub boost", monitor_notes)
        self.assertIn("Speaker EQ", monitor_notes)
        self.assertIn("Mic Monitor on (60%)", self.view._format_notes("mic"))
        # the watched controls also reach the debug log (the initial-state line)
        self.assertTrue(wait_until(lambda: all(
            name in self.log_text() for name in
            ("Sub boost", "Speaker EQ", "Mic Monitor level"))))
        # the sub boost word is only sent with Bass Redirect on and an LFE layout
        support.CONTROLS.set("Bass Redirect Switch", "off")
        self.assertTrue(wait_until(
            lambda: self.view.driver_state.get("Bass Redirect Switch") == "off"))
        self.assertNotIn("sub boost", self.view._format_notes("monitor"))

    def test_wuh_six_channels_are_labelled(self):
        self.assertEqual(self.view._format_notes("wuh", None, 2), [])
        self.assertEqual(self.view._format_notes("wuh", None, 6),
                         ["6 ch (FL FR FC LFE RL RR)"])


class MasterMuteOnAE9(MonitorTest):
    """The ZxR's Master mute note stays on the ZxR: the AE-9 is unchanged."""

    def test_the_zxr_master_note_is_not_on_the_ae9(self):
        self.assertEqual(core.card().key, "ae9")
        for name in ("Master Playback Switch", "Master Playback Volume"):
            self.assertNotIn(name, driverstate.watch_for(core.card()), name)
        support.CONTROLS.set("Master Playback Switch", "off")
        support.CONTROLS.set("Master Playback Volume", "-23 dB")
        self.assertTrue(wait_until(
            lambda: self.view.driver_state.get("Master Playback Switch") == "off"))
        notes = self.view._format_notes("monitor")
        self.assertNotIn("Muted", notes)
        self.assertNotIn("Master -23 dB", notes)


class SixChannelWuh(MonitorTest):
    """The ZxR's 5.1 duplex profile exposes PCM 2's six-channel What U Hear."""

    cards = (support.ZXR_CARD,)

    def tearDown(self):
        super().tearDown()
        core.select_card("")
        support.reset()

    def test_six_channel_node_is_metered_in_windows_order(self):
        self.pw.card_present(False)          # the fake's AE-9 nodes: not this card
        sink = self.pw._node({
            "node.name": "alsa_output.pci-x.analog-stereo", "node.description": "ZxR ACM",
            "media.class": "Audio/Sink", "api.alsa.path": "hw:ZxR,0",
            "alsa.id": "ZxR", "alsa.device": "0", "alsa.driver_name": "SB-ZxR",
            "alsa.card_name": "Sound Blaster ZxR"}, state="running")
        for ch in ("FL", "FR"):
            self.pw._port(sink, "in", f"playback_{ch}", ch)
            self.pw._port(sink, "out", f"monitor_{ch}", ch, monitor=True)
        wuh = self.pw._node({
            "node.name": "alsa_input.pci-x.what_u_hear_51",
            "node.description": "ZxR What U Hear 5.1", "media.class": "Audio/Source",
            "api.alsa.path": "hw:ZxR,2", "alsa.id": "ZxR", "alsa.device": "2",
            "alsa.driver_name": "SB-ZxR", "alsa.card_name": "Sound Blaster ZxR"},
            state="running")
        for ch in ("FL", "FR", "FC", "LFE", "RL", "RR"):
            self.pw._port(wuh, "out", f"capture_{ch}", ch)
        self.pw._bump()
        self.assertTrue(wait_until(lambda: self.view.present.get("wuh") == wuh))
        self.assertTrue(wait_until(lambda: self.view.fixed["wuh"].channels == 6))
        self.assertEqual(self.view.fixed["wuh"].state.names,
                         ["FL", "FR", "FC", "LFE", "RL", "RR"])
        self.assertEqual(self.view.fixed["wuh"].fmt_lbl.text(),
                         "6 ch (FL FR FC LFE RL RR)")


class OneSidedHoldsOnZxR(MonitorTest):
    """The ZxR's 6-channel What U Hear skips only the front-pair hold: a
    stopped sink, an unwired tap, SILENT, GATED and Mic Monitor still hold
    ONE-SIDED, as they do on the AE-9."""

    cards = (support.ZXR_CARD,)

    def setUp(self):
        super().setUp()
        view = self.view
        view.fixed["wuh"].start(6)              # the 5.1 profile's tap
        view.stream_format = "S32_LE, 6 ch, 48000 Hz"
        view.sink_state = "running"
        view.wuh_ready_since = time.monotonic() - 10
        view.silence.active = False
        view.gated.active = False
        view.settle.clear()                     # no settle left from the window's start-up
        view.driver_state.update({
            "Output Select": "Speakers",        # the DSP (speaker) path, as with a 5.1 tap
            "Speaker Config": "5.1",
            "SBX Switch": "off",
            "Bass Redirect Switch": "off",
            "Speaker Level Front L Volume": "+0 dB",
            "Speaker Level Front R Volume": "+0 dB",
            "Speaker Distance Front L": "0 cm",
            "Speaker Distance Front R": "0 cm",
            "Mic Monitor Playback Switch": "off",
        })

    def tearDown(self):
        super().tearDown()
        core.select_card("")
        support.reset()

    def held(self, now=None, pw_held=False, both_why=""):
        return self.view._onesided_held(now or time.monotonic(), pw_held, both_why)

    def tick_calls(self):
        """Run one tick with the driver/PipeWire watches and the graph
        reconcile held still, and return what ONE-SIDED received."""
        calls = []
        self.view.onesided.update = lambda *a, **k: calls.append((a[3], a[4], k))
        self.view._watch_driver = lambda now: None
        self.view._watch_pipewire = lambda now: None
        self.view.seen_version = self.view.graph.version
        self.view.last_reconcile = time.monotonic()
        self.view.fixed["monitor"].start(6)     # a multichannel output tap too
        self.view.tick(time.monotonic(), 0.03)
        self.assertEqual(len(calls), 1)
        return calls[0]

    def test_six_channels_are_judged_while_playing(self):
        self.assertEqual(self.held(), "")

    def test_stopped_still_holds(self):
        self.view.sink_state = "idle"
        self.assertEqual(self.held(), "playback stopped, ZxR sink idle")

    def test_unwired_still_holds(self):
        self.view.wuh_ready_since = None
        self.assertEqual(self.held(), "What U Hear unwired/absent")

    def test_silent_and_gated_still_hold(self):
        self.view.silence.active = True
        self.assertEqual(self.held(), "SILENT")
        self.view.silence.active = False
        self.view.gated.active = True
        self.assertEqual(self.held(), "GATED")

    def test_mic_monitor_still_holds(self):
        self.view.driver_state["Mic Monitor Playback Switch"] = "on"
        self.assertEqual(self.held(), "Mic Monitor on (What U Hear carries the mic)")

    def test_pipewire_and_settling_holds_come_first(self):
        self.view.sink_state = "idle"
        self.assertEqual(self.held(pw_held=True), "PipeWire restarted")
        self.assertEqual(self.held(both_why="SBX switched on"), "SBX switched on")

    def test_the_front_pair_hold_applies_to_a_stereo_tap_and_the_ae9(self):
        self.view.fixed["wuh"].start(2)
        self.assertIn("multichannel", self.held())
        self.view.fixed["wuh"].start(6)
        self.view.card = boards.MODELS["ae9"]
        self.assertIn("multichannel", self.held())

    def test_tick_passes_the_stopped_hold_to_one_sided(self):
        self.view.sink_state = "idle"
        judge, held, setup = self.tick_calls()
        self.assertFalse(judge)
        self.assertEqual(held, "playback stopped, ZxR sink idle")
        # the DSP speaker rules are still computed, but the hold stops a verdict
        self.assertEqual(set(setup), {"sbx", "level_offset_db", "side_delay", "no_lows"})

    def test_tick_passes_a_non_stopped_hold_to_one_sided(self):
        self.view.wuh_ready_since = None        # the tap went away while playing
        judge, held, _ = self.tick_calls()
        self.assertFalse(judge)
        self.assertEqual(held, "What U Hear unwired/absent")

    def test_tick_judges_the_six_channel_front_pair(self):
        judge, held, setup = self.tick_calls()
        self.assertTrue(judge)
        self.assertEqual(held, "")
        self.assertIn("sbx", setup)             # the DSP speaker rules reached the detector


class Selector(MonitorTest):
    cards = (testing.AE9_CARD, support.ZXR_CARD)

    def test_lists_both_cards_and_switches(self):
        card_name = self.win.title_bar.card_name
        self.assertEqual(card_name.name.text(), "AE-9")
        self.assertTrue(card_name.many())
        self.assertTrue(card_name.arrow.isVisibleTo(self.win))
        self.assertIn("Creative Labs Sound Blaster AE-9", card_name.name.toolTip())
        self.assertEqual(list(self.view.fixed), [key for key, *_ in monitor.FIXED_TAPS])

        menu = card_name.build_menu()
        actions = menu.actions()
        self.assertEqual([a.text() for a in actions], ["AE-9", "ZxR"])
        self.assertEqual([a.isChecked() for a in actions], [True, False])
        self.assertIn("Creative Labs Sound Blaster ZxR", actions[1].toolTip())

        actions[1].trigger()                 # what the menu does
        process(250)
        self.assertEqual(self.win.windowTitle(), "SbAe9-AudioMon — ZxR")
        self.assertEqual(card_name.name.text(), "ZxR")
        self.assertEqual(self.win.device_lbl.text(), "ZxR")
        self.assertEqual(self.win.side_caption.text(), "ZxR Monitoring")
        self.assertEqual(self.win.cfg["card"], "ZxR")     # the ALSA id, as SBC saves it
        self.assertEqual(core.picked_card(), "ZxR")
        self.assertEqual(list(self.view.fixed), ZXR_TAPS)
        self.assertNotIn("direct", self.view.fixed)
        # the AE-9 fake graph has no ZxR nodes: absent, never a crash
        self.assertEqual(self.view.fixed["optical"].note, "not found")
        self.assertIn("ZxR Output (monitor): not found", self.log_text())

    def tearDown(self):
        super().tearDown()
        core.select_card("")
        try:
            with open(core.CONFIG_PATH) as f:
                cfg = json.load(f)
            cfg["card"] = ""
            core.save_config(cfg)
        except (OSError, ValueError):
            pass


class SelectorOneCard(MonitorTest):
    def test_one_card_shows_only_the_name(self):
        card_name = self.win.title_bar.card_name
        self.assertEqual(card_name.name.text(), "AE-9")
        self.assertFalse(card_name.many())
        self.assertFalse(card_name.arrow.isVisibleTo(self.win))
        self.assertEqual(card_name.name.toolTip(), "")
        self.assertEqual([a.text() for a in card_name.build_menu().actions()], ["AE-9"])


if __name__ == "__main__":
    unittest.main()
