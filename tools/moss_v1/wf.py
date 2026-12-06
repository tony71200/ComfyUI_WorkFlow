"""Small editor for ComfyUI UI-format workflow JSON: the root graph (list links) and subgraph definitions (dict
links). Node ids and link ids stay unique across the root and every subgraph, as in the Krea2 v4 files."""
import copy
import json
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # .../Comfy/workflow
COMFY = ROOT.parent                                 # .../Comfy
KEYS = ["id", "origin_id", "origin_slot", "target_id", "target_slot", "type"]
WIDGET_TYPES = {"INT", "FLOAT", "BOOLEAN", "STRING", "COMBO"}
DEFAULTS = {"INT": 0, "FLOAT": 0.0, "BOOLEAN": False, "STRING": "", "COMBO": ""}
SG_IN, SG_OUT = -10, -20
TITLE_H = 40


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(wf, path):
    sync_counters(wf)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(wf, ensure_ascii=False, indent=2), encoding="utf-8")


def subgraphs(wf):
    return wf.setdefault("definitions", {}).setdefault("subgraphs", [])


def all_nodes(wf):
    return wf["nodes"] + [n for sg in subgraphs(wf) for n in sg["nodes"]]


def _link_ids(wf):
    return [l[0] for l in wf["links"]] + [l["id"] for sg in subgraphs(wf) for l in sg["links"]]


def next_node_id(wf):
    wf["last_node_id"] = max([wf.get("last_node_id", 0)] + [n["id"] for n in all_nodes(wf)]) + 1
    return wf["last_node_id"]


def next_link_id(wf):
    wf["last_link_id"] = max([wf.get("last_link_id", 0)] + _link_ids(wf)) + 1
    return wf["last_link_id"]


def sync_counters(wf):
    wf["last_node_id"] = max([wf.get("last_node_id", 0)] + [n["id"] for n in all_nodes(wf)])
    wf["last_link_id"] = max([wf.get("last_link_id", 0)] + _link_ids(wf))
    for sg in subgraphs(wf):
        sg.setdefault("state", {}).update(lastNodeId=wf["last_node_id"], lastLinkId=wf["last_link_id"])


def set_w(n, name, value):
    """Set a widget by name; widgets_values follows the order of widgets_values_named."""
    named = n["widgets_values_named"]
    n["widgets_values"][list(named).index(name)] = value
    named[name] = value


def slot_index(n, name):
    """Index of input `name`; a widget that has no input slot yet gets one (type from its current value)."""
    for k, i in enumerate(n.setdefault("inputs", [])):
        if i["name"] == name:
            return k
    v = n.get("widgets_values_named", {})[name]
    typ = "BOOLEAN" if isinstance(v, bool) else "INT" if isinstance(v, int) else "FLOAT" if isinstance(v, float) else "STRING"
    n["inputs"].append({"localized_name": name, "name": name, "type": typ, "widget": {"name": name}, "link": None})
    return len(n["inputs"]) - 1


