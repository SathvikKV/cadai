import sys
import json
import os
import time
import math

# Verify running in FreeCAD
try:
    import FreeCAD
    import Part
    import Mesh
    try: import Draft
    except: pass
except ImportError as e:
    print(f"Error: This script must be run inside FreeCAD. {e}", file=sys.stderr)
    sys.exit(1)

print(f"DEBUG: Script loaded. __name__ is {__name__}", file=sys.stderr)

# Env var parsing logic
def parse_args():
    class Args:
        pass
    a = Args()
    a.plan_json = os.environ.get("PROMPT2CAD_PLAN_JSON")
    a.result_json = os.environ.get("PROMPT2CAD_RESULT_JSON")
    a.out_stl = os.environ.get("PROMPT2CAD_OUT_STL")
    a.out_step = os.environ.get("PROMPT2CAD_OUT_STEP")
    a.out_meta = os.environ.get("PROMPT2CAD_OUT_META")
    
    if not all([a.plan_json, a.result_json, a.out_stl, a.out_step, a.out_meta]):
        print("Error: Missing PROMPT2CAD_* environment variables.", file=sys.stderr)
        sys.exit(1)
    return a

# --- Geometric Helpers ---

def get_vector(v_list):
    return FreeCAD.Base.Vector(*v_list)

def create_capsule(length, radius, axis, center):
    cyl_height = max(0, length - 2 * radius)
    cyl = Part.makeCylinder(radius, cyl_height)
    sphere1 = Part.makeSphere(radius)
    sphere2 = Part.makeSphere(radius)
    sphere1.translate(FreeCAD.Base.Vector(0, 0, cyl_height))
    shape = cyl.fuse(sphere1).fuse(sphere2)
    shape.translate(FreeCAD.Base.Vector(0, 0, -cyl_height/2))
    
    if axis == "X": shape.rotate(FreeCAD.Base.Vector(0,0,0), FreeCAD.Base.Vector(0,1,0), 90)
    elif axis == "Y": shape.rotate(FreeCAD.Base.Vector(0,0,0), FreeCAD.Base.Vector(1,0,0), -90)
        
    shape.translate(FreeCAD.Base.Vector(*center))
    return shape

def create_rounded_box(L, W, H, r):
    box = Part.makeBox(L, W, H)
    edges_to_fillet = []
    for edge in box.Edges:
        try:
            if hasattr(edge.Curve, "Direction"):
                dir = edge.Curve.Direction
                if abs(dir.z) > 0.9:
                    edges_to_fillet.append(edge)
        except: pass
    
    if edges_to_fillet:
        try: box = box.makeFillet(r, edges_to_fillet)
        except: pass
        
    box.translate(FreeCAD.Base.Vector(-L/2, -W/2, 0))
    return box

def make_cutter_cylinder(diameter, length, axis="Z", center=[0,0,0]):
    r = diameter / 2.0
    cyl = Part.makeCylinder(r, length)
    cyl.translate(FreeCAD.Base.Vector(0,0, -length/2))
    if axis == "X": cyl.rotate(FreeCAD.Base.Vector(0,0,0), FreeCAD.Base.Vector(0,1,0), 90)
    elif axis == "Y": cyl.rotate(FreeCAD.Base.Vector(0,0,0), FreeCAD.Base.Vector(1,0,0), -90)
    cyl.translate(FreeCAD.Base.Vector(*center))
    return cyl

def make_slot(length, width, depth, axis="Z", center=[0,0,0], fillet=None):
    L = length
    W = width
    if fillet is None: fillet = W/2.0
    
    box = Part.makeBox(L, W, depth)
    box.translate(FreeCAD.Base.Vector(-L/2, -W/2, -depth/2))
    
    edges = []
    for e in box.Edges:
        if abs(e.Curve.Direction.z) > 0.9:
            edges.append(e)
    
    if edges and fillet > 0.1:
        try: box = box.makeFillet(fillet, edges)
        except: pass
            
    if axis == "X": box.rotate(FreeCAD.Base.Vector(0,0,0), FreeCAD.Base.Vector(0,1,0), 90)
    elif axis == "Y": box.rotate(FreeCAD.Base.Vector(0,0,0), FreeCAD.Base.Vector(1,0,0), -90)
    
    box.translate(FreeCAD.Base.Vector(*center))
    return box

