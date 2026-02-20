from typing import List, Optional, Any, Union, Literal
from pydantic import BaseModel
from .schema_v1 import Operation

class PatchOpUpdate(BaseModel):
    index: int
    field: str
    value: Any

class PatchOpReplace(BaseModel):
    index: int
    op: Operation

class PlanPatch(BaseModel):
    append_ops: Optional[List[Operation]] = None
    delete_op_indices: Optional[List[int]] = None
    replace_ops: Optional[List[PatchOpReplace]] = None
    update_ops: Optional[List[PatchOpUpdate]] = None
    
    reasoning: Optional[str] = None
