import os
import json
import time
import shutil
from typing import List, Optional, Dict
from pydantic import BaseModel

from cad.schema_v1 import Plan, Operation
from cad.patch_schema import PlanPatch, PatchOpReplace, PatchOpUpdate

SESSIONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sessions_data")
# Note: user asked for backend/outputs/sessions/. 
# Let's align with user request to keep sessions in outputs/sessions/ for visibility?
# User prompt: "Use backend/outputs/sessions/<session_id>/."
# My main.py sets OUTPUTS_DIR = backend/outputs.
# So I should use that.

OUTPUTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "outputs", "sessions")
os.makedirs(OUTPUTS_DIR, exist_ok=True)

class Session(BaseModel):
    session_id: str
    plan: Plan
    history: List[Dict] # List of { "prompt": str, "patch": PlanPatch.dict(), "timestamp": float }
    # We store patch as dict to serialise easily

def _get_session_dir(session_id: str) -> str:
    return os.path.join(OUTPUTS_DIR, session_id)

def create_session(session_id: str, initial_prompt: str, initial_plan: Plan) -> Session:
    s_dir = _get_session_dir(session_id)
    os.makedirs(s_dir, exist_ok=True)
    
    session = Session(
        session_id=session_id,
        plan=initial_plan,
        history=[{
            "prompt": initial_prompt,
            "patch": None, # Initial plan has no patch
            "timestamp": time.time(),
            "plan_snapshot": initial_plan.dict() # Store full snapshot for easy undo
        }]
    )
    _save_session(session)
    return session

def get_session(session_id: str) -> Optional[Session]:
    s_dir = _get_session_dir(session_id)
    plan_path = os.path.join(s_dir, "plan.json")
    history_path = os.path.join(s_dir, "history.jsonl")
    
    if not os.path.exists(plan_path) or not os.path.exists(history_path):
        return None
        
    with open(plan_path, 'r') as f:
        plan_data = json.load(f)
        
    history = []
    with open(history_path, 'r') as f:
        for line in f:
            if line.strip():
                history.append(json.loads(line))
                
    return Session(session_id=session_id, plan=Plan(**plan_data), history=history)

def _save_session(session: Session):
    s_dir = _get_session_dir(session.session_id)
    plan_path = os.path.join(s_dir, "plan.json")
    history_path = os.path.join(s_dir, "history.jsonl")
    
    # Save current Plan
    with open(plan_path, 'w') as f:
        json.dump(session.plan.dict(), f, indent=2)
        
    # Save History (rewrite or append? rewrite is safer for now to ensure consistency)
    with open(history_path, 'w') as f:
        for h in session.history:
            f.write(json.dumps(h) + "\n")

def apply_patch(session: Session, prompt: str, patch: PlanPatch) -> Session:
    # 1. Apply changes to plan
    ops = session.plan.operations
    
    # Validation/Application logic
    # Note: Indicies might shift if we delete?
    # We should process deletions first (highest index first), then replacements, then updates, then appends?
    # Or strict order?
    # Let's assume patch is atomic and indices refer to state BEFORE patch.
    # So we apply carefully.
    
    # 1. Copied ops
    new_ops = list(ops)
    
    # Apply Deletes (sort descending to avoid shift issues)
    if patch.delete_op_indices:
        for idx in sorted(patch.delete_op_indices, reverse=True):
            if 0 <= idx < len(new_ops):
                new_ops.pop(idx)
                
    # Apply Replacements
    # Note: if deletions happened, indices might be wrong if we mix them?
    # Use "transactional" or assume patch generator handles logic?
    # Ideally, patch generator works on "current" state.
    # If we allow Delete AND Replace in same patch referring to original indicies, we must be careful.
    # Simpler implementation: Apply sequentially in the order defined in Patch Schema?
    # No, usually schema fields are unrelated.
    # Let's Assume: Patcher emits ONE type of change usually, or compatible ones.
    # But strictly:
    # If we delete index 5, index 6 becomes 5.
    # If we replace index 6 (original), we must know if it's now 5?
    # BETTER: Assume patch indices refer to ORIGINAL state.
    # So we map operations.
    
    # Easier strategy: reconstruct the list.
    final_ops = []
    skipped_indices = set(patch.delete_op_indices or [])
    replaced_map = {r.index: r.op for r in (patch.replace_ops or [])}
    updated_map = {} # handle later if needed
    
    for i, op in enumerate(ops):
        if i in skipped_indices:
            continue
        if i in replaced_map:
            final_ops.append(replaced_map[i])
            continue
        
        # Updates?
        # If we have complex updates (field level), we modify a copy of 'op'.
        # For now, minimal support or use replace.
        final_ops.append(op)
        
    # Appends
    if patch.append_ops:
        final_ops.extend(patch.append_ops)
        
    session.plan.operations = final_ops
    
    # 2. Append history
    session.history.append({
        "prompt": prompt,
        "patch": patch.dict(),
        "timestamp": time.time(),
        "plan_snapshot": session.plan.dict()
    })
    
    _save_session(session)
    return session

def undo_session(session: Session, steps: int = 1) -> Session:
    if len(session.history) <= 1:
        return session # Cannot undo initial state
        
    # Remove last N steps
    new_history = session.history[:-steps]
    if not new_history:
        # Should at least have initial
        new_history = [session.history[0]]
        
    # Restore plan from last valid snapshot
    last_valid = new_history[-1]
    if "plan_snapshot" in last_valid:
        session.plan = Plan(**last_valid["plan_snapshot"])
    else:
        # Fallback: cannot restore? Re-simulate?
        # For MVP we saved snapshots.
        pass
        
    session.history = new_history
    _save_session(session)
    return session
