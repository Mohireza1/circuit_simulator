from typing import Dict, List, Any, Union, Tuple
import heapq
from main import (
    load_circuit,
    load_inputs_csv,
    evaluate_gate,
    build_nets,
    get_net_values,
)

Value = Union[int, str]


class Event:
    """Represents a scheduled value change event."""

    def __init__(self, time: int, node_id: int, value: Value):
        self.time = time
        self.node_id = node_id
        self.value = value

    def __lt__(self, other):
        # For priority queue - earlier times have higher priority
        if self.time != other.time:
            return self.time < other.time
        return self.node_id < other.node_id

    def __repr__(self):
        return f"Event(t={self.time}, node={self.node_id}, val={self.value})"


def simulate_with_delays(
    circuit: Dict[str, Any], input_order: List[int], timepoint_values: List[List[Value]]
):
    """Simulate circuit with gate delays using event-driven simulation.

    Returns (time_snapshots, gate_traces, input_traces) where:
        time_snapshots: dict mapping simulation_time -> node_values at that time
        gate_traces: dict mapping gate_id -> list of (time, value) changes
        input_traces: dict mapping input_id -> list of (time, value) changes
    """
    event_queue = []
    current_time = 0
    node_values = {}

    # Initialize all nodes to 'U' (unknown)
    for inp in circuit["primary_inputs"]:
        node_values[inp["id"]] = "U"
    for gate in circuit["gates"]:
        node_values[gate["id"]] = "U"

    # Track gate value changes over time
    gate_traces = {gate["id"]: [(0, "U")] for gate in circuit["gates"]}
    # Track primary input value changes over time
    input_traces = {inp["id"]: [(0, "U")] for inp in circuit["primary_inputs"]}
    input_ids = set(input_traces.keys())

    # Build gate lookup
    gate_map = {gate["id"]: gate for gate in circuit["gates"]}

    # Build input delay lookup
    input_delays = {}
    for inp in circuit["primary_inputs"]:
        input_delays[inp["id"]] = (
            inp.get("delay", 0) if inp.get("delay") is not None else 0
        )

    # Schedule input events with their delays
    for timepoint_idx, input_vals in enumerate(timepoint_values):
        input_time = timepoint_idx  # 1 time unit per line
        for i, inp_id in enumerate(input_order):
            delay = input_delays.get(inp_id, 0)
            scheduled_time = input_time + delay
            heapq.heappush(event_queue, Event(scheduled_time, inp_id, input_vals[i]))

    # Track all states at different times
    time_snapshots = {}

    # Process events
    while event_queue:
        event = heapq.heappop(event_queue)

        # Update current time
        if event.time > current_time:
            # Save snapshot before time advances
            time_snapshots[current_time] = node_values.copy()
            current_time = event.time

        # Skip if value hasn't actually changed
        if node_values.get(event.node_id) == event.value:
            continue

        # Update node value
        old_value = node_values.get(event.node_id)
        node_values[event.node_id] = event.value

        # Track gate value changes
        if event.node_id in gate_traces:
            gate_traces[event.node_id].append((event.time, event.value))
        if event.node_id in input_traces:
            input_traces[event.node_id].append((event.time, event.value))

        print(f"[t={event.time}] Node {event.node_id}: {old_value} -> {event.value}")

        # Propagate to all gates that use this node as input
        for gate in circuit["gates"]:
            if event.node_id in gate["inputs"]:
                # Evaluate gate with current input values
                input_vals = [node_values.get(inp_id, "U") for inp_id in gate["inputs"]]
                new_output = evaluate_gate(gate["type"], input_vals)

                # Schedule output change with gate delay
                gate_delay = gate.get("delay", 0)
                if gate_delay is None:
                    gate_delay = 0
                output_time = event.time + gate_delay

                # Only schedule if output actually changes
                if node_values.get(gate["id"]) != new_output:
                    heapq.heappush(
                        event_queue, Event(output_time, gate["id"], new_output)
                    )

    # Save final snapshot
    time_snapshots[current_time] = node_values.copy()

    return time_snapshots, gate_traces, input_traces


