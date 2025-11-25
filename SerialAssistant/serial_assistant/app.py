from __future__ import annotations

import sys
import threading
from dataclasses import dataclass
from datetime import datetime
import sys
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets
import serial
from serial.tools import list_ports

try:
  from charset_normalizer import from_bytes
except ImportError:
  from_bytes = None


@dataclass
class LogEntry:
  timestamp: datetime
  direction: str  # "TX" or "RX"
  payload: bytes


PARITY_MAP = {
  "None": serial.PARITY_NONE,
  "Even": serial.PARITY_EVEN,
  "Odd": serial.PARITY_ODD,
  "Mark": serial.PARITY_MARK,
  "Space": serial.PARITY_SPACE,
}

STOP_BITS_MAP = {
  "1": serial.STOPBITS_ONE,
  "1.5": serial.STOPBITS_ONE_POINT_FIVE,
  "2": serial.STOPBITS_TWO,
}

ENCODING_PRIORITY = ["utf-8", "gbk", "gb2312", "big5", "iso-8859-1"]
ENCODING_CHOICES = [
  ("自动 (UTF-8→GBK)", "auto"),
  ("UTF-8", "utf-8"),
  ("GBK", "gbk"),
  ("GB2312", "gb2312"),
  ("Big5", "big5"),
  ("ISO-8859-1", "iso-8859-1"),
]

def resolve_assets_dir() -> Path:
  if hasattr(sys, "_MEIPASS"):
    return Path(sys._MEIPASS) / "assets"
  return Path(__file__).resolve().parent / "assets"


ASSETS_DIR = resolve_assets_dir()
HERO_IMAGE = ASSETS_DIR / "fox.png"


class SerialReader(QtCore.QThread):
  data_received = QtCore.Signal(bytes)
  error_occurred = QtCore.Signal(str)

  def __init__(self, ser: serial.Serial, parent: QtCore.QObject | None = None):
    super().__init__(parent)
    self._serial = ser
    self._running = threading.Event()
    self._running.set()

  def run(self) -> None:
    while self._running.is_set():
      try:
        if not self._serial.is_open:
          break
        data = self._serial.read(self._serial.in_waiting or 1)
        if data:
          self.data_received.emit(data)
      except serial.SerialException as exc:
        self.error_occurred.emit(str(exc))
        break
      except OSError as exc:  # unplugged mid-read
        self.error_occurred.emit(str(exc))
        break

      self.msleep(10)

  def stop(self) -> None:
    self._running.clear()
    self.wait(500)


