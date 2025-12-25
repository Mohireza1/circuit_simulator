from typing import Dict, List, Any, Union
from main import (
    load_circuit,
    load_inputs_csv,
    simulate_timepoint,
    evaluate_gate,
    build_nets,
    get_net_values,
)

Value = Union[int, str]


def write_net_topology(circuit: Dict[str, Any], nets: Dict[str, int], output_file: str):
    """Write net connectivity information at the start of the output file."""
    lines = ["=== NET TOPOLOGY ===", ""]

    # Build mapping of node_id -> gates that use it as input
    node_destinations = {}
    for gate in circuit["gates"]:
        for inp_id in gate["inputs"]:
            if inp_id not in node_destinations:
                node_destinations[inp_id] = []
            node_destinations[inp_id].append(gate["id"])

    # Find source for each node
    node_sources = {}
    for inp in circuit["primary_inputs"]:
        node_sources[inp["id"]] = f"PRIMARY_INPUT ({inp['name']})"
    for gate in circuit["gates"]:
        node_sources[gate["id"]] = f"GATE_{gate['id']} ({gate['type']})"

    # Group nets by their node_id
    nets_by_node = {}
    for net_name, node_id in nets.items():
        if node_id not in nets_by_node:
            nets_by_node[node_id] = []
        nets_by_node[node_id].append(net_name)

    # Write net information
    for node_id in sorted(nets_by_node.keys()):
        net_names = sorted(nets_by_node[node_id])
        source = node_sources.get(node_id, "UNKNOWN")
        destinations = node_destinations.get(node_id, [])

        # If there's only one net for this node (no fanout)
        if len(net_names) == 1:
            net_name = net_names[0]
            if destinations:
                dest_str = ", ".join([f"GATE_{d}" for d in destinations])
            else:
                dest_str = "OUTPUT/unused"
            lines.append(f"{net_name}: {source} -> {dest_str}")
        else:
            # Multiple nets (fanouts) - first show the main net (node itself)
            main_net = str(node_id)
            if destinations:
                dest_str = ", ".join([f"GATE_{d}" for d in destinations])
            else:
                dest_str = "OUTPUT/unused"
            lines.append(f"{main_net}: {source} -> {dest_str} (via fanouts)")

            # Then show each fanout with its specific destination
            for i, net_name in enumerate(net_names):
                if i < len(destinations):
                    dest = f"GATE_{destinations[i]}"
                else:
                    dest = "OUTPUT/unused"
                lines.append(f"  {net_name}: -> {dest}")

    lines.append("=" * 50)
    lines.append("")

    with open(output_file, "w") as f:
        for line in lines:
            f.write(line + "\n")


def print_and_log(
    circuit: Dict[str, Any],
    node_values: Dict[int, Value],
    net_values: Dict[str, Value],
    timepoint: int = None,
    output_file: str = "no_delay.txt",
):
    lines = []

    if timepoint is not None:
        header = f"=== Timepoint {timepoint} ==="
        lines.append(header)
        print(header)

    for gate in circuit["gates"]:
        gate_id = gate["id"]
        gate_type = gate["type"]
        output = node_values[gate_id]
        line = f"Gate {gate_id} ({gate_type}): {output}"
        lines.append(line)
        print(line)

    lines.append("\nNets:")
    print("\nNets:")
    for net_name in sorted(net_values.keys(), key=lambda x: (int(x.split("_")[0]), x)):
        value = net_values[net_name]
        line = f"  {net_name}: {value}"
        lines.append(line)
        print(line)

    lines.append("")

    with open(output_file, "a") as f:
        for line in lines:
            f.write(line + "\n")


if __name__ == "__main__":
    circuit = load_circuit("t.isc")
    input_order, timepoint_values = load_inputs_csv("sample_inputs.csv")
    nets = build_nets(circuit)

    print(
        f"Circuit: {len(circuit['primary_inputs'])} inputs, {len(circuit['gates'])} gates\n"
    )
    print(f"Total nets: {len(nets)}\n")

    write_net_topology(circuit, nets, "no_delay.txt")

    for t, input_vals in enumerate(timepoint_values):
        print(f"=== Timepoint {t} ===")
        print(f"Inputs: {dict(zip(input_order, input_vals))}")
        node_values = simulate_timepoint(circuit, input_order, input_vals)
        net_values = get_net_values(node_values, nets)
        print_and_log(circuit, node_values, net_values, timepoint=t)
        print()
