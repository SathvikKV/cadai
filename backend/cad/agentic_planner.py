import os
import json
from typing import Literal, Optional, Dict, Any, Union
from pydantic import BaseModel
from cad.schema_v1 import Plan
from cad.capabilities import get_capabilities_doc
from cad.llm_plan import generate_plan as fallback_plan
from cad.patch_planner import create_patch as deterministic_patch
from cad.patch_schema import PlanPatch

try:
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
except:
    client = None

SYSTEM_PROMPT = f"""
You are an expert CAD engineer using FreeCAD. 
You must output a strictly valid JSON object.
Your goal is to build or modify a robust 3D model based on the user's prompt.
Refer to the available operations below.

{get_capabilities_doc()}

RULES:
1. Output JSON only. No markdown fencing.
2. Structure: 
   - GENERATE Mode: {{ "explanation": "...", "plan": {{ "operations": [...] }} }}
   - EDIT Mode: {{ "explanation": "...", "patch": {{ "append_ops": [...], "update_ops": [...] }} }}
3. Validate dimensions: ensure cutters are large enough, holes don't intersect incorrectly, etc.
4. Use standard views (XY plane usually) unless specified.
5. prefer 'create_box', 'create_cylinder', 'add_cylinder_boss' (for extensions) over sketches for simple shapes.
6. For 'pattern', you MUST reference the index of the operation that created the feature (cutter) you want to pattern.
"""
    
async def plan_from_prompt(prompt: str, mode: Literal["generate", "edit"], current_plan: Optional[Dict] = None) -> Dict[str, Any]:
    """
    Main entry point for agentic planning.
    """
    # Strategy: Fallback to non-LLM logic if API key is missing
    if not client or not os.environ.get("OPENAI_API_KEY"):
        print("Agentic Planner: No API Key, using fallback.")
        return await _execute_fallback(prompt, mode, current_plan)

        if mode == "generate":
            messages.append({"role": "user", "content": f"Create a Plan for: {prompt}"})
        else:
            # Edit mode: Provide current plan context
            ctx = json.dumps(current_plan.get("operations", []), indent=2)
            messages.append({"role": "user", "content": f"""
    Existing Operations:
    {ctx}
    
    Task: Modify this model: {prompt}.
    Return a JSON object with a 'patch' field conforming to the PlanPatch schema (append_ops, update_ops, delete_op_indices, replace_ops).
    Do NOT return a full 'plan'.
    If you add features like 'shaft' or 'boss', use 'add_cylinder_boss'.
    """})

    try:
        completion = await client.chat.completions.create(
            model="gpt-4o",
            messages=messages,
            response_format={"type": "json_object"}
        )
        content = completion.choices[0].message.content
        data = json.loads(content)
        
        # Validation for Edit Mode
        if mode == "edit":
            # Handle case where LLM returns full plan instead of patch
            if "patch" not in data and "plan" in data:
                pass 
            if "patch" in data:
                p = data["patch"]
                if not any([p.get("append_ops"), p.get("update_ops"), p.get("replace_ops"), p.get("delete_op_indices")]):
                    # Empty patch check
                    print("Agentic Planner: LLM returned empty patch. Trying fallback.")
                    return await _execute_fallback(prompt, mode, current_plan, error_msg="LLM returned empty patch")
                    
        return data
        
    except Exception as e:
        print(f"Agentic Planner Error: {e}")
        # Try fallback on error
        return await _execute_fallback(prompt, mode, current_plan, error_msg=str(e))

async def _execute_fallback(prompt: str, mode: str, current_plan: Optional[Dict], error_msg: str = None) -> Dict[str, Any]:
    """
    Executes deterministic fallback logic.
    """
    warnings = ["Using legacy logic"]
    if error_msg:
        warnings.append(f"LLM Error: {error_msg}")
        
    if mode == "generate":
        p = await fallback_plan(prompt)
        if not p:
             return {"explanation": "Could not understand prompt. No template matched.", "warnings": warnings, "error": True}
        return {"explanation": "Deterministic Fallback", "plan": p, "warnings": warnings}
    else:
        # Edit Fallback
        try:
            cp = Plan(**current_plan) if current_plan else None
            patch = deterministic_patch(cp, prompt)
            
            # Check if patch is effective
            if not any([patch.append_ops, patch.update_ops, patch.replace_ops, patch.delete_op_indices]):
                return {
                    "explanation": f"Could not apply edit '{prompt}'. No matching logic found.",
                    "warnings": warnings,
                    "error": True
                }
                
            return {
                "explanation": patch.reasoning or "Deterministic Fallback",
                "patch": patch.dict(),
                "warnings": warnings
            }
        except Exception as e:
            return {"explanation": f"Fallback failed: {e}", "warnings": warnings, "error": True}

async def repair_plan(current_plan: Dict, error_log: str) -> Dict[str, Any]:
    """
    Attempts to fix a failing plan based on FreeCAD error logs.
    """
    if not client:
        return {"explanation": "No LLM for repair", "plan": current_plan}
        
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"The following plan failed to build in FreeCAD:\n{json.dumps(current_plan)}\n\nError Log:\n{error_log}\n\nPlease fix the plan. Return {{ 'explanation': '...', 'plan': {{ ... }} }}."}
    ]
    
    try:
        completion = await client.chat.completions.create(
            model="gpt-4o",
            messages=messages,
            response_format={"type": "json_object"}
        )
        data = json.loads(completion.choices[0].message.content)
        return data
    except Exception as e:
         return {"explanation": f"Repair failed: {e}", "plan": current_plan}