class DogSerialWindow(QtWidgets.QMainWindow):
  def __init__(self) -> None:
    super().__init__()
    self.setWindowTitle("Dog Serial Com")
    self.resize(1100, 680)
    self.setStyleSheet("""
      QMainWindow {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                    stop:0 #02130f, stop:0.4 #082118,
                                    stop:1 #0b1f17);
        color: #F5F7FF;
        font-family: 'JetBrains Mono', 'Segoe UI', sans-serif;
      }
      QLabel, QComboBox, QPushButton, QPlainTextEdit, QListWidget, QLineEdit {
        font-size: 14px;
      }
      QGroupBox {
        border: 1px solid rgba(255,255,255,0.08);
        border-radius: 12px;
        margin-top: 10px;
        background-color: rgba(15,23,42,0.8);
      }
      QGroupBox::title {
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 12px;
        padding: 0 4px;
      }
      QPushButton {
        border-radius: 10px;
        padding: 10px 16px;
        background-color: #1f2937;
        border: 1px solid rgba(255,255,255,0.12);
        color: #F5F7FF;
      }
      QPushButton:disabled {
        color: rgba(255,255,255,0.4);
      }
      QPushButton.primary {
        background-color: #5eead4;
        color: #062332;
        border: none;
        font-weight: bold;
      }
      QComboBox, QPlainTextEdit, QLineEdit {
        background-color: #0f172a;
        border: 1px solid rgba(255,255,255,0.15);
        border-radius: 10px;
        padding: 6px;
        color: #F5F7FF;
      }
      QTextEdit {
        background: #030712;
      }
      #heroCard {
        border: none;
        background: rgba(3, 7, 18, 0.45);
        border-radius: 18px;
      }
      #heroCard QLabel {
        border-radius: 12px;
      }
    """)

    self.serial: serial.Serial | None = None
    self.reader_thread: SerialReader | None = None
    self.log_entries: list[LogEntry] = []
    self.presets: list[dict] = []
    self._hero_pixmap: QtGui.QPixmap | None = None
    self._load_hero_art()
    self._last_save_dir = str(Path.home())
    self._line_endings = ["\r\n", "\n", "\r", ""]
    self.loop_timer: QtCore.QTimer | None = None
    self.active_preset_index: int | None = None

    self._build_ui()
    self.refresh_ports()

  # UI -----------------------------------------------------------------
  def _build_ui(self) -> None:
    central = QtWidgets.QWidget()
    layout = QtWidgets.QHBoxLayout(central)
    layout.setContentsMargins(16, 16, 16, 16)
    layout.setSpacing(16)

    layout.addWidget(self._build_control_panel(), 0)
    layout.addWidget(self._build_terminal_panel(), 1)
    layout.setStretch(0, 3)
    layout.setStretch(1, 8)

    self.setCentralWidget(central)
    self.statusBar().showMessage("未连接")

  def _load_hero_art(self) -> None:
    if HERO_IMAGE.exists():
      self._hero_pixmap = QtGui.QPixmap(str(HERO_IMAGE))
    else:
      self._hero_pixmap = None

  def _build_control_panel(self) -> QtWidgets.QWidget:
    container = QtWidgets.QWidget()
    hbox = QtWidgets.QHBoxLayout(container)
    hbox.setSpacing(16)
    hbox.setContentsMargins(0, 0, 0, 0)

    left_column = QtWidgets.QWidget()
    vbox = QtWidgets.QVBoxLayout(left_column)
    vbox.setSpacing(12)
    vbox.addWidget(self._create_hero_card())

    port_group = QtWidgets.QGroupBox("串口设备")
    port_layout = QtWidgets.QGridLayout(port_group)

    self.port_combo = QtWidgets.QComboBox()
    self.port_combo.setMinimumWidth(200)
    refresh_btn = QtWidgets.QPushButton("刷新")
    refresh_btn.clicked.connect(self.refresh_ports)

    self.connect_btn = QtWidgets.QPushButton("连接")
    self.connect_btn.setProperty("class", "primary")
    self.connect_btn.clicked.connect(self.toggle_connection)

    port_layout.addWidget(QtWidgets.QLabel("端口"), 0, 0)
    port_layout.addWidget(self.port_combo, 0, 1)
    port_layout.addWidget(refresh_btn, 0, 2)
    port_layout.addWidget(self.connect_btn, 1, 0, 1, 3)
    vbox.addWidget(port_group)

    param_group = QtWidgets.QGroupBox("连接参数")
    form = QtWidgets.QFormLayout(param_group)
    form.setLabelAlignment(QtCore.Qt.AlignLeft)

    self.baud_combo = QtWidgets.QComboBox()
    for rate in ["9600", "19200", "38400", "57600", "115200", "230400"]:
      self.baud_combo.addItem(rate)
    self.baud_combo.setCurrentText("115200")

    self.data_bits_combo = QtWidgets.QComboBox()
    self.data_bits_combo.addItems(["8", "7", "6", "5"])

    self.stop_bits_combo = QtWidgets.QComboBox()
    self.stop_bits_combo.addItems(["1", "1.5", "2"])

    self.parity_combo = QtWidgets.QComboBox()
    self.parity_combo.addItems(list(PARITY_MAP.keys()))

    form.addRow("波特率", self.baud_combo)
    form.addRow("数据位", self.data_bits_combo)
    form.addRow("停止位", self.stop_bits_combo)
    form.addRow("校验位", self.parity_combo)
    self.encoding_combo = QtWidgets.QComboBox()
    for label, value in ENCODING_CHOICES:
      self.encoding_combo.addItem(label, value)
    self.encoding_combo.currentIndexChanged.connect(lambda _=None: self.render_log())
    form.addRow("文本编码", self.encoding_combo)
    vbox.addWidget(param_group)

    view_group = QtWidgets.QGroupBox("显示设置")
    view_layout = QtWidgets.QHBoxLayout(view_group)
    view_layout.addWidget(QtWidgets.QLabel("接收显示"))
    self.view_mode_combo = QtWidgets.QComboBox()
    self.view_mode_combo.addItems(["HEX", "ASCII"])
    self.view_mode_combo.currentTextChanged.connect(self.render_log)
    view_layout.addWidget(self.view_mode_combo)
    vbox.addWidget(view_group)

    vbox.addStretch(1)
    hbox.addWidget(left_column, 1)
    return container

  def _create_hero_card(self) -> QtWidgets.QWidget:
    frame = QtWidgets.QFrame()
    frame.setObjectName("heroCard")
    layout = QtWidgets.QVBoxLayout(frame)
    layout.setContentsMargins(12, 12, 12, 12)
    layout.setSpacing(6)

    label = QtWidgets.QLabel()
    label.setAlignment(QtCore.Qt.AlignCenter)
    label.setMinimumHeight(260)
    if self._hero_pixmap:
      label.setPixmap(self._hero_pixmap.scaled(260, 360, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation))
    else:
      label.setText("请将主题图片放到\nserial_assistant/assets/fox.png")
      label.setWordWrap(True)
    layout.addWidget(label)

    caption = QtWidgets.QLabel("Dog Serial Com · Chunky Dog Theme")
    caption.setAlignment(QtCore.Qt.AlignCenter)
    caption.setStyleSheet("color: rgba(255,255,255,0.7); font-size: 12px;")
    layout.addWidget(caption)
    return frame

  def _build_terminal_panel(self) -> QtWidgets.QWidget:
    container = QtWidgets.QWidget()
    hbox = QtWidgets.QHBoxLayout(container)
    hbox.setSpacing(16)
    hbox.setContentsMargins(0, 0, 0, 0)

    receive_group = QtWidgets.QGroupBox("接收终端")
    recv_layout = QtWidgets.QVBoxLayout(receive_group)

    header = QtWidgets.QLabel("串口数据流")
    header.setFont(QtGui.QFont("JetBrains Mono", 14, QtGui.QFont.Bold))

    self.log_view = QtWidgets.QPlainTextEdit()
    self.log_view.setReadOnly(True)
    self.log_view.setPlaceholderText("等待串口数据...")

    self.clear_log_btn = QtWidgets.QPushButton("清空日志")
    self.clear_log_btn.clicked.connect(self.clear_log)
    self.save_log_btn = QtWidgets.QPushButton("保存日志")
    self.save_log_btn.clicked.connect(self.save_log)

    recv_layout.addWidget(header)
    recv_layout.addWidget(self.log_view, 1)
    log_controls = QtWidgets.QHBoxLayout()
    log_controls.addWidget(self.clear_log_btn)
    log_controls.addWidget(self.save_log_btn)
    log_controls.addStretch(1)
    recv_layout.addLayout(log_controls)

    send_group = self._build_send_group()

    hbox.addWidget(receive_group, 5)
    hbox.addWidget(send_group, 3)
    return container

  def _build_send_group(self) -> QtWidgets.QGroupBox:
    group = QtWidgets.QGroupBox("发送控制")
    layout = QtWidgets.QVBoxLayout(group)
    layout.setSpacing(12)

    settings_box = QtWidgets.QGroupBox("发送参数")
    settings_form = QtWidgets.QFormLayout(settings_box)

    self.send_format_combo = QtWidgets.QComboBox()
    self.send_format_combo.addItems(["ASCII", "HEX"])
    self.line_ending_combo = QtWidgets.QComboBox()
    self.line_ending_combo.addItems(["CR+LF (\\r\\n)", "LF (\\n)", "CR (\\r)", "无"])
    self.line_ending_combo.setCurrentIndex(0)
    settings_form.addRow("发送格式", self.send_format_combo)
    settings_form.addRow("结尾符", self.line_ending_combo)

    self.send_input = QtWidgets.QPlainTextEdit()
    self.send_input.setPlaceholderText("输入要发送的内容，支持 ASCII 或 HEX")
    self.send_input.setMaximumHeight(120)

    self.send_btn = QtWidgets.QPushButton("发送")
    self.send_btn.setProperty("class", "primary")
    self.send_btn.clicked.connect(self.send_data)
    self.send_btn.setEnabled(False)

    self.status_label = QtWidgets.QLabel("未连接")

    top_row = QtWidgets.QHBoxLayout()
    top_row.addWidget(self.status_label)
    top_row.addStretch(1)
    top_row.addWidget(self.send_btn)

    layout.addWidget(settings_box)
    layout.addWidget(QtWidgets.QLabel("立即发送"))
    layout.addWidget(self.send_input)
    layout.addLayout(top_row)
    layout.addWidget(self._build_preset_panel())
    return group

  def _build_preset_panel(self) -> QtWidgets.QWidget:
    container = QtWidgets.QGroupBox("预设循环发送")
    main_layout = QtWidgets.QHBoxLayout(container)
    main_layout.setSpacing(8)

    self.preset_list = QtWidgets.QListWidget()
    self.preset_list.currentRowChanged.connect(self.load_preset_to_form)
    self.preset_list.setMinimumWidth(160)
    self.preset_list.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
    self.preset_list.setAlternatingRowColors(True)
    self.preset_list.setStyleSheet("""
      QListWidget {
        background-color: rgba(3, 7, 18, 0.55);
        border: 1px solid rgba(94, 234, 212, 0.25);
        border-radius: 14px;
        padding: 8px;
        color: #E0FFF4;
      }
      QListWidget::item {
        padding: 8px;
        margin: 2px 0;
        border-radius: 10px;
      }
      QListWidget::item:selected {
        background-color: rgba(94, 234, 212, 0.2);
        color: #5EEAD4;
      }
    """)
    main_layout.addWidget(self.preset_list, 1)

    form_container = QtWidgets.QWidget()
    form_layout = QtWidgets.QFormLayout(form_container)
    form_layout.setFieldGrowthPolicy(QtWidgets.QFormLayout.ExpandingFieldsGrow)
    form_container.setStyleSheet("""
      QLineEdit, QPlainTextEdit, QSpinBox {
        background-color: rgba(5, 11, 20, 0.65);
        border: 1px solid rgba(255, 255, 255, 0.12);
        border-radius: 10px;
        padding: 6px;
        color: #E0FFF4;
      }
      QLabel {
        color: rgba(224, 255, 244, 0.85);
      }
    """)

    self.preset_name_edit = QtWidgets.QLineEdit()
    self.preset_payload_edit = QtWidgets.QPlainTextEdit()
    self.preset_payload_edit.setPlaceholderText("此预设要发送的内容……")
    self.preset_payload_edit.setFixedHeight(80)
    self.preset_interval_spin = QtWidgets.QSpinBox()
    self.preset_interval_spin.setRange(100, 600000)
    self.preset_interval_spin.setSuffix(" ms")
    self.preset_interval_spin.setValue(1000)

    form_layout.addRow("名称", self.preset_name_edit)
    form_layout.addRow("内容", self.preset_payload_edit)
    form_layout.addRow("间隔", self.preset_interval_spin)

    btn_row = QtWidgets.QHBoxLayout()
    self.add_preset_btn = QtWidgets.QPushButton("新增")
    self.add_preset_btn.clicked.connect(self.add_preset)
    self.save_preset_btn = QtWidgets.QPushButton("保存")
    self.save_preset_btn.clicked.connect(self.save_current_preset)
    self.remove_preset_btn = QtWidgets.QPushButton("删除")
    self.remove_preset_btn.clicked.connect(self.remove_selected_preset)
    self.loop_toggle_btn = QtWidgets.QPushButton("启动循环")
    self.loop_toggle_btn.clicked.connect(self.toggle_preset_loop)
    btn_row.addWidget(self.add_preset_btn)
    btn_row.addWidget(self.save_preset_btn)
    btn_row.addWidget(self.remove_preset_btn)
    btn_row.addStretch(1)
    btn_row.addWidget(self.loop_toggle_btn)

    form_layout.addRow(btn_row)
    main_layout.addWidget(form_container, 2)

    self.loop_timer = QtCore.QTimer(self)
    self.loop_timer.timeout.connect(self._handle_preset_timer)
    self.refresh_preset_list()
    return container

  def add_preset(self) -> None:
    preset = {
      "name": f"预设 {len(self.presets) + 1}",
      "content": "",
      "interval": 1000,
    }
    self.presets.append(preset)
    self.refresh_preset_list(select_last=True)

  def remove_selected_preset(self) -> None:
    row = self.preset_list.currentRow()
    if row < 0:
      return
    if self.active_preset_index == row:
      self.stop_preset_loop()
    del self.presets[row]
    self.refresh_preset_list()

  def save_current_preset(self) -> None:
    row = self.preset_list.currentRow()
    if row < 0 or row >= len(self.presets):
      return
    preset = self.presets[row]
    preset["name"] = self.preset_name_edit.text().strip() or f"预设 {row + 1}"
    preset["content"] = self.preset_payload_edit.toPlainText()
    preset["interval"] = self.preset_interval_spin.value()
    self.refresh_preset_list(select_index=row)

  def load_preset_to_form(self, row: int) -> None:
    if row < 0 or row >= len(self.presets):
      self.preset_name_edit.clear()
      self.preset_payload_edit.clear()
      self.preset_interval_spin.setValue(1000)
      return
    preset = self.presets[row]
    self.preset_name_edit.setText(preset["name"])
    self.preset_payload_edit.setPlainText(preset["content"])
    self.preset_interval_spin.setValue(preset["interval"])

  def refresh_preset_list(self, select_last: bool = False, select_index: int | None = None) -> None:
    self.preset_list.clear()
    for preset in self.presets:
      label = f"{preset['name']} ({preset['interval']} ms)"
      self.preset_list.addItem(label)
    if select_last and self.presets:
      self.preset_list.setCurrentRow(len(self.presets) - 1)
    elif select_index is not None:
      self.preset_list.setCurrentRow(select_index)

  def toggle_preset_loop(self) -> None:
    if self.loop_timer.isActive():
      self.stop_preset_loop()
      return
    row = self.preset_list.currentRow()
    if row < 0 or row >= len(self.presets):
      QtWidgets.QMessageBox.information(self, "循环发送", "请先选中一条预设。")
      return
    self.save_current_preset()
    interval = self.presets[row]["interval"]
    if interval <= 0:
      QtWidgets.QMessageBox.warning(self, "循环发送", "请输入有效的间隔（毫秒）。")
      return
    self.active_preset_index = row
    self.loop_timer.start(interval)
    self.loop_toggle_btn.setText("停止循环")

  def stop_preset_loop(self) -> None:
    if self.loop_timer:
      self.loop_timer.stop()
    self.active_preset_index = None
    if hasattr(self, "loop_toggle_btn"):
      self.loop_toggle_btn.setText("启动循环")

  def _handle_preset_timer(self) -> None:
    if self.active_preset_index is None:
      self.stop_preset_loop()
      return
    row = self.active_preset_index
    if row >= len(self.presets):
      self.stop_preset_loop()
      return
    self._send_preset_row(row)

  def _send_preset_row(self, row: int) -> None:
    preset = self.presets[row]
    text = preset["content"].strip()
    if not text:
      return
    fmt = self.send_format_combo.currentText()
    try:
      buffer = self._build_payload_from_text(text, fmt)
    except ValueError as exc:
      QtWidgets.QMessageBox.warning(self, "循环发送", str(exc))
      self.stop_preset_loop()
      return
    self._write_buffer(buffer)

  # Serial ------------------------------------------------------------
  def refresh_ports(self) -> None:
    self.port_combo.clear()
    ports = list_ports.comports()
    if not ports:
      self.port_combo.addItem("未发现串口")
      self.port_combo.setEnabled(False)
      return
    self.port_combo.setEnabled(True)
    for port in ports:
      display = f"{port.device} · {port.description}"
      self.port_combo.addItem(display, port.device)

  def toggle_connection(self) -> None:
    if self.serial and self.serial.is_open:
      self.disconnect_serial()
    else:
      self.connect_serial()

  def connect_serial(self) -> None:
    port = self.port_combo.currentData()
    if not port:
      QtWidgets.QMessageBox.warning(self, "串口", "请选择一个可用端口")
      return
    try:
      self.serial = serial.Serial(
        port=port,
        baudrate=int(self.baud_combo.currentText()),
        bytesize=int(self.data_bits_combo.currentText()),
        parity=PARITY_MAP[self.parity_combo.currentText()],
        stopbits=STOP_BITS_MAP[self.stop_bits_combo.currentText()],
        timeout=0.1,
        write_timeout=1,
      )
    except serial.SerialException as exc:
      QtWidgets.QMessageBox.critical(self, "串口", f"无法打开串口: {exc}")
      self.serial = None
      return

    self.reader_thread = SerialReader(self.serial)
    self.reader_thread.data_received.connect(self.handle_incoming_data)
    self.reader_thread.error_occurred.connect(self.handle_serial_error)
    self.reader_thread.start()

    self.connect_btn.setText("断开")
    self.send_btn.setEnabled(True)
    self.status_label.setText(f"已连接：{port}")
    self.statusBar().showMessage(f"已连接 {port}")

  def disconnect_serial(self) -> None:
    self.send_btn.setEnabled(False)
    self.connect_btn.setText("连接")
    self.status_label.setText("未连接")
    self.statusBar().showMessage("未连接")
    self.stop_preset_loop()

    if self.reader_thread:
      self.reader_thread.stop()
      self.reader_thread = None
    if self.serial:
      try:
        self.serial.close()
      except serial.SerialException:
        pass
      self.serial = None

  def handle_serial_error(self, message: str) -> None:
    self.append_log("ERR", message.encode("utf-8", errors="ignore"))
    self.disconnect_serial()
    QtWidgets.QMessageBox.warning(self, "串口错误", message)

  def handle_incoming_data(self, data: bytes) -> None:
    self.append_log("RX", data)

  def current_encoding(self) -> str:
    if hasattr(self, "encoding_combo") and self.encoding_combo is not None:
      return self.encoding_combo.currentData() or "auto"
    return "auto"

