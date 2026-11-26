
from models import Statement


def remove_inline_comment(line):

    inside_quotes = False

    for i, char in enumerate(line):

        if char == "'":
            inside_quotes = not inside_quotes

        # A period preceded by whitespace starts a comment
        elif char == "." and not inside_quotes:

            if i > 0 and line[i - 1].isspace():
                return line[:i].rstrip()

    return line

def parse_source(source_code):

    statements = []

    # Process the source one line at a time
    lines = source_code.splitlines()

    for line_number, line in enumerate(lines, start=1):

        # Ignore empty lines
        if not line.strip():
            continue

        # Ignore full-line comments
        if line.lstrip().startswith("."):
            continue

        # Remove inline comments
        line = remove_inline_comment(line)

        if not line.strip():
            continue

        # Determine whether the line has a label
        has_label = not line[0].isspace()

        # Separate the line into its components
        parts = line.split(maxsplit=2)

        if has_label:

            if len(parts) < 2:
                raise ValueError(
                    f"Line {line_number}: Label without an opcode"
                )

            label = parts[0].upper()
            opcode = parts[1].upper()

            if len(parts) == 3:
                operand = parts[2]
            else:
                operand = None

        else:

            label = None
            opcode = parts[0].upper()

            if len(parts) >= 2:
                # Preserve the original operand text
                operand = line.strip().split(maxsplit=1)[1]
            else:
                operand = None

        # Create a Statement object
        statement = Statement(
            line_number=line_number,
            label=label,
            opcode=opcode,
            operand=operand,
            original_line=line
        )

        statements.append(statement)

    return statements