def create_polygon_wire(points, plane="XY"):
    vecs = []
    for p in points:
        if plane == "XY": v = FreeCAD.Base.Vector(p[0], p[1], 0)
        elif plane == "YZ": v = FreeCAD.Base.Vector(0, p[0], p[1])
        elif plane == "XZ": v = FreeCAD.Base.Vector(p[0], 0, p[1])
        vecs.append(v)
    if vecs[0] != vecs[-1]:
        vecs.append(vecs[0])
    wire = Part.makePolygon(vecs)
    return wire

def apply_shell(target_shape, thickness, open_face, retry=True):
    try: target_shape = target_shape.removeSplitter()
    except: pass

    bb = target_shape.BoundBox
    min_dim = min(bb.XLength, bb.YLength, bb.ZLength)
    if thickness > min_dim / 2.5:
        thickness = min_dim / 2.5

    faces_to_remove = []
    if open_face != "none":
        target_z = bb.ZMax if open_face == "top" else bb.ZMin
        best_face = None
        min_dist = 1e9
        for face in target_shape.Faces:
            fz = (face.BoundBox.ZMin + face.BoundBox.ZMax) / 2
            if abs(fz - target_z) < min_dist:
                min_dist = abs(fz - target_z)
                best_face = face
        if best_face:
            faces_to_remove.append(best_face)

    signs = [-1, 1]
    for sign in signs:
        try:
            res = target_shape.makeThickness(faces_to_remove, thickness * sign, 1e-4)
            if res.isValid() and res.Volume > 1e-6:
                return res, True
        except: pass
            
    if retry and thickness > 0.5:
        return apply_shell(target_shape, thickness * 0.8, open_face, retry=False)
    return target_shape, False

# --- Builder Class ---

