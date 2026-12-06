"""Unit checks for wf.py on a tiny synthetic workflow. Run: python -I tools/moss_v1/test_wf.py"""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import wf as W  # noqa: E402

BOOL = {"id": 1, "type": "PrimitiveBoolean", "pos": [0, 0], "size": [280, 58], "flags": {}, "order": 0, "mode": 0,
        "inputs": [{"localized_name": "value", "name": "value", "type": "BOOLEAN", "widget": {"name": "value"}, "link": None}],
        "outputs": [{"localized_name": "BOOLEAN", "name": "BOOLEAN", "type": "BOOLEAN", "links": []}],
        "properties": {"Node name for S&R": "PrimitiveBoolean"}, "widgets_values": [False], "widgets_values_named": {"value": False}}
STR = {"id": 2, "type": "PrimitiveString", "pos": [0, 0], "size": [280, 58], "flags": {}, "order": 0, "mode": 0,
       "inputs": [{"localized_name": "value", "name": "value", "type": "STRING", "widget": {"name": "value"}, "link": None}],
       "outputs": [{"localized_name": "STRING", "name": "STRING", "type": "STRING", "links": []}],
       "properties": {"Node name for S&R": "PrimitiveString"}, "widgets_values": [""], "widgets_values_named": {"value": ""}}
SWITCH = {"id": 3, "type": "ComfySwitchNode", "pos": [0, 0], "size": [270, 80], "flags": {}, "order": 0, "mode": 4,
          "inputs": [{"localized_name": "on_false", "name": "on_false", "type": "*", "link": None},
                     {"localized_name": "on_true", "name": "on_true", "type": "*", "link": None},
                     {"localized_name": "switch", "name": "switch", "type": "BOOLEAN", "widget": {"name": "switch"}, "link": None}],
          "outputs": [{"localized_name": "output", "name": "output", "type": "*", "links": []}],
          "properties": {"Node name for S&R": "ComfySwitchNode"}, "widgets_values": [False], "widgets_values_named": {"switch": False}}
LATENT = {"id": 4, "type": "EmptyFlux2LatentImage", "pos": [0, 0], "size": [270, 106], "flags": {}, "order": 0, "mode": 0,
          "inputs": [], "outputs": [{"localized_name": "LATENT", "name": "LATENT", "type": "LATENT", "links": []}],
          "properties": {}, "widgets_values": [1024, 1024, 1], "widgets_values_named": {"width": 1024, "height": 1024, "batch_size": 1}}
STRING3 = dict.fromkeys(("on_false", "on_true", "output"), "STRING")


def main():
    wf = {"nodes": [], "links": [], "definitions": {"subgraphs": []}, "last_node_id": 0, "last_link_id": 0,
          "groups": [{"id": 1, "title": "Switcher", "bounding": [0, 0, 300, 140]}]}
    keep = copy.deepcopy(BOOL)
    root = W.Graph(wf)
    flag = root.add(BOOL, "flag", (20, 60), widgets={"value": True})
    a = root.add(STR, "a", widgets={"value": "A"})
    b = root.add(STR, "b", widgets={"value": "B"})
    assert flag["widgets_values"] == [True] and BOOL == keep, "template must stay untouched"
    assert root.node("a") is a and root.node(lambda n: n["type"] == "PrimitiveBoolean") is flag

    sg = W.new_subgraph(wf, "Pick", [("on", "BOOLEAN"), ("x", "STRING"), ("y", "STRING"), ("w", "INT")], [("out", "STRING")])
    sw = sg.add(SWITCH, "pick", types=STRING3)
    assert sw["mode"] == 0 and sw["outputs"][0]["type"] == "STRING"
    sg.link("x", None, sw, "on_true")
    sg.link("y", None, sw, "on_false")
    sg.link("on", None, sw, "switch")
    sg.link(sw, "output", "out", None)
    lat = sg.add(LATENT, "latent")
    sg.link("w", None, lat, "width")                  # widget without an input slot gets one
    assert lat["inputs"][0] == {"localized_name": "width", "name": "width", "type": "INT", "widget": {"name": "width"}, "link": lat["inputs"][0]["link"]}
    assert sg.origin(sw, "on_true") == "in:x" and sg.origin(lat, "width") == "in:w"

    inst = W.add_instance(wf, sg.sg, (400, 0))
    for src, name in ((flag, "on"), (a, "x"), (b, "y")):
        root.link(src, 0, inst, name)
    assert inst["widgets_values_named"] == {"on": False, "x": "", "y": "", "w": 0}
    assert root.origin(inst, "x") is a
    W.add_sg_input(wf, sg.sg, "extra", "IMAGE")
    assert inst["inputs"][-1]["name"] == "extra" and len(inst["widgets_values"]) == 4

    assert W.check(wf) == {"root": 3, "Pick": 5}, W.check(wf)
    root.link(b, 0, inst, "x")                        # replaces a -> x
    assert a["outputs"][0]["links"] == [] and W.check(wf)["root"] == 3
    root.remove(flag)
    assert inst["inputs"][0]["link"] is None and W.check(wf)["root"] == 2

    old_id = sg.sg["id"]
    W.rename_subgraph(wf, sg.sg, "Pick v2")
    assert inst["type"] == sg.sg["id"] != old_id and sg.sg["name"] == "Pick v2"

    t = root.add(BOOL, "turbo")
    W.place_in_group(wf, "Switcher", [t])
    x, y, w, h = wf["groups"][0]["bounding"]
    assert x <= t["pos"][0] < x + w and y <= t["pos"][1] < y + h and y < 0, wf["groups"][0]

    W.remove_subgraph(wf, sg.sg)
    assert W.subgraphs(wf) == [] and inst not in wf["nodes"] and b["outputs"][0]["links"] == []
    W.sync_counters(wf)
    ids = [n["id"] for n in W.all_nodes(wf)]
    assert len(ids) == len(set(ids)) and wf["last_node_id"] >= max(ids)
    print("wf ok")


if __name__ == "__main__":
    main()
