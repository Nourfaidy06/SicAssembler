import re

from opcodes import INSTRUCTIONS, REGISTER_CODES


def _numeric(operand):
    try:
        return int(operand, 10)
    except (TypeError, ValueError):
        return None


def generate_instruction_code(statement, symbol_table, base_address=None, sic_xe=True):
    name = statement.opcode.lstrip("+")
    opcode, fmt = INSTRUCTIONS[name]
    extended = statement.opcode.startswith("+")
    operand = (statement.operand or "").strip()

    if name == "RSUB" and operand:
        raise ValueError("RSUB does not take an operand")

    if fmt == 1:
        if operand:
            raise ValueError(f"{name} takes no operand")
        return f"{opcode:02X}", False

    if fmt == 2:
        if not operand:
            raise ValueError(f"Missing operand for {name}")
        parts = [part.strip().upper() for part in operand.split(",")]
        if len(parts) == 1 and name == "SVC":
            if not parts[0].isdigit() or not 0 <= int(parts[0]) <= 15:
                raise ValueError("SVC code must be between 0 and 15")
            r1, r2 = int(parts[0]), 0
        else:
            if any(part not in REGISTER_CODES for part in parts[:1]):
                raise ValueError(f"Invalid register operand: {operand}")
            r1 = REGISTER_CODES[parts[0]]
            if name in ("SHIFTL", "SHIFTR"):
                if len(parts) != 2 or not parts[1].isdigit() or not 1 <= int(parts[1]) <= 16:
                    raise ValueError(f"{name} expects register,count (1-16)")
                r2 = int(parts[1]) - 1
            elif len(parts) == 2 and parts[1] in REGISTER_CODES:
                r2 = REGISTER_CODES[parts[1]]
            elif len(parts) == 1 and name in ("CLEAR", "TIXR"):
                r2 = 0
            else:
                raise ValueError(f"Invalid operands for {name}")
        return f"{opcode:02X}{r1:X}{r2:X}", False

    if name == "RSUB" and not operand:
        if not sic_xe:
            return f"{opcode:02X}0000", False
        return "4F0000" if not extended else "4F100000", False
    if not operand:
        raise ValueError(f"Missing operand for {name}")

    if not sic_xe:
        if operand.startswith(("#", "@")):
            raise ValueError("Immediate and indirect addressing require SIC/XE mode")
        indexed = operand.upper().endswith(",X")
        symbol = operand[:-2].strip() if indexed else operand
        symbol = symbol.upper()
        if symbol not in symbol_table:
            raise ValueError(f"Undefined symbol: {symbol}")
        address = symbol_table[symbol]
        if not 0 <= address <= 0x7FFF:
            raise ValueError("SIC address must fit in 15 bits")
        if indexed:
            address |= 0x8000
        return f"{opcode:02X}{address:04X}", False

    operand = operand.upper()
    indexed = operand.endswith(",X")
    if indexed:
        operand = operand[:-2].strip()
    mode = "simple"
    if operand.startswith("#"):
        mode, operand = "immediate", operand[1:].strip()
    elif operand.startswith("@"):
        mode, operand = "indirect", operand[1:].strip()
    if not operand or ("," in operand):
        raise ValueError(f"Invalid operand for {name}")
    if indexed and mode != "simple":
        raise ValueError("Indexed addressing can only be used with simple addressing")

    numeric = _numeric(operand) if mode == "immediate" else None
    relocatable = operand in symbol_table and numeric is None
    if relocatable:
        target = symbol_table[operand]
    elif numeric is not None:
        target = numeric
    elif operand in symbol_table:
        target = symbol_table[operand]
        relocatable = True
    else:
        raise ValueError(f"Undefined symbol: {operand}")

    n, i = (1, 1) if mode == "simple" else ((0, 1) if mode == "immediate" else (1, 0))
    x = 1 if indexed else 0
    if extended:
        if not 0 <= target <= 0xFFFFF:
            raise ValueError("Format 4 address must fit in 20 bits")
        code = ((opcode & 0xFC) | (n << 1) | i) << 24
        code |= (x << 23) | (1 << 20) | target
        return f"{code:08X}", relocatable

    if numeric is not None:
        if not -2048 <= target <= 4095:
            raise ValueError("Format 3 immediate constant must fit in 12 bits")
        b = p = 0
        disp = target & 0xFFF
    else:
        disp = target - (statement.locctr + 3)
        b, p = 0, 1
        if not -2048 <= disp <= 2047:
            if base_address is not None and 0 <= target - base_address <= 4095:
                b, p, disp = 1, 0, target - base_address
            elif 0 <= target <= 0xFFF:
                b, p, disp = 0, 0, target
            else:
                raise ValueError(f"Target {operand} is out of format 3 range; use format 4 or BASE")
    first = (opcode & 0xFC) | (n << 1) | i
    flags = (x << 3) | (b << 2) | (p << 1)
    return f"{first:02X}{flags:X}{disp & 0xFFF:03X}", False


def generate_data_code(statement):
    opcode, operand = statement.opcode, statement.operand
    if opcode == "WORD":
        try:
            value = int(operand, 10)
        except (TypeError, ValueError) as error:
            raise ValueError("WORD expects a decimal integer constant; symbol relocation is not supported") from error
        if not -8388608 <= value <= 16777215:
            raise ValueError("WORD value out of range")
        return f"{value & 0xFFFFFF:06X}"
    if opcode == "BYTE":
        if operand.startswith("C'") and operand.endswith("'"):
            try:
                return operand[2:-1].encode("ascii").hex().upper()
            except UnicodeEncodeError as error:
                raise ValueError("BYTE character constant must contain ASCII characters") from error
        if operand.startswith("X'") and operand.endswith("'"):
            value = operand[2:-1]
            if not value or len(value) % 2 or not re.fullmatch(r"[0-9A-Fa-f]+", value):
                raise ValueError("Hex BYTE must contain an even, non-zero number of digits")
            return value.upper()
    raise ValueError(f"Unsupported data directive: {opcode}")


def pass2(statements, symbol_table, sic_xe=True):
    object_codes, modifications, errors = [], [], []
    base_address = None
    for statement in statements:
        opcode = statement.opcode
        try:
            if opcode == "BASE":
                if not sic_xe:
                    raise ValueError("BASE requires SIC/XE mode")
                symbol = (statement.operand or "").strip().upper()
                if symbol not in symbol_table:
                    raise ValueError(f"Undefined BASE symbol: {symbol}")
                base_address = symbol_table[symbol]
                continue
            if opcode == "NOBASE":
                if not sic_xe:
                    raise ValueError("NOBASE requires SIC/XE mode")
                if statement.operand:
                    raise ValueError("NOBASE does not take an operand")
                base_address = None
                continue
            if opcode.startswith("+") or opcode in INSTRUCTIONS:
                code, relocatable = generate_instruction_code(statement, symbol_table, base_address, sic_xe)
                if statement.opcode.startswith("+") and relocatable:
                    modifications.append(f"M{statement.locctr + 1:06X}05+01")
            elif opcode in ("WORD", "BYTE"):
                code = generate_data_code(statement)
            else:
                continue
            object_codes.append((statement, code))
        except (ValueError, TypeError, KeyError) as error:
            errors.append(f"Line {statement.line_number}: {error}")
    return object_codes, modifications, errors
