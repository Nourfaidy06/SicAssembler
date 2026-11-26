import re

from opcodes import INSTRUCTIONS, SIC_INSTRUCTIONS


def get_statement_size(statement, sic_xe=True):
    opcode = statement.opcode
    operand = statement.operand
    extended = opcode.startswith("+")
    name = opcode[1:] if extended else opcode

    if name in INSTRUCTIONS:
        _, fmt = INSTRUCTIONS[name]
        if not sic_xe and extended:
            raise ValueError("Format 4 requires SIC/XE mode")
        if not sic_xe and name not in SIC_INSTRUCTIONS:
            raise ValueError(f"{name} is not available in standard SIC")
        if extended and fmt != 3:
            raise ValueError(f"{name} cannot use format 4")
        return 4 if extended else fmt
    if opcode == "WORD":
        return 3
    if opcode in ("RESW", "RESB"):
        try:
            count = int(operand, 10)
        except (TypeError, ValueError) as error:
            raise ValueError(f"{opcode} count must be a non-negative decimal integer") from error
        if count < 0:
            raise ValueError(f"{opcode} count cannot be negative")
        return count * 3 if opcode == "RESW" else count
    if opcode == "BYTE":
        if operand.startswith("C'") and operand.endswith("'"):
            if "'" in operand[2:-1]:
                raise ValueError("Invalid BYTE character constant")
            return len(operand[2:-1])
        if operand.startswith("X'") and operand.endswith("'"):
            value = operand[2:-1]
            if not value or len(value) % 2 or not re.fullmatch(r"[0-9A-Fa-f]+", value):
                raise ValueError("Hex BYTE must contain an even, non-zero number of hex digits")
            return len(value) // 2
        raise ValueError("Invalid BYTE constant")
    if opcode in ("START", "END", "BASE", "NOBASE"):
        if not sic_xe and opcode in ("BASE", "NOBASE"):
            raise ValueError(f"{opcode} requires SIC/XE mode")
        return 0
    raise ValueError(f"Unsupported opcode: {opcode}")


def pass1(statements, sic_xe=True):
    locctr = start_address = execution_address = 0
    symbol_table, intermediate, errors, end_statements = {}, [], [], []
    program_name = ""

    if statements and statements[0].opcode == "START":
        try:
            if not statements[0].operand:
                raise ValueError
            start_address = int(statements[0].operand, 16)
            maximum_address = 0xFFFFF if sic_xe else 0x7FFF
            if not 0 <= start_address <= maximum_address:
                raise ValueError
            locctr = execution_address = start_address
            program_name = statements[0].label or ""
            if len(program_name) > 6:
                errors.append(f"Line {statements[0].line_number}: Program name must be at most 6 characters")
        except (ValueError, TypeError):
            address_range = "00000-FFFFF" if sic_xe else "0000-7FFF"
            errors.append(f"Line {statements[0].line_number}: Invalid START address (expected {address_range} hex)")
    elif any(statement.opcode == "START" for statement in statements):
        start = next(statement for statement in statements if statement.opcode == "START")
        errors.append(f"Line {start.line_number}: START must be the first statement")

    end_indexes = [index for index, statement in enumerate(statements) if statement.opcode == "END"]
    if len(end_indexes) > 1:
        errors.append("Program may contain only one END directive")
    if end_indexes and end_indexes[0] != len(statements) - 1:
        after_end = statements[end_indexes[0] + 1]
        errors.append(f"Line {after_end.line_number}: Statement appears after END directive")

    for statement in statements:
        statement.locctr = locctr
        if statement.label:
            if not re.fullmatch(r"[A-Z][A-Z0-9]{0,5}", statement.label):
                errors.append(f"Line {statement.line_number}: Invalid SIC/XE label {statement.label} (use 1-6 letters/digits, starting with a letter)")
            if statement.label in symbol_table:
                errors.append(f"Line {statement.line_number}: Duplicate label {statement.label}")
            else:
                symbol_table[statement.label] = locctr
        if statement.opcode == "END":
            end_statements.append(statement)
        try:
            locctr += get_statement_size(statement, sic_xe)
        except (ValueError, TypeError, AttributeError) as error:
            errors.append(f"Line {statement.line_number}: {error}")
        intermediate.append(statement)

    for statement in end_statements:
        if statement.operand:
            symbol = statement.operand.strip().upper()
            if symbol in symbol_table:
                execution_address = symbol_table[symbol]
            else:
                errors.append(f"Line {statement.line_number}: Undefined execution symbol {symbol}")

    memory_limit = 0x100000 if sic_xe else 0x8000
    if locctr > memory_limit:
        memory_range = "00000-FFFFF" if sic_xe else "0000-7FFF"
        errors.append(f"Program exceeds {'SIC/XE' if sic_xe else 'SIC'} memory address space ({memory_range})")
    return (intermediate, symbol_table, locctr - start_address, errors,
            program_name, start_address, execution_address)
