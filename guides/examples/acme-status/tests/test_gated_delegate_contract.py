from pathlib import Path

import yaml

CONTRACT = Path(__file__).parent.parent / "src/acme_status/nodes/gated_delegate/contract.yaml"


def test_the_contract_lists_the_check_before_the_existing_delegation_workflow() -> None:
    contract = yaml.safe_load(CONTRACT.read_text())
    graph = contract["workflow_coordination"]["workflow_definition"]["execution_graph"]
    steps = [node["step_config"]["node"] for node in graph["nodes"]]
    assert steps == ["status_check", "node_delegate_skill_orchestrator"]
