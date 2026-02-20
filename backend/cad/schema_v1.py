from pydantic import BaseModel, Field
from typing import List, Literal, Optional, Union, Tuple, Any

class BaseOp(BaseModel):
    name: Optional[str] = None # Name of the resulting shape
    target: Optional[str] = "body" # Default target for boolean/modify

# --- Primitives ---
class CreateBox(BaseOp):
    op: Literal["create_box"]
    length: float = Field(..., gt=0)
    width: float = Field(..., gt=0)
    height: float = Field(..., gt=0)

class CreateCylinder(BaseOp):
    op: Literal["create_cylinder"]
    radius: float = Field(..., gt=0)
    height: float = Field(..., gt=0)
    axis: Literal["X", "Y", "Z"] = "Z"
    center: Tuple[float, float, float] = (0, 0, 0)

class CreateSphere(BaseOp):
    op: Literal["create_sphere"]
    radius: float = Field(..., gt=0)
    center: Tuple[float, float, float] = (0, 0, 0)
    
class CreateRoundedBox(BaseOp):
    op: Literal["create_rounded_box"]
    length: float = Field(..., gt=0)
    width: float = Field(..., gt=0)
    height: float = Field(..., gt=0)
    radius: float = Field(..., gt=0)

class CreateCapsule(BaseOp):
    op: Literal["create_capsule"]
    length: float = Field(..., gt=0)
    radius: float = Field(..., gt=0)
    axis: Literal["X", "Y", "Z"] = "Z"
    center: Tuple[float, float, float] = (0, 0, 0)

# --- New Primitives / Extrusions ---
class SketchPolygonExtrude(BaseOp):
    op: Literal["sketch_polygon_extrude"]
    plane: Literal["XY", "YZ", "XZ"] = "XY"
    points: List[Tuple[float, float]] # 2D points
    height: float = Field(..., gt=0)
    center: Optional[Tuple[float, float, float]] = None
    mode: Literal["new", "union", "cut"] = "new"

class RevolveProfile(BaseOp):
    op: Literal["revolve_profile"]
    plane: Literal["XY", "YZ", "XZ"] = "XY"
    profile_points: List[Tuple[float, float]]
    axis: Literal["X", "Y", "Z"] = "Z"
    angle_deg: float = 360.0
    mode: Literal["new", "union", "cut"] = "new"
    
class ExtrudeCircle(BaseOp):
    op: Literal["extrude_circle"]
    axis: Literal["X", "Y", "Z"] = "Z"
    center: Tuple[float, float, float] = (0,0,0)
    radius: float = Field(..., gt=0)
    height: float = Field(..., gt=0)
    mode: Literal["new", "union", "cut"] = "new"

# --- Booleans ---
class BooleanUnion(BaseOp):
    op: Literal["boolean_union"]
    tool: str

class BooleanCut(BaseOp):
    op: Literal["boolean_cut"]
    tool: str

class Mirror(BaseOp):
    op: Literal["mirror"]
    source: str = "body"
    plane: Literal["XY", "YZ", "XZ"]
    mode: Literal["union", "separate"] = "union"
    output_name: Optional[str] = None

class SplitByPlane(BaseOp):
    op: Literal["split_by_plane"]
    plane: Literal["XY", "YZ", "XZ"]
    keep: Literal["both", "positive", "negative"] = "both"
    output_names: List[str] = ["top", "bottom"]

# --- Features / Cuts ---
class CutHole4Corners(BaseOp):
    op: Literal["cut_hole_4_corners"]
    diameter: float
    corner_offset: float

class CutCylinderHole(BaseOp):
    op: Literal["cut_cylinder_hole"]
    axis: Literal["X", "Y", "Z"]
    center: Tuple[float, float, float]
    diameter: float
    length: float

class CutGroovesCircular(BaseOp):
    op: Literal["cut_grooves_circular"]
    axis: Literal["Z"] = "Z"
    z_positions: List[float]
    groove_width: float
    groove_depth: float