class Graph:
    """One graph level: the root (sg=None) or a subgraph definition."""

    def __init__(self, wf, sg=None):
        self.wf, self.sg = wf, sg
        self.c = wf if sg is None else sg

    @property
    def nodes(self):
        return self.c["nodes"]

    def node(self, key):
        """Node by id (int), by title (str) or by predicate; exactly one must match."""
        if callable(key):
            hits = [n for n in self.nodes if key(n)]
        elif isinstance(key, int):
            hits = [n for n in self.nodes if n["id"] == key]
        else:
            hits = [n for n in self.nodes if n.get("title") == key]
        assert len(hits) == 1, (key, len(hits))
        return hits[0]

    def rows(self):
        return [l if isinstance(l, dict) else dict(zip(KEYS, l)) for l in self.c["links"]]

    def link_by_id(self, lid):
        return next(l for l in self.rows() if l["id"] == lid)

    def add(self, tpl, title=None, pos=(0, 0), widgets=None, types=None):
        """Copy of a template node: fresh id, no links, mode 0. types = {slot name: type} retypes inputs/outputs
        (ComfySwitchNode needs the real type on on_false / on_true / output)."""
        n = copy.deepcopy(tpl)
        n["id"] = next_node_id(self.wf)
        if title is None:
            n.pop("title", None)
        else:
            n["title"] = title
        n["pos"], n["mode"] = list(pos), 0
        for i in n.get("inputs", []):
            i["link"] = None
        for o in n.get("outputs", []):
            o["links"] = []
        for slot in n.get("inputs", []) + n.get("outputs", []):
            if slot["name"] in (types or {}):
                slot["type"] = types[slot["name"]]
        for k, v in (widgets or {}).items():
            set_w(n, k, v)
        self.nodes.append(n)
        return n

    def remove(self, n):
        lids = [i["link"] for i in n.get("inputs", []) if i["link"] is not None]
        lids += [lid for o in n.get("outputs", []) for lid in (o["links"] or [])]
        for lid in lids:
            self.unlink(lid)
        self.nodes.remove(n)

    def unlink(self, lid):
        row = self.link_by_id(lid)
        self.c["links"] = [l for l in self.c["links"] if (l["id"] if isinstance(l, dict) else l[0]) != lid]
        if row["origin_id"] == SG_IN:
            self.sg["inputs"][row["origin_slot"]]["linkIds"].remove(lid)
        else:
            self.node(row["origin_id"])["outputs"][row["origin_slot"]]["links"].remove(lid)
        if row["target_id"] == SG_OUT:
            self.sg["outputs"][row["target_slot"]]["linkIds"].remove(lid)
        else:
            self.node(row["target_id"])["inputs"][row["target_slot"]]["link"] = None

    def link(self, src, out, dst, name):
        """src: node, or the name of a subgraph input. out: output index or name (ignored for a subgraph input).
        dst: node + input name, or the name of a subgraph output. A link already on the target is replaced."""
        if isinstance(src, str):
            oid, oslot = SG_IN, next(k for k, e in enumerate(self.sg["inputs"]) if e["name"] == src)
            typ = self.sg["inputs"][oslot]["type"]
        else:
            oid = src["id"]
            oslot = out if isinstance(out, int) else next(k for k, o in enumerate(src["outputs"]) if o["name"] == out)
            typ = src["outputs"][oslot]["type"]
        if isinstance(dst, str):
            tid, tslot = SG_OUT, next(k for k, e in enumerate(self.sg["outputs"]) if e["name"] == dst)
            for old in list(self.sg["outputs"][tslot]["linkIds"]):
                self.unlink(old)
        else:
            tid, tslot = dst["id"], slot_index(dst, name)
            if dst["inputs"][tslot]["link"] is not None:
                self.unlink(dst["inputs"][tslot]["link"])
        lid = next_link_id(self.wf)
        row = {"id": lid, "origin_id": oid, "origin_slot": oslot, "target_id": tid, "target_slot": tslot, "type": typ}
        self.c["links"].append(row if self.sg is not None else [row[k] for k in KEYS])
        if oid == SG_IN:
            self.sg["inputs"][oslot]["linkIds"].append(lid)
        else:
            src["outputs"][oslot]["links"] = (src["outputs"][oslot]["links"] or []) + [lid]
        if tid == SG_OUT:
            self.sg["outputs"][tslot]["linkIds"].append(lid)
        else:
            dst["inputs"][tslot]["link"] = lid
        return lid

    def origin(self, n, inp):
        """Node feeding input `inp` of n, or 'in:<name>' when it comes from the subgraph boundary."""
        i = next(i for i in n["inputs"] if i["name"] == inp)
        assert i["link"] is not None, (n.get("title", n["type"]), inp, "not linked")
        l = self.link_by_id(i["link"])
        if l["origin_id"] == SG_IN:
            return "in:" + self.sg["inputs"][l["origin_slot"]]["name"]
        return self.node(l["origin_id"])


def _io(name, typ, pos):
    return {"id": str(uuid.uuid4()), "name": name, "type": typ, "linkIds": [], "localized_name": name, "pos": pos}


def new_subgraph(wf, name, inputs, outputs):
    """Empty subgraph definition; inputs / outputs: [(name, type)]. Returns its Graph."""
    sg = {"id": str(uuid.uuid4()), "version": 1,
          "state": {"lastGroupId": 0, "lastNodeId": 0, "lastLinkId": 0, "lastRerouteId": 0},
          "revision": 0, "config": {}, "name": name,
          "inputNode": {"id": SG_IN, "bounding": [-400, 0, 160, 40 + 20 * len(inputs)]},
          "outputNode": {"id": SG_OUT, "bounding": [2000, 0, 140, 40 + 20 * len(outputs)]},
          "inputs": [_io(nm, t, [-260, 24 + 20 * k]) for k, (nm, t) in enumerate(inputs)],
          "outputs": [_io(nm, t, [2024, 24 + 20 * k]) for k, (nm, t) in enumerate(outputs)],
          "widgets": [], "nodes": [], "groups": [], "links": [], "extra": {}}
    subgraphs(wf).append(sg)
    return Graph(wf, sg)


def _instance_slot(inst, name, typ):
    slot = {"localized_name": name, "name": name, "type": typ, "link": None}
    if typ in WIDGET_TYPES:
        slot["widget"] = {"name": name}
        inst.setdefault("widgets_values", []).append(DEFAULTS[typ])
        inst.setdefault("widgets_values_named", {})[name] = DEFAULTS[typ]
    inst["inputs"].append(slot)


