from cad.schema_v1 import Plan, Operation
import json

def get_capabilities_doc() -> str:
    """
    Returns a documentation string for the LLM describing available tools.
    """
    schema = Plan.schema()
    ops_schema = schema.get("definitions", {})
    
    doc = ["AVAILABLE CAD OPERATIONS:\n"]
    
    # Primitives
    doc.append("--- Primitives ---")
    doc.append("create_box(length, width, height)")
    doc.append("create_cylinder(radius, height, axis='Z', center=[0,0,0])")
    doc.append("create_sphere(radius, center=[0,0,0])")
    doc.append("create_rounded_box(..., radius)")
    doc.append("create_capsule(length, radius, axis='Z')")
    
    # Sketch & Extrude
    doc.append("\n--- Sketch & Extrude ---")
    doc.append("sketch_polygon_extrude(points=[[x,y],...], height, plane='XY', mode='new|union|cut')")
    doc.append("revolve_profile(profile_points=[[x,y],...], axis='Z', angle_deg=360, mode='...')")
    doc.append("extrude_circle(radius, height, axis='Z', mode='...')")
    
    # Booleans
    doc.append("\n--- Booleans ---")
    doc.append("boolean_union(target, tool)")
    doc.append("boolean_cut(target, tool)")
    doc.append("mirror(source='body', plane='XY|YZ|XZ', mode='union|separate')")
    doc.append("split_by_plane(target, plane, keep='both|positive|negative', output_names=['top','bottom'])")
    
    # Features
    doc.append("\n--- Features (Cuts) ---")
    doc.append("cut_hole_4_corners(diameter, corner_offset)")
    doc.append("cut_cylinder_hole(diameter, length, axis='Z', center=[x,y,z])")
    doc.append("cut_slot(length, width, depth, axis='Z', center=[x,y,z])")
    doc.append("cut_grooves_circular(z_positions=[], groove_width, groove_depth)")
    doc.append("cut_circular_recess(outer_diameter, depth, inner_diameter=None)")
    doc.append("add_cylinder_boss(diameter, height, axis='Z', center=[x,y,z])") # Extrusion/Boss shortcut
    
    # Modifications
    doc.append("\n--- Modifications ---")
    doc.append("fillet(radius, selector='all_outer_edges|top_outer_edges|vertical_edges')")
    doc.append("chamfer(distance, selector='...')")
    doc.append("fillet_edges_by_query(radius, query='top|bottom|vertical|all|by_axis:X')")
    doc.append("shell(thickness, open_face='top|bottom|none')")
    doc.append("draft_angle(angle_deg, faces_query='top|bottom|side')")
    
    # Patterns
    doc.append("\n--- Patterns ---")
    doc.append("pattern_linear(target='body', feature_op_index=int, count, spacing, direction='X')")
    doc.append("pattern_circular(target='body', feature_op_index=int, count, axis='Z', center, radius=0)")
    
    doc.append("\nNOTE: The LLM must output a JSON list of these operations matching schema_v1.")
    return "\n".join(doc)

def get_schema_json():
    return Plan.schema_json()