class Builder:
    def __init__(self):
        self.shapes = {}
        self.doc = FreeCAD.newDocument("Model")
        self.validation = {"ops_ok": True}
        self.op_results = {} 
        
    def run_op(self, op, op_index):
        otype = op.get("op")
        name = op.get("name", "body")
        target_name = op.get("target", "body")
        
        result_shape = None
        tool_shape = None
        
        print(f"DEBUG: Running {otype}", file=sys.stderr)
        
        if otype == "create_box":
            shape = Part.makeBox(op["length"], op["width"], op["height"])
            shape.translate(FreeCAD.Base.Vector(-op["length"]/2, -op["width"]/2, 0))
            self.shapes[name] = shape
            result_shape = shape
            
        elif otype == "create_cylinder":
            shape = Part.makeCylinder(op["radius"], op["height"])
            axis = op.get("axis", "Z")
            if axis == "X": shape.rotate(FreeCAD.Base.Vector(0,0,0), FreeCAD.Base.Vector(0,1,0), -90)
            elif axis == "Y": shape.rotate(FreeCAD.Base.Vector(0,0,0), FreeCAD.Base.Vector(1,0,0), 90)
            c = op.get("center", [0,0,0])
            shape.translate(FreeCAD.Base.Vector(*c))
            self.shapes[name] = shape
            result_shape = shape

        elif otype == "create_sphere":
            shape = Part.makeSphere(op["radius"])
            c = op.get("center", [0,0,0])
            shape.translate(FreeCAD.Base.Vector(*c))
            self.shapes[name] = shape
            result_shape = shape
            
        elif otype == "create_capsule":
            shape = create_capsule(op["length"], op["radius"], op.get("axis", "Z"), op.get("center", [0,0,0]))
            self.shapes[name] = shape
            result_shape = shape
            
        elif otype == "create_rounded_box":
            shape = create_rounded_box(op["length"], op["width"], op["height"], op["radius"])
            self.shapes[name] = shape
            result_shape = shape
        
        elif otype == "sketch_polygon_extrude":
            wire = create_polygon_wire(op["points"], op.get("plane","XY"))
            face = Part.Face(wire)
            h = op["height"]
            dir_vec = FreeCAD.Base.Vector(0,0,h)
            if op.get("plane") == "XZ": dir_vec = FreeCAD.Base.Vector(0,h,0)
            elif op.get("plane") == "YZ": dir_vec = FreeCAD.Base.Vector(h,0,0)
            
            shape = face.extrude(dir_vec)
            if op.get("center"):
                shape.translate(FreeCAD.Base.Vector(*op["center"]))
            tool_shape = shape
            
            mode = op.get("mode", "new")
            t = self.shapes.get(target_name)
            if mode == "new" or not t:
                self.shapes[name or "body"] = shape
                result_shape = shape
            elif mode == "union":
                self.shapes[target_name] = t.fuse(shape)
                result_shape = self.shapes[target_name]
            elif mode == "cut":
                self.shapes[target_name] = t.cut(shape)
                result_shape = self.shapes[target_name]

        elif otype == "revolve_profile":
            wire = create_polygon_wire(op["profile_points"], op.get("plane","XY"))
            ax_char = op.get("axis", "Z")
            axis = FreeCAD.Base.Vector(0,0,1)
            if ax_char=="X": axis=FreeCAD.Base.Vector(1,0,0)
            elif ax_char=="Y": axis=FreeCAD.Base.Vector(0,1,0)
            
            shape = wire.revolve(FreeCAD.Base.Vector(0,0,0), axis, op.get("angle_deg", 360))
            tool_shape = shape
            mode = op.get("mode", "new")
            t = self.shapes.get(target_name)
            if mode == "new" or not t:
                self.shapes[name or "body"] = shape
                result_shape = shape
            elif mode == "union":
                self.shapes[target_name] = t.fuse(shape)
            elif mode == "cut":
                self.shapes[target_name] = t.cut(shape)

        elif otype == "extrude_circle":
            shape = make_cutter_cylinder(op["radius"]*2, op["height"], op.get("axis","Z"), op.get("center",[0,0,0]))
            tool_shape = shape
            mode = op.get("mode","new")
            t = self.shapes.get(target_name)
            if mode == "new" or not t:
                self.shapes[name or "body"] = shape
            elif mode == "union":
                self.shapes[target_name] = t.fuse(shape)
            elif mode == "cut":
                self.shapes[target_name] = t.cut(shape)

        elif otype == "boolean_union":
            t = self.shapes.get(target_name)
            tool = self.shapes.get(op["tool"])
            if t and tool:
                self.shapes[target_name] = t.fuse(tool)
        
        elif otype == "boolean_cut":
            t = self.shapes.get(target_name)
            tool = self.shapes.get(op["tool"])
            if t and tool:
                self.shapes[target_name] = t.cut(tool)

        elif otype == "cut_hole_4_corners":
            t = self.shapes.get(target_name)
            if t:
                bb = t.BoundBox
                d = op["diameter"]
                offset = op["corner_offset"]
                r = d/2.0
                H = bb.ZLength + 10
                holes = []
                xs = [bb.XMin + offset, bb.XMax - offset]
                ys = [bb.YMin + offset, bb.YMax - offset]
                for x in xs:
                    for y in ys:
                        cyl = Part.makeCylinder(r, H)
                        cyl.translate(FreeCAD.Base.Vector(x, y, bb.ZMin - 5))
                        holes.append(cyl)
                if holes:
                    comp = holes[0]
                    for h in holes[1:]: comp = comp.fuse(h)
                    self.shapes[target_name] = t.cut(comp)
                    tool_shape = comp

        elif otype == "cut_cylinder_hole":
             t = self.shapes.get(target_name)
             if t:
                 tool = make_cutter_cylinder(op["diameter"], op["length"], op.get("axis","Z"), op.get("center",[0,0,0]))
                 self.shapes[target_name] = t.cut(tool)
                 tool_shape = tool
                 
        elif otype == "add_cylinder_boss":
            # Syntactic sugar for adding a boss
            shape = make_cutter_cylinder(op["diameter"], op["height"], op.get("axis","Z"), op.get("center",[0,0,0]))
            t = self.shapes.get(target_name)
            if t:
                 self.shapes[target_name] = t.fuse(shape)
            else:
                 self.shapes[target_name or name] = shape
            tool_shape = shape

        elif otype == "cut_slot":
            t = self.shapes.get(target_name)
            if t:
                tool = make_slot(op["length"], op["width"], op["depth"], op.get("axis", "Z"), op.get("center", [0,0,0]), op.get("fillet_radius"))
                self.shapes[target_name] = t.cut(tool)
                tool_shape = tool

        elif otype == "cut_grooves_circular":
            t = self.shapes.get(target_name)
            if t:
                 cutters = []
                 depth = op["groove_depth"]
                 width = op["groove_width"]
                 bb = t.BoundBox
                 R_outer = max(bb.XLength, bb.YLength)
                 R_body = (bb.XLength + bb.YLength)/4.0
                 R_inner = R_body - depth
                 for z in op["z_positions"]:
                     c = Part.makeCylinder(R_outer, width)
                     i = Part.makeCylinder(R_inner, width)
                     ring = c.cut(i)
                     ring.translate(FreeCAD.Base.Vector(0,0, z - width/2))
                     cutters.append(ring)
                 if cutters:
                     comp = cutters[0]
                     for c in cutters[1:]: comp = comp.fuse(c)
                     self.shapes[target_name] = t.cut(comp)
                     tool_shape = comp

        elif otype == "cut_equator_groove":
             t = self.shapes.get(target_name)
             if t:
                 width = op["groove_width"]
                 depth = op["groove_depth"]
                 axis = op.get("axis", "Z")
                 bb = t.BoundBox
                 R_outer = max(bb.XLength, bb.YLength, bb.ZLength)
                 R_body = R_outer / 2.0
                 # Simple approx for equator
                 cutter = Part.makeCylinder(R_outer, width)
                 hole = Part.makeCylinder(R_body - depth, width)
                 ring = cutter.cut(hole)
                 ring.translate(FreeCAD.Base.Vector(0,0, -width/2))
                 if axis == "X": ring.rotate(FreeCAD.Base.Vector(0,0,0), FreeCAD.Base.Vector(0,1,0), 90)
                 elif axis == "Y": ring.rotate(FreeCAD.Base.Vector(0,0,0), FreeCAD.Base.Vector(1,0,0), -90)
                 c = [(bb.XMin+bb.XMax)/2, (bb.YMin+bb.YMax)/2, (bb.ZMin+bb.ZMax)/2]
                 ring.translate(FreeCAD.Base.Vector(*c))
                 self.shapes[target_name] = t.cut(ring)

        elif otype == "fillet" or otype == "fillet_edges_by_query":
             t = self.shapes.get(target_name)
             if t:
                 radius = op["radius"]
                 selector = op.get("selector") or op.get("query")
                 edges = []
                 bb = t.BoundBox
                 try:
                     for e in t.Edges:
                         if selector == "all_outer_edges" or selector == "all": edges.append(e)
                         elif selector == "top_outer_edges" or selector == "top":
                             if e.BoundBox.ZMin > bb.ZMax - 0.1: edges.append(e)
                         elif selector == "bottom":
                             if e.BoundBox.ZMax < bb.ZMin + 0.1: edges.append(e)
                         elif selector == "vertical_edges" or selector == "vertical":
                             if hasattr(e.Curve, "Direction") and abs(e.Curve.Direction.z) > 0.9: edges.append(e)
                 except: pass
                 if edges:
                     try: self.shapes[target_name] = t.makeFillet(radius, edges)
                     except: 
                        try: self.shapes[target_name] = t.makeFillet(radius*0.8, edges)
                        except: pass

        elif otype == "chamfer" or otype == "chamfer_edges_by_query":
             t = self.shapes.get(target_name)
             if t:
                 dist = op["distance"]
                 selector = op.get("selector") or op.get("query")
                 edges = []
                 bb = t.BoundBox
                 try:
                     for e in t.Edges:
                         if selector == "all_outer_edges" or selector == "all": edges.append(e)
                         elif selector == "top_outer_edges" or selector == "top":
                             if e.BoundBox.ZMin > bb.ZMax - 0.1: edges.append(e)
                 except: pass
                 if edges:
                     try: self.shapes[target_name] = t.makeChamfer(dist, edges)
                     except: pass
                     
        elif otype == "shell":
             t = self.shapes.get(target_name)
             if t:
                 new_shape, success = apply_shell(t, op["thickness"], op.get("open_face", "none"))
                 self.shapes[target_name] = new_shape

        elif otype == "split_by_plane":
             t = self.shapes.get(target_name)
             if t:
                 pass 

        elif otype == "mirror":
             t = self.shapes.get(op.get("source", "body"))
             if t:
                 m = t.copy()
                 plane = op["plane"]
                 norm = FreeCAD.Base.Vector(1,0,0) # YZ plane
                 if plane == "XZ": norm = FreeCAD.Base.Vector(0,1,0)
                 if plane == "XY": norm = FreeCAD.Base.Vector(0,0,1)
                 m.mirror(FreeCAD.Base.Vector(0,0,0), norm)
                 mode = op.get("mode", "union")
                 if mode == "union":
                     self.shapes[target_name] = t.fuse(m)
                 elif mode == "separate":
                     out_name = op.get("output_name") or (name + "_mirror")
                     self.shapes[out_name] = m
                     
        elif otype == "pattern_linear" or otype == "pattern_circular":
             target = self.shapes.get(target_name)
             feat_idx = op.get("feature_op_index")
             if target and feat_idx is not None and feat_idx in self.op_results:
                 res = self.op_results[feat_idx]
                 tool_to_copy = res.get("tool") or res.get("shape")
                 if tool_to_copy:
                     new_tools = []
                     count = op["count"]
                     for i in range(1, count):
                         copy = tool_to_copy.copy()
                         if otype == "pattern_linear":
                             spacing = op["spacing"] * i
                             d = op["direction"]
                             vec = FreeCAD.Base.Vector(spacing if d=="X" else 0, spacing if d=="Y" else 0, spacing if d=="Z" else 0)
                             copy.translate(vec)
                         elif otype == "pattern_circular":
                             angle = 360.0 / count * i
                             ax_char = op.get("axis", "Z")
                             ax = FreeCAD.Base.Vector(0,0,1)
                             if ax_char=="X": ax = FreeCAD.Base.Vector(1,0,0)
                             elif ax_char=="Y": ax = FreeCAD.Base.Vector(0,1,0)
                             center = get_vector(op.get("center", [0,0,0]))
                             copy.rotate(center, ax, angle)
                         new_tools.append(copy)
                     if new_tools:
                         compound = new_tools[0]
                         for nt in new_tools[1:]: compound = compound.fuse(nt)
                         orig_type = res.get("type", "")
                         if "cut" in orig_type:
                             self.shapes[target_name] = target.cut(compound)
                         elif "union" in orig_type or "add" in orig_type or "create" in orig_type:
                             self.shapes[target_name] = target.fuse(compound)

        self.op_results[op_index] = {
            "type": otype,
            "shape": result_shape,
            "tool": tool_shape
        }

