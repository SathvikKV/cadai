import json
import re
import os
from openai import AsyncOpenAI
from typing import Dict, Any

# Templates
def get_piston_template(diameter=60, height=70, pin_hole_d=18):
    return {
        "model_name": "piston",
        "units": "mm",
        "operations": [
            # Main body
            {"op": "create_cylinder", "name": "body", "radius": diameter/2.0, "height": height},
            # Pin hole (centered at Z=height/2, through X axis)
            {"op": "cut_cylinder_hole", "target": "body", "diameter": pin_hole_d, "length": diameter + 10, "axis": "X", "center": [0,0,height/2.0]},
            # Grooves (near top)
            {"op": "cut_grooves_circular", "target": "body", "groove_width": 2, "groove_depth": 1.5, "axis": "Z", "z_positions": [height-10, height-15, height-20]}
        ]
    }

def get_case_template(L=110, W=55, H=25, r=12):
    return {
        "model_name": "enclosure",
        "units": "mm",
        "operations": [
            # Rounded box
            {"op": "create_rounded_box", "name": "body", "length": L, "width": W, "height": H, "radius": r},
            # Shell it (open top for visibility)
            {"op": "shell", "target": "body", "thickness": 2, "open_face": "top"},
            # LED hole (Front face +Y, centered on X, adjusted length/center)
            # length = W + 30 to ensure through cut. Axis Y.
            # Center: X=0, Y=W/2 - 0.2 (slightly inside), Z=H/2
            {"op": "cut_cylinder_hole", "target": "body", "diameter": 3, "length": W + 30, "axis": "Y", "center": [0, W/2.0 - 0.2, H/2.0]}
        ]
    }

def get_plate_template(L=100, W=100, T=6):
    return {
        "model_name": "plate",
        "units": "mm",
        "operations": [
            {"op": "create_box", "name": "body", "length": L, "width": W, "height": T},
            {"op": "cut_hole_4_corners", "target": "body", "diameter": 6, "corner_offset": 10},
            {"op": "fillet", "target": "body", "radius": 2, "selector": "vertical_edges"}
        ]
    }

def get_sphere_template(radius=30):
    return {
        "model_name": "sphere",
        "units": "mm",
        "operations": [
            {"op": "create_sphere", "name": "body", "radius": radius, "center": [0,0,0]}
        ]
    }

def get_pokeball_template(diameter=60):
    R = diameter / 2.0
    groove_w = 6
    groove_d = 3
    btn_r = 5    # dia 10
    recess_r = 7 # dia 14
    
    # Button on +Y face? 
    # Center: [0, R, 0] roughly.
    # Recess depth 1.
    return {
        "model_name": "pokeball",
        "units": "mm",
        "operations": [
            # Base Sphere
            {"op": "create_sphere", "name": "body", "radius": R, "center": [0,0,0]},
            
            # Groove at Equator (XZ plane, axis Y? No, usually horizontal groove.
            # If Z is up, equator is XY plane. Axis Z.
            {"op": "cut_equator_groove", "target": "body", "groove_width": groove_w, "groove_depth": groove_d, "axis": "Z"},
            
            # Button Recess (on front +Y)
            # Center of sphere is 0,0,0. Surface is at Y=R.
            {"op": "cut_circular_recess", "target": "body", "axis": "Y", "center": [0, R, 0], "outer_diameter": recess_r*2, "depth": 1},
            
            # Button Boss
            # Sits inside recess? Or flush?
            # "Protrusion height 2". 
            # If recess is 1mm deep, boss should stick out.
            # Base of boss at Y = R - 1 (bottom of recess).
            # Height = 1 (to surface) + 2 (protrude) = 3?
            # Use center at R approx.
            {"op": "add_cylinder_boss", "target": "body", "name": "button", "axis": "Y", "center": [0, R - 1 + 1.5, 0], "diameter": btn_r*2, "height": 3},
            # Note regarding center of cylinder: freecad_build `make_cutter_cylinder` centers on Z then moves. 
            # Our `add_cylinder_boss` implementation uses `make_cutter_cylinder`.
            # If center provided, it moves center of cylinder (midpoint) to there?
            # `make_cutter_cylinder` logic: center on length/2 (local Z 0), then translate to center.
            # So center is the MIDPOINT.
            # If we want base at Y=R-1, height 3... midpoint is Y = R - 1 + 1.5.
            
            # Split
            {"op": "split_by_plane", "target": "body", "plane": "XY", "keep": "both", "output_names": ["top", "bottom"]}
        ]
    }


# Initialize OpenAI client if key is available
client = None
if os.environ.get("OPENAI_API_KEY"):
    client = AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

async def generate_plan(prompt: str) -> Dict[str, Any]:
    """
    Generates a construction plan from the user prompt.
    Uses regex/templates fallback if OPENAI_API_KEY is missing.
    """
    prompt_lower = prompt.lower()
    
    # 1. Deterministic Keyword Matching
    if "sphere" in prompt_lower or "ball" in prompt_lower:
        if "poke" in prompt_lower: return get_pokeball_template()
        return get_sphere_template()

    if "piston" in prompt_lower:
        return get_piston_template()
        
    if "case" in prompt_lower or "enclosure" in prompt_lower or "airpods" in prompt_lower:
        return get_case_template()

    # 2. Try LLM if available and not matched above
    if client:
        try:
            print(f"DEBUG: Using OpenAI for prompt: {prompt}")
            system_prompt = """
You are a CAD engineering assistant. Output JSON only matching this schema:
{
  "units": "mm",
  "model_name": "string",
  "operations": [
    { "op": "create_box", "length": number, "width": number, "height": number },
    { "op": "create_cylinder", "radius": number, "height": number },
    { "op": "create_rounded_box", "length": number, "width": number, "height": number, "radius": number },
    { "op": "fillet", "target": "body", "radius": number, "selector": "all_outer_edges|top_outer_edges|vertical_edges" },
    { "op": "shell", "target": "body", "thickness": number, "open_face": "top|bottom|none" }
  ]
}
"""
            completion = await client.chat.completions.create(
                model="gpt-3.5-turbo-1106",
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ]
            )
            content = completion.choices[0].message.content
            plan = json.loads(content)
            return plan
        except Exception as e:
            print(f"LLM failed: {e}. Falling back to regex.")

    # 3. Fallback: Plate Regex
    match = re.search(r"(\d+)\s*[xX]\s*(\d+)\s*[xX]\s*(\d+)", prompt_lower)
    if match:
        l, w, t = map(float, match.groups())
        return get_plate_template(l, w, t)
        
    # Default
    return None