class CutSlot(BaseOp):
    op: Literal["cut_slot"]
    axis: Literal["X", "Y", "Z"]
    center: Tuple[float, float, float]
    length: float
    width: float
    depth: float
    fillet_radius: Optional[float] = None

class CutTextEmboss(BaseOp):
    op: Literal["cut_text_emboss"]
    plane: Literal["XY", "YZ", "XZ"]
    text: str
    font_size: float
    depth: float
    mode: Literal["engrave", "emboss"] = "engrave"
    center: Tuple[float, float, float]

class CutEquatorGroove(BaseOp):
    op: Literal["cut_equator_groove"]
    groove_width: float
    groove_depth: float
    axis: Literal["X", "Y", "Z"] = "Z"

class AddCylinderBoss(BaseOp):
    op: Literal["add_cylinder_boss"]
    name: str = "boss"
    axis: Literal["X", "Y", "Z"] = "Y"
    center: List[float]
    diameter: float
    height: float
    
class CutCircularRecess(BaseOp):
    op: Literal["cut_circular_recess"]
    axis: Literal["X", "Y", "Z"] = "Y"
    center: List[float]
    outer_diameter: float
    inner_diameter: Optional[float] = None
    depth: float

class CutDebugWindow(BaseOp):
    op: Literal["cut_debug_window"]
    axis: Literal["X", "Y", "Z"] = "Y"
    
# --- Modifications ---
class Fillet(BaseOp):
    op: Literal["fillet"]
    radius: float
    selector: Literal["all_outer_edges", "top_outer_edges", "vertical_edges"]

class Chamfer(BaseOp):
    op: Literal["chamfer"]
    distance: float
    selector: Literal["all_outer_edges", "top_outer_edges", "vertical_edges"]

class FilletEdgesByQuery(BaseOp):
    op: Literal["fillet_edges_by_query"]
    radius: float
    query: Literal["top", "bottom", "vertical", "all", "by_axis:X", "by_axis:Y", "by_axis:Z"]

class ChamferEdgesByQuery(BaseOp):
    op: Literal["chamfer_edges_by_query"]
    distance: float
    query: Literal["top", "bottom", "vertical", "all", "by_axis:X", "by_axis:Y", "by_axis:Z"]

class Shell(BaseOp):
    op: Literal["shell"]
    thickness: float
    open_face: Literal["top", "bottom", "none"] = "none"

class DraftAngle(BaseOp):
    op: Literal["draft_angle"]
    faces_query: Literal["top", "bottom", "side"]
    angle_deg: float

# --- Patterns ---
class PatternLinear(BaseOp):
    op: Literal["pattern_linear"]
    target: str = "body"
    feature_op_index: int
    count: int
    spacing: float
    direction: Literal["X", "Y", "Z"]

class PatternCircular(BaseOp):
    op: Literal["pattern_circular"]
    target: str = "body"
    feature_op_index: int
    count: int
    axis: Literal["X", "Y", "Z"]
    center: Tuple[float, float, float]
    radius: Optional[float] = 0.0

Operation = Union[
    CreateBox, CreateCylinder, CreateSphere, CreateRoundedBox, CreateCapsule,
    SketchPolygonExtrude, RevolveProfile, ExtrudeCircle,
    BooleanUnion, BooleanCut, Mirror, SplitByPlane,
    CutHole4Corners, CutCylinderHole, CutGroovesCircular, CutSlot, CutTextEmboss,
    CutEquatorGroove, AddCylinderBoss, CutCircularRecess, CutDebugWindow,
    Fillet, Chamfer, FilletEdgesByQuery, ChamferEdgesByQuery, Shell, DraftAngle,
    PatternLinear, PatternCircular
]

class Plan(BaseModel):
    schema_version: str = "v1"
    units: str = "mm"
    model_name: str
    operations: List[Operation]
