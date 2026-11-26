from parser import parse_source
from pass1 import pass1
from pass2 import pass2
from records import generate_hte

def assemble(source_code, sic_xe=True):

    # Parse the source code
    try:
        statements = parse_source(source_code)
    except ValueError as error:
        return {"errors": [str(error)]}

    # Run Pass 1
    (
        intermediate,
        symbol_table,
        program_length,
        errors,
        program_name,
        start_address,
        execution_address
    ) = pass1(statements, sic_xe)

    # Stop if Pass 1 found errors
    if errors:
        return {
            "errors": errors
        }

    # Run Pass 2
    object_codes, modification_records, pass2_errors = pass2(intermediate, symbol_table, sic_xe)

    errors.extend(pass2_errors)

    if errors:
        return {
            "errors": errors
        }

    # Generate HTE records
    hte_records = generate_hte(
        program_name,
        start_address,
        program_length,
        object_codes,
        execution_address,
        modification_records
    )

    return {
        "intermediate": intermediate,
        "symbol_table": symbol_table,
        "program_length": program_length,
        "object_codes": object_codes,
        "modification_records": modification_records,
        "mode": "SIC/XE" if sic_xe else "SIC",
        "hte_records": hte_records,
        "errors": errors
    }
