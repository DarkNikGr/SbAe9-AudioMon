# SPDX-License-Identifier: GPL-2.0-only
"""The Sound Blaster ZxR: detection, its PCMs, PipeWire nodes and the card
selector.

The card is registered at run time (audiomon/zxr.py), so the vendored kit
stays byte-for-byte unchanged. Its fake card lives in tests/support.py."""

import json
import unittest

import support  # noqa: E402

support.setup()

from sbae9kit import ae9, testing  # noqa: E402
from audiomon import core, driverstate, monitor, pipewire  # noqa: E402
from test_ae9_monitor import MonitorTest, process  # noqa: E402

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
                   (0x1102, 0x0033), "snd-hda-codec-creative-ae9",
                   ("0p", "0c", "1p", "2c", "3c", "4p", "6c"))
        support.CARD_MODELS[1] = "Sound Blaster ZxR"
        support.sound_tree(testing.HDMI_CARD, renamed)
        self.assertEqual((core.card().id, core.card().short, core.card().source),
                         ("Studio", "ZxR", "card_model"))

    def test_longname_and_subsystem_fall_back(self):
        for card in (support.ZXR_CARD,
                     ("Generic", "SB-ZxR", "Creative Labs Sound Blaster ZxR at 0xfbf04000 irq 46",
                      (0x1102, 0x0033), "snd-hda-codec-creative-ae9", ("0p", "0c"))):
            support.sound_tree(card)
            self.assertEqual(core.card().short, "ZxR")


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
                 "alsa.driver_name": "snd_hda_codec_creative_ae9",
                 "alsa.card_name": "Sound Blaster AE-9"}
        self.assertFalse(ae9.is_our_card(props, self.card))
        self.assertEqual(ae9.input_kind(props), "optical_in")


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
