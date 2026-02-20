import os
import re
import json
import unicodedata
from typing import Optional
from .schema_v1 import Plan, Operation
from .patch_schema import PlanPatch, PatchOpReplace, PatchOpUpdate
from .llm_plan import get_sphere_template, get_piston_template, get_case_template, get_plate_template, get_pokeball_template, client

# Helper: Normalize Prompt
def normalize_prompt(text: str) -> str:
    # Normalize unicode (Pokéball -> Pokeball)
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('utf-8')
    return text.lower().strip()

def create_patch(plan: Plan, prompt: str) -> PlanPatch:
    prompt_norm = normalize_prompt(prompt)
    
    # 1. Deterministic Heuristics
    
    # "Add grooves"
    if "groove" in prompt_norm and ("add" in prompt_norm or "ring" in prompt_norm):
        # Infer parameters
        width = 2.0
        depth = 1.5
        count = 3
        
        # Try to find height from existing create_cylinder
        # We need to look at plan.operations
        cyl_h = 50.0 # Default
        for op in plan.operations:
            if op.op == "create_cylinder" and op.name == "body":
                cyl_h = op.height
                break
        
        # Calculate positions: top-10, top-15, top-20
        z_pos = [cyl_h - 10, cyl_h - 15, cyl_h - 20]
        
        op = {
            "op": "cut_grooves_circular",
            "target": "body",
            "groove_width": width, 
            "groove_depth": depth,
            "axis": "Z",
            "z_positions": z_pos
        }
        return PlanPatch(append_ops=[op], reasoning=f"Added 3 grooves near top of {cyl_h}mm cylinder")
        
    # "Add pin hole"
    if "hole" in prompt_norm and ("pin" in prompt_norm or "through" in prompt_norm):
        # Generic pin hole
        op = {
            "op": "cut_cylinder_hole",
            "target": "body",
            "diameter": 18 if "18" in prompt_norm else 10,
            "length": 100, # Through
            "axis": "X" if "x" in prompt_norm else ("Y" if "y" in prompt_norm else "Z"),
            "center": [0,0, 30] # Middle-ish
        }
        return PlanPatch(append_ops=[op], reasoning="Added pin hole")
        
    # "Make taller" / "Increase height"
    if "taller" in prompt_norm or "increase height" in prompt_norm:
        # Find cylinder
        for i, op in enumerate(plan.operations):
            if op.op == "create_cylinder" and op.name == "body":
                old_h = op.height
                new_h = old_h + 20 # Increment
                return PlanPatch(
                    replace_ops=[
                        PatchOpReplace(index=i, op={**op.dict(), "height": new_h})
                    ],
                    reasoning=f"Increased height from {old_h} to {new_h}"
                )
        return PlanPatch(reasoning="Could not find cylinder to resize")
    
        return PlanPatch(reasoning="Could not find cylinder to resize")

    # "Add shaft / boss / extension"
    if any(k in prompt_norm for k in ["shaft", "boss", "extension", "flange", "skirt"]):
        # Defaults
        d = 30.0
        h = 20.0
        axis = "Z"
        center = [0,0,0]
        
        # Try to infer target from prompt? Assuming body.
        op = {
            "op": "add_cylinder_boss",
            "name": "extension",
            "target": "body",
            "diameter": d,
            "height": h,
            "axis": axis,
            "center": center
        }
        return PlanPatch(append_ops=[op], reasoning="Added shaft/boss at base")
    
    # 2. LLM Fallback (if key exists)
    if client:
        return _plan_patch_llm(plan, prompt)
        
    # 3. Fallback: Empty patch + explanation
    return PlanPatch(reasoning="No deterministic match and no LLM available.")

def _plan_patch_llm(plan: Plan, prompt: str) -> PlanPatch:
    model_dump = plan.json()
    
    system_prompt = """You are a CAD Refinement Agent. 
Current CAD Plan (JSON):
{plan_json}

User Instruction: "{user_prompt}"

Output a JSON Patch to modify the plan.
Schema:
{{
  "append_ops": [List of Operations],
  "delete_op_indices": [List of ints],
  "replace_ops": [List of {{index: int, op: Operation}}],
  "reasoning": "Explanation"
}}

Rules:
1. Append new features (e.g. holes, fillets) as new operations with target="body" (or other existing shape).
2. To resize/move, use replace_ops on the specific operation index.
3. Be precise with geometric values.
4. Output JSON only.
"""
    try:
        completion = client.chat.completions.create(
            model="gpt-4-turbo-preview",  # Or gpt-3.5
            messages=[
                {"role": "system", "content": system_prompt.format(plan_json=model_dump, user_prompt=prompt)}
            ],
            response_format={"type": "json_object"}
        )
        content = completion.choices[0].message.content
        data = json.loads(content)
        return PlanPatch(**data)
    except Exception as e:
        print(f"LLM Patch failed: {e}")
        return PlanPatch(reasoning=f"LLM Error: {e}")
