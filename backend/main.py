import os
import json
import asyncio
import subprocess
from typing import AsyncGenerator, Literal, Dict, Any
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from dotenv import load_dotenv
import time

# Imports
from cad.agentic_planner import plan_from_prompt, repair_plan
from cad.run_freecad_cmd import run_freecad_build
from cad.schema_v1 import Plan
from cad.apply_patch import apply_patch as apply_patch_dict

load_dotenv()

app = FastAPI(title="Prompt2CAD Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUTS_DIR = os.path.join(BASE_DIR, "outputs")
os.makedirs(OUTPUTS_DIR, exist_ok=True)
app.mount("/outputs", StaticFiles(directory=OUTPUTS_DIR), name="outputs")

class GenerateRequest(BaseModel):
    prompt: str

class CommandRequest(BaseModel):
    command: str
    current_plan: dict
    mode: Literal["apply", "preview"] = "apply"

def format_sse(event_type: str, data: dict) -> str:
    return f"event: {event_type}\ndata: {json.dumps(data)}\n\n"

async def build_and_repair(plan_dict: Dict, job_dir: str) -> Dict:
    """
    Executes build, and if fails, runs one repair attempt.
    Returns output_paths dict or raises Exception.
    """
    plan_path = os.path.join(job_dir, "plan.json")
    
    # helper
    def write_plan(p):
        with open(plan_path, 'w') as f: json.dump(p, f, indent=2)

    write_plan(plan_dict)
    
    write_plan(plan_dict)
    
    # Initial build attempt
    try:
        return await run_freecad_build(plan_path, job_dir, export_steps=True)
    except Exception as e:
        error_msg = str(e)
        print(f"Build failed: {error_msg}. Attempting repair...")
        
        # Repair attempt
        try:
             repair_res = await repair_plan(plan_dict, error_msg)
             if "plan" in repair_res:
                 print("Repair plan generated.")
                 repaired_plan = repair_res["plan"]
                 write_plan(repaired_plan)
                 
                 # Retry build with repaired plan
                 res = await run_freecad_build(plan_path, job_dir, export_steps=True)
                 res["repaired"] = True
                 res["repair_explanation"] = repair_res.get("explanation", "Auto-repaired.")
                 return res
             else:
                 raise Exception(f"Repair validation failed: {repair_res.get('explanation')}")
        except Exception as repair_err:
             raise Exception(f"Build failed: {error_msg} | Repair failed: {repair_err}")

async def generation_event_generator(prompt: str, request: Request) -> AsyncGenerator[str, None]:
    job_id = os.urandom(4).hex()
    job_dir = os.path.join(OUTPUTS_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)
    
    try:
        yield format_sse("progress", {"message": "Agentic Planner: Thinking..."})
        
        yield format_sse("progress", {"message": "Agentic Planner: Thinking..."})
        
        # Generate Plan
        plan_res = await plan_from_prompt(prompt, "generate")
        
        if "plan" not in plan_res:
            yield format_sse("error", {"message": f"Planning failed: {plan_res.get('explanation')}"})
            return
            
        plan_dict = plan_res["plan"]
        
        # Notify
        yield format_sse("progress", {"message": f"Plan created: {plan_res.get('explanation')}"})
        yield format_sse("plan", {"plan": plan_dict})
        
        # Build & Repair
        yield format_sse("progress", {"message": "Building geometry (Agentic)..."})
        
        try:
            output_paths = await build_and_repair(plan_dict, job_dir)
            if output_paths.get("repaired"):
                yield format_sse("progress", {"message": f"Repaired: {output_paths['repair_explanation']}"})
                # Send updated plan?
                # yield format_sse("plan", {"plan": plan_dict}) # Actually we should read back the Repaired plan
                # But plan_dict is stale. Reread?
                with open(os.path.join(job_dir, "plan.json"), 'r') as f:
                     new_plan = json.load(f)
                yield format_sse("plan", {"plan": new_plan})

        except Exception as e:
            yield format_sse("error", {"message": str(e)})
            return
            
        # Result
        base_url = str(request.base_url).rstrip("/")
        stl_url = f"{base_url}/outputs/{job_id}/model.stl"
        step_url = f"{base_url}/outputs/{job_id}/model.step"
        
        yield format_sse("result", {
            "job_id": job_id,
            "stl_url": stl_url,
            "step_url": step_url,
            "meta": output_paths.get("meta", {})
        })

    except Exception as e:
        yield format_sse("error", {"message": str(e)})

async def command_event_generator(req: CommandRequest, request: Request) -> AsyncGenerator[str, None]:
    job_id = os.urandom(4).hex()
    job_dir = os.path.join(OUTPUTS_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)
    
    try:
        yield format_sse("progress", {"message": "Agentic Planner: Reviewing Edit..."})
        
        yield format_sse("progress", {"message": "Agentic Planner: Reviewing Edit..."})
        
        # Generate Patch Plan
        plan_res = await plan_from_prompt(req.command, "edit", req.current_plan)
        
        # Debug Logging
        try:
            with open(os.path.join(job_dir, "plan_before.json"), 'w') as f: json.dump(req.current_plan, f, indent=2)
            with open(os.path.join(job_dir, "user_edit_prompt.txt"), 'w') as f: f.write(req.command)
            with open(os.path.join(job_dir, "patch.json"), 'w') as f: json.dump(plan_res, f, indent=2)
        except: pass

        if plan_res.get("error"):
             yield format_sse("error", {"message": plan_res.get("explanation", "Edit failed.")})
             return

        if "patch" in plan_res:
            patch = plan_res["patch"]
             
            yield format_sse("patch", {"patch": patch, "reasoning": plan_res.get("explanation")})
            
            if req.mode == "preview":
                return
                
            # Apply
            yield format_sse("progress", {"message": "Applying patch..."})
            try:
                new_plan_dict = apply_patch_dict(req.current_plan, patch)
                # Log plan_after
                with open(os.path.join(job_dir, "plan_after.json"), 'w') as f: json.dump(new_plan_dict, f, indent=2)
            except Exception as e:
                yield format_sse("error", {"message": f"Failed to apply patch: {e}"})
                return
            
        elif "plan" in plan_res:
            # Planner decided to regenerate/rewrite full plan?
            new_plan_dict = plan_res["plan"]
            yield format_sse("progress", {"message": "Generated new plan based on edit."})
        else:
            yield format_sse("error", {"message": f"Planning failed: {plan_res.get('explanation')}"})
            return

        yield format_sse("plan", {"plan": new_plan_dict})
        
        yield format_sse("plan", {"plan": new_plan_dict})
        
        # Build & Repair
        yield format_sse("progress", {"message": "Building..."})
        
        try:
            output_paths = await build_and_repair(new_plan_dict, job_dir)
            if output_paths.get("repaired"):
                yield format_sse("progress", {"message": f"Repaired: {output_paths['repair_explanation']}"})
                with open(os.path.join(job_dir, "plan.json"), 'r') as f:
                     new_plan = json.load(f)
                yield format_sse("plan", {"plan": new_plan})
        except Exception as e:
            yield format_sse("error", {"message": str(e)})
            return

        # Result
        base_url = str(request.base_url).rstrip("/")
        stl_url = f"{base_url}/outputs/{job_id}/model.stl"
        step_url = f"{base_url}/outputs/{job_id}/model.step"
        
        yield format_sse("result", {
            "job_id": job_id,
            "stl_url": stl_url,
            "step_url": step_url,
            "meta": output_paths.get("meta", {})
        })

    except Exception as e:
        yield format_sse("error", {"message": str(e)})

@app.get("/api/health")
async def health_check():
    return {"status": "ok", "agentic": True}

@app.post("/api/generate")
async def generate(req: GenerateRequest, request: Request):
    return StreamingResponse(generation_event_generator(req.prompt, request), media_type="text/event-stream")

@app.get("/api/generate")
async def generate_get(prompt: str, request: Request):
    return StreamingResponse(generation_event_generator(prompt, request), media_type="text/event-stream")

@app.post("/api/command")
async def command_endpoint(req: CommandRequest, request: Request):
    return StreamingResponse(command_event_generator(req, request), media_type="text/event-stream")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
