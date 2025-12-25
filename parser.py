from typing import Dict, List, Any


def parse_isc(path):

    with open(path) as f:
        lines = f.readlines()

    primary_inputs = []
    gates = []

    i = 0
    n = len(lines)

    def parse_header(line: str):
        s = line.strip()
        if not s or s.startswith("*"):
            return None
        parts = s.split()
        if len(parts) < 3 or not parts[0].isdigit():
            return None

        gate_id = int(parts[0])
        gate_name = parts[1]
        gate_type = parts[2].lower()

        # Optional numeric fields: fanin, delay
        fanin = 0
        delay = None
        idx = 3
        if idx < len(parts) and parts[idx].isdigit():
            fanin = int(parts[idx])
            idx += 1
        if idx < len(parts) and parts[idx].isdigit():
            delay = int(parts[idx])
            idx += 1

        # Stuck-at faults: tokens like '>sa0' '>sa1'
        faults = {"sa0": False, "sa1": False}
        while idx < len(parts):
            tok = parts[idx]
            if tok.startswith(">"):
                label = tok[1:].lower()
                if label in faults:
                    faults[label] = True
            idx += 1

        return gate_id, gate_name, gate_type, fanin, delay, faults

    while i < n:
        raw = lines[i]
        s = raw.rstrip("\n")
        if not s.strip() or s.lstrip().startswith("*"):
            i += 1
            continue

        header = parse_header(s)
        if not header:
            i += 1
            continue
        gate_id, gate_name, gate_type, fanin_count, delay, faults = header

        # Primary inputs are marked with type 'inpt' in this format.
        if gate_type == "inpt":
            primary_inputs.append(
                {
                    "id": gate_id,
                    "name": gate_name,
                    "delay": delay,
                    "faults": faults,
                }
            )
            i += 1
            continue

        # Collect fanin node IDs from subsequent line(s) until we have fanin_count.
        inputs: List[int] = []
        j = i + 1
        while j < n and len(inputs) < fanin_count:
            next_line = lines[j].rstrip("\n")
            header_next = parse_header(next_line)
            if header_next:
                break
            for tok in next_line.split():
                if tok.isdigit():
                    inputs.append(int(tok))
                    if len(inputs) >= fanin_count:
                        break
            j += 1

        gates.append(
            {
                "id": gate_id,
                "name": gate_name,
                "type": gate_type,
                "delay": delay,
                "faults": faults,
                "inputs": inputs[:fanin_count],
            }
        )

        # Move to the next unprocessed line
        i = max(j, i + 1)

    return {
        "primary_inputs": primary_inputs,
        "gates": gates,
    }


def save_isc_json(input_path: str, output_path: str | None = None) -> str:
    """Simple helper to write the parsed ISC to JSON.
    Keeps module minimal: no CLI; call from your code.
    Returns the output file path.
    """
    import json, os

    data = parse_isc(input_path)
    out = output_path or (os.path.splitext(input_path)[0] + ".json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return out