def write_delay_output(
    circuit: Dict[str, Any],
    nets: Dict[str, int],
    time_snapshots: Dict[int, Dict[int, Value]],
    gate_traces: Dict[int, List[Tuple[int, Value]]],
    input_traces: Dict[int, List[Tuple[int, Value]]],
    output_file: str,
):
    """Write simulation results to output file."""
    with open(output_file, "w") as f:
        f.write("=== GATE DELAY SIMULATION ===\n\n")

        # Write time trace for primary inputs
        f.write("=== PRIMARY INPUT TIME TRACES ===\n")
        for inp in circuit["primary_inputs"]:
            inp_id = inp["id"]
            trace = input_traces[inp_id]
            f.write(f"Input {inp_id}: ")
            trace_str = ", ".join([f"t={t}:{v}" for t, v in trace])
            f.write(f"{trace_str}\n")
        f.write("\n")

        # Write time trace for each gate
        f.write("=== GATE TIME TRACES ===\n")
        for gate in circuit["gates"]:
            gate_id = gate["id"]
            gate_type = gate["type"]
            trace = gate_traces[gate_id]
            f.write(f"Gate {gate_id} ({gate_type}): ")
            trace_str = ", ".join([f"t={t}:{v}" for t, v in trace])
            f.write(f"{trace_str}\n")
        f.write("\n")

        # Render a compact timeline grid (columns = simulation time, rows = inputs + gates)
        f.write("=== VALUE TIMELINE (time columns) ===\n")
        times = sorted(time_snapshots.keys())
        time_header = " | ".join([str(t).rjust(3) for t in times])
        f.write(f"Gate/Time | {time_header}\n")
        f.write("-" * (11 + len(time_header)) + "\n")
        # Inputs first
        for inp in circuit["primary_inputs"]:
            inp_id = inp["id"]
            cells = []
            for t in times:
                val = time_snapshots[t].get(inp_id, "U")
                cells.append(str(val).center(3))
            row = " | ".join(cells)
            f.write(f"{str(inp_id).rjust(4)} (in).  | {row}\n")
        # Gates
        for gate in circuit["gates"]:
            gate_id = gate["id"]
            gate_type = gate["type"]
            cells = []
            for t in times:
                val = time_snapshots[t].get(gate_id, "U")
                cells.append(str(val).center(3))
            row = " | ".join(cells)
            f.write(f"{str(gate_id).rjust(4)} ({gate_type}). | {row}\n")
        f.write("\n")

        # Write time snapshots
        f.write("=== TIME SNAPSHOTS ===\n")
        for sim_time in sorted(time_snapshots.keys()):
            node_values = time_snapshots[sim_time]
            net_values = get_net_values(node_values, nets)

            f.write(f"=== Time {sim_time} ===\n")

            # Write gate values
            for gate in circuit["gates"]:
                gate_id = gate["id"]
                gate_type = gate["type"]
                output = node_values.get(gate_id, "U")
                f.write(f"Gate {gate_id} ({gate_type}): {output}\n")

            f.write("\nNets:\n")
            for net_name in sorted(
                net_values.keys(), key=lambda x: (int(x.split("_")[0]), x)
            ):
                value = net_values[net_name]
                f.write(f"  {net_name}: {value}\n")

            f.write("\n")


if __name__ == "__main__":
    circuit = load_circuit("t.isc")
    input_order, timepoint_values = load_inputs_csv("sample_inputs.csv")
    nets = build_nets(circuit)

    print(
        f"Circuit: {len(circuit['primary_inputs'])} inputs, {len(circuit['gates'])} gates\n"
    )
    print("Running delay simulation...\n")

    time_snapshots, gate_traces, input_traces = simulate_with_delays(
        circuit, input_order, timepoint_values
    )

    write_delay_output(
        circuit, nets, time_snapshots, gate_traces, input_traces, "with_delay.txt"
    )

    print(f"\nSimulation complete. Results written to with_delay.txt")
    print(f"Total time points recorded: {len(time_snapshots)}")
