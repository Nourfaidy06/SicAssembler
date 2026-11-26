def generate_hte(program_name, start_address, program_length, object_codes,
                 execution_address, modification_records=None):

    records = []

    # HEADER RECORD
    header = (
        f"H{program_name:<6}"
        f"{start_address:06X}"
        f"{program_length:06X}"
    )

    records.append(header)

    # TEXT RECORDS
    text_start = None
    text_data = ""
    text_length = 0

    for statement, code in object_codes:

        address = statement.locctr
        code_length = len(code) // 2

        # Start a new record if:
        # 1. There is a gap in memory
        # 2. Adding this code exceeds 30 bytes
        if (
            text_start is None
            or address != text_start + text_length
            or text_length + code_length > 30
        ):

            if text_data:
                records.append(
                    f"T{text_start:06X}{text_length:02X}{text_data}"
                )

            text_start = address
            text_data = ""
            text_length = 0

        text_data += code
        text_length += code_length

    # Add the final text record
    if text_data:
        records.append(
            f"T{text_start:06X}{text_length:02X}{text_data}"
        )

    records.extend(modification_records or [])

    # END RECORD
    end_record = f"E{execution_address:06X}"
    records.append(end_record)

    return records