# Logging -----------------------------------------------------------
  def append_log(self, direction: str, payload: bytes) -> None:
    entry = LogEntry(datetime.now(), direction, payload)
    self.log_entries.append(entry)
    self._append_entry_to_view(entry)

  def _append_entry_to_view(self, entry: LogEntry) -> None:
    fmt = self.view_mode_combo.currentText()
    text = self._format_payload(entry.payload, fmt)
    timestamp = entry.timestamp.strftime("%H:%M:%S")
    prefix = "→" if entry.direction == "TX" else ("←" if entry.direction == "RX" else "⚠")
    self.log_view.appendPlainText(f"[{timestamp}] {prefix} {text}")

  def save_log(self) -> None:
    if not self.log_entries:
      QtWidgets.QMessageBox.information(self, "保存日志", "当前没有可保存的日志。")
      return
    file_path, _ = QtWidgets.QFileDialog.getSaveFileName(
      self,
      "保存串口日志",
      str(Path(self._last_save_dir) / "serial-log.txt"),
      "文本文件 (*.txt);;所有文件 (*.*)",
    )
    if not file_path:
      return
    self._last_save_dir = str(Path(file_path).parent)
    target_encoding = "utf-8"
    try:
      with open(file_path, "w", encoding=target_encoding, newline="\n") as fh:
        for entry in self.log_entries:
          timestamp = entry.timestamp.strftime("%Y-%m-%d %H:%M:%S")
          ascii_view = self._format_payload(entry.payload, "ASCII")
          hex_view = " ".join(f"{b:02X}" for b in entry.payload)
          fh.write(f"[{timestamp}] {entry.direction} HEX: {hex_view} | TXT: {ascii_view}\n")
      QtWidgets.QMessageBox.information(self, "保存日志", f"日志已保存到:\n{file_path}")
    except OSError as exc:
      QtWidgets.QMessageBox.critical(self, "保存失败", str(exc))

  def render_log(self) -> None:
    self.log_view.clear()
    fmt = self.view_mode_combo.currentText()
    for entry in self.log_entries:
      timestamp = entry.timestamp.strftime("%H:%M:%S")
      prefix = "→" if entry.direction == "TX" else ("←" if entry.direction == "RX" else "⚠")
      text = self._format_payload(entry.payload, fmt)
      self.log_view.appendPlainText(f"[{timestamp}] {prefix} {text}")

  def clear_log(self) -> None:
    self.log_entries.clear()
    self.log_view.clear()

  def _decode_payload(self, payload: bytes) -> str:
    encoding = self.current_encoding()
    if encoding != "auto":
      try:
        return payload.decode(encoding)
      except (UnicodeDecodeError, LookupError):
        return payload.decode(encoding, errors="replace")

    if from_bytes:
      try:
        result = from_bytes(payload, steps=3)
        best = result.best()
        if best:
          return str(best)
      except Exception:
        pass
    for enc in ENCODING_PRIORITY:
      try:
        return payload.decode(enc)
      except UnicodeDecodeError:
        continue
    return payload.decode(ENCODING_PRIORITY[0], errors="replace")

  def _format_payload(self, payload: bytes, mode: str) -> str:
    if mode == "HEX":
      return " ".join(f"{b:02X}" for b in payload)
    decoded = self._decode_payload(payload)
    return "".join(ch if ord(ch) >= 32 or ch in "\r\n\t" else "·" for ch in decoded)

  # Sending -----------------------------------------------------------
  def send_data(self) -> None:
    if not self.serial or not self.serial.is_open:
      return
    raw_text = self.send_input.toPlainText().strip()
    if not raw_text:
      return
    try:
      payload = self._build_payload_from_text(raw_text, self.send_format_combo.currentText())
    except ValueError as exc:
      QtWidgets.QMessageBox.warning(self, "发送", str(exc))
      return

    if self._write_buffer(payload):
      self.send_input.clear()

  def _write_buffer(self, payload: bytes) -> bool:
    if not self.serial or not self.serial.is_open:
      return False
    try:
      self.serial.write(payload)
      self.serial.flush()
      self.append_log("TX", payload)
      return True
    except serial.SerialException as exc:
      QtWidgets.QMessageBox.critical(self, "发送失败", str(exc))
      self.disconnect_serial()
      return False

  def _build_payload_from_text(self, text: str, fmt: str, apply_line_ending: bool = True) -> bytes:
    if fmt.upper() == "HEX":
      stripped = "".join(text.split())
      if len(stripped) % 2 != 0:
        raise ValueError("HEX 数据长度必须为偶数")
      try:
        data = bytes.fromhex(stripped)
      except ValueError as exc:
        raise ValueError("HEX 数据包含非法字符") from exc
      return data

    ending = ""
    if apply_line_ending:
      index = self.line_ending_combo.currentIndex()
      ending = self._line_endings[index] if 0 <= index < len(self._line_endings) else ""

    return self._encode_text(text + ending)

  def _encode_text(self, text: str) -> bytes:
    encoding = self.current_encoding()
    if encoding != "auto":
      try:
        return text.encode(encoding)
      except (UnicodeEncodeError, LookupError):
        return text.encode(encoding, errors="replace")

    for enc in ENCODING_PRIORITY:
      try:
        return text.encode(enc)
      except UnicodeEncodeError:
        continue
    return text.encode("utf-8", errors="replace")


def main() -> int:
  app = QtWidgets.QApplication(sys.argv)
  QtWidgets.QApplication.setApplicationName("Dog Serial Com")
  window = DogSerialWindow()
  window.show()
  return app.exec()


if __name__ == "__main__":
  raise SystemExit(main())