def build_model(args):
    start_time = time.time()
    with open(args.plan_json, 'r') as f:
        plan = json.load(f)
    ops = plan.get("operations", [])
    
    builder = Builder()
    feature_summary = {}
    export_steps = os.environ.get("PROMPT2CAD_EXPORT_STEPS") == "1"
    steps_meta = []
    
    for i, op in enumerate(ops):
        print(f"DEBUG: Running op {i}: {op.get('op')}", file=sys.stderr)
        try:
            builder.run_op(op, i)
            k = op.get("op")
            feature_summary[k] = feature_summary.get(k, 0) + 1
            if export_steps and i < 25:
                 body = builder.shapes.get("body") or (list(builder.shapes.values())[-1] if builder.shapes else None)
                 if body:
                     base_dir = os.path.dirname(args.out_stl)
                     fname = f"step_{i:02d}.stl"
                     step_path = os.path.join(base_dir, fname)
                     try:
                         try: body = body.removeSplitter()
                         except: pass
                         body.exportStl(step_path)
                         steps_meta.append({"step_index": i, "op": k, "stl": fname})
                     except: pass
        except Exception as e:
             print(f"Op {i} failed: {e}", file=sys.stderr)

    main_shape = builder.shapes.get("body")
    if not main_shape and builder.shapes:
        main_shape = list(builder.shapes.values())[-1]
        
    export_files = {}
    if main_shape:
        try:
             try: main_shape = main_shape.removeSplitter()
             except: pass
             main_shape.exportStl(args.out_stl)
             main_shape.exportStep(args.out_step)
        except Exception as e:
             print(f"Main export failed: {e}", file=sys.stderr)

    meta = {
        "feature_counts": feature_summary,
        "validation": builder.validation,
        "steps": steps_meta,
    }
    with open(args.out_meta, 'w') as f: json.dump(meta, f)
    with open(args.result_json, 'w') as f: json.dump({"ok": True}, f)
    print("PROMPT2CAD_DONE")

if __name__ == "__main__" or __name__ == "freecad_build":
    print("DEBUG: Entering main block", file=sys.stderr)
    try:
        args = parse_args()
        print(f"DEBUG: Args parsed. Plan: {args.plan_json}", file=sys.stderr)
        build_model(args)
        print("DEBUG: build_model returned", file=sys.stderr)
    except Exception as e:
        print(f"Build failed: {e}", file=sys.stderr)
        try: 
            rj = os.environ.get("PROMPT2CAD_RESULT_JSON")
            if rj:
                with open(rj, 'w') as f: json.dump({"ok": False, "error": str(e)}, f)
        except: pass
        sys.exit(1)
