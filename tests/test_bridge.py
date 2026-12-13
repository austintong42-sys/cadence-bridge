import pytest

from cadence_bridge import MockTransport, VirtuosoBridge
from cadence_bridge.bridge import skill_bbox, skill_str


def make_bridge():
    transport = MockTransport()
    return VirtuosoBridge(transport), transport


def test_skill_str_escapes_quotes():
    assert skill_str('a"b\\c') == '"a\\"b\\\\c"'


def test_skill_bbox():
    assert skill_bbox((0, 0, 1.5, 2)) == "list(list(0 0) list(1.5 2))"


def test_open_and_draw_rect():
    bridge, transport = make_bridge()
    bridge.open_cellview("myLib", "inv", "layout")
    bridge.draw_rect("M1", (0, 0, 1, 0.5))
    assert transport.commands[0].startswith("cbCv = dbOpenCellViewByType")
    assert 'dbCreateRect(cbCv list("M1" "drawing")' in transport.commands[1]


def test_draw_before_open_raises():
    bridge, _ = make_bridge()
    with pytest.raises(RuntimeError):
        bridge.draw_rect("M1", (0, 0, 1, 1))


def test_list_cells_parses_reply():
    transport = MockTransport(replies={"foreach": '("inv" "nand2" "nor2")'})
    bridge = VirtuosoBridge(transport)
    assert bridge.list_cells("myLib") == ["inv", "nand2", "nor2"]


def test_create_pin_builds_net_and_pin():
    bridge, transport = make_bridge()
    bridge.open_cellview("myLib", "inv")
    bridge.create_pin("Y", "M1", (0, 0, 0.4, 0.4), direction="output")
    cmd = transport.commands[-1]
    assert 'dbCreateNet(cbCv "Y")' in cmd
    assert 'dbCreatePin' in cmd and '"output"' in cmd
