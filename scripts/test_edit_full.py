import requests
import json
import os
import sys

BASE_URL = "http://127.0.0.1:8000"

def parse_sse(response):
    events = []
    buffer = ""
    for chunk in response.iter_content(chunk_size=None):
        if chunk:
            buffer += chunk.decode('utf-8')
            while "\n\n" in buffer:
                part, buffer = buffer.split("\n\n", 1)
                lines = part.split("\n")
                event_type = ""
                data = {}
                for line in lines:
                    if line.startswith("event: "):
                        event_type = line[7:]
                    elif line.startswith("data: "):
                        try:
                            data = json.loads(line[6:])
                        except: pass
                if event_type:
                    events.append({"type": event_type, "data": data})
    return events

def test_edit_flow():
    print("1. Generating Piston...")
    try:
        r = requests.post(f"{BASE_URL}/api/generate", json={"prompt": "Piston diameter 60mm height 70mm"}, stream=True)
        events = parse_sse(r)
    except Exception as e:
        print(f"Failed to connect: {e}")
        return

    plan_event = next((e for e in events if e["type"] == "plan"), None)
    result_event = next((e for e in events if e["type"] == "result"), None)
    
    if not plan_event or not result_event:
        print("Generation failed to produce plan or result.")
        count = 0
        for e in events:
            if e["type"] == "error":
                print(f"Error: {e['data']}")
            count+=1
        if count==0: print("No events received.")
        return

    print("Generation Success.")
    current_plan = plan_event["data"]["plan"]
    
    # 2. Edit
    print("2. Editing: Add Shaft...")
    cmd = {
        "command": "Add a 20mm tall shaft at the base",
        "current_plan": current_plan,
        "mode": "apply"
    }
    r = requests.post(f"{BASE_URL}/api/command", json=cmd, stream=True)
    events = parse_sse(r)
    
    patch_event = next((e for e in events if e["type"] == "patch"), None)
    plan_event = next((e for e in events if e["type"] == "plan"), None)
    
    if patch_event:
        print("Patch received:")
        print(json.dumps(patch_event["data"], indent=2))
    else:
        print("No patch event received.")
        
    if plan_event:
        new_plan = plan_event["data"]["plan"]
        ops = new_plan["operations"]
        boss = next((op for op in ops if op["op"] == "add_cylinder_boss"), None)
        if boss:
            print("SUCCESS: add_cylinder_boss found in new plan.")
        else:
            print("FAILURE: add_cylinder_boss NOT found.")
            print([op["op"] for op in ops])
    else:
        print("No new plan received.")
        for e in events:
            if e["type"] == "error": print(f"Error: {e['data']}")

if __name__ == "__main__":
    test_edit_flow()