def add_instance(wf, sg, pos, size=(420, 330)):
    """Root node that runs subgraph `sg`; widget-type inputs get default widget values."""
    n = {"id": next_node_id(wf), "type": sg["id"], "pos": list(pos), "size": list(size), "flags": {}, "order": 0,
         "mode": 0, "inputs": [],
         "outputs": [{"localized_name": e["name"], "name": e["name"], "type": e["type"], "links": []} for e in sg["outputs"]],
         "properties": {}, "widgets_values": [], "widgets_values_named": {}}
    for e in sg["inputs"]:
        _instance_slot(n, e["name"], e["type"])
    wf["nodes"].append(n)
    return n


def add_sg_input(wf, sg, name, typ):
    """New last input of a subgraph definition and of every instance of it in the root graph."""
    sg["inputs"].append(_io(name, typ, [-260, 24 + 20 * len(sg["inputs"])]))
    sg["inputNode"]["bounding"][3] += 20
    for inst in [n for n in wf["nodes"] if n["type"] == sg["id"]]:
        _instance_slot(inst, name, typ)


def rename_subgraph(wf, sg, name):
    """New name and a fresh id, so the definition never clashes with the Krea2 one when both are open."""
    new = str(uuid.uuid4())
    for n in all_nodes(wf):
        if n["type"] == sg["id"]:
            n["type"] = new
    sg["id"], sg["name"] = new, name


def remove_subgraph(wf, sg):
    root = Graph(wf)
    for inst in [n for n in wf["nodes"] if n["type"] == sg["id"]]:
        root.remove(inst)
    subgraphs(wf).remove(sg)


def place_in_group(container, title, nodes, pad=20, gap=40):
    """Stack nodes above the group's current content and move the group's top up to hold them (the space above
    the Switcher and source groups is empty in both Krea2 v4 frames)."""
    grp = next(g for g in container["groups"] if g["title"] == title)
    x, y, w, h = grp["bounding"]
    total = sum(n["size"][1] + gap for n in nodes)
    top, cy = y - total, y - total + TITLE_H
    for n in nodes:
        n["pos"] = [x + pad, cy]
        cy += n["size"][1] + gap
    grp["bounding"] = [x, top, max([w] + [n["size"][0] + 2 * pad for n in nodes]), h + total]


def fit_group(container, prefix, nodes, pad=20):
    """Grow the group whose title starts with `prefix` so it contains `nodes`."""
    grp = next(g for g in container["groups"] if g["title"].startswith(prefix))
    x, y, w, h = grp["bounding"]
    x2 = max([x + w] + [n["pos"][0] + n["size"][0] + pad for n in nodes])
    y2 = max([y + h] + [n["pos"][1] + n["size"][1] + pad for n in nodes])
    grp["bounding"] = [x, y, x2 - x, y2 - y]


def _check_level(g):
    N = {n["id"]: n for n in g.nodes}
    L = g.rows()
    for l in L:
        if l["origin_id"] == SG_IN:
            assert l["id"] in g.sg["inputs"][l["origin_slot"]]["linkIds"], l
        else:
            assert l["id"] in (N[l["origin_id"]]["outputs"][l["origin_slot"]]["links"] or []), ("output missing link", l)
        if l["target_id"] == SG_OUT:
            assert l["id"] in g.sg["outputs"][l["target_slot"]]["linkIds"], l
        else:
            i = N[l["target_id"]]["inputs"][l["target_slot"]]
            assert i["link"] == l["id"], ("input mismatch", l, i)
            assert i["type"] in (l["type"], "*"), ("type", l, i)
    ids = {l["id"] for l in L}
    for n in g.nodes:
        for i in n.get("inputs", []):
            assert i["link"] in (None, *ids), (n.get("title", n["type"]), i["name"])
        for o in n.get("outputs", []):
            assert set(o["links"] or []) <= ids, (n.get("title", n["type"]), o["name"])
    if g.sg is not None:
        for e in g.sg["inputs"] + g.sg["outputs"]:
            assert set(e["linkIds"]) <= ids, (g.sg["name"], e["name"])
    return len(L)


def check(wf):
    """Link bookkeeping on every graph level; returns {graph name: link count}."""
    ids = [n["id"] for n in all_nodes(wf)]
    assert len(ids) == len(set(ids)), "node id used twice"
    lids = _link_ids(wf)
    assert len(lids) == len(set(lids)), "link id used twice"
    out = {"root": _check_level(Graph(wf))}
    for sg in subgraphs(wf):
        out[sg["name"]] = _check_level(Graph(wf, sg))
        for inst in (n for n in wf["nodes"] if n["type"] == sg["id"]):
            assert [i["name"] for i in inst["inputs"]] == [e["name"] for e in sg["inputs"]], (sg["name"], "inputs")
            assert [o["name"] for o in inst["outputs"]] == [e["name"] for e in sg["outputs"]], (sg["name"], "outputs")
    return out
