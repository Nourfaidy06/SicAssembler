
import re
from html import escape

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPlainTextEdit, QTabWidget, QTableWidget,
    QTableWidgetItem, QSplitter, QPushButton,
    QFileDialog, QMessageBox, QDockWidget, QLabel, QComboBox, QTextEdit,
    QFrame, QHeaderView, QSizePolicy, QTextBrowser, QScrollArea
)

from PySide6.QtCore import Qt, QRect, QSize, QTimer
from PySide6.QtGui import (
    QFont, QAction, QColor, QPainter, QTextFormat,
    QSyntaxHighlighter, QTextCharFormat
)
from PySide6.QtCore import QRegularExpression
from opcodes import INSTRUCTIONS

from assembler import assemble
from simulator import SICSimulator


class LineNumberArea(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.line_number_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_line_numbers(event)


class AssemblyEditor(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.line_area = LineNumberArea(self)
        self.error_lines = set()
        self.blockCountChanged.connect(self.update_line_number_width)
        self.updateRequest.connect(self.update_line_number_area)
        self.cursorPositionChanged.connect(self.highlight_current_line)
        self.textChanged.connect(self.clear_error_highlights)
        self.update_line_number_width()
        self.highlight_current_line()
        self.highlighter = AssemblyHighlighter(self.document())

    def line_number_width(self):
        digits = max(2, len(str(max(1, self.blockCount()))))
        return 14 + self.fontMetrics().horizontalAdvance("9") * digits

    def update_line_number_width(self, _count=None):
        self.setViewportMargins(self.line_number_width(), 0, 0, 0)

    def update_line_number_area(self, rect, dy):
        if dy:
            self.line_area.scroll(0, dy)
        else:
            self.line_area.update(0, rect.y(), self.line_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self.update_line_number_width()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        rect = self.contentsRect()
        self.line_area.setGeometry(QRect(rect.left(), rect.top(), self.line_number_width(), rect.height()))

    def paint_line_numbers(self, event):
        painter = QPainter(self.line_area)
        painter.fillRect(event.rect(), QColor("#111827"))
        block = self.firstVisibleBlock()
        number = block.blockNumber()
        top = int(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + int(self.blockBoundingRect(block).height())
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                line_number = number + 1
                if line_number in self.error_lines:
                    color = QColor("#fb7185")
                else:
                    color = QColor("#38bdf8") if block == self.textCursor().block() else QColor("#70819a")
                painter.setPen(color)
                painter.drawText(0, top, self.line_area.width() - 7,
                                 self.fontMetrics().height(), Qt.AlignmentFlag.AlignRight, str(number + 1))
            block = block.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(block).height())
            number += 1

    def set_error_lines(self, line_numbers):
        self.error_lines = set(line_numbers)
        self.line_area.update()
        self.highlight_current_line()

    def clear_error_highlights(self):
        if self.error_lines:
            self.error_lines.clear()
            self.line_area.update()
            self.highlight_current_line()

    def highlight_current_line(self):
        selections = []
        if not self.isReadOnly():
            current = QTextEdit.ExtraSelection()
            current.format.setBackground(QColor("#142b3a"))
            current.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            current.cursor = self.textCursor()
            current.cursor.clearSelection()
            selections.append(current)
        for line_number in sorted(self.error_lines):
            block = self.document().findBlockByNumber(line_number - 1)
            if not block.isValid():
                continue
            error = QTextEdit.ExtraSelection()
            error.format.setBackground(QColor("#4a202b"))
            error.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            error.cursor = self.textCursor()
            error.cursor.setPosition(block.position())
            error.cursor.clearSelection()
            selections.append(error)
        self.setExtraSelections(selections)


class AssemblyHighlighter(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self.rules = []
        for words, color, bold in (
            ("\\b(?:" + "|".join(sorted(INSTRUCTIONS)) + r")\\b", "#7dd3fc", True),
            (r"\b(?:START|END|BYTE|WORD|RESB|RESW|BASE|NOBASE)\b", "#c4b5fd", True),
            (r"\b[0-9A-Fa-f]+\b", "#fbbf24", False),
        ):
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(color))
            fmt.setFontWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
            self.rules.append((QRegularExpression(words, QRegularExpression.PatternOption.CaseInsensitiveOption), fmt))
        self.comment_format = QTextCharFormat()
        self.comment_format.setForeground(QColor("#64748b"))
        self.string_format = QTextCharFormat()
        self.string_format.setForeground(QColor("#a6e3a1"))

    def highlightBlock(self, text):
        for expression, fmt in self.rules:
            match = expression.globalMatch(text)
            while match.hasNext():
                item = match.next()
                self.setFormat(item.capturedStart(), item.capturedLength(), fmt)
        comment_at = text.find(".")
        if comment_at >= 0 and (comment_at == 0 or text[comment_at - 1].isspace()):
            self.setFormat(comment_at, len(text) - comment_at, self.comment_format)
        matches = QRegularExpression(
            r"[CX]'[^']*'", QRegularExpression.PatternOption.CaseInsensitiveOption
        ).globalMatch(text)
        while matches.hasNext():
            match = matches.next()
            self.setFormat(match.capturedStart(), match.capturedLength(), self.string_format)


class SICAssemblerWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.current_file = None
        self.last_result = None

        self.setWindowTitle("SIC Studio · SIC / SIC-XE Assembler")
        self.setMinimumSize(960, 640)
        self.resize(1360, 820)

        self.create_interface()
        self.create_menu()
        self.create_toolbar()
        self.apply_style()

    def create_interface(self):

        # Main container
        central = QWidget()
        self.setCentralWidget(central)

        layout = QVBoxLayout(central)
        layout.setContentsMargins(18, 16, 18, 8)
        layout.setSpacing(12)

        heading = QHBoxLayout()
        title_group = QVBoxLayout()
        title_group.setSpacing(2)
        title = QLabel("Assembly workspace")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Write, assemble, and inspect SIC programs")
        subtitle.setObjectName("pageSubtitle")
        title_group.addWidget(title)
        title_group.addWidget(subtitle)
        self.workspace_badge = QLabel("READY")
        self.workspace_badge.setObjectName("statusBadge")
        self.workspace_badge.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.workspace_badge.setSizePolicy(
            QSizePolicy.Policy.Fixed,
            QSizePolicy.Policy.Fixed,
        )
        title_group.addWidget(self.workspace_badge, 0, Qt.AlignmentFlag.AlignLeft)
        heading.addLayout(title_group)
        heading.addStretch()
        layout.addLayout(heading)

        # Main horizontal splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Source code editor
        editor_panel = QFrame()
        editor_panel.setObjectName("panel")
        editor_layout = QVBoxLayout(editor_panel)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        editor_layout.setSpacing(0)
        editor_header = QLabel("SOURCE")
        editor_header.setObjectName("panelHeading")
        editor_header.setContentsMargins(16, 12, 16, 12)
        editor_layout.addWidget(editor_header)

        self.editor = AssemblyEditor()
        self.editor.setObjectName("sourceEditor")
        self.editor.setPlaceholderText(
            "Write your SIC assembly code here..."
        )

        font = QFont("Consolas", 12)
        self.editor.setFont(font)

        editor_layout.addWidget(self.editor)
        splitter.addWidget(editor_panel)

        # Results tabs
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)

        self.symtab = self.create_table(
            ["Symbol", "Address"]
        )

        self.listing = self.create_table(
            ["LOCCTR", "Label", "Opcode", "Operand", "Object Code"]
        )

        self.reference_summary = QLabel("Choose a symbol from SYMTAB to trace its definition and uses. Select a row to jump to source.")
        self.reference_summary.setObjectName("referenceSummary")
        self.references = self.create_table(["Line", "Kind", "LOCCTR", "Source"])
        self.references.setObjectName("referencesTable")
        self.references.setColumnWidth(0, 64)
        self.references.setColumnWidth(1, 112)
        self.references.setColumnWidth(2, 92)
        self.references.cellClicked.connect(self._jump_from_reference)
        self.reference_page = QWidget()
        reference_layout = QVBoxLayout(self.reference_page)
        reference_layout.setContentsMargins(12, 12, 12, 12)
        reference_layout.setSpacing(10)
        reference_layout.addWidget(self.reference_summary)
        reference_layout.addWidget(self.references)
        self.symtab.cellClicked.connect(self._show_symbol_references)

        self.object_code = QPlainTextEdit()
        self.object_code.setReadOnly(True)
        self._listing_row_by_line = {}

        self.hte = QPlainTextEdit()
        self.hte.setReadOnly(True)
        self.pass_details = QTextBrowser()
        self.pass_details.setObjectName("passDetails")
        self.pass_details.setOpenLinks(False)
        self.pass_details.setOpenExternalLinks(False)

        self.simulator_registers = self.create_table(["Register", "Value"])
        for register in ("A", "X", "L", "PC", "B", "S", "T", "F", "SW"):
            row = self.simulator_registers.rowCount()
            self.simulator_registers.insertRow(row)
            self.simulator_registers.setItem(row, 0, QTableWidgetItem(register))
            self.simulator_registers.setItem(row, 1, QTableWidgetItem("000000"))
        self.simulator_registers.setColumnWidth(0, 85)
        self.simulator_registers.verticalHeader().setDefaultSectionSize(38)
        self.simulator_registers.setFixedSize(260, 360)
        self.simulator_registers.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        self.simulator_memory = QTableWidget(16, 17)
        self.simulator_memory.setObjectName("memoryView")
        self.simulator_memory.setHorizontalHeaderLabels(["Address"] + [f"{n:X}" for n in range(16)])
        self.simulator_memory.verticalHeader().setVisible(False)
        self.simulator_memory.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.simulator_memory.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.simulator_memory.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.simulator_memory.setColumnWidth(0, 82)
        for column in range(1, 17):
            self.simulator_memory.setColumnWidth(column, 32)
        self.simulator_memory.setFixedSize(640, 360)
        self.simulator_memory.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.simulator_memory.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        self.simulator_trace = QPlainTextEdit()
        self.simulator_trace.setObjectName("simulatorTrace")
        self.simulator_trace.setReadOnly(True)
        self.simulator_trace.document().setMaximumBlockCount(300)
        self.simulation_status = QLabel("Assemble a program to start the simulator.")
        self.simulation_status.setObjectName("simulationStatus")
        self.simulation_step_button = QPushButton("Step")
        self.simulation_step_button.clicked.connect(self._step_simulation)
        self.simulation_run_button = QPushButton("Run")
        self.simulation_run_button.setObjectName("primaryButton")
        self.simulation_run_button.clicked.connect(self._toggle_simulation_run)
        self.simulation_reset_button = QPushButton("Reset")
        self.simulation_reset_button.clicked.connect(self._reset_simulation)
        self.simulation_step_button.setEnabled(False)
        self.simulation_run_button.setEnabled(False)
        self.simulation_reset_button.setEnabled(False)
        self.active_simulator = None
        self.simulation_timer = QTimer(self)
        self.simulation_timer.setInterval(100)
        self.simulation_timer.timeout.connect(self._run_simulation_step)
        self.editor.textChanged.connect(self._assembly_inputs_changed)

        simulator_page = QWidget()
        simulator_page_layout = QVBoxLayout(simulator_page)
        simulator_page_layout.setContentsMargins(0, 0, 0, 0)
        simulator_scroll = QScrollArea()
        simulator_scroll.setObjectName("simulatorScrollArea")
        simulator_scroll.setWidgetResizable(True)
        simulator_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        simulator_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        simulator_content = QWidget()
        simulator_content.setMinimumSize(940, 900)
        simulator_scroll.setWidget(simulator_content)
        simulator_page_layout.addWidget(simulator_scroll)
        simulator_layout = QVBoxLayout(simulator_content)
        simulator_layout.setContentsMargins(14, 14, 14, 14)
        simulator_layout.setSpacing(10)
        sim_toolbar = QHBoxLayout()
        sim_title = QLabel("Execution controls")
        sim_title.setObjectName("simulatorTitle")
        sim_toolbar.addWidget(sim_title)
        sim_toolbar.addStretch()
        sim_toolbar.addWidget(self.simulation_step_button)
        sim_toolbar.addWidget(self.simulation_run_button)
        sim_toolbar.addWidget(self.simulation_reset_button)
        simulator_layout.addLayout(sim_toolbar)
        simulator_layout.addWidget(self.simulation_status)
        sim_data_row = QHBoxLayout()
        sim_data_row.setSpacing(10)
        register_panel = QVBoxLayout()
        register_heading = QLabel("REGISTERS")
        register_heading.setObjectName("simSectionHeading")
        register_panel.addWidget(register_heading)
        register_panel.addWidget(self.simulator_registers)
        sim_data_row.addLayout(register_panel, 1)
        memory_panel = QVBoxLayout()
        memory_heading = QLabel("MEMORY NEAR PC")
        memory_heading.setObjectName("simSectionHeading")
        memory_panel.addWidget(memory_heading)
        memory_panel.addWidget(self.simulator_memory)
        sim_data_row.addLayout(memory_panel, 3)
        simulator_layout.addLayout(sim_data_row, 3)
        trace_heading = QLabel("EXECUTION TRACE")
        trace_heading.setObjectName("simSectionHeading")
        simulator_layout.addWidget(trace_heading)
        self.simulator_trace.setMinimumHeight(230)
        simulator_layout.addWidget(self.simulator_trace, 1)

        self.tabs.addTab(self.symtab, "SYMTAB")
        self.tabs.addTab(self.listing, "Listing")
        self.tabs.addTab(self.object_code, "Object Code")
        self.tabs.addTab(self.hte, "HTE Records")
        self.tabs.addTab(self.pass_details, "Pass Details")
        self.tabs.addTab(simulator_page, "Simulator")
        self.tabs.addTab(self.reference_page, "Cross-reference")

        splitter.addWidget(self.tabs)

        # Initial editor/results proportions
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(8)
        splitter.setMinimumHeight(360)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([720, 720])

        layout.addWidget(splitter)

        # Bottom diagnostics panel
        self.errors = QPlainTextEdit()
        self.errors.setReadOnly(True)
        self.errors.setMaximumHeight(120)
        self.errors.setPlaceholderText(
            "Errors and diagnostic messages will appear here."
        )

        dock = QDockWidget("Diagnostics", self)
        dock.setWidget(self.errors)
        self.addDockWidget(
            Qt.DockWidgetArea.BottomDockWidgetArea,
            dock
        )
        dock.setMaximumHeight(104)
        self.resizeDocks([dock], [82], Qt.Orientation.Vertical)

        # Status bar
        self.statusBar().showMessage("Ready")

    def create_table(self, headers):

        table = QTableWidget()
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )
        table.horizontalHeader().setStretchLastSection(True)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        table.verticalHeader().setDefaultSectionSize(32)
        table.verticalHeader().setVisible(False)
        table.setAlternatingRowColors(True)
        table.setShowGrid(False)

        return table

    def create_menu(self):

        file_menu = self.menuBar().addMenu("File")

        open_action = QAction("Open", self)
        open_action.triggered.connect(self.open_file)

        save_action = QAction("Save", self)
        save_action.triggered.connect(self.save_file)

        file_menu.addAction(open_action)
        file_menu.addAction(save_action)
        file_menu.addSeparator()
        export_listing = QAction("Export Listing...", self)
        export_listing.triggered.connect(self.export_listing)
        export_records = QAction("Export Object Records...", self)
        export_records.triggered.connect(self.export_records)
        file_menu.addAction(export_listing)
        file_menu.addAction(export_records)

    def create_toolbar(self):

        toolbar = self.addToolBar("Main Toolbar")
        toolbar.setMovable(False)

        open_button = QPushButton("Open")
        open_button.clicked.connect(self.open_file)

        save_button = QPushButton("Save")
        save_button.clicked.connect(self.save_file)

        assemble_button = QPushButton("Assemble")
        assemble_button.setObjectName("primaryButton")
        assemble_button.clicked.connect(self.assemble)
        self.mode_selector = QComboBox()
        self.mode_selector.addItems(["SIC", "SIC/XE"])
        self.mode_selector.setToolTip("Select the target instruction set")
        self.mode_selector.currentTextChanged.connect(self._assembly_inputs_changed)

        open_button.setObjectName("quietButton")
        save_button.setObjectName("quietButton")
        toolbar.addWidget(open_button)
        toolbar.addWidget(save_button)
        toolbar.addWidget(self.mode_selector)
        toolbar.addWidget(assemble_button)

    def open_file(self):

        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open SIC Assembly File",
            "",
            "Assembly Files (*.asm *.txt);;All Files (*)"
        )

        if path:
            try:
                with open(path, "r", encoding="utf-8") as file:
                    self.editor.setPlainText(file.read())
            except (OSError, UnicodeError) as error:
                QMessageBox.critical(self, "Open failed", str(error))
                return

            self.current_file = path
            self.statusBar().showMessage(f"Opened: {path}")

    def save_file(self):

        if not self.current_file:
            path, _ = QFileDialog.getSaveFileName(
                self,
                "Save SIC Assembly File",
                "",
                "Assembly Files (*.asm)"
            )
        else:
            path = self.current_file

        if path:
            try:
                with open(path, "w", encoding="utf-8", newline="\n") as file:
                    file.write(self.editor.toPlainText())
            except OSError as error:
                QMessageBox.critical(self, "Save failed", str(error))
                return

            self.current_file = path
            self.statusBar().showMessage("File saved successfully")

    def assemble(self):

        # Get source code from the editor
        source_code = self.editor.toPlainText()
        self.editor.set_error_lines([])
        self.simulation_timer.stop()
        self.simulation_run_button.setText("Run")
        self.active_simulator = None
        self._set_simulation_controls(False)
        self.simulator_trace.clear()
        self.simulation_status.setText("Assemble a program to start the simulator.")

        # Run the assembler
        result = assemble(source_code, sic_xe=self.mode_selector.currentText() == "SIC/XE")

        # Clear previous results
        self.symtab.setRowCount(0)
        self.listing.setRowCount(0)
        self._listing_row_by_line.clear()
        self.object_code.clear()
        self.hte.clear()
        self.pass_details.clear()
        self.errors.clear()
        self.last_result = None
        self._clear_cross_references()

        # Check for errors
        if result.get("errors"):
            error_lines = {
                int(match.group(1))
                for message in result["errors"]
                if (match := re.search(r"\bLine\s+(\d+)\b", message, re.IGNORECASE))
            }
            self.editor.set_error_lines(error_lines)
            self.errors.setPlainText(
                "\n".join(result["errors"])
            )

            self.statusBar().showMessage("Assembly failed")
            self.workspace_badge.setText("ASSEMBLY FAILED")
            self.workspace_badge.setStyleSheet("color: #fda4af; background: #321c2a; border: 1px solid #633044; border-radius: 10px; padding: 5px 11px; font-size: 10px; font-weight: 700; letter-spacing: 1px;")
            return

        # Populate Symbol Table
        for symbol, address in result["symbol_table"].items():

            row = self.symtab.rowCount()
            self.symtab.insertRow(row)

            self.symtab.setItem(
                row, 0, QTableWidgetItem(symbol)
            )

            self.symtab.setItem(
                row, 1, QTableWidgetItem(f"{address:04X}")
            )

        # Match each statement with its generated object code
        code_lookup = {
            id(statement): code
            for statement, code in result["object_codes"]
        }

        # Populate Assembly Listing
        for statement in result["intermediate"]:

            row = self.listing.rowCount()
            self.listing.insertRow(row)
            self._listing_row_by_line[statement.line_number] = row

            locctr = (
                f"{statement.locctr:04X}"
                if statement.locctr is not None
                else ""
            )

            object_code = code_lookup.get(id(statement), "")

            values = [
                locctr,
                statement.label or "",
                statement.opcode,
                statement.operand or "",
                object_code
            ]

            for column, value in enumerate(values):
                self.listing.setItem(
                    row,
                    column,
                    QTableWidgetItem(value)
                )

        # Populate Object Code
        object_code_text = []

        for statement, code in result["object_codes"]:
            object_code_text.append(
                f"{statement.locctr:04X}  "
                f"{statement.opcode:<8} {code}"
            )

        self.object_code.setPlainText(
            "\n".join(object_code_text)
        )

        # Populate HTE Records
        self.hte.setPlainText(
            "\n".join(result["hte_records"])
        )

        self.last_result = result
        code_lookup = {id(statement): code for statement, code in result["object_codes"]}
        self.pass_details.setHtml(self._pass_details_html(result, code_lookup))
        try:
            self.active_simulator = SICSimulator(result)
        except ValueError as error:
            self.simulation_status.setText(f"Simulator could not load program: {error}")
            self._set_simulation_controls(False)
        else:
            self._set_simulation_controls(True)
            self._reset_simulation()
        self.tabs.setCurrentWidget(self.listing)

        # Display successful assembly message
        self.errors.setPlainText("No errors detected.")
        self.statusBar().showMessage("Assembly successful")
        self.workspace_badge.setText("ASSEMBLY COMPLETE")
        self.workspace_badge.setStyleSheet("color: #6ee7b7; background: #102a2a; border: 1px solid #1c4b45; border-radius: 10px; padding: 5px 11px; font-size: 10px; font-weight: 700; letter-spacing: 1px;")

    def _set_simulation_controls(self, enabled):
        self.simulation_step_button.setEnabled(enabled)
        self.simulation_run_button.setEnabled(enabled)
        self.simulation_reset_button.setEnabled(enabled)

    def _assembly_inputs_changed(self, *_args):
        if self.active_simulator is None:
            return
        self.simulation_timer.stop()
        self.active_simulator = None
        self.simulation_run_button.setText("Run")
        self._set_simulation_controls(False)
        self.simulation_status.setText("Source or target changed. Assemble again before running.")

    def _reset_simulation(self):
        if self.active_simulator is None:
            return
        self.simulation_timer.stop()
        self.simulation_run_button.setText("Run")
        self.active_simulator.reset()
        self.simulator_trace.clear()
        pc = self.active_simulator.registers["PC"]
        current = self.active_simulator.instructions.get(pc)
        statement = current[0] if current else None
        self._refresh_simulator_view()
        self.simulation_status.setText(f"Ready at {pc:05X}. Step or run to begin.")
        if statement:
            self._move_editor_to_statement(statement)

    def _step_simulation(self):
        if self.simulation_timer.isActive():
            self.simulation_timer.stop()
            self.simulation_run_button.setText("Run")
        self._execute_simulation_step()

    def _toggle_simulation_run(self):
        if self.active_simulator is None:
            return
        if self.simulation_timer.isActive():
            self.simulation_timer.stop()
            self.simulation_run_button.setText("Run")
            self.simulation_status.setText(f"Paused at {self.active_simulator.registers['PC']:05X}.")
        else:
            if self.active_simulator.halted:
                return
            self.simulation_run_button.setText("Pause")
            self.simulation_status.setText("Running...")
            self.simulation_timer.start()

    def _run_simulation_step(self):
        self._execute_simulation_step()
        if self.active_simulator is None or self.active_simulator.halted:
            self.simulation_timer.stop()
            self.simulation_run_button.setText("Run")

    def _execute_simulation_step(self):
        if self.active_simulator is None:
            return
        try:
            statement = self.active_simulator.step()
        except ValueError as error:
            self.simulation_timer.stop()
            self.simulation_run_button.setText("Run")
            self.simulation_status.setText(str(error))
            self._refresh_simulator_view()
            return
        if statement is None:
            self.simulation_timer.stop()
            self.simulation_run_button.setText("Run")
            self.simulation_status.setText(self.active_simulator.halt_reason)
            self._refresh_simulator_view()
            return

        self._move_editor_to_statement(statement)
        self.simulator_trace.appendPlainText(
            f"{statement.locctr:05X}  |  line {statement.line_number:03}  |  {statement.original_line.strip()}"
        )
        self._refresh_simulator_view()
        self.simulation_status.setText(
            f"Executed {statement.opcode} at {statement.locctr:05X}  |  PC {self.active_simulator.registers['PC']:05X}"
        )

    def _refresh_simulator_view(self):
        simulator = self.active_simulator
        if simulator is None:
            return
        for row in range(self.simulator_registers.rowCount()):
            name = self.simulator_registers.item(row, 0).text()
            value = simulator.registers.get(name, 0)
            digits = 12 if name == "F" else (5 if name == "PC" else 6)
            shown = { -1: "LT", 0: "EQ", 1: "GT" }[simulator.condition] if name == "SW" else f"{value:0{digits}X}"
            self.simulator_registers.setItem(row, 1, QTableWidgetItem(shown))

        pc = simulator.registers["PC"]
        base, data = simulator.read_memory_row(pc, 256)
        for row in range(16):
            address_item = QTableWidgetItem(f"{base + row * 16:05X}")
            address_item.setForeground(QColor("#65d5c4" if base + row * 16 <= pc < base + row * 16 + 16 else "#f5c26b"))
            self.simulator_memory.setItem(row, 0, address_item)
            for column in range(16):
                item = QTableWidgetItem(f"{data[row * 16 + column]:02X}")
                if base + row * 16 + column == pc:
                    item.setBackground(QColor("#234b80"))
                    item.setForeground(QColor("#ffffff"))
                self.simulator_memory.setItem(row, column + 1, item)

    def _move_editor_to_statement(self, statement):
        block = self.editor.document().findBlockByNumber(statement.line_number - 1)
        if not block.isValid():
            return
        cursor = self.editor.textCursor()
        cursor.setPosition(block.position())
        self.editor.setTextCursor(cursor)
        self.editor.ensureCursorVisible()
        row = self._listing_row_by_line.get(statement.line_number)
        if row is not None:
            self.listing.setCurrentCell(row, 0)
            item = self.listing.item(row, 0)
            if item is not None:
                self.listing.scrollToItem(item)

    def _clear_cross_references(self):
        self.references.setRowCount(0)
        self.reference_summary.setText("Choose a symbol from SYMTAB to trace its definition and uses. Select a row to jump to source.")

    def _show_symbol_references(self, row, _column):
        symbol_item = self.symtab.item(row, 0)
        if symbol_item is None or not self.last_result:
            return

        symbol = symbol_item.text().upper()
        rows = []
        definitions = 0
        uses = 0
        for statement in self.last_result["intermediate"]:
            if (statement.label or "").upper() == symbol:
                rows.append((statement, "Definition"))
                definitions += 1

            operand = re.sub(r"[CX]'[^']*'", " ", statement.operand or "", flags=re.IGNORECASE)
            if any(token.upper() == symbol for token in re.findall(r"[A-Za-z][A-Za-z0-9]*", operand)):
                rows.append((statement, "Reference"))
                uses += 1

        self.references.setRowCount(0)
        for statement, kind in rows:
            target_row = self.references.rowCount()
            self.references.insertRow(target_row)
            location = f"{statement.locctr:04X}" if statement.locctr is not None else "-"
            values = [f"{statement.line_number}", kind, location, statement.original_line.strip()]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, statement.line_number)
                if column == 1:
                    item.setForeground(QColor("#c4a7ff" if kind == "Definition" else "#6ed8e0"))
                elif column == 2:
                    item.setForeground(QColor("#f5c26b"))
                self.references.setItem(target_row, column, item)

        self.reference_summary.setText(
            f"{symbol}   |   {definitions} definition   |   {uses} reference{'s' if uses != 1 else ''}   |   Select a row to jump to source"
        )
        self.tabs.setCurrentWidget(self.reference_page)

    def _jump_from_reference(self, row, _column):
        line_item = self.references.item(row, 0)
        if line_item is None:
            return
        line_number = line_item.data(Qt.ItemDataRole.UserRole)
        if line_number is None:
            return
        block = self.editor.document().findBlockByNumber(int(line_number) - 1)
        if not block.isValid():
            return
        cursor = self.editor.textCursor()
        cursor.setPosition(block.position())
        self.editor.setTextCursor(cursor)
        self.editor.setFocus()
        self.editor.ensureCursorVisible()
        self.statusBar().showMessage(f"Source line {line_number}")

    def _pass_details_html(self, result, code_lookup):
        statements = result["intermediate"]
        symbols = result["symbol_table"]
        modifications = result.get("modification_records", [])

        def table_row(cells, first=False):
            tag = "th" if first else "td"
            return "<tr>" + "".join(
                f'<{tag}>{cell}</{tag}>' for cell in cells
            ) + "</tr>"

        loc_rows = "".join(
            table_row([
                f'<span class="dim">{statement.line_number:03}</span>',
                f'<span class="hex">{statement.locctr:05X}</span>' if statement.locctr is not None else '<span class="dim">—</span>',
                f'<span class="label">{escape(statement.label or "—")}</span>',
                f'<span class="opcode">{escape(statement.opcode)}</span>',
                f'<span class="operand">{escape(statement.operand or "")}</span>',
            ]) for statement in statements
        ) or table_row(["", "", "", "No statements", ""])

        symbol_rows = "".join(
            table_row([f'<span class="symbol">{escape(name)}</span>', f'<span class="hex">{address:05X}</span>'])
            for name, address in symbols.items()
        ) or table_row(["—", "No symbols defined"])

        object_rows = "".join(
            table_row([
                f'<span class="hex">{statement.locctr:05X}</span>' if statement.locctr is not None else '<span class="dim">—</span>',
                f'<span class="opcode">{escape(statement.opcode)}</span>',
                f'<span class="machine">{escape(code_lookup.get(id(statement), "—"))}</span>',
            ]) for statement in statements
        ) or table_row(["", "", "No object code"])

        relocations = "".join(
            f'<div class="record"><span class="record-mark">↳</span><code>{escape(record)}</code></div>'
            for record in modifications
        ) or '<div class="empty-note"><span class="check">✓</span> No relocation records required</div>'

        mode = escape(result.get("mode", "SIC"))
        length = result.get("program_length", 0)
        start = next((s.locctr for s in statements if s.opcode.upper() == "START" and s.locctr is not None), 0)
        return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
            body {{ background:#0e1628; color:#dbe4f0; font-family:'Segoe UI',sans-serif; margin:0; padding:18px; }}
            .hero {{ background:#111f35; border:1px solid #283d58; border-radius:12px; padding:16px 18px; margin-bottom:16px; }}
            .eyebrow {{ color:#6ed8d0; font-size:10px; font-weight:700; letter-spacing:2px; }}
            h1 {{ color:#f1f5f9; font-size:20px; margin:5px 0 14px; }}
            .stats {{ width:100%; border-spacing:8px 0; margin-left:-8px; }}
            .stats td {{ background:#0d182a; border:1px solid #263a54; border-radius:8px; padding:9px 12px; }}
            .stat-label {{ color:#8194ae; font-size:9px; letter-spacing:1.2px; }}
            .stat-value {{ color:#e8f4ff; font-size:15px; font-weight:700; margin-top:3px; }}
            .section {{ background:#0c1424; border:1px solid #24344d; border-radius:10px; margin-bottom:12px; }}
            .section-title {{ color:#dce8f7; font-size:12px; font-weight:700; padding:11px 14px; background:#121e31; border-bottom:1px solid #24344d; }}
            .section-title span {{ color:#38bdf8; font-family:Consolas,monospace; margin-right:9px; }}
            .section-body {{ padding:5px 12px 10px; }}
            table.data {{ width:100%; border-spacing:0; }}
            .data th {{ color:#71849e; font-size:9px; letter-spacing:1px; text-align:left; padding:8px 7px; border-bottom:1px solid #24344d; }}
            .data td {{ color:#cfdae9; font-family:Consolas,monospace; font-size:11px; padding:7px; border-bottom:1px solid #19263a; }}
            .hex {{ color:#f5c26b; }} .opcode {{ color:#6ed8e0; font-weight:700; }} .label,.symbol {{ color:#c4a7ff; font-weight:700; }}
            .operand {{ color:#d5deeb; }} .machine {{ color:#9fe3ac; font-weight:700; letter-spacing:1px; }} .dim {{ color:#687a93; }}
            .record {{ padding:7px 9px; border-bottom:1px solid #19263a; }}
            .record-mark {{ color:#65d5c4; margin-right:10px; }} code {{ color:#9fe3ac; font-family:Consolas,monospace; font-size:11px; }}
            .empty-note {{ color:#8da0b8; padding:10px 8px; font-size:11px; }} .check {{ color:#6ed8a7; margin-right:8px; }}
        </style></head><body>
        <div class="hero"><div class="eyebrow">ASSEMBLY REPORT &nbsp;·&nbsp; {mode}</div><h1>Pass overview</h1>
        <table class="stats"><tr>
          <td><div class="stat-label">START ADDRESS</div><div class="stat-value">{start:05X}</div></td>
          <td><div class="stat-label">PROGRAM LENGTH</div><div class="stat-value">{length:05X}</div></td>
          <td><div class="stat-label">SYMBOLS</div><div class="stat-value">{len(symbols):02}</div></td>
          <td><div class="stat-label">SOURCE LINES</div><div class="stat-value">{len(statements):02}</div></td>
        </tr></table></div>
        <div class="section"><div class="section-title"><span>01</span>PASS 1 &nbsp;·&nbsp; LOCATION COUNTER</div><div class="section-body"><table class="data">
          {table_row(["LINE", "LOCCTR", "LABEL", "OPCODE", "OPERAND"], True)}{loc_rows}
        </table></div></div>
        <div class="section"><div class="section-title"><span>02</span>SYMBOL TABLE</div><div class="section-body"><table class="data">
          {table_row(["SYMBOL", "ADDRESS"], True)}{symbol_rows}
        </table></div></div>
        <div class="section"><div class="section-title"><span>03</span>PASS 2 &nbsp;·&nbsp; OBJECT CODE</div><div class="section-body"><table class="data">
          {table_row(["ADDRESS", "OPCODE", "MACHINE CODE"], True)}{object_rows}
        </table></div></div>
        <div class="section"><div class="section-title"><span>04</span>RELOCATION RECORDS</div><div class="section-body">{relocations}</div></div>
        </body></html>"""

    def export_listing(self):
        if not self.last_result:
            QMessageBox.information(self, "No assembly", "Assemble the source before exporting a listing.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export Assembly Listing", "listing.lst", "Listing Files (*.lst *.txt)")
        if not path:
            return
        lines = ["LINE  LOC   LABEL   OPCODE   OPERAND                 OBJECT CODE", "-" * 76]
        code_lookup = {id(statement): code for statement, code in self.last_result["object_codes"]}
        for statement in self.last_result["intermediate"]:
            loc = f"{statement.locctr:05X}" if statement.locctr is not None else "     "
            lines.append(f"{statement.line_number:>4}  {loc}  {(statement.label or ''):<6}  {statement.opcode:<8} {(statement.operand or ''):<23} {code_lookup.get(id(statement), '')}")
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as output:
                output.write("\n".join(lines) + "\n")
        except OSError as error:
            QMessageBox.critical(self, "Export failed", str(error))
            return
        self.statusBar().showMessage(f"Listing exported: {path}")

    def export_records(self):
        if not self.last_result:
            QMessageBox.information(self, "No assembly", "Assemble the source before exporting object records.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export Object Records", "program.obj", "Object Files (*.obj *.txt)")
        if not path:
            return
        try:
            with open(path, "w", encoding="ascii", newline="\n") as output:
                output.write("\n".join(self.last_result["hte_records"]) + "\n")
        except (OSError, UnicodeError) as error:
            QMessageBox.critical(self, "Export failed", str(error))
            return
        self.statusBar().showMessage(f"Object records exported: {path}")

    def apply_style(self):

        self.setStyleSheet("""
            QMainWindow { background: #0b1020; }
            QWidget { color: #dbe4f0; font-family: "Segoe UI"; font-size: 13px; }
            QLabel#pageTitle { color: #f1f5f9; font-size: 22px; font-weight: 650; }
            QLabel#pageSubtitle { color: #8190a8; font-size: 12px; }
            QLabel#referenceSummary { color: #dce8f7; background: #111f35; border: 1px solid #283d58; border-left: 3px solid #65d5c4; border-radius: 7px; padding: 10px 12px; font-size: 12px; font-weight: 650; }
            QLabel#simulatorTitle { color: #f1f5f9; font-size: 16px; font-weight: 700; }
            QLabel#simulationStatus { color: #8bd5ff; background: #111f35; border: 1px solid #283d58; border-left: 3px solid #38bdf8; border-radius: 7px; padding: 9px 12px; }
            QLabel#simSectionHeading { color: #8ea1bc; font-size: 10px; font-weight: 700; letter-spacing: 1.4px; padding: 3px 1px; }
            QLabel#statusBadge { color: #6ee7b7; background: #102a2a; border: 1px solid #1c4b45; border-radius: 10px; padding: 5px 11px; font-size: 10px; font-weight: 700; letter-spacing: 1px; }
            QFrame#panel { background: #0e1628; border: 1px solid #24324a; border-radius: 10px; }
            QLabel#panelHeading { color: #8ea1bc; font-size: 10px; font-weight: 700; letter-spacing: 1.5px; background: #111b2f; border-top-left-radius: 10px; border-top-right-radius: 10px; border-bottom: 1px solid #24324a; }
            QPlainTextEdit, QTableWidget { background: #0e1628; color: #dbe4f0; border: 1px solid #24324a; selection-background-color: #234b80; selection-color: white; }
            QPlainTextEdit#sourceEditor { border: 0; border-bottom-left-radius: 10px; border-bottom-right-radius: 10px; padding: 12px 10px; }
            QPlainTextEdit { padding: 12px; }
            QTextBrowser#passDetails { background: #0e1628; color: #dbe4f0; border: 1px solid #24324a; padding: 0; selection-background-color: #234b80; }
            QTableWidget#memoryView { font-family: Consolas; font-size: 11px; }
            QTableWidget#memoryView::item { padding: 2px; }
            QScrollArea#simulatorScrollArea { background: #0e1628; border: none; }
            QScrollArea#simulatorScrollArea > QWidget > QWidget { background: #0e1628; }
            QPlainTextEdit#simulatorTrace { font-family: Consolas; font-size: 11px; }
            QTableWidget { alternate-background-color: #111b2e; }
            QTableWidget::item { padding: 5px 8px; border: none; }
            QTableWidget::item:selected { background: #234b80; }
            QTabWidget::pane { background: #0e1628; border: 1px solid #24324a; border-radius: 9px; }
            QTabBar::tab { color: #8190a8; background: transparent; padding: 11px 14px; margin-right: 4px; border-bottom: 2px solid transparent; }
            QTabBar::tab:selected { color: #8bd5ff; background: #111d32; border-bottom: 2px solid #38bdf8; }
            QTabBar::tab:hover:!selected { color: #cbd5e1; background: #111827; }
            QPushButton { color: #cbd5e1; background: #172338; padding: 8px 15px; border: 1px solid #2a3a54; border-radius: 7px; }
            QPushButton:hover { background: #20314b; border-color: #3b5577; }
            QPushButton#primaryButton { color: #07111d; background: #38bdf8; border: 1px solid #38bdf8; font-weight: 700; padding-left: 20px; padding-right: 20px; }
            QPushButton#primaryButton:hover { background: #70d3ff; border-color: #70d3ff; }
            QPushButton#quietButton { background: transparent; border-color: transparent; }
            QPushButton#quietButton:hover { background: #172338; border-color: #2a3a54; }
            QComboBox { color: #cbd5e1; background: #111b2e; border: none; border-radius: 7px; padding: 8px 12px; min-width: 100px; }
            QComboBox:focus, QComboBox:hover { border: none; }
            QComboBox::drop-down { border: none; width: 24px; }
            QComboBox QAbstractItemView { background: #111b2e; selection-background-color: #234b80; border: 1px solid #2a3a54; }
            QHeaderView::section { color: #8ea1bc; background: #111b2e; padding: 10px 8px; border: none; border-bottom: 1px solid #24324a; font-size: 11px; font-weight: 650; }
            QToolBar { background: #0b1020; spacing: 8px; padding: 10px 16px; border-bottom: 1px solid #1c2940; }
            QToolBar::separator { background: #26344b; width: 1px; margin: 5px 6px; }
            QDockWidget { color: #a9b8cc; background: #0e1628; font-weight: 600; }
            QDockWidget::title { background: #111b2e; padding: 8px 12px; border-top: 1px solid #24324a; }
            QDockWidget QWidget { background: #0e1628; }
            QScrollBar:vertical { background: #0e1628; width: 10px; margin: 0; }
            QScrollBar::handle:vertical { background: #2a3a54; min-height: 24px; border-radius: 5px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
            QScrollBar:horizontal { background: #0e1628; height: 10px; margin: 0; }
            QScrollBar::handle:horizontal { background: #2a3a54; min-width: 24px; border-radius: 5px; }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
            QMenuBar { background: #0b1020; color: #cbd5e1; }
            QMenuBar::item { padding: 7px 10px; background: transparent; }
            QMenuBar::item:selected, QMenu { background: #111b2e; }
            QMenu { border: 1px solid #2a3a54; padding: 5px; }
            QMenu::item { padding: 7px 24px 7px 12px; }
            QMenu::item:selected { background: #234b80; }
            QStatusBar { background: #0b1020; color: #8ea1bc; border-top: 1px solid #1c2940; }
            QSplitter::handle { background: transparent; width: 8px; }
            QSplitter::handle:hover { background: #24324a; }
        """)
