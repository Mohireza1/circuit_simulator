import argparse
from typing import Dict, List, Any, Union
from parser import parse_isc

Value = Union[int, str]


def load_circuit(isc_path: str) -> Dict[str, Any]:
    """Load the circuit from an .isc file.

    Returns a dict with:
    {
        "primary_inputs": [...],
        "gates": [...],
    }
    """
    return parse_isc(isc_path)


def load_inputs_csv(csv_path: str) -> tuple[List[int], List[List[Value]]]:
    """Load inputs from CSV file.

    First line: order of input IDs (e.g., "3 1 2" or "312")
    Subsequent lines: input values at each timepoint in that order

    Returns:
        (input_order, timepoint_values)
        - input_order: list of input IDs in the order they appear in CSV (e.g., [3, 1, 2])
        - timepoint_values: list of lists, each inner list is the input values for that timepoint
          Values can be: 0, 1, 'Z', 'U'
    """
    with open(csv_path, "r") as f:
        lines = [line.strip() for line in f.readlines() if line.strip()]

    if not lines:
        raise ValueError("CSV file is empty")

    # Parse first line: input order
    first_line = lines[0]
    # Handle both space-separated and concatenated formats
    if " " in first_line:
        input_order = [int(x) for x in first_line.split()]
    else:
        # Treat as concatenated digits
        input_order = [int(x) for x in first_line]

    # Parse subsequent lines: values at each timepoint
    timepoint_values = []
    for idx, line in enumerate(lines[1:], start=1):
        values = []
        # Handle both space-separated and concatenated formats
        if " " in line:
            tokens = line.split()
        else:
            tokens = list(line)

        for tok in tokens:
            if tok in ["Z", "U"]:
                values.append(tok)
            else:
                values.append(int(tok))
        if len(values) != len(input_order):
            raise ValueError(
                f"CSV line {idx + 1} has {len(values)} values but header declares {len(input_order)} inputs"
            )
        timepoint_values.append(values)

    return input_order, timepoint_values


def gate_and(inputs: List[Value]) -> Value:
    if "U" in inputs:
        return "U"
    if "Z" in inputs:
        return "U"
    return 1 if all(v == 1 for v in inputs) else 0


def gate_nand(inputs: List[Value]) -> Value:
    if "U" in inputs:
        return "U"
    if "Z" in inputs:
        return "U"
    return 0 if all(v == 1 for v in inputs) else 1


def gate_or(inputs: List[Value]) -> Value:
    if "U" in inputs:
        return "U"
    if "Z" in inputs:
        return "U"
    return 1 if any(v == 1 for v in inputs) else 0


def gate_nor(inputs: List[Value]) -> Value:
    if "U" in inputs:
        return "U"
    if "Z" in inputs:
        return "U"
    return 0 if any(v == 1 for v in inputs) else 1


def gate_xor(inputs: List[Value]) -> Value:
    if "U" in inputs:
        return "U"
    if "Z" in inputs:
        return "U"
    count = sum(1 for v in inputs if v == 1)
    return 1 if count % 2 == 1 else 0


def gate_xnor(inputs: List[Value]) -> Value:
    if "U" in inputs:
        return "U"
    if "Z" in inputs:
        return "U"
    count = sum(1 for v in inputs if v == 1)
    return 1 if count % 2 == 0 else 0


def gate_inv(inputs: List[Value]) -> Value:
    if inputs[0] == "U":
        return "U"
    if inputs[0] == "Z":
        return "U"
    return 0 if inputs[0] == 1 else 1


def gate_buf(inputs: List[Value]) -> Value:
    return inputs[0]


def evaluate_gate(gate_type: str, inputs: List[Value]) -> Value:
    """Evaluate a gate based on its type and input values.

    Args:
        gate_type: type of gate (and, nand, or, nor, xor, xnor, inv, buf)
        inputs: list of input values (0, 1, 'Z', 'U')

    Returns:
        output value (0, 1, 'Z', 'U')
    """
    gate_map = {
        "and": gate_and,
        "nand": gate_nand,
        "or": gate_or,
        "nor": gate_nor,
        "xor": gate_xor,
        "xnor": gate_xnor,
        "inv": gate_inv,
        "buf": gate_buf,
    }

    if gate_type not in gate_map:
        raise ValueError(f"Unknown gate type: {gate_type}")

    return gate_map[gate_type](inputs)


