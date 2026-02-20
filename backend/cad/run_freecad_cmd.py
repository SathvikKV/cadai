import os
import subprocess
import json
import asyncio
from typing import Dict, Any

def validate_freecadcmd_path() -> str:
    """
    Validates that FREECADCMD_PATH is set and points to an existing file.
    Returns the valid path or raises RuntimeError.
    """
    path = os.getenv("FREECADCMD_PATH")
    if not path:
        raise RuntimeError("FREECADCMD_PATH environment variable is not set.")
    
    # normalize path: strip quotes and handle backslashes
    path = path.strip().strip('"').strip("'")
    path = path.replace("\\", "/")
    
    if not os.path.exists(path):
         # Try to be helpful
        msg = (
            f"FreeCADCmd executable not found at: '{path}'\n"
            "Please check backend/.env and set FREECADCMD_PATH correctly.\n"
            "Example: C:\\Program Files\\FreeCAD 1.0\\bin\\freecadcmd.exe"
        )
        raise RuntimeError(msg)
        
    # Check filename valid (FreeCADCmd.exe or freecadcmd.exe)
    basename = os.path.basename(path).lower()
    if "freecadcmd" not in basename:
         print(f"Warning: Executable name '{basename}' does not look like FreeCADCmd.")

    return path

async def run_freecad_build(plan_path: str, output_dir: str, export_steps: bool = False) -> Dict[str, Any]:
    """
    Executes FreeCADCmd.exe to run the build script.
    """
    freecad_cmd = validate_freecadcmd_path()
        
    # Script path relative to this file - resolve absolute
    script_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "freecad_build.py"))
    
    # Resolve all paths absolute
    plan_path_abs = os.path.abspath(plan_path)
    output_dir_abs = os.path.abspath(output_dir)
    
    result_json_path = os.path.join(output_dir_abs, "result.json")
    out_stl_path = os.path.join(output_dir_abs, "model.stl")
    out_step_path = os.path.join(output_dir_abs, "model.step")
    out_meta_path = os.path.join(output_dir_abs, "meta.json")
    
    # Arguments: just the script. FreeCADCmd script.py
    cmd = [freecad_cmd, script_path]
    
    # Environment variables for inputs
    env = os.environ.copy()
    env["PROMPT2CAD_PLAN_JSON"] = plan_path_abs
    env["PROMPT2CAD_RESULT_JSON"] = result_json_path
    env["PROMPT2CAD_OUT_STL"] = out_stl_path
    env["PROMPT2CAD_OUT_STEP"] = out_step_path
    env["PROMPT2CAD_OUT_META"] = out_meta_path
    
    if export_steps:
        env["PROMPT2CAD_EXPORT_STEPS"] = "1"
    
    # Cwd to backend root (parent of cad/)
    backend_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    
    try:
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=backend_root,
            env=env
        )
        
        # Enforce timeout
        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=120)
        except asyncio.TimeoutError:
            process.kill()
            raise RuntimeError("FreeCAD build timed out after 120s")
            
        # Check exit code
        if process.returncode != 0:
            error_msg = stderr.decode('utf-8', errors='ignore') or stdout.decode('utf-8', errors='ignore')
            # Check if result.json exists and has more info
            if os.path.exists(result_json_path):
                try:
                    with open(result_json_path, 'r') as f:
                        res = json.load(f)
                        if not res.get("ok"):
                            error_msg = f"{res.get('error')} \n(Process Error: {error_msg})"
                except:
                    pass
            raise RuntimeError(f"FreeCAD execution failed (code {process.returncode}): {error_msg}")
            
        # Parse result.json
        if not os.path.exists(result_json_path):
            full_out = stdout.decode('utf-8', errors='ignore')
            full_err = stderr.decode('utf-8', errors='ignore')
            raise RuntimeError(f"JSON result file not found at {result_json_path}.\nStdout:\n{full_out}\nStderr:\n{full_err}")
            
        with open(result_json_path, 'r') as f:
            json_result = json.load(f)
            
        if not json_result.get("ok"):
             raise RuntimeError(f"Build failed: {json_result.get('error')}")
             
        # Merge meta into result for upstream compatibility
        if os.path.exists(out_meta_path):
             with open(out_meta_path, 'r') as f:
                 json_result["meta"] = json.load(f)
            
        return json_result
        
    except Exception as e:
        raise RuntimeError(f"Build failed: {str(e)}")
