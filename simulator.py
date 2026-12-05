"""A small instruction-level SIC/SIC-XE simulator for assembled object code."""

from opcodes import INSTRUCTIONS, REGISTER_CODES, SIC_INSTRUCTIONS


MEMORY_SIZE = 1 << 20
WORD_MASK = 0xFFFFFF
REGISTER_NAMES = {code: name for name, code in REGISTER_CODES.items()}


class SICSimulator:
    def __init__(self, result):
        self.result = result
        self.sic_xe = result.get("mode") == "SIC/XE"
        self.symbols = result["symbol_table"]
        self.memory = bytearray(MEMORY_SIZE)
        self.instructions = {}
        self.registers = {name: 0 for name in REGISTER_CODES}
        self.condition = 0
        self.halted = False
        self.halt_reason = "Ready"
        self.last_statement = None
        self._load_program()
        self.reset()

    def _load_program(self):
        for statement, object_code in self.result["object_codes"]:
            if statement.locctr is None:
                continue
            data = bytes.fromhex(object_code)
            end = statement.locctr + len(data)
            if statement.locctr < 0 or end > MEMORY_SIZE:
                raise ValueError("Program does not fit in simulator memory")
            self.memory[statement.locctr:end] = data
            if statement.opcode.lstrip("+") in INSTRUCTIONS:
                self.instructions[statement.locctr] = (statement, data)
        self.initial_memory = bytes(self.memory)

    def reset(self):
        self.memory = bytearray(self.initial_memory)
        self.registers = {name: 0 for name in REGISTER_CODES}
        self.condition = 0
        self.halted = False
        self.halt_reason = "Ready"
        self.last_statement = None
        start = next(
            (s.locctr for s in self.result["intermediate"] if s.opcode == "START" and s.locctr is not None),
            min(self.instructions, default=0),
        )
        entry = next(
            (self.symbols[s.operand.strip().upper()] for s in self.result["intermediate"]
             if s.opcode == "END" and s.operand and s.operand.strip().upper() in self.symbols),
            start,
        )
        self.registers["PC"] = entry

    @staticmethod
    def _signed(value, bits):
        sign = 1 << (bits - 1)
        return value - (1 << bits) if value & sign else value

    def _read_byte(self, address):
        if not 0 <= address < MEMORY_SIZE:
            raise ValueError(f"Memory read outside range at {address:05X}")
        return self.memory[address]

    def _read_word(self, address):
        if not 0 <= address <= MEMORY_SIZE - 3:
            raise ValueError(f"Word read outside range at {address:05X}")
        return int.from_bytes(self.memory[address:address + 3], "big")

    def _write_word(self, address, value):
        if not 0 <= address <= MEMORY_SIZE - 3:
            raise ValueError(f"Word write outside range at {address:05X}")
        self.memory[address:address + 3] = (value & WORD_MASK).to_bytes(3, "big")

    def read_memory_row(self, address, width=16):
        base = max(0, min(address & ~(width - 1), MEMORY_SIZE - width))
        return base, list(self.memory[base:base + width])

    def step(self):
        if self.halted:
            return None
        pc = self.registers["PC"]
        found = self.instructions.get(pc)
        if found is None:
            self.halted = True
            self.halt_reason = f"Execution stopped: no instruction at {pc:05X}"
            return None

        statement, data = found
        self.last_statement = statement
        name = statement.opcode.lstrip("+")
        if name not in SIC_INSTRUCTIONS and not self.sic_xe:
            self.halted = True
            self.halt_reason = f"{name} is not available in SIC mode"
            raise ValueError(self.halt_reason)

        try:
            if not self.sic_xe:
                self._execute_sic(name, data)
            else:
                self._execute_xe(name, data)
        except (IndexError, KeyError, ValueError, ZeroDivisionError) as error:
            self.halted = True
            self.halt_reason = f"Cannot execute {name}: {error}"
            raise ValueError(self.halt_reason) from error
        return statement

    def _compare(self, left, right):
        left = self._signed(left & WORD_MASK, 24)
        right = self._signed(right & WORD_MASK, 24)
        self.condition = (left > right) - (left < right)
        self.registers["SW"] = {-1: 0x00, 0: 0x40, 1: 0x80}[self.condition]

    def _execute_sic(self, name, data):
        if len(data) != 3:
            raise ValueError(f"Unexpected SIC instruction size for {name}")
        first, high, low = data
        next_pc = self.registers["PC"] + 3
        target = ((first & 0x80) << 8) | (high << 8) | low
        if first & 0x80:
            target = (target + self.registers["X"]) & 0x7FFF
        self.registers["PC"] = next_pc
        self._execute_memory_operation(name, target, False, next_pc)

    def _execute_xe(self, name, data):
        if name not in INSTRUCTIONS:
            raise ValueError(f"Unsupported instruction {name}")
        _opcode, fmt = INSTRUCTIONS[name]
        if fmt == 1:
            raise ValueError(f"Format 1 instruction {name} is not implemented")
        if fmt == 2:
            if len(data) != 2:
                raise ValueError(f"Unexpected format 2 instruction size for {name}")
            self._execute_format2(name, data[1] >> 4, data[1] & 0xF)
            self.registers["PC"] += 2
            return

        extended = bool(data[1] & 0x10)
        size = 4 if extended else 3
        if len(data) != size:
            raise ValueError(f"Unexpected format {size} instruction size for {name}")
        first, second = data[0], data[1]
        n, i = (first >> 1) & 1, first & 1
        x, b, p = (second >> 7) & 1, (second >> 6) & 1, (second >> 5) & 1
        next_pc = self.registers["PC"] + size
        if size == 4:
            field = ((second & 0x0F) << 16) | (data[2] << 8) | data[3]
            target = field
        else:
            field = ((second & 0x0F) << 8) | data[2]
            if p:
                target = next_pc + self._signed(field, 12)
            elif b:
                target = self.registers["B"] + field
            elif n == 0 and i == 1:
                target = self._signed(field, 12)
            else:
                target = field
        if x:
            target += self.registers["X"]
        immediate = n == 0 and i == 1
        indirect = n == 1 and i == 0
        if indirect:
            target = self._read_word(target)

        self.registers["PC"] = next_pc
        if name == "RSUB":
            self.registers["PC"] = self.registers["L"]
            return
        self._execute_memory_operation(name, target, immediate, next_pc)

    def _execute_memory_operation(self, name, target, immediate, next_pc):
        registers = self.registers
        if name == "J":
            registers["PC"] = target
        elif name == "JEQ" and self.condition == 0:
            registers["PC"] = target
        elif name == "JGT" and self.condition > 0:
            registers["PC"] = target
        elif name == "JLT" and self.condition < 0:
            registers["PC"] = target
        elif name == "JSUB":
            registers["L"], registers["PC"] = next_pc, target
        elif name == "RSUB":
            registers["PC"] = registers["L"]
        elif name in ("LDA", "LDX", "LDL", "LDB", "LDS", "LDT"):
            register = name[-1]
            registers[register] = (target if immediate else self._read_word(target)) & WORD_MASK
        elif name == "LDCH":
            value = target if immediate else self._read_byte(target)
            registers["A"] = (registers["A"] & 0xFFFF00) | (value & 0xFF)
        elif name in ("STA", "STX", "STL", "STB", "STS", "STT", "STSW"):
            if immediate:
                raise ValueError(f"{name} cannot use immediate addressing")
            register = "SW" if name == "STSW" else name[-1]
            self._write_word(target, registers[register])
        elif name == "STCH":
            if immediate:
                raise ValueError("STCH cannot use immediate addressing")
            self.memory[target] = registers["A"] & 0xFF
        elif name in ("ADD", "SUB", "MUL", "DIV", "AND", "OR", "COMP"):
            value = target if immediate else self._read_word(target)
            if name == "ADD":
                registers["A"] = (registers["A"] + value) & WORD_MASK
            elif name == "SUB":
                registers["A"] = (registers["A"] - value) & WORD_MASK
            elif name == "MUL":
                registers["A"] = (registers["A"] * value) & WORD_MASK
            elif name == "DIV":
                if value == 0:
                    raise ValueError("division by zero")
                dividend = self._signed(registers["A"], 24)
                divisor = self._signed(value & WORD_MASK, 24)
                if divisor == 0:
                    raise ValueError("division by zero")
                quotient = abs(dividend) // abs(divisor)
                registers["A"] = (quotient if (dividend < 0) == (divisor < 0) else -quotient) & WORD_MASK
            elif name == "AND":
                registers["A"] &= value
            elif name == "OR":
                registers["A"] |= value
            else:
                self._compare(registers["A"], value)
        elif name == "TIX":
            registers["X"] = (registers["X"] + 1) & WORD_MASK
            self._compare(registers["X"], target if immediate else self._read_word(target))
        else:
            raise ValueError(f"Instruction {name} is not implemented by the simulator")

    def _execute_format2(self, name, r1_code, r2_code):
        if name == "SVC":
            raise ValueError("SVC is not implemented by the simulator")
        if r1_code not in REGISTER_NAMES or r2_code not in REGISTER_NAMES:
            raise ValueError(f"Invalid register code in {name}")
        r1, r2 = REGISTER_NAMES[r1_code], REGISTER_NAMES[r2_code]
        registers = self.registers
        if name == "CLEAR":
            registers[r1] = 0
        elif name == "TIXR":
            registers["X"] = (registers["X"] + 1) & WORD_MASK
            self._compare(registers["X"], registers[r1])
        elif name == "COMPR":
            self._compare(registers[r1], registers[r2])
        elif name == "RMO":
            registers[r2] = registers[r1]
        elif name in ("ADDR", "SUBR", "MULR", "DIVR"):
            left, right = registers[r1], registers[r2]
            if name == "ADDR":
                value = right + left
            elif name == "SUBR":
                value = right - left
            elif name == "MULR":
                value = right * left
            else:
                dividend = self._signed(right, 24)
                divisor = self._signed(left, 24)
                if divisor == 0:
                    raise ValueError("division by zero")
                quotient = abs(dividend) // abs(divisor)
                value = quotient if (dividend < 0) == (divisor < 0) else -quotient
            registers[r2] = value & WORD_MASK
        elif name in ("SHIFTL", "SHIFTR"):
            count = r2_code + 1
            value = registers[r1]
            if name == "SHIFTL":
                registers[r1] = (value << count) & WORD_MASK
            else:
                registers[r1] = (self._signed(value, 24) >> count) & WORD_MASK
        else:
            raise ValueError(f"Instruction {name} is not implemented by the simulator")
