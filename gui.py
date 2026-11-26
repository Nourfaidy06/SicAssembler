
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPlainTextEdit, QTabWidget, QTableWidget,
    QTableWidgetItem, QSplitter, QPushButton,
    QFileDialog, QMessageBox, QDockWidget, QLabel, QComboBox, QTextEdit
)

from PySide6.QtCore import Qt, QRect, QSize
from PySide6.QtGui import (
    QFont, QAction, QColor, QPainter, QTextFormat,
    QSyntaxHighlighter, QTextCharFormat
)
from PySide6.QtCore import QRegularExpression
from opcodes import INSTRUCTIONS

from assembler import assemble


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
        self.blockCountChanged.connect(self.update_line_number_width)
        self.updateRequest.connect(self.update_line_number_area)
        self.cursorPositionChanged.connect(self.highlight_current_line)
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
                color = QColor("#60a5fa") if block == self.textCursor().block() else QColor("#64748b")
                painter.setPen(color)
                painter.drawText(0, top, self.line_area.width() - 7,
                                 self.fontMetrics().height(), Qt.AlignmentFlag.AlignRight, str(number + 1))
            block = block.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(block).height())
            number += 1

    def highlight_current_line(self):
        selections = []
        if not self.isReadOnly():
            selection = QTextEdit.ExtraSelection()
            selection.format.setBackground(QColor("#1e293b"))
            selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            selection.cursor = self.textCursor()
            selection.cursor.clearSelection()
            selections.append(selection)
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
        self.string_format.setForeground(QColor("#86efac"))

    def highlightBlock(self, text):
        for expression, fmt in self.rules:
            match = expression.globalMatch(text)
            while match.hasNext():
                item = match.next()
                self.setFormat(item.capturedStart(), item.capturedLength(), fmt)
        comment_at = text.find(".")
        if comment_at >= 0 and (comment_at == 0 or text[comment_at - 1].isspace()):
            self.setFormat(comment_at, len(text) - comment_at, self.comment_format)
        for match in QRegularExpression(r"[CX]'[^']*'", QRegularExpression.PatternOption.CaseInsensitiveOption).globalMatch(text):
            self.setFormat(match.capturedStart(), match.capturedLength(), self.string_format)


class SICAssemblerWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.current_file = None
        self.last_result = None

        self.setWindowTitle("SIC Studio · SIC / SIC-XE Assembler")
        self.resize(1250, 800)

        self.create_interface()
        self.create_menu()
        self.create_toolbar()
        self.apply_style()

    def create_interface(self):

        # Main container
        central = QWidget()
        self.setCentralWidget(central)

        layout = QVBoxLayout(central)

        # Main horizontal splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Source code editor
        self.editor = AssemblyEditor()
        self.editor.setPlaceholderText(
            "Write your SIC assembly code here..."
        )

        font = QFont("Consolas", 12)
        self.editor.setFont(font)

        splitter.addWidget(self.editor)

        # Results tabs
        self.tabs = QTabWidget()

        self.symtab = self.create_table(
            ["Symbol", "Address"]
        )

        self.listing = self.create_table(
            ["LOCCTR", "Label", "Opcode", "Operand", "Object Code"]
        )

        self.object_code = QPlainTextEdit()
        self.object_code.setReadOnly(True)

        self.hte = QPlainTextEdit()
        self.hte.setReadOnly(True)
        self.pass_details = QPlainTextEdit()
        self.pass_details.setReadOnly(True)

        self.tabs.addTab(self.symtab, "SYMTAB")
        self.tabs.addTab(self.listing, "Listing")
        self.tabs.addTab(self.object_code, "Object Code")
        self.tabs.addTab(self.hte, "HTE Records")
        self.tabs.addTab(self.pass_details, "Pass Details")

        splitter.addWidget(self.tabs)

        # Initial editor/results proportions
        splitter.setSizes([600, 650])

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
        assemble_button.clicked.connect(self.assemble)
        self.mode_selector = QComboBox()
        self.mode_selector.addItems(["SIC", "SIC/XE"])
        self.mode_selector.setToolTip("Select the target instruction set")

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

        # Run the assembler
        result = assemble(source_code, sic_xe=self.mode_selector.currentText() == "SIC/XE")

        # Clear previous results
        self.symtab.setRowCount(0)
        self.listing.setRowCount(0)
        self.object_code.clear()
        self.hte.clear()
        self.pass_details.clear()
        self.errors.clear()
        self.last_result = None

        # Check for errors
        if result.get("errors"):
            self.errors.setPlainText(
                "\n".join(result["errors"])
            )

            self.statusBar().showMessage("Assembly failed")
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
        pass_lines = ["PASS 1 - LOCATION COUNTER AND SYMBOL TABLE", ""]
        for statement in result["intermediate"]:
            location = f"{statement.locctr:05X}" if statement.locctr is not None else "-----"
            source = " ".join(part for part in (statement.label or "", statement.opcode, statement.operand or "") if part)
            pass_lines.append(f"{statement.line_number:>4}  {location}  {source}")
        pass_lines.extend(["", "PASS 1 - SYMBOL TABLE", ""])
        pass_lines.extend(f"{name:<8} {address:05X}" for name, address in result["symbol_table"].items())
        pass_lines.extend(["", "PASS 2 - OBJECT CODE", ""])
        code_lookup = {id(statement): code for statement, code in result["object_codes"]}
        pass_lines.extend(
            f"{statement.locctr:05X}  {statement.opcode:<8} {code_lookup.get(id(statement), '-')}"
            for statement in result["intermediate"]
        )
        pass_lines.extend(["", "RELOCATION RECORDS", "", *(result.get("modification_records", []))])
        self.pass_details.setPlainText("\n".join(pass_lines))

        # Display successful assembly message
        self.errors.setPlainText("No errors detected.")
        self.statusBar().showMessage("Assembly successful")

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
            QMainWindow {
                background-color: #0b1220;
            }

            QWidget {
                color: #e2e8f0;
                font-size: 13px;
            }

            QPlainTextEdit, QTableWidget {
                background-color: #0f172a;
                color: #e2e8f0;
                border: 1px solid #263449;
                selection-background-color: #1d4ed8;
            }

            QTabWidget::pane {
                border: 1px solid #263449;
                border-radius: 8px;
            }

            QTabBar::tab {
                background-color: #111c30;
                padding: 10px 16px;
                margin-right: 3px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
            }

            QTabBar::tab:selected {
                background-color: #1d4ed8;
            }

            QPushButton {
                background-color: #172554;
                padding: 8px 16px;
                border: 1px solid #2563eb;
                border-radius: 6px;
            }

            QPushButton:hover {
                background-color: #1e40af;
            }

            QComboBox {
                background-color: #111c30;
                border: 1px solid #263449;
                border-radius: 6px;
                padding: 7px 10px;
                min-width: 90px;
            }

            QHeaderView::section {
                background-color: #111c30;
                padding: 7px;
                border: none;
                border-bottom: 1px solid #263449;
            }

            QToolBar {
                background-color: #0f172a;
                spacing: 10px;
                padding: 9px;
                border-bottom: 1px solid #263449;
            }

            QDockWidget {
                background-color: #0f172a;
            }

            QStatusBar {
                background-color: #0f172a;
                color: #93c5fd;
            }

            QSplitter::handle {
                background-color: #263449;
                width: 3px;
            }
        """)