def build_nets(circuit: Dict[str, Any]) -> Dict[str, int]:
    """Build net names from circuit, handling fanouts.

    Returns a dict mapping net_name -> node_id.
    For nodes with fanout > 1, creates net_name_1, net_name_2, etc.
    """
    nets = {}
    fanout_count = {}

    # Count how many times each node is used as input
    for gate in circuit["gates"]:
        for inp_id in gate["inputs"]:
            fanout_count[inp_id] = fanout_count.get(inp_id, 0) + 1

    # Primary inputs are also nodes
    for inp in circuit["primary_inputs"]:
        inp_id = inp["id"]
        if inp_id not in fanout_count:
            fanout_count[inp_id] = 0

    # Create net names
    for node_id, fanout in fanout_count.items():
        if fanout <= 1:
            nets[str(node_id)] = node_id
        else:
            for i in range(1, fanout + 1):
                nets[f"{node_id}_{i}"] = node_id

    # Gates also produce nets
    for gate in circuit["gates"]:
        gate_id = gate["id"]
        if gate_id not in fanout_count:
            fanout_count[gate_id] = 0

        fanout = fanout_count.get(gate_id, 0)
        if fanout <= 1:
            nets[str(gate_id)] = gate_id
        else:
            for i in range(1, fanout + 1):
                nets[f"{gate_id}_{i}"] = gate_id

    return nets


def get_net_values(
    node_values: Dict[int, Value], nets: Dict[str, int]
) -> Dict[str, Value]:
    """Convert node values to net values using net mapping."""
    net_values = {}
    for net_name, node_id in nets.items():
        if node_id in node_values:
            net_values[net_name] = node_values[node_id]
    return net_values


def simulate_timepoint(
    circuit: Dict[str, Any], input_order: List[int], input_values: List[Value]
) -> Dict[int, Value]:
    node_values = {}

    for i, inp_id in enumerate(input_order):
        node_values[inp_id] = input_values[i]

    for gate in circuit["gates"]:
        gate_id = gate["id"]
        gate_type = gate["type"]
        gate_inputs = gate["inputs"]

        input_vals = [node_values[inp_id] for inp_id in gate_inputs]
        output = evaluate_gate(gate_type, input_vals)
        node_values[gate_id] = output

    return node_values


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run no-delay and gate-delay simulations for an ISC circuit"
    )
    parser.add_argument(
        "isc_path",
        nargs="?",
        default="majority.isc",
        help="Path to the .isc netlist file",
    )
    parser.add_argument(
        "csv_path",
        nargs="?",
        default="sample_inputs.csv",
        help="Path to the input CSV file",
    )
    return parser.parse_args()


if __name__ == "__main__":
    # Lazy imports to avoid circular import during module reuse
    from true_value_simulation import write_net_topology, print_and_log
    from gate_delay_simulation import simulate_with_delays, write_delay_output

    args = parse_args()
    isc_path = args.isc_path
    csv_path = args.csv_path

    circuit = load_circuit(isc_path)
    input_order, timepoint_values = load_inputs_csv(csv_path)
    primary_input_ids = [inp["id"] for inp in circuit["primary_inputs"]]
    missing = [i for i in input_order if i not in primary_input_ids]
    if missing:
        raise ValueError(
            f"Input CSV references IDs not in primary inputs: {missing}. Primary inputs: {primary_input_ids}"
        )
    if len(input_order) != len(primary_input_ids):
        raise ValueError(
            f"CSV header declares {len(input_order)} inputs but circuit has {len(primary_input_ids)} primary inputs: {primary_input_ids}"
        )
    nets = build_nets(circuit)

    print(
        f"Circuit: {len(circuit['primary_inputs'])} inputs, {len(circuit['gates'])} gates\n"
    )

    # Run no-delay simulation and write to no_delay.txt
    print("Running no-delay simulation...\n")
    write_net_topology(circuit, nets, "no_delay.txt")
    for t, input_vals in enumerate(timepoint_values):
        node_values = simulate_timepoint(circuit, input_order, input_vals)
        net_values = get_net_values(node_values, nets)
        print_and_log(circuit, node_values, net_values, timepoint=t)

    # Run gate-delay simulation and write to with_delay.txt
    print("Running gate-delay simulation...\n")
    time_snapshots, gate_traces, input_traces = simulate_with_delays(
        circuit, input_order, timepoint_values
    )
    write_delay_output(
        circuit, nets, time_snapshots, gate_traces, input_traces, "with_delay.txt"
    )

    print("\nAll simulations complete. Outputs: no_delay.txt, with_delay.txt")
