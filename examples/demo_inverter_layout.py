"""Demo: sketch an inverter layout through the bridge API.

Runs in mock mode (no Cadence needed) and prints the SKILL commands that
would be sent to Virtuoso. Swap MockTransport for SSHTransport to drive a
real session:

    bridge = VirtuosoBridge(SSHTransport("user@eda-host"))
"""

from cadence_bridge import MockTransport, VirtuosoBridge


def main() -> None:
    transport = MockTransport()
    bridge = VirtuosoBridge(transport)

    bridge.open_cellview("myLib", "inv_x1", "layout")
    # PMOS / NMOS placeholders (real flow: instantiate PDK devices here)
    bridge.create_instance("tsmc180", "pmos2v", "M0", (0.0, 1.2))
    bridge.create_instance("tsmc180", "nmos2v", "M1", (0.0, 0.0))
    # VDD / VSS rails and output strap on M1
    bridge.draw_rect("M1", (-0.5, 2.0, 2.5, 2.4))
    bridge.draw_rect("M1", (-0.5, -0.9, 2.5, -0.5))
    bridge.draw_path("M1", [(1.0, 1.2), (1.0, 0.6), (2.0, 0.6)], width=0.28)
    # Pins + labels
    bridge.create_pin("VDD", "M1", (-0.5, 2.0, -0.1, 2.4), direction="inputOutput")
    bridge.create_pin("VSS", "M1", (-0.5, -0.9, -0.1, -0.5), direction="inputOutput")
    bridge.create_pin("Y", "M1", (1.9, 0.46, 2.3, 0.74), direction="output")
    bridge.create_label("M1", (2.1, 0.9), "Y")
    bridge.save_cellview()
    bridge.export_gds("myLib", "inv_x1", "/tmp/inv_x1.gds")

    print(f"{len(transport.commands)} SKILL commands generated:\n")
    for cmd in transport.commands:
        print(" ", cmd)


if __name__ == "__main__":
    main()
