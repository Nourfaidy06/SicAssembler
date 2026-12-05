# SIC Studio

SIC Studio is a desktop application for writing and assembling programs for the SIC and SIC/XE educational computers. It shows how source lines map to memory addresses and machine code, making it useful for learning two-pass assembly.

## Features

- Assemble standard SIC or SIC/XE programs. SIC is selected by default; choose the target in the toolbar.
- View the symbol table, assembly listing, object code, object records, and a summary of both assembly passes.
- Step through assembled programs in the simulator and inspect registers, memory, and the execution trace.
- Export an assembly listing or object records from the **File** menu.
- Edit source with line numbers, syntax highlighting, and line-based diagnostics.

## Use the Windows application

1. Download the Windows x64 ZIP from the [SIC Studio releases](https://github.com/Nourfaidy06/SicAssembler/releases).
2. Extract the ZIP, keeping the `SIC Studio` folder contents together.
3. Run `SIC Studio.exe`.
4. Open an assembly file or write code in the editor, choose **SIC** or **SIC/XE**, then select **Assemble**.
5. Review the results in the tabs. Use **File > Export Listing...** or **File > Export Object Records...** to save output.

## Simulator

Assemble a program, open the **Simulator** tab, then use **Step**, **Run**, and **Reset** to control execution. The simulator shows the current register values, memory around the program counter, and a trace of executed source lines. It supports common SIC and SIC/XE integer instructions; floating-point and device I/O instructions are not simulated. Unsupported instructions stop execution with an explanatory message. Editing the source or changing the target mode requires assembling again before execution.

## Example program

The editor uses traditional SIC source layout: labels begin in the first column, and instructions without labels are indented.

```asm
COPY    START   1000
FIRST   LDA     VALUE
        ADD     VALUE
        STA     RESULT
VALUE   WORD    5
RESULT  RESW    1
        END     FIRST
```

Paste the example into the editor and assemble it in the default SIC mode. The listing shows each statement's location counter and generated object code. The symbol table shows the addresses assigned to `FIRST`, `VALUE`, and `RESULT`.

## SIC/XE mode

Choose **SIC/XE** in the toolbar to use SIC/XE instruction formats and addressing. This mode supports format 1 through 4 instructions, immediate (`#`) and indirect (`@`) operands, indexed addressing, PC-relative addressing, `BASE` and `NOBASE`, and modification records for relocatable format 4 instructions.

`WORD` values must be decimal integer constants. Symbol-valued `WORD` relocation is not currently supported.

## Run from source

If Python is installed, install the application dependency and start the GUI:

```powershell
python -m pip install -r requirements.txt
python main.py
```
