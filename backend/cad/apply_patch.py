from typing import Dict, Any

def apply_patch(current_plan: Dict[str, Any], patch: Dict[str, Any]) -> Dict[str, Any]:
    """
    Applies a JSON-based patch to a plan dictionary (stateless).
    """
    # Deep copy plan to avoid mutation issues if needed
    import copy
    plan = copy.deepcopy(current_plan)
    ops = plan.get("operations", [])
    
    # 1. Update Params
    # Schema: list of {index, field, value}
    if "update_ops" in patch and patch["update_ops"]:
        for update in patch["update_ops"]:
            idx = update["index"]
            if 0 <= idx < len(ops):
                ops[idx][update["field"]] = update["value"]
                
    # 2. Replace Ops
    # Schema: list of {index, op}
    if "replace_ops" in patch and patch["replace_ops"]:
        for repl in patch["replace_ops"]:
            idx = repl["index"]
            if 0 <= idx < len(ops):
                ops[idx] = repl["op"]
                
    # 3. Append Ops
    # Schema: list of ops
    if "append_ops" in patch and patch["append_ops"]:
        ops.extend(patch["append_ops"])
        
    plan["operations"] = ops
    return plan
