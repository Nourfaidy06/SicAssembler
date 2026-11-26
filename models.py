
from dataclasses import dataclass
from typing import Optional




@dataclass
class Statement:
    line_number: int
    label: Optional[str]
    opcode: str
    operand: Optional[str]
    original_line: str
    locctr: Optional[int] = None