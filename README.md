# cadence-bridge

Drive Cadence Virtuoso from Python over a SKILL channel — a small bridge for
scripting IC layout work (and for letting an AI agent draft layout code
against a real EDA session).

```
Python (this library) --SSH tunnel--> cb_helper.py --pipes--> Virtuoso CIW
                                        (TCP socket)          evalstring
```

## Quickstart (no Cadence needed)

Mock mode records the SKILL commands instead of sending them:

```bash
pip install -e .
python examples/demo_inverter_layout.py
```

```python
from cadence_bridge import MockTransport, VirtuosoBridge

bridge = VirtuosoBridge(MockTransport())
bridge.open_cellview("myLib", "inv_x1", "layout")
bridge.draw_rect("M1", (-0.5, 2.0, 2.5, 2.4))          # VDD rail
bridge.create_pin("Y", "M1", (1.9, 0.46, 2.3, 0.74), direction="output")
bridge.save_cellview()
```

## Connect a real Virtuoso

1. Copy `cadence_bridge/skill_server.il` and `cadence_bridge/cb_helper.py`
   to the EDA host, next to each other.
2. In the Virtuoso CIW:

   ```lisp
   load("skill_server.il")
   cbStartServer(18765)
   ```

3. From your machine:

   ```python
   from cadence_bridge import SSHTransport, VirtuosoBridge

   bridge = VirtuosoBridge(SSHTransport("user@eda-host"))
   print(bridge.list_cells("myLib"))
   bridge.open_cellview("myLib", "inv_x1", "layout")
   bridge.create_instance("tsmc180", "pmos2v", "M0", (0.0, 1.2))
   bridge.save_cellview()
   bridge.export_gds("myLib", "inv_x1", "/tmp/inv_x1.gds")
   ```

> **Security:** the bridge evaluates arbitrary SKILL for whoever connects.
> The helper binds to `127.0.0.1` only — always reach it through the SSH
> tunnel, never expose the port.

## API

| Method | SKILL underneath |
| --- | --- |
| `eval_skill(expr)` | raw expression, returns printed result |
| `list_cells(library)` | `ddGetObj(...)->cells` |
| `open_cellview(lib, cell, view, mode)` | `dbOpenCellViewByType` |
| `create_instance(lib, cell, name, xy, view, orient)` | `dbCreateInst` |
| `draw_rect(layer, bbox, purpose)` | `dbCreateRect` |
| `draw_path(layer, points, width, purpose)` | `dbCreatePath` |
| `create_label(layer, xy, text, ...)` | `dbCreateLabel` |
| `create_pin(name, layer, bbox, direction)` | `dbCreateNet` + `dbCreatePin` |
| `save_cellview()` | `dbSave` |
| `export_gds(lib, cell, out_path)` | `strmout` |

Coordinates are in microns, bboxes are `(x0, y0, x1, y1)`.

## Tests

```bash
pip install pytest
pytest
```

## License

MIT
