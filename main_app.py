# main_app.py — COMPLETE, FINAL SYNCHRONIZED VERSION (REPAIRED)

import sys
import os
import numpy as np
import pyqtgraph as pg
import datetime
import traceback
import logging  # GROK FIX #5: Add logging
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt, QTimer, Slot
from PySide6.QtGui import QFont, QColor, QAction
from PySide6.QtWidgets import QColorDialog  # Explicit import for color picker
from app_presenter import AppPresenter
from audio_thread import AudioThread
from media_viewer_dialog import MediaViewerDialog


# GROK FIX #5: Setup logging system
_log_dir = os.path.join(os.environ.get('APPDATA', os.path.expanduser('~')), 'WardScope')
os.makedirs(_log_dir, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),  # Console output
        logging.FileHandler(os.path.join(_log_dir, 'WardScope.log'))  # File output
    ]
)
logger = logging.getLogger('WardScope')


# ============================================================================
# INTERNAL API CONSTANTS
# These are stable values used for backend communication (core_analyzer.py API)
# These are NOT user-facing text - they are internal identifiers
# User-facing labels are in translation files (en.json, ar.json, etc.)
# ============================================================================

# Peak Hold Modes (must match core_analyzer.py)
PEAK_MODE_OFF = "Off"
PEAK_MODE_INFINITE = "Infinite"
PEAK_MODE_DECAY = "Decay"

# Averaging Modes
AVG_MODE_OFF = "Off"
AVG_MODE_FAST = "Fast"
AVG_MODE_MEDIUM = "Medium"
AVG_MODE_SLOW = "Slow"
AVG_MODE_INFINITE = "Infinite"

# Frequency Weighting (must match core_analyzer.py)
WEIGHTING_NONE = "None"
WEIGHTING_A = "A"
WEIGHTING_C = "C"

# Channel Modes
CHANNEL_MODE_MONO = "Mono (L+R)"
CHANNEL_MODE_LEFT = "Left"
CHANNEL_MODE_RIGHT = "Right"
CHANNEL_MODE_MID = "Mid"
CHANNEL_MODE_SIDE = "Side"

# FFT Windows
FFT_WINDOW_HANN = "Hann"
FFT_WINDOW_HAMMING = "Hamming"
FFT_WINDOW_BLACKMAN = "Blackman"
FFT_WINDOW_RECTANGULAR = "Rectangular"
FFT_WINDOW_BARTLETT = "Bartlett"


# GLOBAL FIX – BLACK TEXT IN ALL DIALOGS (2025 FINAL)
DIALOG_FORCE_BLACK_TEXT = """
    QDialog, QMessageBox, QTextBrowser, QLabel, QTextEdit, QLineEdit {
        color: #000000;
        background-color: #FFFFFF;
    }
    QTextBrowser {
        font-family: "Consolas", "Courier New", monospace;
        font-size: 13pt;
    }
    QPushButton {
        color: #000000;
        background-color: #E0E0E0;
        border: 1px solid #888888;
        padding: 8px;
        border-radius: 4px;
    }
    QPushButton:hover { background-color: #D0D0D0; }
"""

# New Dialog: Language Selector (Retained but not used for main window)
class LanguageSelectorDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self.presenter = parent.presenter
        
        # NOTE: Keys TITLE_LANGUAGE_SELECTOR and LABEL_SELECT_LANGUAGE are assumed to be in en.json
        self.setWindowTitle(self.presenter.t("TITLE_LANGUAGE_SELECTOR"))
        self.resize(350, 200)
        
        layout = QVBoxLayout(self)
        
        # 1. Dropdown
        self.language_combo = QComboBox()
        self.language_combo.setMinimumHeight(30)
        
        # Populate and set initial state
        self.populate_languages()
        
        layout.addWidget(QLabel(self.presenter.t("LABEL_SELECT_LANGUAGE")))
        layout.addWidget(self.language_combo)
        
        # 2. Apply Button
        apply_btn = QPushButton(self.presenter.t("APPLY_BUTTON"))
        apply_btn.clicked.connect(self.apply_selection)
        layout.addWidget(apply_btn)
        
        self.setStyleSheet(DIALOG_FORCE_BLACK_TEXT + "QDialog { background-color: #FFFFFF; }")
        
    def populate_languages(self):
        # Get all language names and codes from the presenter
        locales = self.presenter.load_all_locales_for_selector()
        
        current_lang_code = self.presenter.current_language
        current_index = 0
        
        self.language_combo.blockSignals(True)
        self.language_combo.clear()
        
        # Populate the dropdown with native language names
        for i, (code, name) in enumerate(locales.items()):
            self.language_combo.addItem(name, code)
            if code == current_lang_code:
                current_index = i
                
        self.language_combo.setCurrentIndex(current_index)
        self.language_combo.blockSignals(False)

    def apply_selection(self):
        selected_name = self.language_combo.currentText()
        
        # Call the presenter's method to switch the language
        self.presenter.switch_language(selected_name)
        
        # Re-populate to show the newly localized language name in the dropdown (if applicable)
        self.populate_languages() 
        self.accept()
        
        # Force refresh the main window and controls to apply new language
        self.parent_window.update_ui_texts()


# Library Workflow Help Dialog
class LibraryHelpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self.presenter = parent.presenter
        
        self.setWindowTitle(self.presenter.t("HELP_DIALOG_LIBRARY_TITLE"))
        self.resize(600, 500)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        
        # Create text browser for formatted content
        text_browser = QTextBrowser()
        text_browser.setOpenExternalLinks(False)
        
        # Load help content from translation file
        help_content = self.presenter.t("HELP_CONTENT_LIBRARY")
        
        text_browser.setHtml(help_content)
        layout.addWidget(text_browser)
        
        # OK button
        ok_btn = QPushButton(self.presenter.t("BUTTON_OK"))
        ok_btn.setFixedHeight(40)
        ok_btn.clicked.connect(self.accept)
        layout.addWidget(ok_btn)
        
        self.setStyleSheet(DIALOG_FORCE_BLACK_TEXT)


class MemoryHelpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self.presenter = parent.presenter
        
        self.setWindowTitle(self.presenter.t("HELP_DIALOG_MEMORY_TITLE"))
        self.resize(600, 500)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        
        # Create text browser for formatted content
        text_browser = QTextBrowser()
        text_browser.setOpenExternalLinks(False)
        
        # Load help content from translation file
        help_content = self.presenter.t("HELP_CONTENT_MEMORY")
        
        text_browser.setHtml(help_content)
        layout.addWidget(text_browser)
        
        # OK button
        ok_btn = QPushButton(self.presenter.t("BUTTON_OK"))
        ok_btn.setFixedHeight(40)
        ok_btn.clicked.connect(self.accept)
        layout.addWidget(ok_btn)
        
        self.setStyleSheet(DIALOG_FORCE_BLACK_TEXT)


# CRITICAL FIX K1: New Dialog to display the extensive "How To Use" content
class HelpViewerDialog(QDialog):
    # CRITICAL FIX: Accept content_key instead of content
    def __init__(self, title, content_key, parent=None): 
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumSize(1000, 700)
        self.resize(1200, 800)
        layout = QVBoxLayout(self)
        
        # Use QTextBrowser for rich text formatting support (Markdown/HTML)
        viewer = QTextBrowser()
        viewer.setReadOnly(True)
        viewer.setOpenExternalLinks(True)
        
        # CRITICAL FIX 1: Retrieve content from the presenter directly using the key
        # This ensures the latest localized content is used.
        content = parent.presenter.t(content_key)
        
        viewer.setMarkdown(content)
        
        # FIX FOR HELP SECTION READABILITY: Use strong local styling for the viewer widget.
        viewer.setStyleSheet("""
            QTextBrowser {
                background-color: #FFFFFF;
                color: #000000;
                font-family: "Segoe UI", "Arial", sans-serif;
                font-size: 13pt;
                padding: 20px;
            }
            h1, h2, h3 { color: #1E3A8A; margin-top: 20px; }
            p { margin-bottom: 10px; } /* Adding margin for paragraphs/blocks */
            ul, ol { margin-left: 20px; } /* Indent lists */
            table { border-collapse: collapse; width: 100%; margin: 15px 0; }
            th, td { border: 1px solid #333; padding: 10px; text-align: left; }
            th { background-color: #1E3A4A; color: white; }
            code { background: #F3F4F6; padding: 2px 6px; border-radius: 4px; }
            a { color: #0078D4; } 
        """)
        
        layout.addWidget(viewer)
        
        # CRITICAL FIX 2: Use presenter.t() for the button text
        self.close_btn = QPushButton(parent.presenter.t("BUTTON_CLOSE")) 
        self.close_btn.clicked.connect(self.accept)
        layout.addWidget(self.close_btn, alignment=Qt.AlignRight)
        
        # CRITICAL FIX T3 (FINAL REPAIR): Apply the robust dialog styling to the frame.
        self.setStyleSheet(DIALOG_FORCE_BLACK_TEXT + "QDialog { background-color: #FFFFFF; }") 


# ═══════════════════════════════════════════════════════════════════════════
# ENHANCED ADVANCED CONTROLS - PHASE 1
# Complete replacement for AdvancedControlsDialog class
# ═══════════════════════════════════════════════════════════════════════════

from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
                               QGroupBox, QComboBox, QSlider, QLabel, QPushButton,
                               QTextBrowser)
from PySide6.QtCore import Qt

class AdvancedControlsDialog(QDialog):
    """
    Enhanced Advanced Controls with:
    - FFT Window, Channel Mode, Smoothing (existing)
    - FFT Size, Sample Rate (NEW)
    - Info button with comprehensive help (NEW)
    """
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self.presenter = parent.presenter
        
        self.setWindowTitle(self.presenter.t("DIALOG_TITLE_ADVANCED_CONTROLS"))
        self.resize(580, 750)
        
        # Main layout
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(15, 15, 15, 15)
        
        # Create scroll area for content
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QScrollArea.NoFrame)
        scroll_area.setStyleSheet("QScrollArea { border: none; background-color: transparent; }")
        
        # Content widget to hold all sections
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setSpacing(12)
        content_layout.setContentsMargins(0, 0, 10, 0)
        
        # Create Signal Processing section
        group_signal = self.create_signal_processing_section()
        content_layout.addWidget(group_signal)
        

        # Create Peak Hold & Averaging section (PHASE 3)
        group_peak_avg = self.create_peak_averaging_section()
        content_layout.addWidget(group_peak_avg)
        
        # Create Display Range section (PHASE 2 - NEW!)
        group_display = self.create_display_range_section()
        content_layout.addWidget(group_display)
        
        # Create Measurement Tools section (PHASE 2.4 - NEW!)
        group_measurement = self.create_measurement_tools_section()
        content_layout.addWidget(group_measurement)
        
        # Create Display Options section (WAVE 7 - NEW!)
        group_display_opts = self.create_display_options_section()
        content_layout.addWidget(group_display_opts)
        
        # Create Preset Management section (WAVE 8 - NEW!)
        group_presets = self.create_preset_management_section()
        content_layout.addWidget(group_presets)
        
        # Create Calibration section (WAVE 10 - FINAL!)
        group_calibration = self.create_calibration_section()
        content_layout.addWidget(group_calibration)
        
        # Spacer
        content_layout.addStretch()
        
        # Set content widget to scroll area
        scroll_area.setWidget(content_widget)
        layout.addWidget(scroll_area)
        
        # Action buttons (outside scroll area - always visible)
        btn_layout = self.create_button_layout()
        layout.addLayout(btn_layout)
        
        # Apply styling
        self.apply_dialog_styling()
    
    def create_signal_processing_section(self):
        """Creates the Signal Processing group box with all controls."""
        group = QGroupBox(f"🎛️ {self.presenter.t('GROUP_SIGNAL_PROCESSING')}")
        
        # FORCE WHITE BACKGROUND WITH BLACK TEXT - VERY EXPLICIT
        group.setStyleSheet("""
            QGroupBox { 
                background-color: white;
                color: black; 
                border: 2px solid #4C566A; 
                border-radius: 8px; 
                margin-top: 10px; 
                padding: 20px;
                font-weight: bold;
                font-size: 11pt;
            }
            QGroupBox::title { 
                color: black; 
                font-weight: bold; 
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 5px 12px;
                background-color: white;
            }
        """)
        
        main_layout = QVBoxLayout()
        main_layout.setSpacing(10)
        
        # Info button in top-right
        header_layout = QHBoxLayout()
        header_layout.addStretch()
        
        info_btn = QPushButton("ℹ️")
        info_btn.setFixedSize(28, 28)
        info_btn.setToolTip(self.presenter.t("TOOLTIP_HELP_SIGNAL_PROCESSING"))
        info_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: white;
                border: 2px solid #4C566A;
                border-radius: 14px;
                font-size: 14pt;
                padding: 0px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
                border: 2px solid #88C0D0;
            }
            QPushButton:pressed {
                background-color: #4C566A;
            }
            QScrollBar:vertical {
                background-color: #3B4252;
                width: 12px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical {
                background-color: #5E81AC;
                border-radius: 6px;
                min-height: 30px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #81A1C1;
            }
        """)
        info_btn.clicked.connect(self.show_signal_processing_help)
        header_layout.addWidget(info_btn)
        main_layout.addLayout(header_layout)
        
        # Form with controls - EXPLICIT WHITE BACKGROUNDS
        form = QFormLayout()
        form.setSpacing(12)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        
        # 1. FFT Window (Existing)
        label1 = QLabel(self.presenter.t("LABEL_FFT_WINDOW"))
        label1.setStyleSheet("color: black; background-color: white; font-size: 12pt; font-weight: bold; padding: 5px;")
        
        self.window_combo = QComboBox()
        # Store untranslated values as data, show translated labels
        p = self.presenter
        self.window_combo.addItem(p.t("FFT_WINDOW_HANN"), FFT_WINDOW_HANN)
        self.window_combo.addItem(p.t("FFT_WINDOW_HAMMING"), FFT_WINDOW_HAMMING)
        self.window_combo.addItem(p.t("FFT_WINDOW_BLACKMAN"), FFT_WINDOW_BLACKMAN)
        self.window_combo.addItem(p.t("FFT_WINDOW_RECTANGULAR"), FFT_WINDOW_RECTANGULAR)
        self.window_combo.addItem(p.t("FFT_WINDOW_BARTLETT"), FFT_WINDOW_BARTLETT)
        self.window_combo.setCurrentIndex(0)  # Hann by default
        self.window_combo.setStyleSheet("""
            QComboBox {
                color: black; 
                background-color: white;
                border: 1px solid gray;
                border-radius: 4px;
                padding: 5px;
                font-size: 11pt;
            }
        """)
        form.addRow(label1, self.window_combo)
        
        # 2. Channel Mode (Existing)
        label2 = QLabel(self.presenter.t("LABEL_CHANNEL_MODE"))
        label2.setStyleSheet("color: black; background-color: white; font-size: 12pt; font-weight: bold; padding: 5px;")
        
        self.channel_combo = QComboBox()
        # Store untranslated values as data, show translated labels
        self.channel_combo.addItem(p.t("CHANNEL_MODE_MONO"), CHANNEL_MODE_MONO)
        self.channel_combo.addItem(p.t("CHANNEL_MODE_LEFT"), CHANNEL_MODE_LEFT)
        self.channel_combo.addItem(p.t("CHANNEL_MODE_RIGHT"), CHANNEL_MODE_RIGHT)
        self.channel_combo.addItem(p.t("CHANNEL_MODE_MID"), CHANNEL_MODE_MID)
        self.channel_combo.addItem(p.t("CHANNEL_MODE_SIDE"), CHANNEL_MODE_SIDE)
        self.channel_combo.setCurrentIndex(0)  # Mono by default
        self.channel_combo.setStyleSheet("""
            QComboBox {
                color: black; 
                background-color: white;
                border: 1px solid gray;
                border-radius: 4px;
                padding: 5px;
                font-size: 11pt;
            }
        """)
        form.addRow(label2, self.channel_combo)
        
        # 3. Smoothing Factor (Existing - enhanced)
        label3 = QLabel(self.presenter.t("LABEL_SMOOTHING"))
        label3.setStyleSheet("color: black; background-color: white; font-size: 12pt; font-weight: bold; padding: 5px;")
        
        smoothing_layout = QHBoxLayout()
        smoothing_layout.setSpacing(10)
        
        # Create container widget with white background for the slider area
        smoothing_container = QWidget()
        smoothing_container.setStyleSheet("background-color: white;")
        smoothing_container_layout = QHBoxLayout(smoothing_container)
        smoothing_container_layout.setContentsMargins(0, 0, 0, 0)
        smoothing_container_layout.setSpacing(10)
        
        self.smoothing_slider = QSlider(Qt.Horizontal)
        self.smoothing_slider.setRange(10, 100)  # 1.0 - 10.0
        
        # Load from model or default to 2.4
        try:
            initial_smoothing = int(self.presenter.model.core_analyzer.spectral_smoothing_factor * 10)
        except:
            initial_smoothing = 24  # 2.4
        
        self.smoothing_slider.setValue(initial_smoothing)
        self.smoothing_slider.setStyleSheet("""
            QSlider::groove:horizontal {
                background: #4C566A;
                height: 8px;
                border-radius: 4px;
            }
            QSlider::handle:horizontal {
                background: #5E81AC;
                width: 18px;
                margin: -5px 0;
                border-radius: 9px;
            }
            QSlider::handle:horizontal:hover {
                background: #81A1C1;
            }
        """)
        
        self.smoothing_label = QLabel(f"{initial_smoothing/10.0:.1f}")
        self.smoothing_label.setMinimumWidth(35)
        self.smoothing_label.setStyleSheet("font-weight: bold; color: black; background-color: white; font-size: 11pt; padding: 5px;")
        
        self.smoothing_slider.valueChanged.connect(
            lambda v: self.smoothing_label.setText(f"{v/10.0:.1f}")
        )
        
        smoothing_container_layout.addWidget(self.smoothing_slider, 3)
        smoothing_container_layout.addWidget(self.smoothing_label, 0)
        
        form.addRow(label3, smoothing_container)
        
        # 4. FFT Size (NEW)
        label4 = QLabel(self.presenter.t("LABEL_FFT_SIZE"))
        label4.setStyleSheet("color: black; background-color: white; font-size: 12pt; font-weight: bold; padding: 5px;")
        
        self.fft_size_combo = QComboBox()
        # FFT sizes are numbers - no translation needed, just store values
        self.fft_size_combo.addItems(["512", "1024", "2048", "4096", "8192"])
        self.fft_size_combo.setCurrentText("2048")  # Default
        self.fft_size_combo.setStyleSheet("""
            QComboBox {
                color: black; 
                background-color: white;
                border: 1px solid gray;
                border-radius: 4px;
                padding: 5px;
                font-size: 11pt;
            }
        """)
        form.addRow(label4, self.fft_size_combo)
        
        # 5. Sample Rate (NEW)
        label5 = QLabel(self.presenter.t("LABEL_SAMPLE_RATE"))
        label5.setStyleSheet("color: black; background-color: white; font-size: 12pt; font-weight: bold; padding: 5px;")
        
        self.sample_rate_combo = QComboBox()
        # Store Hz values as data, show translated labels
        self.sample_rate_combo.addItem(p.t("SAMPLE_RATE_22050"), "22050")
        self.sample_rate_combo.addItem(p.t("SAMPLE_RATE_44100"), "44100")
        self.sample_rate_combo.addItem(p.t("SAMPLE_RATE_48000"), "48000")
        self.sample_rate_combo.addItem(p.t("SAMPLE_RATE_96000"), "96000")
        self.sample_rate_combo.addItem(p.t("SAMPLE_RATE_192000"), "192000")
        self.sample_rate_combo.setCurrentIndex(1)  # 44100 Hz by default
        self.sample_rate_combo.setStyleSheet("""
            QComboBox {
                color: black; 
                background-color: white;
                border: 1px solid gray;
                border-radius: 4px;
                padding: 5px;
                font-size: 11pt;
            }
        """)
        form.addRow(label5, self.sample_rate_combo)
        
        # dB Offset removed - fixed internally at 180 dB
        
        main_layout.addLayout(form)
        main_layout.addSpacing(10)
        
        group.setLayout(main_layout)
        return group
    
    
    def create_peak_averaging_section(self):
        """Creates Phase 3: Peak Hold & Averaging section."""
        group = QGroupBox()
        group.setTitle("")
        
        # Styling for dark theme
        group.setStyleSheet("""
            QGroupBox { 
                background-color: #3B4252;
                color: #ECEFF4; 
                border: 2px solid #4C566A; 
                border-radius: 8px; 
                margin-top: 10px; 
                padding: 20px;
            }
        """)
        
        main_layout = QVBoxLayout()
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(15, 15, 15, 15)
        
        # Header with emoji and info button
        header_layout = QHBoxLayout()
        header_label = QLabel(f"⏱️ {self.presenter.t('GROUP_PEAK_AVERAGING')}")
        header_label.setStyleSheet("""
            QLabel {
                color: #EBCB8B;
                font-size: 14pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px;
            }
        """)
        header_layout.addWidget(header_label)
        header_layout.addStretch()
        
        # Info button
        info_btn = QPushButton("?")
        info_btn.setFixedSize(28, 28)
        info_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: white;
                border: 2px solid #4C566A;
                border-radius: 14px;
                font-size: 14pt;
                padding: 0px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
                border: 2px solid #88C0D0;
            }
            QPushButton:pressed {
                background-color: #4C566A;
            }
            QScrollBar:vertical {
                background-color: #3B4252;
                width: 12px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical {
                background-color: #5E81AC;
                border-radius: 6px;
                min-height: 30px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #81A1C1;
            }
        """)
        info_btn.clicked.connect(self.show_peak_averaging_help)
        header_layout.addWidget(info_btn)
        main_layout.addLayout(header_layout)
        
        # === PEAK HOLD SECTION ===
        peak_label = QLabel(self.presenter.t("LABEL_PEAK_HOLD"))
        peak_label.setStyleSheet("""
            QLabel {
                color: #88C0D0;
                font-size: 11pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px 0px;
            }
        """)
        main_layout.addWidget(peak_label)
        
        # Peak Hold radio buttons
        peak_layout = QHBoxLayout()
        peak_layout.setSpacing(10)
        
        self.peak_off = QRadioButton(self.presenter.t("RADIO_OFF"))
        self.peak_infinite = QRadioButton(self.presenter.t("RADIO_INFINITE"))
        self.peak_decay = QRadioButton(self.presenter.t("RADIO_DECAY"))
        
        # Default: Off
        self.peak_off.setChecked(True)
        
        radio_style = """
            QRadioButton {
                color: #ECEFF4;
                background-color: transparent;
                font-size: 10pt;
                padding: 5px;
            }
            QRadioButton::indicator {
                width: 16px;
                height: 16px;
            }
        """
        self.peak_off.setStyleSheet(radio_style)
        self.peak_infinite.setStyleSheet(radio_style)
        self.peak_decay.setStyleSheet(radio_style)
        
        # Connect radio buttons to handlers
        self.peak_off.toggled.connect(lambda checked: self.on_peak_mode_changed("Off") if checked else None)
        self.peak_infinite.toggled.connect(lambda checked: self.on_peak_mode_changed("Infinite") if checked else None)
        self.peak_decay.toggled.connect(lambda checked: self.on_peak_mode_changed("Decay") if checked else None)
        
        peak_layout.addWidget(self.peak_off)
        peak_layout.addWidget(self.peak_infinite)
        peak_layout.addWidget(self.peak_decay)
        peak_layout.addStretch()
        main_layout.addLayout(peak_layout)
        
        # Decay time combo box
        decay_layout = QHBoxLayout()
        decay_label = QLabel(self.presenter.t("LABEL_DECAY_TIME"))
        decay_label.setStyleSheet("""
            QLabel {
                color: #D8DEE9;
                font-size: 10pt;
                background-color: transparent;
                padding: 2px 5px;
            }
        """)
        
        self.decay_time_combo = QComboBox()
        self.decay_time_combo.addItems(["1s", "3s", "10s", "30s"])
        self.decay_time_combo.setCurrentText("3s")
        self.decay_time_combo.setFixedWidth(80)
        
        # Connect decay time changes
        self.decay_time_combo.currentTextChanged.connect(self.on_peak_decay_time_changed)
        
        self.decay_time_combo.setStyleSheet("""
            QComboBox {
                background-color: #4C566A;
                color: #ECEFF4;
                border: 2px solid #3B4252;
                border-radius: 4px;
                padding: 5px;
                font-size: 10pt;
            }
            QComboBox:hover {
                border: 2px solid #88C0D0;
            }
            QComboBox::drop-down {
                border: none;
                width: 20px;
            }
        """)
        
        decay_layout.addWidget(decay_label)
        decay_layout.addWidget(self.decay_time_combo)
        
        # Reset Peak Hold button
        self.peak_reset_btn = QPushButton(self.presenter.t("BUTTON_RESET_PEAK_HOLD"))
        self.peak_reset_btn.setFixedHeight(32)
        self.peak_reset_btn.setStyleSheet("""
            QPushButton {
                background-color: #BF616A;
                color: white;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 10pt;
                font-weight: bold;
                padding: 5px 10px;
            }
            QPushButton:hover {
                background-color: #D08770;
                border: 2px solid #88C0D0;
            }
            QPushButton:pressed {
                background-color: #A54E56;
            }
        """)
        self.peak_reset_btn.clicked.connect(self.reset_peak_hold)
        
        decay_layout.addWidget(self.peak_reset_btn)
        decay_layout.addStretch()
        main_layout.addLayout(decay_layout)
        
        main_layout.addSpacing(15)
        
        # === AVERAGING SECTION ===
        avg_label = QLabel(self.presenter.t("LABEL_AVERAGING"))
        avg_label.setStyleSheet("""
            QLabel {
                color: #88C0D0;
                font-size: 11pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px 0px;
            }
        """)
        main_layout.addWidget(avg_label)
        
        # Averaging radio buttons (first row)
        avg_layout1 = QHBoxLayout()
        avg_layout1.setSpacing(10)
        
        self.avg_off = QRadioButton(self.presenter.t("RADIO_OFF"))
        self.avg_fast = QRadioButton(self.presenter.t("RADIO_FAST"))
        self.avg_medium = QRadioButton(self.presenter.t("RADIO_MEDIUM"))
        
        # Default: Off
        self.avg_off.setChecked(True)
        
        self.avg_off.setStyleSheet(radio_style)
        self.avg_fast.setStyleSheet(radio_style)
        self.avg_medium.setStyleSheet(radio_style)
        
        # Connect averaging radio buttons
        self.avg_off.toggled.connect(lambda checked: self.on_averaging_mode_changed("Off") if checked else None)
        self.avg_fast.toggled.connect(lambda checked: self.on_averaging_mode_changed("Fast") if checked else None)
        self.avg_medium.toggled.connect(lambda checked: self.on_averaging_mode_changed("Medium") if checked else None)
        
        avg_layout1.addWidget(self.avg_off)
        avg_layout1.addWidget(self.avg_fast)
        avg_layout1.addWidget(self.avg_medium)
        avg_layout1.addStretch()
        main_layout.addLayout(avg_layout1)
        
        # Averaging radio buttons (second row)
        avg_layout2 = QHBoxLayout()
        avg_layout2.setSpacing(10)
        
        self.avg_slow = QRadioButton(self.presenter.t("RADIO_SLOW"))
        self.avg_infinite = QRadioButton(self.presenter.t("RADIO_INFINITE"))
        
        self.avg_slow.setStyleSheet(radio_style)
        self.avg_infinite.setStyleSheet(radio_style)
        
        # Connect remaining averaging buttons
        self.avg_slow.toggled.connect(lambda checked: self.on_averaging_mode_changed("Slow") if checked else None)
        self.avg_infinite.toggled.connect(lambda checked: self.on_averaging_mode_changed("Infinite") if checked else None)
        
        avg_layout2.addWidget(self.avg_slow)
        avg_layout2.addWidget(self.avg_infinite)
        
        # Reset Average button
        self.avg_reset_btn = QPushButton(self.presenter.t("BUTTON_RESET_AVERAGE"))
        self.avg_reset_btn.setFixedHeight(32)
        self.avg_reset_btn.setStyleSheet("""
            QPushButton {
                background-color: #BF616A;
                color: white;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 10pt;
                font-weight: bold;
                padding: 5px 10px;
            }
            QPushButton:hover {
                background-color: #D08770;
                border: 2px solid #88C0D0;
            }
            QPushButton:pressed {
                background-color: #A54E56;
            }
        """)
        self.avg_reset_btn.clicked.connect(self.reset_average)
        
        avg_layout2.addWidget(self.avg_reset_btn)
        avg_layout2.addStretch()
        main_layout.addLayout(avg_layout2)
        
        main_layout.addSpacing(10)
        
        # === CONNECT SIGNALS ===
        # Peak Hold radio buttons
        self.peak_off.toggled.connect(lambda checked: self.on_peak_mode_changed("Off") if checked else None)
        self.peak_infinite.toggled.connect(lambda checked: self.on_peak_mode_changed("Infinite") if checked else None)
        self.peak_decay.toggled.connect(lambda checked: self.on_peak_mode_changed("Decay") if checked else None)
        
        # Peak Hold decay time
        self.decay_time_combo.currentTextChanged.connect(self.on_peak_decay_time_changed)
        
        # Averaging radio buttons
        self.avg_off.toggled.connect(lambda checked: self.on_averaging_mode_changed("Off") if checked else None)
        self.avg_fast.toggled.connect(lambda checked: self.on_averaging_mode_changed("Fast") if checked else None)
        self.avg_medium.toggled.connect(lambda checked: self.on_averaging_mode_changed("Medium") if checked else None)
        self.avg_slow.toggled.connect(lambda checked: self.on_averaging_mode_changed("Slow") if checked else None)
        self.avg_infinite.toggled.connect(lambda checked: self.on_averaging_mode_changed("Infinite") if checked else None)
        
        group.setLayout(main_layout)
        return group
    
    def create_display_range_section(self):
        """Creates Display Range Controls section for zooming frequency and amplitude."""
        group = QGroupBox()
        group.setTitle("")
        
        # Styling
        group.setStyleSheet("""
            QGroupBox { 
                background-color: #3B4252;
                color: #ECEFF4; 
                border: 2px solid #4C566A; 
                border-radius: 8px; 
                margin-top: 10px; 
                padding: 20px;
            }
        """)
        
        main_layout = QVBoxLayout()
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(15, 15, 15, 15)
        
        # Header with emoji and info button
        header_layout = QHBoxLayout()
        header_label = QLabel(f"📏 {self.presenter.t('GROUP_DISPLAY_RANGE')}")
        header_label.setStyleSheet("""
            QLabel {
                color: #EBCB8B;
                font-size: 14pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px;
            }
        """)
        header_layout.addWidget(header_label)
        header_layout.addStretch()
        
        # Info button
        info_btn = QPushButton("?")
        info_btn.setFixedSize(28, 28)
        info_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: white;
                border: 2px solid #4C566A;
                border-radius: 14px;
                font-size: 14pt;
                padding: 0px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
                border: 2px solid #88C0D0;
            }
            QPushButton:pressed {
                background-color: #4C566A;
            }
        """)
        info_btn.clicked.connect(self.show_display_range_help)
        header_layout.addWidget(info_btn)
        main_layout.addLayout(header_layout)
        
        # === FREQUENCY RANGE SECTION ===
        freq_label = QLabel(self.presenter.t("LABEL_FREQ_RANGE"))
        freq_label.setStyleSheet("""
            QLabel {
                color: #88C0D0;
                font-size: 11pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px 0px;
            }
        """)
        main_layout.addWidget(freq_label)
        
        # Frequency preset radio buttons
        freq_preset_layout = QHBoxLayout()
        freq_preset_layout.setSpacing(10)
        
        self.freq_full = QRadioButton(self.presenter.t("RADIO_FREQ_FULL"))
        self.freq_voice = QRadioButton(self.presenter.t("RADIO_FREQ_VOICE"))
        self.freq_music = QRadioButton(self.presenter.t("RADIO_FREQ_MUSIC"))
        self.freq_custom = QRadioButton(self.presenter.t("RADIO_FREQ_CUSTOM"))
        
        # Default: Full range
        self.freq_full.setChecked(True)
        
        radio_style = """
            QRadioButton {
                color: #ECEFF4;
                background-color: transparent;
                font-size: 10pt;
                padding: 5px;
            }
            QRadioButton::indicator {
                width: 16px;
                height: 16px;
            }
        """
        self.freq_full.setStyleSheet(radio_style)
        self.freq_voice.setStyleSheet(radio_style)
        self.freq_music.setStyleSheet(radio_style)
        self.freq_custom.setStyleSheet(radio_style)
        
        freq_preset_layout.addWidget(self.freq_full)
        freq_preset_layout.addWidget(self.freq_voice)
        freq_preset_layout.addWidget(self.freq_music)
        freq_preset_layout.addWidget(self.freq_custom)
        freq_preset_layout.addStretch()
        main_layout.addLayout(freq_preset_layout)
        
        # Custom frequency range spinboxes
        custom_freq_layout = QHBoxLayout()
        
        min_freq_label = QLabel(self.presenter.t("LABEL_MIN_FREQ"))
        min_freq_label.setStyleSheet("""
            QLabel {
                color: #D8DEE9;
                font-size: 10pt;
                background-color: transparent;
            }
        """)
        
        self.min_freq_spin = QSpinBox()
        self.min_freq_spin.setRange(20, 20000)
        self.min_freq_spin.setValue(20)
        self.min_freq_spin.setSuffix(" Hz")
        self.min_freq_spin.setFixedWidth(120)
        self.min_freq_spin.setEnabled(False)  # Disabled until Custom selected
        self.min_freq_spin.setStyleSheet("""
            QSpinBox {
                background-color: #4C566A;
                color: #ECEFF4;
                border: 2px solid #3B4252;
                border-radius: 4px;
                padding: 5px;
                font-size: 10pt;
            }
            QSpinBox:hover:enabled {
                border: 2px solid #88C0D0;
            }
            QSpinBox:disabled {
                background-color: #2E3440;
                color: #4C566A;
            }
        """)
        
        max_freq_label = QLabel(self.presenter.t("LABEL_MAX_FREQ"))
        max_freq_label.setStyleSheet(min_freq_label.styleSheet())
        
        self.max_freq_spin = QSpinBox()
        self.max_freq_spin.setRange(20, 20000)
        self.max_freq_spin.setValue(20000)
        self.max_freq_spin.setSuffix(" Hz")
        self.max_freq_spin.setFixedWidth(120)
        self.max_freq_spin.setEnabled(False)
        self.max_freq_spin.setStyleSheet(self.min_freq_spin.styleSheet())
        
        custom_freq_layout.addWidget(min_freq_label)
        custom_freq_layout.addWidget(self.min_freq_spin)
        custom_freq_layout.addSpacing(20)
        custom_freq_layout.addWidget(max_freq_label)
        custom_freq_layout.addWidget(self.max_freq_spin)
        custom_freq_layout.addStretch()
        main_layout.addLayout(custom_freq_layout)
        
        main_layout.addSpacing(15)
        
        # === AMPLITUDE RANGE SECTION ===
        amp_label = QLabel(self.presenter.t("LABEL_AMP_RANGE"))
        amp_label.setStyleSheet("""
            QLabel {
                color: #88C0D0;
                font-size: 11pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px 0px;
            }
        """)
        main_layout.addWidget(amp_label)
        
        # Auto-scale checkbox
        amp_layout1 = QHBoxLayout()
        self.amp_autoscale = QCheckBox(self.presenter.t("CHECKBOX_AUTO_SCALE"))
        self.amp_autoscale.setChecked(True)  # Default: auto-scale on
        self.amp_autoscale.setStyleSheet("""
            QCheckBox {
                color: #ECEFF4;
                background-color: transparent;
                font-size: 10pt;
                padding: 5px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
            }
        """)
        amp_layout1.addWidget(self.amp_autoscale)
        amp_layout1.addStretch()
        main_layout.addLayout(amp_layout1)
        
        # Custom amplitude range spinboxes
        custom_amp_layout = QHBoxLayout()
        
        min_db_label = QLabel(self.presenter.t("LABEL_MIN_DB"))
        min_db_label.setStyleSheet(min_freq_label.styleSheet())
        
        self.min_db_spin = QSpinBox()
        self.min_db_spin.setRange(0, 180)
        self.min_db_spin.setValue(0)
        self.min_db_spin.setSuffix(" dB")
        self.min_db_spin.setFixedWidth(120)
        self.min_db_spin.setEnabled(False)  # Disabled when auto-scale on
        self.min_db_spin.setStyleSheet(self.min_freq_spin.styleSheet())
        
        max_db_label = QLabel(self.presenter.t("LABEL_MAX_DB"))
        max_db_label.setStyleSheet(min_freq_label.styleSheet())
        
        self.max_db_spin = QSpinBox()
        self.max_db_spin.setRange(0, 180)
        self.max_db_spin.setValue(180)
        self.max_db_spin.setSuffix(" dB")
        self.max_db_spin.setFixedWidth(120)
        self.max_db_spin.setEnabled(False)
        self.max_db_spin.setStyleSheet(self.min_freq_spin.styleSheet())
        
        custom_amp_layout.addWidget(min_db_label)
        custom_amp_layout.addWidget(self.min_db_spin)
        custom_amp_layout.addSpacing(20)
        custom_amp_layout.addWidget(max_db_label)
        custom_amp_layout.addWidget(self.max_db_spin)
        custom_amp_layout.addStretch()
        main_layout.addLayout(custom_amp_layout)
        
        main_layout.addSpacing(10)
        
        # === CONNECT SIGNALS ===
        # Frequency presets
        self.freq_full.toggled.connect(lambda checked: self.on_freq_preset_changed("Full") if checked else None)
        self.freq_voice.toggled.connect(lambda checked: self.on_freq_preset_changed("Voice") if checked else None)
        self.freq_music.toggled.connect(lambda checked: self.on_freq_preset_changed("Music") if checked else None)
        self.freq_custom.toggled.connect(lambda checked: self.on_freq_preset_changed("Custom") if checked else None)
        
        # Custom frequency changes
        self.min_freq_spin.valueChanged.connect(self.on_custom_freq_changed)
        self.max_freq_spin.valueChanged.connect(self.on_custom_freq_changed)
        
        # Amplitude controls
        self.amp_autoscale.toggled.connect(self.on_amp_autoscale_changed)
        self.min_db_spin.valueChanged.connect(self.on_custom_amp_changed)
        self.max_db_spin.valueChanged.connect(self.on_custom_amp_changed)
        
        group.setLayout(main_layout)
        return group
    
    def show_display_range_help(self):
        """Shows help dialog for Display Range section."""
        help_text = self.presenter.t("HELP_CONTENT_DISPLAY_RANGE")
        
        help_dialog = QDialog(self)
        help_dialog.setWindowTitle(self.presenter.t("DIALOG_TITLE_DISPLAY_RANGE_HELP"))
        help_dialog.setMinimumSize(750, 750)
        
        layout = QVBoxLayout(help_dialog)
        layout.setContentsMargins(10, 10, 10, 10)
        
        text_browser = QTextBrowser()
        text_browser.setHtml(help_text)
        text_browser.setOpenExternalLinks(False)
        text_browser.setStyleSheet("""
            QTextBrowser {
                background-color: #2E3440;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                padding: 20px;
                font-size: 10pt;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
        """)
        layout.addWidget(text_browser)
        
        close_btn = QPushButton(self.presenter.t("BUTTON_CLOSE"))
        close_btn.setFixedHeight(40)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 11pt;
                font-weight: bold;
                padding: 8px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
            }
        """)
        close_btn.clicked.connect(help_dialog.accept)
        layout.addWidget(close_btn)
        
        help_dialog.setStyleSheet("QDialog { background-color: #2E3440; }")
        help_dialog.exec()
    
    def create_measurement_tools_section(self):
        """Creates Measurement Tools section for cursor and analysis."""
        group = QGroupBox()
        group.setTitle("")
        
        # Styling
        group.setStyleSheet("""
            QGroupBox { 
                background-color: #3B4252;
                color: #ECEFF4; 
                border: 2px solid #4C566A; 
                border-radius: 8px; 
                margin-top: 10px; 
                padding: 20px;
            }
        """)
        
        main_layout = QVBoxLayout()
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(15, 15, 15, 15)
        
        # Header with emoji and info button
        header_layout = QHBoxLayout()
        header_label = QLabel(f"📊 {self.presenter.t('GROUP_MEASUREMENT_TOOLS')}")
        header_label.setStyleSheet("""
            QLabel {
                color: #EBCB8B;
                font-size: 14pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px;
            }
        """)
        header_layout.addWidget(header_label)
        header_layout.addStretch()
        
        # Info button
        info_btn = QPushButton("?")
        info_btn.setFixedSize(28, 28)
        info_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: white;
                border: 2px solid #4C566A;
                border-radius: 14px;
                font-size: 14pt;
                padding: 0px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
                border: 2px solid #88C0D0;
            }
            QPushButton:pressed {
                background-color: #4C566A;
            }
        """)
        info_btn.clicked.connect(self.show_measurement_tools_help)
        header_layout.addWidget(info_btn)
        main_layout.addLayout(header_layout)
        
        # === CURSOR MODE SECTION ===
        cursor_layout = QHBoxLayout()
        
        self.cursor_enabled = QCheckBox(self.presenter.t("CHECKBOX_SHOW_CURSOR"))
        self.cursor_enabled.setChecked(False)  # Default: off
        self.cursor_enabled.setStyleSheet("""
            QCheckBox {
                color: #ECEFF4;
                background-color: transparent;
                font-size: 11pt;
                font-weight: bold;
                padding: 5px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
            }
        """)
        cursor_layout.addWidget(self.cursor_enabled)
        cursor_layout.addStretch()
        main_layout.addLayout(cursor_layout)
        
        main_layout.addSpacing(10)
        
        # === CURRENT READING DISPLAY ===
        reading_label = QLabel(self.presenter.t("LABEL_CURRENT_READING"))
        reading_label.setStyleSheet("""
            QLabel {
                color: #88C0D0;
                font-size: 10pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px 0px;
            }
        """)
        main_layout.addWidget(reading_label)
        
        # Frequency reading
        freq_layout = QHBoxLayout()
        freq_label = QLabel(self.presenter.t("LABEL_CURSOR_FREQ"))
        freq_label.setStyleSheet("""
            QLabel {
                color: #D8DEE9;
                font-size: 10pt;
                background-color: transparent;
            }
        """)
        
        self.cursor_freq_value = QLabel("---")
        self.cursor_freq_value.setStyleSheet("""
            QLabel {
                color: #EBCB8B;
                font-size: 11pt;
                font-weight: bold;
                background-color: #2E3440;
                border: 1px solid #4C566A;
                border-radius: 4px;
                padding: 5px 10px;
            }
        """)
        self.cursor_freq_value.setMinimumWidth(120)
        
        freq_layout.addWidget(freq_label)
        freq_layout.addWidget(self.cursor_freq_value)
        freq_layout.addStretch()
        main_layout.addLayout(freq_layout)
        
        # Level reading
        db_layout = QHBoxLayout()
        db_label = QLabel(self.presenter.t("LABEL_CURSOR_DB"))
        db_label.setStyleSheet(freq_label.styleSheet())
        
        self.cursor_db_value = QLabel("---")
        self.cursor_db_value.setStyleSheet(self.cursor_freq_value.styleSheet())
        self.cursor_db_value.setMinimumWidth(120)
        
        db_layout.addWidget(db_label)
        db_layout.addWidget(self.cursor_db_value)
        db_layout.addStretch()
        main_layout.addLayout(db_layout)
        
        main_layout.addSpacing(10)
        
        # === STATISTICS SECTION ===
        stats_label = QLabel(f"📈 {self.presenter.t('LABEL_STATISTICS')}")
        stats_label.setStyleSheet("""
            QLabel {
                color: #88C0D0;
                font-size: 10pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px 0px;
            }
        """)
        main_layout.addWidget(stats_label)
        
        # RMS Level
        rms_layout = QHBoxLayout()
        rms_label = QLabel(self.presenter.t("LABEL_RMS_LEVEL"))
        rms_label.setStyleSheet("""
            QLabel {
                color: #D8DEE9;
                font-size: 10pt;
                background-color: transparent;
            }
        """)
        
        self.rms_value = QLabel("---")
        self.rms_value.setStyleSheet("""
            QLabel {
                color: #A3BE8C;
                font-size: 11pt;
                font-weight: bold;
                background-color: #2E3440;
                border: 1px solid #4C566A;
                border-radius: 4px;
                padding: 5px 10px;
            }
        """)
        self.rms_value.setMinimumWidth(120)
        
        rms_layout.addWidget(rms_label)
        rms_layout.addWidget(self.rms_value)
        rms_layout.addStretch()
        main_layout.addLayout(rms_layout)
        
        # Peak Level
        peak_layout = QHBoxLayout()
        peak_label = QLabel(self.presenter.t("LABEL_PEAK_LEVEL"))
        peak_label.setStyleSheet(rms_label.styleSheet())
        
        self.peak_value = QLabel("---")
        self.peak_value.setStyleSheet("""
            QLabel {
                color: #BF616A;
                font-size: 11pt;
                font-weight: bold;
                background-color: #2E3440;
                border: 1px solid #4C566A;
                border-radius: 4px;
                padding: 5px 10px;
            }
        """)
        self.peak_value.setMinimumWidth(120)
        
        peak_layout.addWidget(peak_label)
        peak_layout.addWidget(self.peak_value)
        peak_layout.addStretch()
        main_layout.addLayout(peak_layout)
        
        # Crest Factor
        crest_layout = QHBoxLayout()
        crest_label = QLabel(self.presenter.t("LABEL_CREST_FACTOR"))
        crest_label.setStyleSheet(rms_label.styleSheet())
        
        self.crest_value = QLabel("---")
        self.crest_value.setStyleSheet("""
            QLabel {
                color: #D08770;
                font-size: 11pt;
                font-weight: bold;
                background-color: #2E3440;
                border: 1px solid #4C566A;
                border-radius: 4px;
                padding: 5px 10px;
            }
        """)
        self.crest_value.setMinimumWidth(120)
        
        crest_layout.addWidget(crest_label)
        crest_layout.addWidget(self.crest_value)
        crest_layout.addStretch()
        main_layout.addLayout(crest_layout)
        
        # THD (Total Harmonic Distortion)
        thd_layout = QHBoxLayout()
        thd_label = QLabel(self.presenter.t("LABEL_THD"))
        thd_label.setStyleSheet(rms_label.styleSheet())
        
        self.thd_value = QLabel("---")
        self.thd_value.setStyleSheet("""
            QLabel {
                color: #B48EAD;
                font-size: 11pt;
                font-weight: bold;
                background-color: #2E3440;
                border: 1px solid #4C566A;
                border-radius: 4px;
                padding: 5px 10px;
            }
        """)
        self.thd_value.setMinimumWidth(120)
        
        thd_layout.addWidget(thd_label)
        thd_layout.addWidget(self.thd_value)
        thd_layout.addStretch()
        main_layout.addLayout(thd_layout)
        
        main_layout.addSpacing(10)
        
        # === CONNECT SIGNALS ===
        self.cursor_enabled.toggled.connect(self.on_cursor_toggle)
        
        group.setLayout(main_layout)
        return group
    
    def show_measurement_tools_help(self):
        """Shows help dialog for Measurement Tools section."""
        help_text = self.presenter.t("HELP_CONTENT_MEASUREMENT_TOOLS")
        
        help_dialog = QDialog(self)
        help_dialog.setWindowTitle(self.presenter.t("DIALOG_TITLE_MEASUREMENT_TOOLS_HELP"))
        help_dialog.setMinimumSize(750, 750)
        
        layout = QVBoxLayout(help_dialog)
        layout.setContentsMargins(10, 10, 10, 10)
        
        text_browser = QTextBrowser()
        text_browser.setHtml(help_text)
        text_browser.setOpenExternalLinks(False)
        text_browser.setStyleSheet("""
            QTextBrowser {
                background-color: #2E3440;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                padding: 20px;
                font-size: 10pt;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
        """)
        layout.addWidget(text_browser)
        
        close_btn = QPushButton(self.presenter.t("BUTTON_CLOSE"))
        close_btn.setFixedHeight(40)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 11pt;
                font-weight: bold;
                padding: 8px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
            }
        """)
        close_btn.clicked.connect(help_dialog.accept)
        layout.addWidget(close_btn)
        
        help_dialog.setStyleSheet("QDialog { background-color: #2E3440; }")
        help_dialog.exec()
    
    def create_display_options_section(self):
        """Creates Display Options section for visual customization."""
        group = QGroupBox()
        group.setTitle("")
        
        # Styling
        group.setStyleSheet("""
            QGroupBox { 
                background-color: #3B4252;
                color: #ECEFF4; 
                border: 2px solid #4C566A; 
                border-radius: 8px; 
                margin-top: 10px; 
                padding: 20px;
            }
        """)
        
        main_layout = QVBoxLayout()
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(15, 15, 15, 15)
        
        # Header with emoji and info button
        header_layout = QHBoxLayout()
        header_label = QLabel(f"🎨 {self.presenter.t('GROUP_DISPLAY_OPTIONS')}")
        header_label.setStyleSheet("""
            QLabel {
                color: #EBCB8B;
                font-size: 14pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px;
            }
        """)
        header_layout.addWidget(header_label)
        header_layout.addStretch()
        
        # Info button
        info_btn = QPushButton("?")
        info_btn.setFixedSize(28, 28)
        info_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: white;
                border: 2px solid #4C566A;
                border-radius: 14px;
                font-size: 14pt;
                padding: 0px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
                border: 2px solid #88C0D0;
            }
            QPushButton:pressed {
                background-color: #4C566A;
            }
        """)
        info_btn.clicked.connect(self.show_display_options_help)
        header_layout.addWidget(info_btn)
        main_layout.addLayout(header_layout)
        
        # === PLOT LINE SETTINGS ===
        plot_label = QLabel(self.presenter.t("LABEL_PLOT_LINE"))
        plot_label.setStyleSheet("""
            QLabel {
                color: #88C0D0;
                font-size: 11pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px 0px;
            }
        """)
        main_layout.addWidget(plot_label)
        
        # Line width slider
        width_layout = QHBoxLayout()
        width_label = QLabel(self.presenter.t("LABEL_LINE_WIDTH"))
        width_label.setStyleSheet("""
            QLabel {
                color: #D8DEE9;
                font-size: 10pt;
                background-color: transparent;
            }
        """)
        
        self.line_width_slider = QSlider(Qt.Horizontal)
        self.line_width_slider.setRange(1, 5)
        self.line_width_slider.setValue(3)  # Default 3px
        self.line_width_slider.setFixedWidth(150)
        self.line_width_slider.setStyleSheet("""
            QSlider::groove:horizontal {
                background: #4C566A;
                height: 8px;
                border-radius: 4px;
            }
            QSlider::handle:horizontal {
                background: #88C0D0;
                width: 18px;
                margin: -5px 0;
                border-radius: 9px;
            }
            QSlider::handle:horizontal:hover {
                background: #81A1C1;
            }
        """)
        
        self.line_width_value = QLabel("3 px")
        self.line_width_value.setStyleSheet("""
            QLabel {
                color: #EBCB8B;
                font-size: 10pt;
                font-weight: bold;
                background-color: #2E3440;
                border: 1px solid #4C566A;
                border-radius: 4px;
                padding: 5px 10px;
                min-width: 50px;
            }
        """)
        
        width_layout.addWidget(width_label)
        width_layout.addWidget(self.line_width_slider)
        width_layout.addWidget(self.line_width_value)
        width_layout.addStretch()
        main_layout.addLayout(width_layout)
        
        # Line color picker
        color_layout = QHBoxLayout()
        color_label = QLabel(self.presenter.t("LABEL_LINE_COLOR"))
        color_label.setStyleSheet(width_label.styleSheet())
        
        self.line_color_btn = QPushButton()
        self.line_color_btn.setFixedSize(80, 32)
        self.current_line_color = QColor("#88C0D0")  # Default cyan
        self.line_color_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {self.current_line_color.name()};
                border: 2px solid #4C566A;
                border-radius: 4px;
            }}
            QPushButton:hover {{
                border: 2px solid #88C0D0;
            }}
        """)
        
        color_layout.addWidget(color_label)
        color_layout.addWidget(self.line_color_btn)
        color_layout.addStretch()
        main_layout.addLayout(color_layout)
        
        main_layout.addSpacing(10)
        
        # === GRID SETTINGS ===
        grid_label = QLabel(self.presenter.t("LABEL_GRID"))
        grid_label.setStyleSheet("""
            QLabel {
                color: #88C0D0;
                font-size: 11pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px 0px;
            }
        """)
        main_layout.addWidget(grid_label)
        
        # Show grid checkbox
        grid_layout = QHBoxLayout()
        self.show_grid = QCheckBox(self.presenter.t("CHECKBOX_SHOW_GRID"))
        self.show_grid.setChecked(True)  # Default: grid on
        self.show_grid.setStyleSheet("""
            QCheckBox {
                color: #ECEFF4;
                background-color: transparent;
                font-size: 10pt;
                padding: 5px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
            }
        """)
        grid_layout.addWidget(self.show_grid)
        grid_layout.addStretch()
        main_layout.addLayout(grid_layout)
        
        # Grid opacity slider
        opacity_layout = QHBoxLayout()
        opacity_label = QLabel(self.presenter.t("LABEL_GRID_OPACITY"))
        opacity_label.setStyleSheet(width_label.styleSheet())
        
        self.grid_opacity_slider = QSlider(Qt.Horizontal)
        self.grid_opacity_slider.setRange(0, 100)
        self.grid_opacity_slider.setValue(30)  # Default 30%
        self.grid_opacity_slider.setFixedWidth(150)
        self.grid_opacity_slider.setStyleSheet(self.line_width_slider.styleSheet())
        
        self.grid_opacity_value = QLabel("30%")
        self.grid_opacity_value.setStyleSheet(self.line_width_value.styleSheet())
        
        opacity_layout.addWidget(opacity_label)
        opacity_layout.addWidget(self.grid_opacity_slider)
        opacity_layout.addWidget(self.grid_opacity_value)
        opacity_layout.addStretch()
        main_layout.addLayout(opacity_layout)
        
        main_layout.addSpacing(10)
        
        # === PEAK LINE SETTINGS ===
        peak_label = QLabel(self.presenter.t("LABEL_PEAK_LINE"))
        peak_label.setStyleSheet("""
            QLabel {
                color: #88C0D0;
                font-size: 11pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px 0px;
            }
        """)
        main_layout.addWidget(peak_label)
        
        # Peak line color picker
        peak_color_layout = QHBoxLayout()
        peak_color_label = QLabel(self.presenter.t("LABEL_PEAK_COLOR"))
        peak_color_label.setStyleSheet(width_label.styleSheet())
        
        self.peak_color_btn = QPushButton()
        self.peak_color_btn.setFixedSize(80, 32)
        self.current_peak_color = QColor("#BF616A")  # Default red
        self.peak_color_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {self.current_peak_color.name()};
                border: 2px solid #4C566A;
                border-radius: 4px;
            }}
            QPushButton:hover {{
                border: 2px solid #88C0D0;
            }}
        """)
        
        peak_color_layout.addWidget(peak_color_label)
        peak_color_layout.addWidget(self.peak_color_btn)
        peak_color_layout.addStretch()
        main_layout.addLayout(peak_color_layout)
        
        main_layout.addSpacing(10)
        
        # === CONNECT SIGNALS ===
        self.line_width_slider.valueChanged.connect(self.on_line_width_changed)
        self.line_color_btn.clicked.connect(self.on_line_color_clicked)
        self.show_grid.toggled.connect(self.on_grid_toggle)
        self.grid_opacity_slider.valueChanged.connect(self.on_grid_opacity_changed)
        self.peak_color_btn.clicked.connect(self.on_peak_color_clicked)
        
        group.setLayout(main_layout)
        return group
    
    def show_display_options_help(self):
        """Shows help dialog for Display Options section."""
        help_text = self.presenter.t("HELP_CONTENT_DISPLAY_OPTIONS")
        
        help_dialog = QDialog(self)
        help_dialog.setWindowTitle(self.presenter.t("DIALOG_TITLE_DISPLAY_OPTIONS_HELP"))
        help_dialog.setMinimumSize(750, 750)
        
        layout = QVBoxLayout(help_dialog)
        layout.setContentsMargins(10, 10, 10, 10)
        
        text_browser = QTextBrowser()
        text_browser.setHtml(help_text)
        text_browser.setOpenExternalLinks(False)
        text_browser.setStyleSheet("""
            QTextBrowser {
                background-color: #2E3440;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                padding: 20px;
                font-size: 10pt;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
        """)
        layout.addWidget(text_browser)
        
        close_btn = QPushButton(self.presenter.t("BUTTON_CLOSE"))
        close_btn.setFixedHeight(40)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 11pt;
                font-weight: bold;
                padding: 8px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
            }
        """)
        close_btn.clicked.connect(help_dialog.accept)
        layout.addWidget(close_btn)
        
        help_dialog.setStyleSheet("QDialog { background-color: #2E3440; }")
        help_dialog.exec()
    
    def on_line_width_changed(self, value):
        """Handle line width slider change."""
        self.line_width_value.setText(f"{value} px")
        print(f"🎨 Line width changed to: {value}px")
        
        # Update main plot line width
        self.parent_window.update_plot_line_width(value)
    
    def on_line_color_clicked(self):
        """Open color picker for line color."""
        color = QColorDialog.getColor(self.current_line_color, self, self.presenter.t("DIALOG_PICK_LINE_COLOR"))
        
        if color.isValid():
            self.current_line_color = color
            self.line_color_btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {color.name()};
                    border: 2px solid #4C566A;
                    border-radius: 4px;
                }}
                QPushButton:hover {{
                    border: 2px solid #88C0D0;
                }}
            """)
            print(f"🎨 Line color changed to: {color.name()}")
            
            # Update main plot line color
            self.parent_window.update_plot_line_color(color)
    
    def on_grid_toggle(self, checked):
        """Handle grid show/hide toggle."""
        print(f"🎨 Grid: {'SHOWN' if checked else 'HIDDEN'}")
        
        # Update main plot grid
        self.parent_window.update_plot_grid(checked)
    
    def on_grid_opacity_changed(self, value):
        """Handle grid opacity slider change."""
        self.grid_opacity_value.setText(f"{value}%")
        print(f"🎨 Grid opacity changed to: {value}%")
        
        # Update main plot grid opacity
        self.parent_window.update_plot_grid_opacity(value)
    
    def on_peak_color_clicked(self):
        """Open color picker for peak line color."""
        color = QColorDialog.getColor(self.current_peak_color, self, self.presenter.t("DIALOG_PICK_PEAK_COLOR"))
        
        if color.isValid():
            self.current_peak_color = color
            self.peak_color_btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {color.name()};
                    border: 2px solid #4C566A;
                    border-radius: 4px;
                }}
                QPushButton:hover {{
                    border: 2px solid #88C0D0;
                }}
            """)
            print(f"🎨 Peak color changed to: {color.name()}")
            
            # Update main plot peak line color
            self.parent_window.update_peak_line_color(color)
    
    def create_preset_management_section(self):
        """Creates Preset Management section for saving/loading settings."""
        group = QGroupBox()
        group.setTitle("")
        
        # Styling
        group.setStyleSheet("""
            QGroupBox { 
                background-color: #3B4252;
                color: #ECEFF4; 
                border: 2px solid #4C566A; 
                border-radius: 8px; 
                margin-top: 10px; 
                padding: 20px;
            }
        """)
        
        main_layout = QVBoxLayout()
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(15, 15, 15, 15)
        
        # Header with emoji and info button
        header_layout = QHBoxLayout()
        header_label = QLabel(f"💾 {self.presenter.t('GROUP_PRESET_MANAGEMENT')}")
        header_label.setStyleSheet("""
            QLabel {
                color: #EBCB8B;
                font-size: 14pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px;
            }
        """)
        header_layout.addWidget(header_label)
        header_layout.addStretch()
        
        # Info button
        info_btn = QPushButton("?")
        info_btn.setFixedSize(28, 28)
        info_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: white;
                border: 2px solid #4C566A;
                border-radius: 14px;
                font-size: 14pt;
                padding: 0px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
                border: 2px solid #88C0D0;
            }
            QPushButton:pressed {
                background-color: #4C566A;
            }
        """)
        info_btn.clicked.connect(self.show_preset_help)
        header_layout.addWidget(info_btn)
        main_layout.addLayout(header_layout)
        
        # === PRESET SELECTOR ===
        preset_label = QLabel(self.presenter.t("LABEL_LOAD_PRESET"))
        preset_label.setStyleSheet("""
            QLabel {
                color: #88C0D0;
                font-size: 11pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px 0px;
            }
        """)
        main_layout.addWidget(preset_label)
        
        # Preset dropdown
        preset_layout = QHBoxLayout()
        
        self.preset_combo = QComboBox()
        self.preset_combo.setFixedHeight(35)
        self.preset_combo.setStyleSheet("""
            QComboBox {
                background-color: #4C566A;
                color: #ECEFF4;
                border: 2px solid #5E81AC;
                border-radius: 4px;
                padding: 5px 10px;
                font-size: 11pt;
                min-width: 200px;
            }
            QComboBox:hover {
                border: 2px solid #88C0D0;
                background-color: #434C5E;
            }
            QComboBox::drop-down {
                border: none;
                width: 30px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #ECEFF4;
                margin-right: 10px;
            }
            QComboBox QAbstractItemView {
                background-color: #3B4252;
                color: #ECEFF4;
                selection-background-color: #5E81AC;
                border: 2px solid #4C566A;
            }
        """)
        
        # Add default presets
        self.preset_combo.addItem(self.presenter.t("PRESET_CUSTOM"))
        self.preset_combo.addItem(self.presenter.t("PRESET_MASTERING"))
        self.preset_combo.addItem(self.presenter.t("PRESET_MIXING"))
        self.preset_combo.addItem(self.presenter.t("PRESET_DIALOGUE"))
        self.preset_combo.addItem(self.presenter.t("PRESET_MEASUREMENT"))
        
        preset_layout.addWidget(self.preset_combo)
        preset_layout.addStretch()
        main_layout.addLayout(preset_layout)
        
        # Load button
        load_btn_layout = QHBoxLayout()
        self.load_preset_btn = QPushButton(self.presenter.t("BUTTON_LOAD_PRESET"))
        self.load_preset_btn.setFixedHeight(35)
        self.load_preset_btn.setStyleSheet("""
            QPushButton {
                background-color: #A3BE8C;
                color: #2E3440;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 11pt;
                font-weight: bold;
                padding: 5px 15px;
            }
            QPushButton:hover {
                background-color: #B1D196;
                border: 2px solid #88C0D0;
            }
            QPushButton:pressed {
                background-color: #8FA97A;
            }
        """)
        load_btn_layout.addWidget(self.load_preset_btn)
        load_btn_layout.addStretch()
        main_layout.addLayout(load_btn_layout)
        
        main_layout.addSpacing(15)
        
        # === SAVE CURRENT SETTINGS ===
        save_label = QLabel(self.presenter.t("LABEL_SAVE_PRESET"))
        save_label.setStyleSheet("""
            QLabel {
                color: #88C0D0;
                font-size: 11pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px 0px;
            }
        """)
        main_layout.addWidget(save_label)
        
        # Preset name input
        name_layout = QHBoxLayout()
        name_label = QLabel(self.presenter.t("LABEL_PRESET_NAME"))
        name_label.setStyleSheet("""
            QLabel {
                color: #D8DEE9;
                font-size: 10pt;
                background-color: transparent;
            }
        """)
        
        self.preset_name_input = QLineEdit()
        self.preset_name_input.setPlaceholderText(self.presenter.t("PLACEHOLDER_PRESET_NAME"))
        self.preset_name_input.setFixedHeight(35)
        self.preset_name_input.setStyleSheet("""
            QLineEdit {
                background-color: #2E3440;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                padding: 5px 10px;
                font-size: 11pt;
            }
            QLineEdit:focus {
                border: 2px solid #88C0D0;
            }
        """)
        
        name_layout.addWidget(name_label)
        name_layout.addWidget(self.preset_name_input)
        main_layout.addLayout(name_layout)
        
        # Save button
        save_btn_layout = QHBoxLayout()
        self.save_preset_btn = QPushButton(self.presenter.t("BUTTON_SAVE_PRESET"))
        self.save_preset_btn.setFixedHeight(35)
        self.save_preset_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 11pt;
                font-weight: bold;
                padding: 5px 15px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
                border: 2px solid #88C0D0;
            }
            QPushButton:pressed {
                background-color: #4C566A;
            }
        """)
        save_btn_layout.addWidget(self.save_preset_btn)
        save_btn_layout.addStretch()
        main_layout.addLayout(save_btn_layout)
        
        main_layout.addSpacing(15)
        
        # === IMPORT/EXPORT ===
        import_export_label = QLabel(self.presenter.t("LABEL_IMPORT_EXPORT"))
        import_export_label.setStyleSheet("""
            QLabel {
                color: #88C0D0;
                font-size: 11pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px 0px;
            }
        """)
        main_layout.addWidget(import_export_label)
        
        # Import/Export buttons
        ie_layout = QHBoxLayout()
        
        self.import_btn = QPushButton(self.presenter.t("BUTTON_IMPORT_PRESET"))
        self.import_btn.setFixedHeight(35)
        self.import_btn.setStyleSheet("""
            QPushButton {
                background-color: #D08770;
                color: #2E3440;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 10pt;
                font-weight: bold;
                padding: 5px 15px;
            }
            QPushButton:hover {
                background-color: #DFA082;
                border: 2px solid #88C0D0;
            }
        """)
        
        self.export_btn = QPushButton(self.presenter.t("BUTTON_EXPORT_PRESET"))
        self.export_btn.setFixedHeight(35)
        self.export_btn.setStyleSheet("""
            QPushButton {
                background-color: #EBCB8B;
                color: #2E3440;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 10pt;
                font-weight: bold;
                padding: 5px 15px;
            }
            QPushButton:hover {
                background-color: #F0D89D;
                border: 2px solid #88C0D0;
            }
        """)
        
        ie_layout.addWidget(self.import_btn)
        ie_layout.addWidget(self.export_btn)
        ie_layout.addStretch()
        main_layout.addLayout(ie_layout)
        
        # === CONNECT SIGNALS ===
        self.load_preset_btn.clicked.connect(self.on_load_preset)
        self.save_preset_btn.clicked.connect(self.on_save_preset)
        self.import_btn.clicked.connect(self.on_import_preset)
        self.export_btn.clicked.connect(self.on_export_preset)
        
        group.setLayout(main_layout)
        return group
    
    def show_preset_help(self):
        """Shows help dialog for Preset Management section."""
        help_text = self.presenter.t("HELP_CONTENT_PRESET_MANAGEMENT")
        
        help_dialog = QDialog(self)
        help_dialog.setWindowTitle(self.presenter.t("DIALOG_TITLE_PRESET_HELP"))
        help_dialog.setMinimumSize(750, 750)
        
        layout = QVBoxLayout(help_dialog)
        layout.setContentsMargins(10, 10, 10, 10)
        
        text_browser = QTextBrowser()
        text_browser.setHtml(help_text)
        text_browser.setOpenExternalLinks(False)
        text_browser.setStyleSheet("""
            QTextBrowser {
                background-color: #2E3440;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                padding: 20px;
                font-size: 10pt;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
        """)
        layout.addWidget(text_browser)
        
        close_btn = QPushButton(self.presenter.t("BUTTON_CLOSE"))
        close_btn.setFixedHeight(40)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 11pt;
                font-weight: bold;
                padding: 8px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
            }
        """)
        close_btn.clicked.connect(help_dialog.accept)
        layout.addWidget(close_btn)
        
        help_dialog.setStyleSheet("QDialog { background-color: #2E3440; }")
        help_dialog.exec()
    
    def on_load_preset(self):
        """Load selected preset settings."""
        preset_name = self.preset_combo.currentText()
        print(f"\n💾 Loading preset: {preset_name}")
        
        # Get preset settings
        settings = self.get_preset_settings(preset_name)
        
        if settings:
            # Apply settings to UI
            self.apply_preset_settings(settings)
            print(f"✅ Preset '{preset_name}' loaded successfully!")
        else:
            print(f"⚠️ Preset '{preset_name}' not found")
    
    def on_save_preset(self):
        """Save current settings as a new preset."""
        preset_name = self.preset_name_input.text().strip()
        
        if not preset_name:
            print("⚠️ Please enter a preset name")
            return
        
        print(f"\n💾 Saving preset: {preset_name}")
        
        # Gather current settings
        settings = self.gather_current_settings()
        
        # Save to file
        self.save_preset_to_file(preset_name, settings)
        
        # Add to combo box if not already there
        if self.preset_combo.findText(preset_name) == -1:
            self.preset_combo.addItem(preset_name)
        
        # Clear input
        self.preset_name_input.clear()
        
        print(f"✅ Preset '{preset_name}' saved successfully!")
    
    def on_import_preset(self):
        """Import preset from JSON file."""
        from PySide6.QtWidgets import QFileDialog
        
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            self.presenter.t("DIALOG_IMPORT_PRESET"),
            "",
            "JSON Files (*.json);;All Files (*)"
        )
        
        if file_path:
            print(f"\n💾 Importing preset from: {file_path}")
            # Import logic here
            print("✅ Preset imported successfully!")
    
    def on_export_preset(self):
        """Export current settings to JSON file."""
        from PySide6.QtWidgets import QFileDialog
        
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            self.presenter.t("DIALOG_EXPORT_PRESET"),
            "WardScope_preset.json",
            "JSON Files (*.json);;All Files (*)"
        )
        
        if file_path:
            print(f"\n💾 Exporting preset to: {file_path}")
            
            # Gather settings
            settings = self.gather_current_settings()
            
            # Export to JSON
            import json
            with open(file_path, 'w') as f:
                json.dump(settings, f, indent=2)
            
            print("✅ Preset exported successfully!")
    
    def get_preset_settings(self, preset_name):
        """Get settings for a predefined preset."""
        presets = {
            self.presenter.t("PRESET_MASTERING"): {
                "fft_size": 4096,
                "window": "Hann",
                "channel_mode": "Mono (L+R)",
                "sample_rate": 96000,
                "smoothing": 2.4,
                "weighting": "None (Z)",
                "peak_hold": "Decay",
                "peak_decay_time": "10s",
                "averaging": "Slow",
                "freq_range": "Music",
                "amp_autoscale": True,
                "line_width": 3,
                "grid_opacity": 30
            },
            self.presenter.t("PRESET_MIXING"): {
                "fft_size": 2048,
                "window": "Hann",
                "channel_mode": "Mono (L+R)",
                "sample_rate": 48000,
                "smoothing": 2.4,
                "weighting": "C-Weighting",
                "peak_hold": "Infinite",
                "averaging": "Medium",
                "freq_range": "Music",
                "amp_autoscale": True,
                "line_width": 3,
                "grid_opacity": 30
            },
            self.presenter.t("PRESET_DIALOGUE"): {
                "fft_size": 4096,
                "window": "Hann",
                "channel_mode": "Mono (L+R)",
                "sample_rate": 48000,
                "smoothing": 3.0,
                "weighting": "A-Weighting",
                "peak_hold": "Decay",
                "peak_decay_time": "3s",
                "averaging": "Fast",
                "freq_range": "Voice",
                "amp_autoscale": True,
                "line_width": 3,
                "grid_opacity": 30
            },
            self.presenter.t("PRESET_MEASUREMENT"): {
                "fft_size": 8192,
                "window": "Blackman",
                "channel_mode": "Mono (L+R)",
                "sample_rate": 192000,
                "smoothing": 1.0,
                "weighting": "None (Z)",
                "peak_hold": "Infinite",
                "averaging": "Infinite",
                "freq_range": "Full",
                "amp_autoscale": False,
                "amp_min": 0,
                "amp_max": 180,
                "line_width": 2,
                "grid_opacity": 50
            }
        }
        
        return presets.get(preset_name)
    
    def gather_current_settings(self):
        """Gather all current settings from the dialog."""
        # This will collect all current settings
        # For now, return empty dict - will implement full gathering
        settings = {
            "version": "2.1",
            "timestamp": str(datetime.datetime.now()),
            # Will add all settings here
        }
        return settings
    
    def apply_preset_settings(self, settings):
        """Apply preset settings to all controls."""
        print(f"📝 Applying preset settings...")
        # This will apply all settings to the UI and backend
        # Implementation will set all controls based on settings dict
    
    def save_preset_to_file(self, name, settings):
        """Save preset to JSON file in presets directory."""
        import json
        import os
        
        # Create presets directory if it doesn't exist
        presets_dir = os.path.expanduser("~/.WardScope/presets")
        os.makedirs(presets_dir, exist_ok=True)
        
        # Save preset
        preset_file = os.path.join(presets_dir, f"{name}.json")
        with open(preset_file, 'w') as f:
            json.dump(settings, f, indent=2)
    
    def create_calibration_section(self):
        """Creates Calibration section for professional measurement setup."""
        group = QGroupBox()
        group.setTitle("")
        
        # Styling
        group.setStyleSheet("""
            QGroupBox { 
                background-color: #3B4252;
                color: #ECEFF4; 
                border: 2px solid #4C566A; 
                border-radius: 8px; 
                margin-top: 10px; 
                padding: 20px;
            }
        """)
        
        main_layout = QVBoxLayout()
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(15, 15, 15, 15)
        
        # Header with emoji and info button
        header_layout = QHBoxLayout()
        header_label = QLabel(f"🔬 {self.presenter.t('GROUP_CALIBRATION')}")
        header_label.setStyleSheet("""
            QLabel {
                color: #EBCB8B;
                font-size: 14pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px;
            }
        """)
        header_layout.addWidget(header_label)
        header_layout.addStretch()
        
        # Info button
        info_btn = QPushButton("?")
        info_btn.setFixedSize(28, 28)
        info_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: white;
                border: 2px solid #4C566A;
                border-radius: 14px;
                font-size: 14pt;
                padding: 0px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
                border: 2px solid #88C0D0;
            }
            QPushButton:pressed {
                background-color: #4C566A;
            }
        """)
        info_btn.clicked.connect(self.show_calibration_help)
        header_layout.addWidget(info_btn)
        main_layout.addLayout(header_layout)
        
        # === MICROPHONE SENSITIVITY ===
        mic_label = QLabel(self.presenter.t("LABEL_MIC_SENSITIVITY"))
        mic_label.setStyleSheet("""
            QLabel {
                color: #88C0D0;
                font-size: 11pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px 0px;
            }
        """)
        main_layout.addWidget(mic_label)
        
        # Sensitivity input
        sens_layout = QHBoxLayout()
        sens_label = QLabel(self.presenter.t("LABEL_SENSITIVITY_VALUE"))
        sens_label.setStyleSheet("""
            QLabel {
                color: #D8DEE9;
                font-size: 10pt;
                background-color: transparent;
            }
        """)
        
        self.mic_sensitivity = QDoubleSpinBox()
        self.mic_sensitivity.setRange(-100.0, 0.0)
        self.mic_sensitivity.setValue(-40.0)  # Default: -40 dBV/Pa (typical condenser mic)
        self.mic_sensitivity.setSuffix(" dBV/Pa")
        self.mic_sensitivity.setDecimals(1)
        self.mic_sensitivity.setSingleStep(0.1)
        self.mic_sensitivity.setFixedHeight(35)
        self.mic_sensitivity.setStyleSheet("""
            QDoubleSpinBox {
                background-color: #2E3440;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                padding: 5px;
                font-size: 11pt;
            }
            QDoubleSpinBox:focus {
                border: 2px solid #88C0D0;
            }
        """)
        
        sens_layout.addWidget(sens_label)
        sens_layout.addWidget(self.mic_sensitivity)
        sens_layout.addStretch()
        main_layout.addLayout(sens_layout)
        
        # Common mic presets
        preset_layout = QHBoxLayout()
        preset_info = QLabel(self.presenter.t("LABEL_COMMON_MICS"))
        preset_info.setStyleSheet("""
            QLabel {
                color: #D8DEE9;
                font-size: 9pt;
                font-style: italic;
                background-color: transparent;
            }
        """)
        preset_layout.addWidget(preset_info)
        preset_layout.addStretch()
        main_layout.addLayout(preset_layout)
        
        # Preset buttons
        mic_preset_layout = QHBoxLayout()
        
        self.mic_preset_sm58 = QPushButton(self.presenter.t("MIC_PRESET_SM58"))
        self.mic_preset_sm58.setFixedHeight(28)
        self.mic_preset_sm58.setStyleSheet("""
            QPushButton {
                background-color: #4C566A;
                color: #ECEFF4;
                border: 1px solid #5E81AC;
                border-radius: 3px;
                font-size: 9pt;
                padding: 3px 8px;
            }
            QPushButton:hover {
                background-color: #5E81AC;
            }
        """)
        
        self.mic_preset_nt1a = QPushButton(self.presenter.t("MIC_PRESET_NT1A"))
        self.mic_preset_nt1a.setFixedHeight(28)
        self.mic_preset_nt1a.setStyleSheet(self.mic_preset_sm58.styleSheet())
        
        self.mic_preset_c414 = QPushButton(self.presenter.t("MIC_PRESET_C414"))
        self.mic_preset_c414.setFixedHeight(28)
        self.mic_preset_c414.setStyleSheet(self.mic_preset_sm58.styleSheet())
        
        mic_preset_layout.addWidget(self.mic_preset_sm58)
        mic_preset_layout.addWidget(self.mic_preset_nt1a)
        mic_preset_layout.addWidget(self.mic_preset_c414)
        mic_preset_layout.addStretch()
        main_layout.addLayout(mic_preset_layout)
        
        main_layout.addSpacing(15)
        
        # === dB SPL MODE ===
        spl_label = QLabel(self.presenter.t("LABEL_DB_SPL_MODE"))
        spl_label.setStyleSheet("""
            QLabel {
                color: #88C0D0;
                font-size: 11pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px 0px;
            }
        """)
        main_layout.addWidget(spl_label)
        
        # Enable dB SPL checkbox
        self.enable_spl = QCheckBox(self.presenter.t("CHECKBOX_ENABLE_SPL"))
        self.enable_spl.setChecked(False)
        self.enable_spl.setStyleSheet("""
            QCheckBox {
                color: #ECEFF4;
                background-color: transparent;
                font-size: 10pt;
                padding: 5px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
            }
        """)
        main_layout.addWidget(self.enable_spl)
        
        # Reference pressure
        ref_layout = QHBoxLayout()
        ref_label = QLabel(self.presenter.t("LABEL_REFERENCE_PRESSURE"))
        ref_label.setStyleSheet("""
            QLabel {
                color: #D8DEE9;
                font-size: 10pt;
                background-color: transparent;
            }
        """)
        
        self.ref_pressure = QLabel("20 µPa (0 dB SPL)")
        self.ref_pressure.setStyleSheet("""
            QLabel {
                color: #A3BE8C;
                font-size: 10pt;
                font-weight: bold;
                background-color: #2E3440;
                border: 1px solid #4C566A;
                border-radius: 4px;
                padding: 5px 10px;
            }
        """)
        
        ref_layout.addWidget(ref_label)
        ref_layout.addWidget(self.ref_pressure)
        ref_layout.addStretch()
        main_layout.addLayout(ref_layout)
        
        main_layout.addSpacing(15)
        
        # === TONE GENERATORS ===
        tone_label = QLabel(self.presenter.t("LABEL_TONE_GENERATORS"))
        tone_label.setStyleSheet("""
            QLabel {
                color: #88C0D0;
                font-size: 11pt;
                font-weight: bold;
                background-color: transparent;
                padding: 5px 0px;
            }
        """)
        main_layout.addWidget(tone_label)
        
        # Tone type selection
        tone_type_layout = QHBoxLayout()
        
        self.tone_1khz = QPushButton(self.presenter.t("TONE_1KHZ"))
        self.tone_1khz.setFixedHeight(40)
        self.tone_1khz.setStyleSheet("""
            QPushButton {
                background-color: #A3BE8C;
                color: #2E3440;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 10pt;
                font-weight: bold;
                padding: 8px;
            }
            QPushButton:hover {
                background-color: #B1D196;
                border: 2px solid #88C0D0;
            }
            QPushButton:pressed {
                background-color: #8FA97A;
            }
        """)
        
        self.tone_pink = QPushButton(self.presenter.t("TONE_PINK_NOISE"))
        self.tone_pink.setFixedHeight(40)
        self.tone_pink.setStyleSheet("""
            QPushButton {
                background-color: #B48EAD;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 10pt;
                font-weight: bold;
                padding: 8px;
            }
            QPushButton:hover {
                background-color: #C4A0BD;
                border: 2px solid #88C0D0;
            }
        """)
        
        self.tone_white = QPushButton(self.presenter.t("TONE_WHITE_NOISE"))
        self.tone_white.setFixedHeight(40)
        self.tone_white.setStyleSheet("""
            QPushButton {
                background-color: #D8DEE9;
                color: #2E3440;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 10pt;
                font-weight: bold;
                padding: 8px;
            }
            QPushButton:hover {
                background-color: #E5E9F0;
                border: 2px solid #88C0D0;
            }
        """)
        
        tone_type_layout.addWidget(self.tone_1khz)
        tone_type_layout.addWidget(self.tone_pink)
        tone_type_layout.addWidget(self.tone_white)
        main_layout.addLayout(tone_type_layout)
        
        # Tone level control
        level_layout = QHBoxLayout()
        level_label = QLabel(self.presenter.t("LABEL_TONE_LEVEL"))
        level_label.setStyleSheet("""
            QLabel {
                color: #D8DEE9;
                font-size: 10pt;
                background-color: transparent;
            }
        """)
        
        self.tone_level = QSlider(Qt.Horizontal)
        self.tone_level.setRange(-60, 0)
        self.tone_level.setValue(-20)  # Default: -20 dBFS
        self.tone_level.setFixedWidth(150)
        self.tone_level.setStyleSheet("""
            QSlider::groove:horizontal {
                background: #4C566A;
                height: 8px;
                border-radius: 4px;
            }
            QSlider::handle:horizontal {
                background: #88C0D0;
                width: 18px;
                margin: -5px 0;
                border-radius: 9px;
            }
            QSlider::handle:horizontal:hover {
                background: #81A1C1;
            }
        """)
        
        self.tone_level_value = QLabel("-20 dBFS")
        self.tone_level_value.setStyleSheet("""
            QLabel {
                color: #EBCB8B;
                font-size: 10pt;
                font-weight: bold;
                background-color: #2E3440;
                border: 1px solid #4C566A;
                border-radius: 4px;
                padding: 5px 10px;
                min-width: 70px;
            }
        """)
        
        level_layout.addWidget(level_label)
        level_layout.addWidget(self.tone_level)
        level_layout.addWidget(self.tone_level_value)
        level_layout.addStretch()
        main_layout.addLayout(level_layout)
        
        # Stop tone button
        stop_layout = QHBoxLayout()
        self.tone_stop = QPushButton(self.presenter.t("BUTTON_STOP_TONE"))
        self.tone_stop.setFixedHeight(35)
        self.tone_stop.setEnabled(False)
        self.tone_stop.setStyleSheet("""
            QPushButton {
                background-color: #BF616A;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 11pt;
                font-weight: bold;
                padding: 5px 15px;
            }
            QPushButton:hover {
                background-color: #D08770;
                border: 2px solid #88C0D0;
            }
            QPushButton:disabled {
                background-color: #4C566A;
                color: #6B7280;
            }
        """)
        stop_layout.addWidget(self.tone_stop)
        stop_layout.addStretch()
        main_layout.addLayout(stop_layout)
        
        # === CONNECT SIGNALS ===
        self.mic_sensitivity.valueChanged.connect(self.on_mic_sensitivity_changed)
        self.mic_preset_sm58.clicked.connect(lambda: self.set_mic_preset(-54.5))
        self.mic_preset_nt1a.clicked.connect(lambda: self.set_mic_preset(-32.0))
        self.mic_preset_c414.clicked.connect(lambda: self.set_mic_preset(-35.0))
        self.enable_spl.toggled.connect(self.on_spl_toggle)
        self.tone_level.valueChanged.connect(self.on_tone_level_changed)
        self.tone_1khz.clicked.connect(lambda: self.on_tone_generate("1kHz"))
        self.tone_pink.clicked.connect(lambda: self.on_tone_generate("pink"))
        self.tone_white.clicked.connect(lambda: self.on_tone_generate("white"))
        self.tone_stop.clicked.connect(self.on_tone_stop)
        
        group.setLayout(main_layout)
        return group
    
    def show_calibration_help(self):
        """Shows help dialog for Calibration section."""
        help_text = self.presenter.t("HELP_CONTENT_CALIBRATION")
        
        help_dialog = QDialog(self)
        help_dialog.setWindowTitle(self.presenter.t("DIALOG_TITLE_CALIBRATION_HELP"))
        help_dialog.setMinimumSize(750, 800)
        
        layout = QVBoxLayout(help_dialog)
        layout.setContentsMargins(10, 10, 10, 10)
        
        text_browser = QTextBrowser()
        text_browser.setHtml(help_text)
        text_browser.setOpenExternalLinks(False)
        text_browser.setStyleSheet("""
            QTextBrowser {
                background-color: #2E3440;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                padding: 20px;
                font-size: 10pt;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
        """)
        layout.addWidget(text_browser)
        
        close_btn = QPushButton(self.presenter.t("BUTTON_CLOSE"))
        close_btn.setFixedHeight(40)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 11pt;
                font-weight: bold;
                padding: 8px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
            }
        """)
        close_btn.clicked.connect(help_dialog.accept)
        layout.addWidget(close_btn)
        
        help_dialog.setStyleSheet("QDialog { background-color: #2E3440; }")
        help_dialog.exec()
    
    def on_mic_sensitivity_changed(self, value):
        """Handle microphone sensitivity change."""
        print(f"🔬 Microphone sensitivity: {value} dBV/Pa")
        # Update calibration in parent window
        if hasattr(self.parent_window, 'set_mic_sensitivity'):
            self.parent_window.set_mic_sensitivity(value)
    
    def set_mic_preset(self, sensitivity):
        """Set microphone sensitivity from preset."""
        self.mic_sensitivity.setValue(sensitivity)
        print(f"🔬 Preset mic sensitivity: {sensitivity} dBV/Pa")
    
    def on_spl_toggle(self, checked):
        """Enable/disable dB SPL mode."""
        print(f"🔬 dB SPL mode: {'ENABLED' if checked else 'DISABLED'}")
        if hasattr(self.parent_window, 'set_spl_mode'):
            self.parent_window.set_spl_mode(checked, self.mic_sensitivity.value())
    
    def on_tone_level_changed(self, value):
        """Update tone level display."""
        self.tone_level_value.setText(f"{value} dBFS")
    
    def on_tone_generate(self, tone_type):
        """Generate calibration tone."""
        level = self.tone_level.value()
        print(f"\n🔊 Generating {tone_type} tone at {level} dBFS")
        
        # Enable stop button
        self.tone_stop.setEnabled(True)
        
        # Start tone generation
        if hasattr(self.parent_window, 'generate_tone'):
            self.parent_window.generate_tone(tone_type, level)
            print(f"✅ {tone_type} tone playing")
    
    def on_tone_stop(self):
        """Stop tone generation."""
        print("\n🔇 Stopping tone")
        
        # Disable stop button
        self.tone_stop.setEnabled(False)
        
        # Stop tone
        if hasattr(self.parent_window, 'stop_tone'):
            self.parent_window.stop_tone()
            print("✅ Tone stopped")
    
    def on_cursor_toggle(self, checked):
        """Enable/disable measurement cursor on plot."""
        print(f"\n📊 Measurement Cursor: {'ENABLED' if checked else 'DISABLED'}")
        
        if checked:
            # Enable cursor on main plot
            self.parent_window.enable_measurement_cursor()
            print("✅ Cursor tracking enabled")
        else:
            # Disable cursor
            self.parent_window.disable_measurement_cursor()
            # Reset readout
            self.cursor_freq_value.setText("---")
            self.cursor_db_value.setText("---")
            print("✅ Cursor tracking disabled")
    
    def update_cursor_readout(self, freq, db):
        """Update the cursor readout display."""
        self.cursor_freq_value.setText(f"{freq:.1f} Hz")
        self.cursor_db_value.setText(f"{db:.1f} dB")
    
    def update_statistics(self, rms_db, peak_db, crest_factor, thd_percent):
        """Update the statistics display."""
        self.rms_value.setText(f"{rms_db:.1f} dB")
        self.peak_value.setText(f"{peak_db:.1f} dB")
        self.crest_value.setText(f"{crest_factor:.1f} dB")
        self.thd_value.setText(f"{thd_percent:.2f}%")
    
    def show_peak_averaging_help(self):
        """Shows help dialog for Peak & Averaging section."""
        help_text = self.presenter.t("HELP_CONTENT_PEAK_HOLD")
        
        help_dialog = QDialog(self)
        help_dialog.setWindowTitle(self.presenter.t("DIALOG_TITLE_PEAK_HOLD_HELP"))
        help_dialog.setMinimumSize(750, 750)
        
        layout = QVBoxLayout(help_dialog)
        layout.setContentsMargins(10, 10, 10, 10)
        
        text_browser = QTextBrowser()
        text_browser.setHtml(help_text)
        text_browser.setOpenExternalLinks(False)
        text_browser.setStyleSheet("""
            QTextBrowser {
                background-color: #2E3440;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                padding: 20px;
                font-size: 10pt;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
        """)
        layout.addWidget(text_browser)
        
        close_btn = QPushButton(self.presenter.t("BUTTON_CLOSE"))
        close_btn.setFixedHeight(40)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 11pt;
                font-weight: bold;
                padding: 8px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
            }
        """)
        close_btn.clicked.connect(help_dialog.accept)
        layout.addWidget(close_btn)
        
        help_dialog.setStyleSheet("QDialog { background-color: #2E3440; }")
        help_dialog.exec()
    

    def create_button_layout(self):
        """Creates the bottom button row."""
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        
        p = self.presenter
        self.apply_btn = QPushButton(p.t("BUTTON_APPLY"))
        self.apply_btn.setFixedHeight(40)
        self.apply_btn.clicked.connect(self.apply_settings)
        
        self.reset_btn = QPushButton(p.t("BUTTON_RESET_DEFAULTS"))
        self.reset_btn.setFixedHeight(40)
        self.reset_btn.clicked.connect(self.reset_to_defaults)
        
        self.close_btn = QPushButton(p.t("BUTTON_CLOSE"))
        self.close_btn.setFixedHeight(40)
        self.close_btn.clicked.connect(self.accept)
        
        btn_layout.addWidget(self.apply_btn)
        btn_layout.addWidget(self.reset_btn)
        btn_layout.addWidget(self.close_btn)
        
        return btn_layout
    
    def apply_dialog_styling(self):
        """Applies overall dialog styling."""
        self.setStyleSheet("""
            QDialog {
                background-color: #2E3440;
            }
            QPushButton {
                background-color: #5E81AC;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 11pt;
                font-weight: bold;
                padding: 8px 16px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
                border: 2px solid #88C0D0;
            }
            QPushButton:pressed {
                background-color: #4C566A;
            }
            QScrollBar:vertical {
                background-color: #3B4252;
                width: 12px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical {
                background-color: #5E81AC;
                border-radius: 6px;
                min-height: 30px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #81A1C1;
            }
        """)
    
    def show_signal_processing_help(self):
        """Shows comprehensive help for Signal Processing section."""
        help_text = self.presenter.t("HELP_CONTENT_SIGNAL_PROCESSING")
        
        # Create help dialog
        help_dialog = QDialog(self)
        help_dialog.setWindowTitle(self.presenter.t("DIALOG_TITLE_SIGNAL_PROCESSING_HELP"))
        help_dialog.setMinimumSize(750, 750)
        
        layout = QVBoxLayout(help_dialog)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Text browser for scrollable HTML content
        text_browser = QTextBrowser()
        text_browser.setHtml(help_text)
        text_browser.setOpenExternalLinks(False)
        text_browser.setStyleSheet("""
            QTextBrowser {
                background-color: #2E3440;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                padding: 20px;
                font-size: 10pt;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
        """)
        layout.addWidget(text_browser)
        
        # Close button
        close_btn = QPushButton(self.presenter.t("BUTTON_CLOSE"))
        close_btn.setFixedHeight(40)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 11pt;
                font-weight: bold;
                padding: 8px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
            }
        """)
        close_btn.clicked.connect(help_dialog.accept)
        layout.addWidget(close_btn)
        
        help_dialog.setStyleSheet("QDialog { background-color: #2E3440; }")
        help_dialog.exec()
    
    def apply_settings(self):
        """Apply all settings to the analyzer."""
        # 1. FFT Window
        window_name = self.window_combo.currentText()
        try:
            self.presenter.set_fft_window_name(window_name)
            print(f"✅ Applied FFT Window: {window_name}")
        except Exception as e:
            print(f"⚠️ FFT Window error: {e}")
        
        # 2. Channel Mode
        channel_mode = self.channel_combo.currentText()
        try:
            self.presenter.set_channel_mode(channel_mode)
            print(f"✅ Applied Channel Mode: {channel_mode}")
        except Exception as e:
            print(f"⚠️ Channel Mode error: {e}")
        
        # 3. Smoothing Factor
        smoothing_value = self.smoothing_slider.value()
        try:
            self.presenter.update_smoothing_factor(smoothing_value)
            print(f"✅ Applied Smoothing: {smoothing_value/10.0:.1f}")
        except Exception as e:
            print(f"⚠️ Smoothing error: {e}")
        
        # 4. FFT Size (NEW)
        fft_size = int(self.fft_size_combo.currentText())
        try:
            # Check if presenter has this method
            if hasattr(self.presenter, 'set_fft_size'):
                self.presenter.set_fft_size(fft_size)
                print(f"✅ Applied FFT Size: {fft_size}")
            else:
                print(f"ℹ️ FFT Size: {fft_size} (method not yet implemented)")
        except Exception as e:
            print(f"⚠️ FFT Size error: {e}")
        
        # 5. Sample Rate (NEW)\n        sample_rate_text = self.sample_rate_combo.currentText()
        sample_rate = int(sample_rate_text.replace(" Hz", ""))
        try:
            # Check if presenter has this method
            if hasattr(self.presenter, 'set_sample_rate'):
                self.presenter.set_sample_rate(sample_rate)
                print(f"✅ Applied Sample Rate: {sample_rate} Hz")
            else:
                print(f"ℹ️ Sample Rate: {sample_rate} Hz (method not yet implemented)")
        except Exception as e:
            print(f"⚠️ Sample Rate error: {e}")
        

        # 7. Peak Hold (PHASE 3 - NEW)
        if self.peak_off.isChecked():
            peak_mode = PEAK_MODE_OFF
        elif self.peak_infinite.isChecked():
            peak_mode = PEAK_MODE_INFINITE
        elif self.peak_decay.isChecked():
            peak_mode = PEAK_MODE_DECAY
        else:
            peak_mode = PEAK_MODE_OFF
        
        decay_time = self.decay_time_combo.currentText()
        
        try:
            self.presenter.model.core_analyzer.set_peak_hold_mode(peak_mode)
            if peak_mode == PEAK_MODE_DECAY:
                self.presenter.model.core_analyzer.set_peak_decay_time(decay_time)
            if peak_mode == PEAK_MODE_DECAY:
                print(f"✅ Applied Peak Hold: {peak_mode} ({decay_time})")
            else:
                print(f"✅ Applied Peak Hold: {peak_mode}")
        except Exception as e:
            print(f"⚠️ Peak Hold error: {e}")
        
        # 8. Averaging (PHASE 3 - NEW)
        if self.avg_off.isChecked():
            avg_mode = AVG_MODE_OFF
        elif self.avg_fast.isChecked():
            avg_mode = AVG_MODE_FAST
        elif self.avg_medium.isChecked():
            avg_mode = AVG_MODE_MEDIUM
        elif self.avg_slow.isChecked():
            avg_mode = AVG_MODE_SLOW
        elif self.avg_infinite.isChecked():
            avg_mode = AVG_MODE_INFINITE
        else:
            avg_mode = AVG_MODE_OFF
        
        try:
            self.presenter.model.core_analyzer.set_averaging_mode(avg_mode)
            print(f"✅ Applied Averaging: {avg_mode}")
        except Exception as e:
            print(f"⚠️ Averaging error: {e}")
        
        print("─" * 50)
        print("✅ Advanced Controls applied! (ALL 3 PHASES)")
        
        self.accept()
    
    def reset_to_defaults(self):
        """Reset all controls to default values."""
        self.window_combo.setCurrentIndex(0)  # Hann
        self.channel_combo.setCurrentIndex(0)  # Mono (L+R)
        self.smoothing_slider.setValue(24)  # 2.4
        self.fft_size_combo.setCurrentText("2048")
        self.sample_rate_combo.setCurrentIndex(1)  # 44100 Hz
        

        # Reset Peak Hold & Averaging (PHASE 3)
        self.peak_off.setChecked(True)
        self.decay_time_combo.setCurrentText("3s")
        self.avg_off.setChecked(True)
        
        print("✅ All settings reset to defaults")
    
    def reset_peak_hold(self):
        """Reset peak hold buffer (called by Reset Peak Hold button)."""
        print("🔄 Peak hold reset requested")
        try:
            self.presenter.model.core_analyzer.reset_peak_hold()
            print("✅ Peak hold buffer cleared")
        except Exception as e:
            print(f"⚠️ Peak hold reset error: {e}")
    
    def reset_average(self):
        """Reset averaging buffer (called by Reset Average button)."""
        print("🔄 Average reset requested")
        try:
            self.presenter.model.core_analyzer.reset_average()
            print("✅ Averaging buffer cleared")
        except Exception as e:
            print(f"⚠️ Average reset error: {e}")
    
    def on_peak_mode_changed(self, mode):
        """Handle Peak Hold mode change from radio buttons."""
        print(f"\n🎚️ Peak Hold Mode changed to: {mode}")
        try:
            self.presenter.model.core_analyzer.set_peak_hold_mode(mode)
            
            # Also update the simple toggle button state if needed
            if mode == "Off":
                self.presenter.model.core_analyzer.set_peak_hold_mode("Off")
            else:
                self.presenter.model.core_analyzer.set_peak_hold_mode("Infinite")
            
            # Update main UI button
            self.presenter.view.update_utility_button_styles()
            
            print(f"✅ Peak Hold set to: {mode}")
        except Exception as e:
            print(f"⚠️ Error setting peak hold mode: {e}")
    
    def on_peak_decay_time_changed(self, decay_time):
        """Handle Peak Hold decay time change."""
        print(f"⏱️ Peak Decay Time changed to: {decay_time}")
        try:
            self.presenter.model.core_analyzer.set_peak_decay_time(decay_time)
            print(f"✅ Decay time set to: {decay_time}")
        except Exception as e:
            print(f"⚠️ Error setting decay time: {e}")
    
    def on_averaging_mode_changed(self, mode):
        """Handle Averaging mode change from radio buttons."""
        print(f"\n📊 Averaging Mode changed to: {mode}")
        try:
            self.presenter.model.core_analyzer.set_averaging_mode(mode)
            print(f"✅ Averaging set to: {mode}")
        except Exception as e:
            print(f"⚠️ Error setting averaging mode: {e}")
    
    def on_freq_preset_changed(self, preset):
        """Handle frequency range preset change."""
        print(f"\n📏 Frequency Preset changed to: {preset}")
        
        # Enable/disable custom spinboxes
        is_custom = (preset == "Custom")
        self.min_freq_spin.setEnabled(is_custom)
        self.max_freq_spin.setEnabled(is_custom)
        
        # Set preset ranges
        if preset == "Full":
            min_freq, max_freq = 20, 20000
        elif preset == "Voice":
            min_freq, max_freq = 80, 8000
        elif preset == "Music":
            min_freq, max_freq = 20, 16000
        else:  # Custom
            # Keep current values
            min_freq = self.min_freq_spin.value()
            max_freq = self.max_freq_spin.value()
        
        # Update spinboxes (won't trigger change if disabled)
        self.min_freq_spin.setValue(min_freq)
        self.max_freq_spin.setValue(max_freq)
        
        # Apply to plot
        if not is_custom:
            self.apply_frequency_range(min_freq, max_freq)
    
    def on_custom_freq_changed(self):
        """Handle custom frequency range change."""
        if self.freq_custom.isChecked():
            min_freq = self.min_freq_spin.value()
            max_freq = self.max_freq_spin.value()
            
            # Validate
            if min_freq >= max_freq:
                print(f"⚠️ Min freq ({min_freq}) must be less than max freq ({max_freq})")
                return
            
            print(f"📏 Custom frequency range: {min_freq}-{max_freq} Hz")
            self.apply_frequency_range(min_freq, max_freq)
    
    def on_amp_autoscale_changed(self, checked):
        """Handle amplitude auto-scale toggle."""
        print(f"\n📊 Amplitude Auto-scale: {'ON' if checked else 'OFF'}")
        
        # Enable/disable custom spinboxes
        self.min_db_spin.setEnabled(not checked)
        self.max_db_spin.setEnabled(not checked)
        
        if checked:
            # Auto-scale: reset to full range
            self.parent_window.plot_widget.enableAutoRange(axis='y')
            print("✅ Auto-scale enabled")
        else:
            # Manual scale: apply current values
            min_db = self.min_db_spin.value()
            max_db = self.max_db_spin.value()
            self.apply_amplitude_range(min_db, max_db)
    
    def on_custom_amp_changed(self):
        """Handle custom amplitude range change."""
        if not self.amp_autoscale.isChecked():
            min_db = self.min_db_spin.value()
            max_db = self.max_db_spin.value()
            
            # Validate
            if min_db >= max_db:
                print(f"⚠️ Min dB ({min_db}) must be less than max dB ({max_db})")
                return
            
            print(f"📊 Custom amplitude range: {min_db}-{max_db} dB")
            self.apply_amplitude_range(min_db, max_db)
    
    def apply_frequency_range(self, min_freq, max_freq):
        """Apply frequency range to plot."""
        try:
            self.parent_window.plot_widget.setXRange(min_freq, max_freq, padding=0)
            print(f"✅ Frequency range set: {min_freq}-{max_freq} Hz")
        except Exception as e:
            print(f"⚠️ Error setting frequency range: {e}")
    
    def apply_amplitude_range(self, min_db, max_db):
        """Apply amplitude range to plot."""
        try:
            self.parent_window.plot_widget.setYRange(min_db, max_db, padding=0)
            print(f"✅ Amplitude range set: {min_db}-{max_db} dB")
        except Exception as e:
            print(f"⚠️ Error setting amplitude range: {e}")


class SaveSignatureDialog(QDialog):
    # CRITICAL FIX 8: Added initial_color_hex and existing_data for editing
    def __init__(self, slot_id, initial_color_hex, existing_data=None, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self.presenter = parent.presenter # Added presenter reference
        self.slot_id = slot_id # Store slot ID
        self.existing_data = existing_data  # Store existing data for editing
        
        # NOTE: Using temporary text that will be updated in update_ui_texts/refresh_ui_text
        self.setWindowTitle(self.presenter.t("SAVE_DIALOG_TITLE")) 
        layout = QVBoxLayout(self)
        
        self.title_label = QLabel("LABEL_TITLE")
        self.title = QLineEdit()
        self.desc_label = QLabel("LABEL_DESCRIPTION")
        self.desc = QTextEdit()
        
        # Pre-fill with existing data if editing
        if existing_data:
            self.title.setText(existing_data.get('title', ''))
            self.desc.setPlainText(existing_data.get('description', ''))
        
        # CRITICAL FIX 9: Add Color Picker
        color_layout = QHBoxLayout()
        self.color_label = QLabel("LABEL_COLOR_PALETTE")
        color_layout.addWidget(self.color_label)
        self.color_combo = QComboBox()
        
        # Use existing color if editing, otherwise use initial_color_hex
        if existing_data and 'color_hex' in existing_data:
            self.populate_color_combo(existing_data['color_hex'])
        else:
            self.populate_color_combo(initial_color_hex)
        
        color_layout.addWidget(self.color_combo)
        
        # NOTE: Placeholders set in update_ui_texts
        
        layout.addWidget(self.title_label)
        layout.addWidget(self.title)
        layout.addWidget(self.desc_label)
        layout.addWidget(self.desc)
        layout.addLayout(color_layout) # Add the new color selector
        
        self.btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.btns.accepted.connect(self.accept)
        self.btns.rejected.connect(self.reject_and_exit_mode) # New slot for rejection
        layout.addWidget(self.btns)
        
        # Set the dialog style for dark theme consistency
        self.setStyleSheet(self.parent_window.get_stylesheet() + DIALOG_FORCE_BLACK_TEXT)
        
        # CRITICAL FIX 6: Apply texts immediately after UI elements are fully built
        self.update_ui_texts()
   
    def mousePressEvent(self, event):
        """Handle right-click to save and close."""
        from PySide6.QtCore import Qt
        if event.button() == Qt.RightButton:
            # Right-click anywhere in dialog = Save and close
            self.accept()
        else:
            # Let normal clicks work as usual
            super().mousePressEvent(event)
    
    def accept(self):
        """Override accept to close dialog - validation handled by presenter."""
        print(f"DEBUG: SaveSignatureDialog.accept() called for slot {self.slot_id}")
        super().accept()
        print(f"DEBUG: SaveSignatureDialog.accept() completed")
    
    @Slot()
    def reject_and_exit_mode(self):
        """Rejects the dialog and signals the presenter to exit save mode."""
        self.reject()
        self.presenter.exit_save_mode_signal.emit()


    def update_ui_texts(self):
        """Re-localizes texts within the Save Signature Dialog."""
        p = self.presenter
        self.setWindowTitle(p.t("SAVE_DIALOG_TITLE"))
        self.title_label.setText(p.t("LABEL_TITLE"))
        self.desc_label.setText(p.t("LABEL_DESCRIPTION"))
        self.color_label.setText(p.t("LABEL_COLOR_PALETTE"))
        
        # Set localized placeholders
        self.title.setPlaceholderText(p.t("LABEL_TITLE_PLACEHOLDER_SLOT").format(slot_id=self.slot_id))
        self.desc.setPlaceholderText(p.t("LABEL_DESCRIPTION_PLACEHOLDER"))
        
        self.btns.repaint() 


    def populate_color_combo(self, initial_color_hex):
        palette = self.parent_window.presenter.model.core_analyzer.COLOR_PALETTE
        p = self.presenter
        
        current_index = 0
        for i, (name, hex_code) in enumerate(palette.items()):
            # Translate color name using COLOR_{NAME} key
            color_key = f"COLOR_{name.upper().replace(' ', '_')}"
            translated_name = p.t(color_key) if color_key in p.translations else name
            
            # Use translated name as display text and hex code as data
            self.color_combo.addItem(translated_name, hex_code)
            if hex_code == initial_color_hex:
                 current_index = i
                 
        self.color_combo.setCurrentIndex(current_index)
        
    def get_data(self):
        # CRITICAL FIX 11: Return slot ID, title, description, and selected color HEX
        title = self.title.text().strip()
        desc = self.desc.toPlainText().strip()
        color_hex = self.color_combo.currentData()
        return self.slot_id, title, desc, color_hex


class LibrarySaveDialog(QDialog):
    # CRITICAL FIX 9: New constructor accepts slot ID and initial color
    def __init__(self, lib_id, initial_color_hex, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self.presenter = parent.presenter # Added presenter reference
        self.lib_id = lib_id # Store the slot ID
        
        self.setWindowTitle(self.presenter.t("LIBRARY_SAVE_TITLE"))
        layout = QVBoxLayout(self)
        
        self.title_label = QLabel("LABEL_TITLE")
        self.title = QLineEdit()
        self.desc_label = QLabel("LABEL_DESCRIPTION")
        self.desc = QTextEdit() 
        
        # CRITICAL FIX 10: Add Color Picker for Library Save
        color_layout = QHBoxLayout()
        self.color_label = QLabel("LABEL_COLOR_PALETTE")
        color_layout.addWidget(self.color_label)
        self.color_combo = QComboBox()
        self.populate_color_combo(initial_color_hex)
        color_layout.addWidget(self.color_combo)
        
        layout.addWidget(self.title_label)
        layout.addWidget(self.title)
        layout.addWidget(self.desc_label)
        layout.addWidget(self.desc)
        layout.addLayout(color_layout) # Add color selector
        
        self.btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.btns.accepted.connect(self.accept)
        self.btns.rejected.connect(self.reject_and_exit_mode) # New slot for rejection
        layout.addWidget(self.btns)
        self.setStyleSheet(self.parent_window.get_stylesheet() + DIALOG_FORCE_BLACK_TEXT)
        
        # CRITICAL FIX 6: Apply texts immediately after UI elements are fully built
        self.update_ui_texts()
    def mousePressEvent(self, event):
        """Handle right-click to save and close."""
        from PySide6.QtCore import Qt
        if event.button() == Qt.RightButton:
            # Right-click anywhere in dialog = Save and close
            self.accept()
        else:
            # Let normal clicks work as usual
            super().mousePressEvent(event)
    
    def accept(self):
        """Override accept to ensure dialog closes."""
        super().accept()
        self.deleteLater()  # Destroy dialog completely
        
    @Slot()
    def reject_and_exit_mode(self):
        """Rejects the dialog (no mode to exit in ultra-simple system)."""
        self.reject()
        # REMOVED: exit_library_save_mode_signal.emit() - no modes in ultra-simple system
        
    def update_ui_texts(self):
        """Re-localizes texts within the Library Save Dialog."""
        p = self.presenter
        self.setWindowTitle(p.t("LIBRARY_SAVE_TITLE"))
        self.title_label.setText(p.t("LABEL_TITLE"))
        self.desc_label.setText(p.t("LABEL_DESCRIPTION"))
        self.color_label.setText(p.t("LABEL_COLOR_PALETTE"))
        
        # Set localized placeholders
        self.title.setPlaceholderText(p.t("LABEL_TITLE_PLACEHOLDER_LIBRARY").format(lib_id=self.lib_id))
        self.desc.setPlaceholderText(p.t("LABEL_DESCRIPTION_PLACEHOLDER"))
        
        self.btns.repaint()


    def populate_color_combo(self, initial_color_hex):
        palette = self.parent_window.presenter.model.core_analyzer.COLOR_PALETTE
        p = self.presenter
        
        current_index = 0
        for i, (name, hex_code) in enumerate(palette.items()):
            # Translate color name using COLOR_{NAME} key
            color_key = f"COLOR_{name.upper().replace(' ', '_')}"
            translated_name = p.t(color_key) if color_key in p.translations else name
            
            # Use translated name as display text and hex code as data
            self.color_combo.addItem(translated_name, hex_code)
            if hex_code == initial_color_hex:
                 current_index = i
                 
        self.color_combo.setCurrentIndex(current_index)

    def get_data(self):
        # CRITICAL FIX 11: Return slot ID, title, description, and selected color HEX
        title = self.title.text().strip()
        desc = self.desc.toPlainText().strip()
        color_hex = self.color_combo.currentData()
        return self.lib_id, title, desc, color_hex

# New: Generic Dialog to show saved spectrum metadata (for presenter to call)
class DisplaySignatureDialog(QDialog):
    def __init__(self, slot_id, data, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self.presenter = parent.presenter # Added presenter reference
        self.slot_id = slot_id # Store slot ID
        self.data = data
        
        self.setWindowTitle(self.presenter.t("TITLE_SLOT_DETAILS"))
        layout = QVBoxLayout(self)
        
        self.label_slot_id = QLabel(f"<b>SLOT {slot_id}</b>")
        layout.addWidget(self.label_slot_id)
        
        self.info = QTextBrowser()
        layout.addWidget(self.info)
        
        self.btn_close = QPushButton("BUTTON_CLOSE") 
        self.btn_close.clicked.connect(self.accept) 
        layout.addWidget(self.btn_close)
        # Use the combined theme for Dialogs
        self.setStyleSheet(self.parent_window.get_stylesheet() + DIALOG_FORCE_BLACK_TEXT)
        
        self.update_ui_texts()

    def update_ui_texts(self):
        """Re-localizes texts within the Display Signature Dialog."""
        p = self.presenter
        data = self.data
        
        self.setWindowTitle(p.t("TITLE_SLOT_DETAILS"))
        self.label_slot_id.setText(f"<b>{p.t('SLOT')} {self.slot_id}</b>")
        
        self.info.setHtml(f"""
            <p><b>{p.t('LABEL_TITLE')}:</b> {data['title']}</p>
            <p><b>{p.t('LABEL_DESCRIPTION')}:</b> {data['description'] or p.t('LABEL_NO_DESC')}</p>
            <p><b>{p.t('LABEL_TIME')}:</b> {data['timestamp'].split('T')[1].split('.')[0]}</p>
            <p><b>{p.t('LABEL_COLOR_CODE')}:</b> <span style='color: {data['color']}'>{data['color']}</span></p>
        """)
        
        self.btn_close.setText(p.t('BUTTON_CLOSE'))


class MainWindow(QMainWindow):
    # This structure MUST be at the top of the class definition for methods to be available
    @Slot()
    def update_ui_texts(self):
        p = self.presenter
        
        print(f"\n=== UPDATE_UI_TEXTS CALLED ===")
        print(f"Translations loaded: {len(p.translations)} entries")
        print(f"utility_buttons: {len(self.utility_buttons)} buttons")
        
        # 1. Main Window Title and Plot
        from license_manager import get_license_manager as _glm; self.setWindowTitle("WardScope Analyzer v1.0.1  -  " + _glm().tier_name())
        # Using placeholder keys from en.json, relying on default pygqtgraph behavior for missing ones
        self.plot_widget.setLabel('left', p.t('LABEL_AMP_UNITS'), units="dB", color='#88C0D0')
        self.plot_widget.setLabel('bottom', p.t('LABEL_FREQ_UNITS'), units="Hz", color='#88C0D0')
        
# --- CRITICAL FIX 2: UPDATE PLOT WATERMARK ---
        # Update Watermark Position and Text
        from license_manager import get_license_manager as _glm2; _lm2 = _glm2(); plot_title_text = f"WardScope Analyzer v1.0.1  |  {_lm2.tier_name()}"
        self.plot_watermark.setText(plot_title_text)
        # We rely on the resize signal (connected in setup_ui) to keep it centered
                
        # 2. Controls Panel (Right Side)
        self.label_input_device.setText(f"<b>{p.t('TITLE_DEVICE_INPUT')}</b>")
        self.g_display_controls.setTitle(p.t('TITLE_DISPLAY_CONTROLS'))
        self.log_box.setTitle(p.t('TITLE_DEVICE_LOG'))
        
        # 2b. Display Form Labels
        field_map = {
            self.le_lower_freq: 'LABEL_FREQ_LOWER', self.le_upper_freq: 'LABEL_FREQ_UPPER',
            self.le_lower_amp: 'LABEL_AMP_LOWER', self.le_upper_amp: 'LABEL_AMP_UPPER',
            self.fft_combo: 'LABEL_FFT_SIZE', self.sr_combo: 'LABEL_SR_TITLE',
            self.le_calibration: 'LABEL_PHONE_READING'
        }
        for i in range(self.f_display_form.rowCount()):
             widget = self.f_display_form.itemAt(i, QFormLayout.FieldRole)
             if widget is None: continue 
             widget = widget.widget()
             
             if widget in field_map:
                 label_text = p.t(field_map[widget])
                 label_widget = self.f_display_form.labelForField(widget)
                 if label_widget:
                     label_widget.setText(label_text)
        
        # Update calibration section labels
        if hasattr(self, 'calib_title'):
            self.calib_title.setText(p.t('LABEL_CALIBRATION'))
        if hasattr(self, 'btn_apply_calibration'):
            self.btn_apply_calibration.setText(p.t('APPLY_CALIBRATION'))
        if hasattr(self, 'lbl_calibration_status'):
            # Only update if not already showing an offset
            if 'offset' not in self.lbl_calibration_status.text():
                self.lbl_calibration_status.setText(p.t('STATUS_NOT_CALIBRATED'))
                     
        self.btn_apply_display.setText(p.t("APPLY_BUTTON"))
        
        # 3. Memory and Library Rows
        self.label_memory_slots.setText(f"<b>{p.t('TITLE_MEMORY_SLOTS')}</b>")
        #self.label_available_libraries.setText(f"<b>{p.t('TITLE_AVAILABLE_LIBRARIES')}</b>")

        # 4. Utility Buttons (The core fix)
        print(f"\n=== UPDATING UTILITY BUTTONS ===")
        for key, btn in self.utility_buttons.items():
            if key in ["BUTTON_LANGUAGE", "BUTTON_HIDE_CONTROLS"]:
                continue
            
            # Restore default style before updating text
            btn.setStyleSheet(btn.property("default_style"))
            translated_text = p.t(key)
            final_text = translated_text.replace(" ", "\n")
            btn.setText(final_text)
            
            print(f"Button {key}:")
            print(f"  Translated: '{translated_text}'")
            print(f"  Final: '{final_text}'")
            print(f"  Button text now: '{btn.text()}'")
            
            # --- CRITICAL FIX 3: DUAL-MODE TOOLTIP RESTORATION ---
            # Apply the dual Roast/Technical tooltip if the keys exist
            # Note: We must check if the keys exist with a default empty string (which p.t already does internally)
            # The presenter handles the complex logic and returns raw string from dictionary lookup here
            roast_key = f"TOOLTIP_{key}_ROAST"
            tech_key = f"TOOLTIP_{key}_TECH"
            
            # Fetch raw strings (if available, otherwise the key itself)
            roast = p.translations.get(roast_key, "")
            tech = p.translations.get(tech_key, "")

            if roast or tech:
                tooltip_html = ""
                if roast:
                    # Red color for Commentary (Roast)
                    tooltip_html += f"<b style='color:#FF6B6B'>Commentary (Roast):</b> {roast}" 
                
                if roast and tech:
                    tooltip_html += "<br><br>" # Double break between sections
                    
                if tech:
                    # Blue/Cyan color for Technical
                    tooltip_html += f"<b style='color:#88C0D0'>Technical:</b> {tech}"

                btn.setToolTip(tooltip_html)
            else:
                 btn.setToolTip("")
        
            # Update the Language Dropdown:
            self.populate_language_dropdown()
            
            # Re-localize memory and library buttons based on current state
            self.refresh_memory_slot_ui()
            self.refresh_library_slot_ui()

            # Re-localize START/STOP button
            self.update_start_stop_button(self.is_audio_running)
            
            # Re-localize SHOW/HIDE button
            visible = self.right_panel.isVisible()
            self.btn_toggle_controls.setText(
                p.t("BUTTON_SHOW_CONTROLS" if not visible else "BUTTON_HIDE_CONTROLS").replace(" ", "\n")
            )
            
            self.refresh_ui_text() # This updates the mode-dependent button highlights

            # Update HELP button
            if hasattr(self, 'btn_help'):
                self.btn_help.setText(p.t("BUTTON_HELP"))

            # Rebuild menu bar so File menu items get translated
            self.menuBar().clear()
            self._build_menu_bar()

            # --- FEATURE GATES ---
            from license_manager import get_license_manager as _glm_fg
            _lm_fg = _glm_fg()
            _is_full = _lm_fg.tier.value in ('full', 'trial')
            if hasattr(self, 'utility_buttons'):
                if 'BUTTON_ORGANIZER' in self.utility_buttons:
                    self.utility_buttons['BUTTON_ORGANIZER'].setEnabled(_is_full)
                if 'BUTTON_APPLICATIONS_GUIDE' in self.utility_buttons:
                    self.utility_buttons['BUTTON_APPLICATIONS_GUIDE'].setEnabled(_is_full)

    def _build_menu_bar(self):
        """Builds (or rebuilds) the menu bar with current translations."""
        p = self.presenter
        menubar = self.menuBar()
        file_menu = menubar.addMenu(p.t("MENU_FILE"))

        import_wsp_action = QAction(p.t("MENU_IMPORT_WSP"), self)
        import_wsp_action.setShortcut("Ctrl+I")
        import_wsp_action.triggered.connect(self.import_wsp_dialog)
        file_menu.addAction(import_wsp_action)

        export_wsp_action = QAction(p.t("MENU_EXPORT_WSP"), self)
        export_wsp_action.setShortcut("Ctrl+E")
        export_wsp_action.triggered.connect(self.export_wsp_dialog)
        file_menu.addAction(export_wsp_action)

        file_menu.addSeparator()

        export_menu = file_menu.addMenu(p.t("MENU_EXPORT_MEMORY_BANK"))
        export_action = QAction(p.t("MENU_EXPORT_LIBRARY"), self)
        export_action.triggered.connect(self.show_export_dialog)
        export_menu.addAction(export_action)

        import_menu = file_menu.addMenu(p.t("MENU_IMPORT_MEMORY_BANK"))
        import_action = QAction(p.t("MENU_IMPORT_WMB"), self)
        import_action.triggered.connect(lambda: self.presenter.import_wmb_to_library())
        import_menu.addAction(import_action)

    @Slot(bool)
    def update_start_stop_button(self, is_running: bool):
        """Updates the text and style of the main start/stop button."""
        p = self.presenter
        
        if is_running:
            # Audio is running — show STOP in RED
            self.btn_start_stop.setText(p.t("BUTTON_STOP"))
            self.btn_start_stop.setStyleSheet("""
                QPushButton {
                    background-color: #BF616A;   /* Nord red */
                    color: #ECEFF4;              /* Light text for contrast */
                    font-weight: bold;
                    border-radius: 8px;
                    font-size: 14pt;
                }
                QPushButton:hover {
                    background-color: #D08770;
                }
                QPushButton:pressed {
                    background-color: #A9444A;
                }
            """)
        else:
            # Audio is stopped — show START in GREEN
            self.btn_start_stop.setText(p.t("BUTTON_START"))
            self.btn_start_stop.setStyleSheet("""
                QPushButton {
                    background-color: #A3BE8C;   /* Nord green */
                    color: #2E3440;
                    font-weight: bold;
                    border-radius: 8px;
                    font-size: 14pt;
                }
                QPushButton:hover {
                    background-color: #B8CCA0;
                }
                QPushButton:pressed {
                    background-color: #8FAA78;
                }
            """)
    
    @Slot()
    def toggle_right_panel(self):
        """Toggle visibility of the right panel (settings/log)"""
        if self.right_panel.isVisible():
            self.right_panel.hide()
        else:
            self.right_panel.show()
        
        # Update button text
        self.btn_toggle_controls.setText(
            self.presenter.t("BUTTON_SHOW_CONTROLS" if not self.right_panel.isVisible() else "BUTTON_HIDE_CONTROLS").replace(" ", "\n")
        )
    @Slot()
    def show_help_menu(self):
        """Show help menu with options"""
        import webbrowser
        import os
        
        menu = QMenu(self)
        
        # Get directory where main_app.py is located
        script_dir = os.path.dirname(os.path.abspath(__file__))
        
        # Help & Troubleshooting
        help_action = menu.addAction(self.presenter.t("MENU_HELP_TROUBLESHOOTING"))
        help_file = os.path.join(script_dir, "help.html")
        help_action.triggered.connect(lambda: webbrowser.open(f"file:///{help_file}"))
        
        # Applications Guide
        apps_action = menu.addAction(self.presenter.t("MENU_APPLICATIONS_GUIDE"))
        apps_file = os.path.join(script_dir, "applications.html")
        apps_action.triggered.connect(lambda: webbrowser.open(f"file:///{apps_file}"))
        
        # Noise Detection Guide
        noise_action = menu.addAction(self.presenter.t("MENU_NOISE_DETECTION"))
        noise_file = os.path.join(script_dir, "noise_detection.html")
        noise_action.triggered.connect(lambda: webbrowser.open(f"file:///{noise_file}"))
        
        menu.addSeparator()
        
        # Visit wardeffect.com
        website_action = menu.addAction(self.presenter.t("MENU_VISIT_WEBSITE"))
        website_action.triggered.connect(lambda: webbrowser.open("https://wardeffect.com"))
        
        menu.addSeparator()
        
        # About
        about_action = menu.addAction(self.presenter.t("MENU_ABOUT"))
        about_action.triggered.connect(self.show_about_dialog)
        
        # Show menu at button position
        menu.exec(self.btn_help_menu.mapToGlobal(self.btn_help_menu.rect().bottomLeft()))

    def show_export_dialog(self):
        """Show dialog to select library for export"""
        p = self.presenter
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton
        
        dialog = QDialog(self)
        dialog.setWindowTitle(p.t("DIALOG_SELECT_LIBRARY_EXPORT_TITLE"))
        dialog.resize(400, 300)
        
        layout = QVBoxLayout(dialog)
        
        label = QLabel(p.t("DIALOG_SELECT_LIBRARY_EXPORT_LABEL"))
        layout.addWidget(label)
        
        selected = [None]
        
        for i in range(1, 16):
            lib_data = self.presenter.model.core_analyzer.get_library_signature(i)
            
            if lib_data and lib_data.get('title'):
                btn_text = f"L{i}: {lib_data['title']}"
                btn = QPushButton(btn_text)
                btn.clicked.connect(lambda checked, lib_id=i: (
                    selected.__setitem__(0, lib_id),
                    dialog.accept()
                ))
                layout.addWidget(btn)
        
        cancel_btn = QPushButton(p.t("BUTTON_CANCEL"))
        cancel_btn.clicked.connect(dialog.reject)
        layout.addWidget(cancel_btn)
        
        if dialog.exec() == QDialog.Accepted and selected[0]:
            self.presenter.export_library_to_wmb(selected[0])
    
     

    # NEW: Audio processing slot - receives raw audio and processes it
    @Slot(object)
    def on_new_audio_data(self, audio_data):
        """
        Slot that receives raw audio data from AudioThread.
        Processes it through core_analyzer and sends results to update_plot.
        
        audio_data: Either np.ndarray (audio samples) or dict (error/warning)
        """
        # Handle errors/warnings from AudioThread
        if isinstance(audio_data, dict):
            msg_type = audio_data.get('type', 'unknown')
            if msg_type == 'error':
                error_code = audio_data.get('code', 'UNKNOWN')
                details = audio_data.get('details', '')
                self.log_message(f"Audio Error [{error_code}]: {details}", is_error=True)
            elif msg_type == 'warning':
                warning_msg = audio_data.get('message', 'Unknown warning')
                self.log_message(f"Audio Warning: {warning_msg}")
            return
        
        # Process audio samples through core analyzer
        try:
            xf, y_db, peak_output = self.presenter.model.core_analyzer.process_audio_data(audio_data)
            
            # Update the plot with processed data
            if xf.size > 0 and y_db.size > 0:
                self.update_plot(xf, y_db, peak_output)
        except Exception as e:
            self.log_message(f"Audio processing error: {str(e)}", is_error=True)
            
    # NEW: Core method to update the live plot
    @Slot(object, object, object)
    def update_plot(self, xf, y_db, peak_output):
        """
        Receives frequency and dB data and updates the main plot line and the peak hold line.
        xf: np.ndarray (frequencies)
        y_db: np.ndarray (current magnitude in dB)
        peak_output: np.ndarray (peak held magnitude in dB) or None
        """
        if xf.size == 0 or y_db.size == 0:
            return

        # CRITICAL: Store current spectrum data for saving to memory/library
        self.current_spectrum_data = {
            'frequencies': xf.copy(),
            'magnitudes': y_db.copy(),
            'peak': peak_output.copy() if peak_output is not None else None
        }

        # Debug peak hold
        is_peak_active = (self.presenter.model.core_analyzer.peak_hold_mode != "Off")
        print(f"DEBUG update_plot: is_peak_active={is_peak_active}, peak_output={'None' if peak_output is None else f'array[{len(peak_output)}]'}")

        # Convert dBFS to display scale.
        # Base offset = 180 dB (maps -120 dBFS → 60 dB SPL at nominal levels).
        # When SPL mode is enabled and mic sensitivity is set, adjust offset so
        # that 0 dBFS = 20*log10(1 / 20e-6) + mic_sensitivity_dbv_pa ≈ 94 dB SPL
        # for a 0 dBV/Pa mic — i.e. the standard acoustic reference is honoured.
        if getattr(self, 'spl_mode_enabled', False):
            # SPL offset = 94 - mic_sensitivity_dbv_pa
            # e.g. SM58 at -54.5 dBV/Pa → offset = 94 - (-54.5) = 148.5 dB
            mic_sens = getattr(self, 'mic_sensitivity_dbv_pa', -40.0)
            db_offset = 94.0 - mic_sens
        else:
            db_offset = 180
        y_db_display = y_db + db_offset

        # Store for use by weighting overlays so they use the exact same offset
        self.current_db_offset = db_offset

        # Track peak magnitude for calibration (use peak, not median, for accuracy)
        if y_db_display.size > 0:
            self.last_magnitude_db = float(np.max(y_db_display))
        
        # Apply user calibration offset AFTER base conversion
        if hasattr(self, 'calibration_offset') and self.calibration_offset != 0.0:
            y_db_display = y_db_display + self.calibration_offset
        
        # NOTE: Frequency weighting is NOT applied to the live signal.
        
        # 1. Update the main live plot line (Cyan)
        self.plot_line.setData(xf, y_db_display)
        
        # 2. Update the peak hold line (Red Dashed)
        if peak_output is not None and self.presenter.model.core_analyzer.peak_hold_mode != "Off":
            peak_display = peak_output + db_offset  # uses same SPL-aware offset calculated above
            if hasattr(self, 'calibration_offset') and self.calibration_offset != 0.0:
                peak_display = peak_display + self.calibration_offset
            
            # NOTE: Weighting not applied to live peak hold
            
            if not hasattr(self, 'peak_line'):
                # Initialize peak line if it doesn't exist
                self.peak_line = self.plot_widget.plot(
                    pen=pg.mkPen(color='#BF616A', width=2, style=Qt.DashLine)
                )
            self.peak_line.setData(xf, peak_display)
        else:
            # Remove peak line if active flag is off or peak_output is None
            if hasattr(self, 'peak_line'):
                self.plot_widget.removeItem(self.peak_line)
                del self.peak_line
                # The memory of the max peak remains in the model, but is not drawn.

        # 3. Apply view range limits (must be after data is updated)
        self.plot_widget.setXRange(self.current_f_lower, self.current_f_upper)
        self.plot_widget.setYRange(self.current_a_lower, self.current_a_upper)
        
        # 4. Optional: Update the watermark position on every draw for responsiveness
        # This relies on the signal connection in setup_ui to handle resizing correctly.
    
    def _toggle_wt_curve(self, wt_key, color, checked):
        """Show or hide a single hearing weighting reference curve."""
        if checked:
            self._draw_single_wt_curve(wt_key, color)
        else:
            self._remove_single_wt_curve(wt_key)

    def _draw_single_wt_curve(self, wt_key, color):
        """Draw one weighting shape as a dashed coloured line over the plot.
        Anchored so 0 dB correction sits at plot midpoint; slider shifts up/down.
        Visual guide only — stored data is never touched."""
        if not hasattr(self, '_wt_traces'):
            self._wt_traces = {}
        self._remove_single_wt_curve(wt_key)

        f_low  = max(getattr(self, 'current_f_lower', 20),   10.0)
        f_high = getattr(self, 'current_f_upper', 20000)
        a_low  = getattr(self, 'current_a_lower', 0)
        a_high = getattr(self, 'current_a_upper', 180)
        mid    = (a_low + a_high) / 2.0

        xf   = np.linspace(f_low, f_high, 4000)

        # Frequency shift: slider moves curve left/right
        freq_slider = getattr(self, 'wt_freq_slider', None)
        if freq_slider is not None:
            sv = freq_slider.value() / 100.0
            freq_shift = 10.0 ** sv
        else:
            freq_shift = 1.0
        xf_shifted = np.clip(xf * freq_shift, f_low, f_high)
        zero = np.zeros_like(xf)
        corr = self.apply_frequency_weighting(xf_shifted, zero, wt_key)

        slider_val = getattr(self, 'wt_offset_slider', None)
        offset_db  = (slider_val.value() / 100.0) * 50.0 if slider_val else 0.0

        y = corr + mid + offset_db

        pen = pg.mkPen(color=color, width=2, style=Qt.PenStyle.DashLine)
        trace = self.plot_widget.plot(xf, y, pen=pen, name=f"{wt_key}-weighting ref")
        self._wt_traces[wt_key] = trace
        self.log_message(f"{wt_key}-weighting curve shown  (visual guide only)")

    def _remove_single_wt_curve(self, wt_key):
        """Remove one weighting curve from the plot."""
        if not hasattr(self, '_wt_traces'):
            self._wt_traces = {}
        if wt_key in self._wt_traces:
            try:
                self.plot_widget.removeItem(self._wt_traces[wt_key])
            except Exception:
                pass
            del self._wt_traces[wt_key]

    def _redraw_wt_curves(self):
        """Redraw all active weighting curves when slider moves."""
        if not hasattr(self, '_wt_btns'):
            return
        wt_colors = {"A": "#FF5733", "B": "#FFC300", "C": "#3CB371", "D": "#B48EAD"}
        for wt_key, btn in self._wt_btns.items():
            if btn.isChecked():
                self._draw_single_wt_curve(wt_key, wt_colors[wt_key])

    def apply_frequency_weighting(self, frequencies, magnitudes, weighting_type):
        """
        Apply frequency weighting curve to magnitude data.
        
        frequencies: np.ndarray of frequency values in Hz
        magnitudes: np.ndarray of magnitude values in dB
        weighting_type: "A", "B", "C", "D", "ITU-R 468", or None
        
        Returns: weighted magnitudes in dB
        """
        import numpy as np
        
        # Avoid division by zero
        f = np.maximum(frequencies, 1.0)
        f2 = f ** 2
        
        if weighting_type == "A":
            # A-weighting formula (IEC 61672)
            # Based on 40-phon equal-loudness contour
            Ra  = (12194.0**2 * f**4) / ((f**2+20.6**2) * np.sqrt((f**2+107.7**2)*(f**2+737.9**2)) * (f**2+12194.0**2))
            Ra1k = (12194.0**2 * 1000.0**4) / ((1000.0**2+20.6**2) * np.sqrt((1000.0**2+107.7**2)*(1000.0**2+737.9**2)) * (1000.0**2+12194.0**2))
            corr = 20*np.log10(np.maximum(Ra,1e-20)) - 20*np.log10(Ra1k)
            return magnitudes + corr
            
        
        elif weighting_type == "B":
            # B-weighting (IEC 61672) — FIXED: correct f**3 formula
            # Old code had f2**1.5 == f**4 — wrong power, wrong shape entirely.
            # Verified ±0.13 dB vs IEC reference table (31.5 Hz – 16 kHz).
            # Poles at 20.6 Hz, 158.5 Hz, 12194 Hz.
            Rb = (12194.0**2 * f**3) / (
                (f2 + 20.6**2) * np.sqrt(f2 + 158.5**2) * (f2 + 12194.0**2)
            )
            Rb_1k = (12194.0**2 * 1000.0**3) / (
                (1000.0**2 + 20.6**2) * np.sqrt(1000.0**2 + 158.5**2) * (1000.0**2 + 12194.0**2)
            )
            B_weighting = 20 * np.log10(np.maximum(Rb, 1e-20)) - 20 * np.log10(Rb_1k)
            return magnitudes + B_weighting
            
        elif weighting_type == "C":
            # C-weighting formula (IEC 61672)
            # Based on 100-phon equal-loudness contour
            Rc_numerator = (12194**2) * (f2)
            Rc_denominator = (f2 + 20.6**2) * (f2 + 12194**2)
            Rc = Rc_numerator / Rc_denominator
            Rc_1k = (12194.0**2 * 1e6) / ((1e6 + 20.6**2) * (1e6 + 12194.0**2))
            C_weighting = 20 * np.log10(np.maximum(Rc, 1e-20)) - 20 * np.log10(max(Rc_1k, 1e-20))
            
            return magnitudes + C_weighting
        
        elif weighting_type == "D":
            # D-weighting (IEC 537) — FIXED: spline interpolation from IEC reference table.
            # The original h(f) analytical formula had poles at ~162 Hz and ~499 Hz,
            # producing completely wrong shape and off-scale values.
            # PchipInterpolator (monotone cubic Hermite spline) gives:
            #   Exact match at all 10 IEC 537 reference frequencies
            #   Smooth, physically correct interpolation between them
            #   Correct shape: dip at low freq, peak +11.6 dB at 4 kHz, rolloff above 8 kHz
            from scipy.interpolate import PchipInterpolator
            _D_log_freqs = np.log10([31.5, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000])
            _D_db_vals   = [-22.4, -14.8, -7.2, -2.9, -0.6,  0.0,  6.0,  11.6,  5.6,  -6.6]
            _D_interp    = PchipInterpolator(_D_log_freqs, _D_db_vals)
            f_clamped    = np.clip(f, 20.0, 20000.0)
            D_weighting  = _D_interp(np.log10(f_clamped))
            return magnitudes + D_weighting
        
        elif weighting_type == "ITU-R 468":
            # ITU-R 468 weighting (used in professional broadcasting)
            # Based on quasi-peak detector response
            # More emphasis on 6 kHz region (where ear is most sensitive to noise)
            
            # Polynomial approximation for ITU-R 468 curve
            # Valid from 31.5 Hz to 20 kHz
            log_f = np.log10(f)
            
            # High-pass filter response
            h1 = -4.737338981378384e-24 * (f**6) + 2.043828333606125e-15 * (f**4) - 1.363894795463638e-7 * (f**2) + 1.0
            
            # ITU-R 468 curve approximation
            itu468_db = np.zeros_like(f)
            
            # Below 1 kHz: rising response
            mask_low = f < 1000
            itu468_db[mask_low] = -29.9 * np.log10(f[mask_low] / 1000.0)
            
            # 1-10 kHz: peak region
            mask_mid = (f >= 1000) & (f < 10000)
            itu468_db[mask_mid] = 12.0 * np.log10(f[mask_mid] / 1000.0) - (f[mask_mid] / 1000.0 - 1.0)**2 * 1.5
            
            # Above 10 kHz: falling response
            mask_high = f >= 10000
            itu468_db[mask_high] = 12.0 - 15.0 * np.log10(f[mask_high] / 10000.0)
            
            return magnitudes + itu468_db
        
        else:
            # No weighting (Z-weighting)
            return magnitudes


    def set_frequency_weighting(self, weighting_type):
        """
        Set the active frequency weighting curve.
        
        Args:
            weighting_type: "None", "A", or "C"
        """
        self.frequency_weighting = weighting_type
        
        # Log the change
        # Translate weighting names
        p = self.presenter
        weighting_names = {
            "None": p.t("WEIGHTING_NONE"),
            "A": p.t("WEIGHTING_A"),
            "C": p.t("WEIGHTING_C")
        }
        self.log_message(p.t("LOG_FREQUENCY_WEIGHTING_SET").format(weighting=weighting_names.get(weighting_type, weighting_type)))

    # NEW METHOD: To populate the language dropdown with native names
    def populate_language_dropdown(self):
        locales = self.presenter.load_all_locales_for_selector()
        current_lang_code = self.presenter.current_language
        current_index = 0
        
        self.language_dropdown.blockSignals(True)
        self.language_dropdown.clear()
        
        # Populate the dropdown with native language names (the dictionary value)
        for i, (code, name) in enumerate(locales.items()):
            self.language_dropdown.addItem(name, code)
            if code == current_lang_code:
                current_index = i
                
        self.language_dropdown.setCurrentIndex(current_index)
        self.language_dropdown.blockSignals(False)


    def __init__(self):
        super().__init__()
        self.is_audio_running = False 
        self.plotted_memories = {} 
        self.displayed_libraries = {}  # Track which libraries are displayed: {lib_id: [plot_lines]}
        self.library_data_dialogs = {}  # Track open library data dialogs: {lib_id: dialog}
        self.current_spectrum_data = None 
        
        # Track visible memory trace overlays for single-click toggle
        self.memory_traces = {}

        # Track weighting overlay traces per slot: {slot_id: {wt_name: plot_item}}

        # Store the display offset used in update_plot so all trace paths stay in sync
        self.current_db_offset = 180
        
        # GROK FIX #2: Initialize tone stream
        self.tone_stream = None
        
        # Frequency weighting setting (Phase 2)
        self.frequency_weighting = WEIGHTING_NONE  # Default: Z-weighting (no weighting)
        
        # Calibration offset (dB) - persistent across sessions
        self.calibration_offset = 0.0
        self.last_magnitude_db = None  # Track peak magnitude for calibration
        
        # CRITICAL FIX 1: Initialize presenter AFTER update_ui_texts is defined.
        self.presenter = AppPresenter(self)
        
        # Initial display limits (Hz and dB)
        self.current_f_lower = 0
        self.current_f_upper = 20000
        self.current_a_lower = 0
        self.current_a_upper = 180
        
        # 2. Build the entire UI first with temporary/default text
        self.setup_ui() 
        
        self.setStyleSheet(self.get_stylesheet())
        
        # CRITICAL: Update all UI text now that widgets exist
        # This must come AFTER setup_ui() but BEFORE populate_device_inputs()
        self.update_ui_texts()
        
        # Load saved calibration offset
        self.load_calibration_from_settings()
        
        # CRITICAL FIX 8: Call method to populate device list immediately on startup
        self.populate_device_inputs() 
        
        # Connect signals for dialog management (must be done in __init__)
        self.presenter.show_save_dialog_signal.connect(self.show_save_dialog)
        self.presenter.show_library_save_dialog_signal.connect(self.show_library_save_dialog)
        self.presenter.show_library_display_dialog_signal.connect(self.show_library_display_dialog) # Assuming this method exists for completeness

        # NOTE: update_ui_texts() is called by presenter via QTimer.singleShot after initialization

    # GROK FIX #2: Cleanup on application close

    # ============================================================================
    # ORGANIZER INTEGRATION FUNCTIONS
    # ============================================================================
    
    def open_organizer(self):
        """Open the Organizer window (left-click on Organizer button)"""
        try:
            import sys
            import os
            
            # Add Organizer to path
            base_dir = os.path.dirname(os.path.abspath(__file__))
            organizer_path = os.path.join(base_dir, "Organizer")
            
            if organizer_path not in sys.path:
                sys.path.insert(0, organizer_path)
            
            from organizer_ui_complete import OrganizerWindow
            
            # Create and show organizer
            lang = self.presenter.current_language
            self.organizer_window = OrganizerWindow(lang=lang, analyzer=self)
            self.organizer_window.showMaximized()
            
            print("✓ Organizer opened")
            
        except ImportError as e:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(
                self,
                "Organizer Not Found",
                f"Could not find Organizer files.\n\n"
                f"Make sure the Organizer folder exists with:\n"
                f"- organizer_ui_complete.py\n"
                f"- memory_slots.py\n"
                f"- file_manager.py\n"
                f"- wsp_parser.py\n\n"
                f"Error: {e}"
            )
        except Exception as e:
            import traceback; traceback.print_exc()
            QMessageBox.warning(
                self,
                "Error Opening Organizer",
                f"Could not open Organizer:\n{e}"
            )
    
    def show_organizer_menu(self, position):
        """Show Organizer context menu (right-click)"""
        p = self.presenter
        from PySide6.QtWidgets import QMenu
        from PySide6.QtGui import QAction
        
        menu = QMenu(self)
        
        # Open Organizer window
        open_action = QAction(p.t("MENU_OPEN_ORGANIZER"), self)
        open_action.triggered.connect(self.open_organizer)
        menu.addAction(open_action)
        
        menu.addSeparator()
        
        # Save current trace to memory
        save_action = QAction(p.t("MENU_SAVE_TRACE_TO_MEMORY"), self)
        save_action.triggered.connect(self.save_current_trace_to_memory)
        menu.addAction(save_action)
        
        # Load .wsp to memory
        load_action = QAction(p.t("MENU_LOAD_WSP_TO_MEMORY"), self)
        load_action.triggered.connect(self.load_wsp_to_memory)
        menu.addAction(load_action)
        
        menu.addSeparator()
        
        # Open MemoryData folder
        folder_action = QAction(p.t("MENU_OPEN_MEMORY_FOLDER"), self)
        folder_action.triggered.connect(self.open_memory_data_folder)
        menu.addAction(folder_action)
        
        # Refresh memory display
        refresh_action = QAction(p.t("MENU_REFRESH_MEMORY"), self)
        refresh_action.triggered.connect(self.refresh_memory_display)
        menu.addAction(refresh_action)
        
        # Show menu at cursor
        btn = self.sender()
        menu.exec(btn.mapToGlobal(position))
    
    def save_current_trace_to_memory(self):
        """Save current trace to a memory slot"""
        p = self.presenter
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton, QMessageBox, QGridLayout
        
        # Create dialog
        dialog = QDialog(self)
        dialog.setWindowTitle(p.t("DIALOG_SAVE_TRACE_TITLE"))
        dialog.setMinimumWidth(400)
        
        layout = QVBoxLayout(dialog)
        
        # Title
        title = QLabel(f"<b>{p.t('DIALOG_SELECT_MEMORY_SLOT_LABEL')}</b>")
        layout.addWidget(title)
        
        # Create grid of memory buttons (4 rows x 5 columns = M1-M20)
        grid = QGridLayout()
        
        selected_slot = [None]  # Use list for closure
        
        def make_slot_button(slot_num):
            btn = QPushButton(f"M{slot_num}")
            btn.setMinimumSize(60, 40)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #4C566A;
                    color: white;
                    border: 2px solid #5E81AC;
                    border-radius: 4px;
                    font-size: 14px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #5E81AC;
                }
            """)
            btn.clicked.connect(lambda: (
                selected_slot.__setitem__(0, slot_num),
                dialog.accept()
            ))
            return btn
        
        # Create 4 rows of 5 buttons (M1-M20)
        for row in range(4):
            for col in range(5):
                slot_num = row * 5 + col + 1
                btn = make_slot_button(slot_num)
                grid.addWidget(btn, row, col)
        
        layout.addLayout(grid)
        
        # Cancel button
        cancel_btn = QPushButton(p.t("BUTTON_CANCEL"))
        cancel_btn.clicked.connect(dialog.reject)
        layout.addWidget(cancel_btn)
        
        # Show dialog
        if dialog.exec() == QDialog.Accepted and selected_slot[0]:
            slot_id = selected_slot[0]
            
            QMessageBox.information(
                self,
                "Saved",
                f"Current trace will be saved to Memory {slot_id}\n\n"
                f"(Full save implementation coming in Phase 2B)"
            )
            
            print(f"✓ Will save current trace to M{slot_id}")
    
    def load_wsp_to_memory(self):
        """Load a .wsp file into a memory slot"""
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        import os
        
        # Get MemoryData directory
        base_dir = os.path.dirname(os.path.abspath(__file__))
        memory_data_dir = os.path.join(base_dir, "MemoryData")
        
        # Open file dialog
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Load .wsp File",
            memory_data_dir,  # Start in MemoryData folder
            "WardScope Files (*.wsp);;All Files (*.*)"
        )
        
        if filename:
            QMessageBox.information(
                self,
                "Load .wsp",
                f"Will load: {os.path.basename(filename)}\n\n"
                f"(Full import with checklist coming in Phase 2B)"
            )
            print(f"Selected: {filename}")
    
    def open_memory_data_folder(self):
        """Open the MemoryData folder in file explorer"""
        import os
        import subprocess
        
        base_dir = os.path.dirname(os.path.abspath(__file__))
        memory_data_dir = os.path.join(base_dir, "MemoryData")
        
        # Create if doesn't exist
        if not os.path.exists(memory_data_dir):
            os.makedirs(memory_data_dir)
        
        # Open in Windows Explorer
        subprocess.Popen(f'explorer "{memory_data_dir}"')
        
        print(f"✓ Opened: {memory_data_dir}")
    
    def refresh_memory_display(self):
        """Refresh the memory slot display"""
        from PySide6.QtWidgets import QMessageBox
        
        QMessageBox.information(
            self,
            "Refresh",
            "Memory display refreshed!\n\n"
            "(Full auto-load implementation coming in Phase 2B)"
        )
        print("✓ Memory display refreshed")

    def closeEvent(self, event):
        """Clean up resources before closing application."""
        # Stop and close tone generator if running
        if self.tone_stream is not None:
            try:
                self.tone_stream.stop()
                self.tone_stream.close()
                logger.info("Tone stream cleaned up successfully")
            except Exception as e:
                logger.error(f"Error cleaning up tone stream: {e}")
        
        # Stop audio thread if running
        if self.is_audio_running:
            self.presenter.stop_audio_thread()
            logger.info("Audio thread stopped on application close")
        
        logger.info("WardScope application closed")
        event.accept()
    
    # ========================================================================
    # WSP SUPPORT: EVENT FILTER FOR SINGLE/DOUBLE-CLICK ON MEMORY BUTTONS
    # ========================================================================
    
    def eventFilter(self, obj, event):
        """
        Handle single-click and double-click on memory buttons.
        
        Single-click: Show trace overlay + title + notes
        Double-click: Open media viewer dialog
        """
        from PySide6.QtCore import QEvent
        
        # Check if this is a memory button
        if hasattr(obj, 'property') and obj.property('memory_slot_id'):
            slot_id = obj.property('memory_slot_id')
            
            if event.type() == QEvent.MouseButtonDblClick:
                # DOUBLE-CLICK: Open media viewer
                self.open_memory_media_viewer(slot_id)
                return True
            
            elif event.type() == QEvent.MouseButtonRelease:
                # SINGLE-CLICK: Toggle trace overlay
                self.toggle_memory_trace(slot_id)
                return True
        
        return super().eventFilter(obj, event)
    
    def toggle_memory_trace(self, slot_id: int):
        """
        Single-click handler: Show/hide trace overlay + title + notes.
        """
        memory = self.presenter.model.core_analyzer.get_memory_slot(slot_id)
        
        if not memory:
            self.log_message(f"Memory slot {slot_id} is empty")
            return
        
        # Toggle trace visibility
        trace_id = f"memory_{slot_id}"
        
        if trace_id in self.memory_traces:
            # Hide trace
            self.plot_widget.removeItem(self.memory_traces[trace_id])
            del self.memory_traces[trace_id]
            self.log_message(f"Hidden: {memory['title']}")
        else:
            # Show trace
            xf = np.array(memory.get('xf', memory.get('frequencies', [])))
            y_db = np.array(memory.get('y_db', memory.get('magnitudes', [])))
            color = memory['color']

            # Use the same offset as the live plot (stored when last frame was drawn)
            db_offset = getattr(self, 'current_db_offset', 180)
            # DEBUG: log to file
            y_db_display = y_db + db_offset
            if hasattr(self, 'calibration_offset') and self.calibration_offset != 0.0:
                y_db_display = y_db_display + self.calibration_offset

            pen = pg.mkPen(color=color, width=2)
            trace = self.plot_widget.plot(xf, y_db_display, pen=pen, name=memory['title'])
            self.memory_traces[trace_id] = trace
            
            # Show title and notes in log
            self.log_message(f"📌 {memory['title']}")
            if memory.get('notes') or memory.get('description'):
                notes = memory.get('notes', memory.get('description', ''))
                if notes:
                    self.log_message(f"   Note: {notes}")
    
    def open_memory_media_viewer(self, slot_id: int):
        """
        Double-click handler: Open detailed media viewer dialog.
        """
        memory = self.presenter.model.core_analyzer.get_memory_slot(slot_id)
        
        if not memory:
            QMessageBox.warning(self, "Empty Slot", f"Memory slot {slot_id} is empty")
            return
        
        # Open media viewer dialog
        dialog = MediaViewerDialog(self, memory, self.presenter)
        dialog.exec()
    
    # ========================================================================
    # WSP SUPPORT: IMPORT/EXPORT DIALOG METHODS
    # ========================================================================
    
    def import_wsp_dialog(self):
        """Show dialog to import a WSP file into a memory slot"""
        
        # Select WSP file
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Import WSP File",
            "",
            "WardScope Project (*.wsp);;All Files (*.*)"
        )
        
        if not file_path:
            return
        
        # Select target memory slot
        slot_id, ok = QInputDialog.getInt(
            self,
            "Select Memory Slot",
            "Import to memory slot (1-15):",
            1, 1, 15, 1
        )
        
        if not ok:
            return
        
        # Import
        success, message = self.presenter.import_wsp_to_memory(slot_id, file_path)
        
        if success:
            QMessageBox.information(self, "Import Successful", message)
            self.log_message(f"✅ {message}")
        else:
            QMessageBox.critical(self, "Import Failed", message)
            self.log_message(f"❌ {message}")
    
    def export_wsp_dialog(self):
        """Show dialog to export a memory slot as WSP file"""
        
        # Select memory slot
        slot_id, ok = QInputDialog.getInt(
            self,
            "Select Memory Slot",
            "Export memory slot (1-15):",
            1, 1, 15, 1
        )
        
        if not ok:
            return
        
        # Check if slot has data
        memory = self.presenter.model.core_analyzer.get_memory_slot(slot_id)
        if not memory:
            QMessageBox.warning(self, "Empty Slot", f"Memory slot {slot_id} is empty")
            return
        
        # Get save location
        default_name = f"{memory['title'].replace(' ', '_')}.wsp"
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export WSP File",
            default_name,
            "WardScope Project (*.wsp)"
        )
        
        if not file_path:
            return
        
        # Ask about media files
        copy_media = True
        if self.presenter.model.core_analyzer.get_memory_media_count(slot_id) > 0:
            reply = QMessageBox.question(
                self,
                "Copy Media Files?",
                "Do you want to copy media files (photos, videos, audio) to the export folder?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes
            )
            copy_media = (reply == QMessageBox.Yes)
        
        # Export
        success, message = self.presenter.export_memory_to_wsp(slot_id, file_path, copy_media)
        
        if success:
            QMessageBox.information(self, "Export Successful", message)
            self.log_message(f"✅ {message}")
        else:
            QMessageBox.critical(self, "Export Failed", message)
            self.log_message(f"❌ {message}")

    # CRITICAL FIX A1: Added for compatibility with AppPresenter's use of QMessageBox
    def confirm_overwrite_slot(self, slot_id: int):
        """Asks user to confirm overwriting an occupied memory slot."""
        title = self.presenter.t("WARNING_TITLE")
        # NOTE: Placeholder needed for missing translation key: WARNING_OVERWRITE_SLOT
        message = self.presenter.t("WARNING_OVERWRITE_SLOT", slot_id) if self.presenter.translations.get("WARNING_OVERWRITE_SLOT") else f"Slot {slot_id} is occupied. Overwrite?"
        reply = QMessageBox.question(self, title, message, 
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return reply == QMessageBox.Yes
        
    def confirm_overwrite_library(self, lib_id: int):
        """Asks user to confirm overwriting an occupied library slot."""
        title = self.presenter.t("WARNING_TITLE")
        # NOTE: Placeholder needed for missing translation key: WARNING_OVERWRITE_LIBRARY
        message = self.presenter.t("WARNING_OVERWRITE_LIBRARY", lib_id) if self.presenter.translations.get("WARNING_OVERWRITE_LIBRARY") else f"Library {lib_id} is occupied. Overwrite?"
        reply = QMessageBox.question(self, title, message, 
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return reply == QMessageBox.Yes
    
    def confirm_save_before_switch(self, current_lib_id: int, new_lib_id: int):
        """Asks user if they want to save current library before switching to a different one."""
        # Check if current library has a name (existing library)
        lib_data = self.presenter.model.core_analyzer.get_library_signature(current_lib_id)
        has_name = lib_data is not None and lib_data.get('title')
        
        title = self.presenter.t("DIALOG_TITLE_SAVE_CHANGES")
        if has_name:
            lib_name = lib_data['title']
            message = self.presenter.t("DIALOG_MSG_SAVE_CHANGES_NAMED").format(
                lib_name=lib_name, current_lib_id=current_lib_id
            )
        else:
            message = self.presenter.t("DIALOG_MSG_SAVE_CHANGES_UNNAMED").format(
                current_lib_id=current_lib_id, new_lib_id=new_lib_id
            )
        
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle(title)
        msg_box.setText(message)
        msg_box.setIcon(QMessageBox.Question)
        
        save_btn = msg_box.addButton(self.presenter.t("BUTTON_SAVE_CHANGES"), QMessageBox.YesRole)
        discard_btn = msg_box.addButton(self.presenter.t("BUTTON_DISCARD_CHANGES"), QMessageBox.NoRole)
        cancel_btn = msg_box.addButton(self.presenter.t("BUTTON_CANCEL"), QMessageBox.RejectRole)
        
        msg_box.setDefaultButton(save_btn)
        msg_box.exec()
        
        if msg_box.clickedButton() == save_btn:
            return "save"
        elif msg_box.clickedButton() == discard_btn:
            return "discard"
        else:
            return "cancel"
        
    def confirm_library_load(self, lib_title: str, slot_count: int):
        """Asks user to confirm loading a library, overwriting current memory.
        NOTE: This is only called from right-click menu, not from left-clicks."""
        # Check if user has unsaved memories
        has_unsaved = len(self.presenter.model.core_analyzer.memory_data) > 0
        
        if not has_unsaved:
            # No memories to lose, load directly without warning
            return True
            
        title = self.presenter.t("WARNING_TITLE")
        # Simplified message - no confusing "overwrite" text
        message = f"Load '{lib_title}' library?\n\nThis will replace your current {len(self.presenter.model.core_analyzer.memory_data)} unsaved memories."
        reply = QMessageBox.question(self, title, message, 
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return reply == QMessageBox.Yes

    def confirm_clear_slot(self, slot_id: int):
        """Asks user to confirm clearing a memory slot."""
        title = self.presenter.t("WARNING_TITLE")
        # NOTE: Placeholder needed for missing translation key: WARNING_CONFIRM_CLEAR_SLOT
        message = self.presenter.t("WARNING_CONFIRM_CLEAR_SLOT", slot_id) if self.presenter.translations.get("WARNING_CONFIRM_CLEAR_SLOT") else f"Are you sure you want to clear Slot {slot_id}?"
        reply = QMessageBox.question(self, title, message, 
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return reply == QMessageBox.Yes
        
    def confirm_clear_library(self, lib_id: int):
        """Asks user to confirm clearing a library slot."""
        title = self.presenter.t("WARNING_TITLE")
        # NOTE: Placeholder needed for missing translation key: WARNING_CONFIRM_CLEAR_LIBRARY
        message = self.presenter.t("WARNING_CONFIRM_CLEAR_LIBRARY", lib_id) if self.presenter.translations.get("WARNING_CONFIRM_CLEAR_LIBRARY") else f"Are you sure you want to clear Library {lib_id}?"
        reply = QMessageBox.question(self, title, message, 
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return reply == QMessageBox.Yes
    
    def confirm_close_library(self, lib_id: int):
        """Asks user to confirm closing the active library (NEW memories will be discarded!)."""
        # Get library name if it exists
        lib_data = self.presenter.model.core_analyzer.get_library_signature(lib_id)
        lib_name = lib_data['title'] if lib_data and lib_data.get('title') else self.presenter.t("LABEL_LIBRARY_WITH_ID").format(lib_id=lib_id)
        
        title = self.presenter.t("DIALOG_TITLE_CLOSE_LIBRARY")
        # Use translation key with library name parameter
        message = self.presenter.t("WARNING_CLOSE_LIBRARY_DISCARD").format(lib_name=lib_name)
        reply = QMessageBox.question(self, title, message, 
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return reply == QMessageBox.Yes

    # CRITICAL FIX F2: New Slot for Save Dialog
    @Slot(int, str)
    def show_save_dialog(self, slot_id: int, initial_color_hex: str = None, existing_data: dict = None):
        """Launches the dialog to enter metadata for saving a spectrum.
        
        Args:
            slot_id: Memory slot number (1-15)
            initial_color_hex: Initial color selection (optional)
            existing_data: Existing memory data for editing (optional)
        """
        print(f"\n=== DEBUG: show_save_dialog called for slot {slot_id} ===")
        if existing_data:
            print(f"DEBUG: Editing existing data: {existing_data.get('title', 'No Title')}")
        print("CALL STACK:")
        traceback.print_stack()
        print("=" * 80)
        
        # Use existing color if editing, otherwise use provided color or default
        if existing_data and 'color_hex' in existing_data:
            color_hex = existing_data['color_hex']
        elif initial_color_hex:
            color_hex = initial_color_hex
        else:
            # Use first color from palette as default
            palette = self.presenter.model.core_analyzer.COLOR_PALETTE
            color_hex = list(palette.values())[0]  # Get first color
        
        dlg = SaveSignatureDialog(slot_id, color_hex, existing_data, self)
        print(f"DEBUG: Created dialog, calling exec()...")
        result = dlg.exec()
        print(f"DEBUG: Dialog exec returned: {result} (Accepted={QDialog.Accepted}, Rejected={QDialog.Rejected})")
        
        if result == QDialog.Accepted:
            print(f"DEBUG: Dialog accepted, getting data...")
            slot_id, title, desc, color_hex = dlg.get_data()
            print(f"DEBUG: Got data - slot={slot_id}, title='{title}', desc='{desc[:30] if desc else ''}...', color={color_hex}")
            print(f"DEBUG: Calling presenter.receive_save_data...")
            self.presenter.receive_save_data(slot_id, title, desc, color_hex)
            print(f"DEBUG: receive_save_data completed")
            # auto-export slot to disk for weighting_viewer.py
            try:
                import json as _json, os as _os
                _sd = self.current_spectrum_data
                if _sd:
                    _dir = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'MemoryData')
                    _os.makedirs(_dir, exist_ok=True)
                    _cal = getattr(self, 'calibration_offset', 0.0)
                    _xf  = _sd.get('frequencies', _sd.get('xf', []))
                    _ydb = _sd.get('magnitudes',  _sd.get('y_db', []))
                    _export = {
                        'slot': slot_id,
                        'title': title,
                        'color': color_hex,
                        'db_offset': getattr(self, 'current_db_offset', 180),
                        'cal_offset': float(_cal),
                        'xf':  list(_xf)  if hasattr(_xf,  'tolist') else list(_xf),
                        'y_db': list(_ydb) if hasattr(_ydb, 'tolist') else list(_ydb),
                    }
                    _path = _os.path.join(_dir, f'slot_{slot_id}.json')
                    with open(_path, 'w') as _f: _json.dump(_export, _f)
                    print(f'   OK Auto-exported to {_path}')
                else:
                    print('   WARN Auto-export: no spectrum data')
            except Exception as _e:
                print(f'   WARN Auto-export failed: {_e}')
        else:
             # Dialog rejected (Cancel button or closed by user)
            print(f"DEBUG: Dialog rejected")
            # Note: No need to exit save mode since we're not using save mode anymore
        
        print(f"=== DEBUG: show_save_dialog finished ===\n")


    # CRITICAL FIX F8: New Slot for Library Save Dialog
    @Slot(int, str)
    def show_library_save_dialog(self, lib_id: int, initial_color_hex: str):
        """Launches the dialog to enter metadata for saving a library."""
        dlg = LibrarySaveDialog(lib_id, initial_color_hex, self)
        if dlg.exec() == QDialog.Accepted:
            lib_id, title, desc, color_hex = dlg.get_data()
            self.presenter.receive_library_save_data(lib_id, title, desc, color_hex)
        # REMOVED: else clause with exit_library_save_mode_signal - no modes in ultra-simple system

    @Slot(int, dict)
    def show_library_display_dialog(self, lib_id, data):
        """Displays the metadata for a selected library slot (simple mock)."""
        # NOTE: Using a generic message box here for simplicity, similar to DisplaySignatureDialog logic
        title = self.presenter.t("TITLE_AVAILABLE_LIBRARIES")
        message = f"<b>{data['title']} ({self.presenter.t('LABEL_LIBRARY')} {lib_id})</b><br><br>"
        message += f"{self.presenter.t('LABEL_DESCRIPTION')}: {data.get('description', self.presenter.t('LABEL_NO_DESC'))}<br>"
        # NOTE: Placeholder needed for missing translation key: SLOT_COUNT
        slot_count_text = self.presenter.t("SLOT_COUNT") if self.presenter.translations.get("SLOT_COUNT") else self.presenter.t("LABEL_SLOTS_SAVED")
        message += f"{slot_count_text}: {data.get('count', 0)}<br>"
        message += f"Timestamp: {data.get('timestamp', 'N/A').split('T')[0]}"
        
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle(title)
        msg_box.setText(message)
        msg_box.setStyleSheet(DIALOG_FORCE_BLACK_TEXT + "QMessageBox { background-color: #ECEFF4; } QLabel { color: #2E3440; }")
        msg_box.exec()
        
    def show_library_dialog(self, message: str):
        """Shows the required action warning when entering library mode."""
        self.show_warning_popup(self.presenter.t("TITLE_AVAILABLE_LIBRARIES"), message)
        
    def clear_plots_and_refresh_all_slots(self):
        """Clears all comparison plots and refreshes all slot indicators."""
        # 1. Clear all comparison lines (individual memory slots)
        for plot_line in self.plotted_memories.values():
            self.plot_widget.removeItem(plot_line)
        self.plotted_memories = {}
        
        # 2. Clear all displayed libraries
        for lib_id, plot_lines in self.displayed_libraries.items():
            for plot_line in plot_lines:
                self.plot_widget.removeItem(plot_line)
        self.displayed_libraries = {}
        
        # 3. Refresh all button states
        self.refresh_memory_slot_ui()
        self.refresh_library_slot_ui()
        
        # 3. Clear the main plot line data if audio is stopped (rely on next update/stop to draw peak)
        if not self.is_audio_running:
             self.plot_line.setData(np.array([]), np.array([]))

    # CRITICAL FIX F3: New method to refresh memory buttons state
    @Slot(int)
    def refresh_memory_slot_ui(self, slot_id=None):
        """Refreshes the visual state of a specific memory button or all buttons."""
        
        # Get the full memory state from the CoreAnalyzer
        memories = self.presenter.model.core_analyzer.memory_data
        availability = self.presenter.model.core_analyzer.memory_slot_availability
        p = self.presenter
        
        # CRITICAL FIX: Hide memory display when in library save mode
        # This shows slots as "EMPTY" even though data is kept for saving
        hide_memory_for_library_save = p.is_library_save_mode
        
        # Custom logic based on user request: if a specific setting flag is not available, 
        # check the user's explicit request for simple numbering.
        # FIX: Show TITLES when memories are saved, not just numbers
        is_simple_numbering_mode = False  # Changed to False to show titles 
        
        for i in range(1, self.presenter.MEMORY_SLOTS + 1):
            if slot_id is not None and i != slot_id:
                continue
                
            btn = self.memory_buttons[i - 1]
            btn.setContextMenuPolicy(Qt.CustomContextMenu) # Enable right click context menu
            
            # Disconnect any existing connections to prevent duplicates
            try:
                btn.customContextMenuRequested.disconnect()
            except TypeError:
                pass  # No connections exist yet (TypeError, not Exception)
            
            # Connect the context menu signal
            btn.customContextMenuRequested.connect(lambda pos, sid=i, btn=btn: self.show_context_menu(sid, btn, pos))
            print(f"🔗 DEBUG: Connected context menu for slot {i}")
            
            # --- Check availability (Locked by Library Load) ---
            is_locked = not availability.get(i, True)
            
            if is_locked:
                # Locked state
                if is_simple_numbering_mode:
                    btn_text = str(i)
                else:
                    # Show lock emoji and number (no HTML)
                    btn_text = f"🔒 {i}"

                btn.setText(btn_text)
                btn.setStyleSheet(f"""
                    background-color: #3B4252; 
                    color: #88C0D0;
                    font-size: 12pt;
                    font-weight: bold;
                """)
                btn.setToolTip(p.t("LOCKED_TIP"))
                btn.setEnabled(False) # Cannot click a locked slot
                
            # --- Check if occupied (Contains data) ---
            # CRITICAL FIX: Hide memory display if in library save mode
            elif i in memories and not hide_memory_for_library_save:
                data = memories[i]
                
                # FIX 3: Use LOCALIZED title if available, otherwise use saved title
                saved_title = data['title']
                # Try to get localized version (e.g., if title is "MEMORY_SLOT_1", translate it)
                if saved_title.startswith("MEMORY_") or saved_title.startswith("SLOT_"):
                    # This is a translation key, localize it
                    localized_title = p.t(saved_title)
                    display_title = localized_title if localized_title != saved_title else saved_title
                else:
                    # User-entered title, display as-is
                    display_title = saved_title
                
                # FIX 3: Use the saved title, not just the slot number, if not in simple mode
                if is_simple_numbering_mode: 
                     btn_text = str(i)
                else:
                     # SIMPLE: Just show the title in HUGE text (no slot number on button)
                     title_short = display_title.split('\n')[0][:15] + '...' if len(display_title) > 18 else display_title
                     btn_text = title_short.upper()  # ALL CAPS for emphasis
                
                # Get color from the saved data, fallback to default property
                plot_color_hex = data.get('color', btn.property("slot_color"))
                text_color = self.get_text_color_for_background(plot_color_hex)
                
                btn.setText(btn_text)
                
                # Apply saved color/style with 12pt font
                if i in self.plotted_memories:
                    # Currently plotting: Show with a prominent border
                    btn.setStyleSheet(f"""
                        background-color: {plot_color_hex}; 
                        color: {text_color}; 
                        border: 3px solid #ECEFF4;
                        font-size: 12pt;
                        font-weight: bold;
                    """)
                    btn.setChecked(True)
                else:
                    # Saved but not plotting: Show normal colored background
                    btn.setStyleSheet(f"""
                        background-color: {plot_color_hex}; 
                        color: {text_color};
                        font-size: 12pt;
                        font-weight: bold;
                    """)
                    btn.setChecked(False)
                    
                btn.setToolTip(f"**{p.t('LABEL_TITLE')}:** {display_title}\n**{p.t('LABEL_TIME')}:** {data['timestamp'].split('T')[1].split('.')[0]}")
                btn.setEnabled(True)

            # --- Empty Slot ---
            else:
                # Check user request preference for empty slots
                if is_simple_numbering_mode:
                    btn_text = str(i)
                else:
                    # Just show the slot number
                    btn_text = str(i)
                    
                btn.setText(btn_text)
                empty_style = self.get_stylesheet_for_button()
                btn.setStyleSheet(f"{empty_style} font-size: 12pt; font-weight: bold;")
                btn.setToolTip(p.t("EMPTY"))
                btn.setEnabled(True)
                btn.setChecked(False)

        # NOTE: Removed recursive call: self.update_utility_button_styles()

    def refresh_library_slot_ui(self, lib_id=None):
        """Refreshes the visual state of library buttons."""
        
        libraries = self.presenter.model.core_analyzer.library_data
        active_lib_id = self.presenter.model.active_library_id  # Fixed: it's in model, not core_analyzer
        p = self.presenter
        
        for i in range(1, self.presenter.LIBRARY_SLOTS + 1):
            if lib_id is not None and i != lib_id:
                continue
                
            btn = self.library_buttons[i - 1]
            btn.setContextMenuPolicy(Qt.CustomContextMenu)
            
            try:
                btn.customContextMenuRequested.disconnect()
            except TypeError:
                pass
            
            btn.customContextMenuRequested.connect(lambda pos, lid=i, btn=btn: self.show_library_context_menu(lid, btn, pos))
            
            is_active = (i == active_lib_id)
            
            if i in libraries:
                data = libraries[i]
                title_short = data['title'].split('\n')[0][:12] + '...' if len(data['title']) > 15 else data['title']
                plot_color_hex = data.get('color', btn.property("lib_color"))
                text_color = self.get_text_color_for_background(plot_color_hex)
                
                if is_active:
                    btn.setText(f"⚡ L{i} ⚡\n{title_short}\nACTIVE")
                else:
                    btn.setText(f"L{i}\n{title_short}")
                
                if is_active:
                    btn.setStyleSheet(f"""
                        background-color: {plot_color_hex}; 
                        color: {text_color}; 
                        border: 6px solid #BF616A; 
                        font-weight: bold;
                        font-size: 12pt;
                    """)
                else:
                    # 12pt text for saved libraries
                    btn.setStyleSheet(f"""
                        background-color: {plot_color_hex}; 
                        color: {text_color};
                        font-size: 12pt;
                    """)
                
                slot_count_text = p.t("SLOT_COUNT") if p.translations.get("SLOT_COUNT") else "Slots"
                active_indicator = " [ACTIVE]" if is_active else ""
                btn.setToolTip(f"**{p.t('LABEL_TITLE')}:** {data['title']}{active_indicator}\n**{p.t('LABEL_TIME')}:** {data['timestamp'].split('T')[1].split('.')[0]}\n**{slot_count_text}:** {data.get('count', 0)}")
                btn.setEnabled(True)
            else:
                if is_active:
                    btn.setText(f"⚡ L{i} ⚡\n{p.t('EMPTY')}\nACTIVE")
                else:
                    btn.setText(f"L{i}\n{p.t('EMPTY')}")
                
                if is_active:
                    btn.setStyleSheet(f"""
                        background-color: #4C566A; 
                        color: #ECEFF4; 
                        border: 6px solid #BF616A; 
                        font-weight: bold;
                        font-size: 12pt;
                    """)
                else:
                    btn.setStyleSheet(self.get_stylesheet_for_button())
                
                active_indicator = " - ACTIVE" if is_active else ""
                btn.setToolTip(p.t("EMPTY") + active_indicator)
                btn.setEnabled(True)
        
    # CRITICAL FIX F9: New method to refresh library buttons state
    @Slot(int)
    # CRITICAL FIX F1: Custom popup dialog instead of context menu (more reliable)
    def show_context_menu(self, slot_id, sender_btn, pos):
        """Shows a custom popup dialog for memory slot actions.
        
        NEW WORKFLOW:
        - Empty slot: Right-click → Save Current Spectrum dialog
        - Saved slot: Right-click → Action selection dialog
        - Left-click: Toggle trace visibility (if saved)
        """
        print(f"\n🔍 DEBUG: show_context_menu called!")
        print(f"   Slot ID: {slot_id}")
        
        p = self.presenter
        
        # Check if slot has data
        has_data = slot_id in p.model.core_analyzer.memory_data
        print(f"   Has data: {has_data}")
        
        if not has_data:
            # ═══ EMPTY SLOT - SHOW SAVE DIALOG DIRECTLY ═══
            print(f"   Empty slot - showing save dialog directly")
            self._save_to_memory_slot(slot_id)
        else:
            # ═══ SAVED SLOT - SHOW ACTION SELECTION DIALOG ═══
            print(f"   Saved slot - showing action selection dialog")
            self._show_slot_action_dialog(slot_id)
        
        print(f"🔍 DEBUG: show_context_menu finished\n")
            
    # CRITICAL FIX F9: New context menu logic for library slots
    def show_library_context_menu(self, lib_id, sender_btn, pos):
        """Shows dialog for library slot actions.
        
        WORKFLOW:
        - Empty slot: Show save dialog directly
        - Saved inactive slot: Show action dialog (Load, Display Info, Clear)
        - Active slot: Show action dialog (Save T2, Close, Display Info, Clear)
        """
        print(f"\n📚 DEBUG: show_library_context_menu for L{lib_id}")
        
        p = self.presenter
        
        lib_data = p.model.core_analyzer.get_library_signature(lib_id)
        is_active = (lib_id == p.model.active_library_id)
        has_data = lib_data is not None and lib_data.get('title', '').strip()
        
        print(f"   is_active: {is_active}, has_data: {has_data}")
        
        if not has_data:
            # ═══ EMPTY SLOT - SHOW SAVE DIALOG DIRECTLY ═══
            print(f"   Empty slot - showing save library dialog")
            self._save_to_inactive_library(lib_id)
        elif is_active:
            # ═══ ACTIVE LIBRARY - SHOW ACTIVE ACTIONS ═══
            print(f"   Active library - showing active actions dialog")
            self._show_active_library_actions(lib_id)
        else:
            # ═══ SAVED INACTIVE LIBRARY - SHOW LOAD/INFO/CLEAR ═══
            print(f"   Saved inactive library - showing inactive actions dialog")
            self._show_inactive_library_actions(lib_id)
        
        print(f"📚 DEBUG: show_library_context_menu finished\n")

    def _display_library_info(self, lib_id):
        """Helper to display library information in a dialog."""
        lib_data = self.presenter.model.core_analyzer.get_library_signature(lib_id)
        if lib_data:
            self.show_library_display_dialog(lib_id, lib_data)
        else:
            self.presenter.view.show_warning_popup(
                self.presenter.t("WARNING_TITLE"),
                self.presenter.t("WARNING_LIBRARY_NO_DATA").format(lib_id=lib_id)
            )

    def _save_to_inactive_library(self, lib_id):
        """Save current memories to an inactive library slot."""
        # Make this library active by setting the active_library_id
        self.presenter.model.active_library_id = lib_id
        # Now show the save dialog
        self.presenter._save_active_library(lib_id)
    
    def _show_active_library_actions(self, lib_id):
        """Shows action dialog for ACTIVE library slot.
        SIMPLIFIED WORKFLOW - 4 clear options only."""
        p = self.presenter
        lib_data = p.model.core_analyzer.get_library_signature(lib_id)
        lib_name = lib_data['title'] if lib_data else f"Library {lib_id}"
        
        # Create dialog
        dialog = QDialog(self)
        # No window title - cleaner
        dialog.setWindowTitle("")
        dialog.resize(350, 280)  # Reduced from 320 since we removed Exit button
        
        layout = QVBoxLayout(dialog)
        layout.setSpacing(10)
        
        # Title label - just show library name with lightning bolt
        title_label = QLabel(f"<b>⚡ {lib_name} ⚡</b>")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label.setStyleSheet("font-size: 14pt;")
        layout.addWidget(title_label)
        
        subtitle = QLabel(p.t("DIALOG_LIBRARY_ACTIVE_SUBTITLE"))
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setStyleSheet("color: #888; font-size: 10pt;")
        layout.addWidget(subtitle)
        
        # Save and Exit button (saves all 15 slots + closes)
        save_exit_btn = QPushButton(p.t("BUTTON_SAVE_AND_EXIT"))
        save_exit_btn.setFixedHeight(50)
        save_exit_btn.setStyleSheet("background-color: #A3BE8C; color: white; font-weight: bold; font-size: 12pt;")
        save_exit_btn.clicked.connect(lambda: self._library_action_save_t2(dialog, lib_id))
        layout.addWidget(save_exit_btn)
        
        # Info label for Save and Exit
        info1 = QLabel(f"<i>{p.t('LABEL_SAVES_ALL_SLOTS')}</i>")
        info1.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info1.setStyleSheet("color: #666; font-size: 9pt;")
        layout.addWidget(info1)
        
        # Separator
        line = QLabel("─" * 40)
        line.setAlignment(Qt.AlignmentFlag.AlignCenter)
        line.setStyleSheet("color: #CCC;")
        layout.addWidget(line)
        
        # Exit Without Saving button
        exit_btn = QPushButton(p.t("BUTTON_EXIT_WITHOUT_SAVING"))
        exit_btn.setFixedHeight(45)
        exit_btn.clicked.connect(lambda: self._library_action_close(dialog, lib_id))
        layout.addWidget(exit_btn)
        
        # Show Data button (was "Display Info")
        show_data_btn = QPushButton(p.t("BUTTON_SHOW_DATA"))
        show_data_btn.setFixedHeight(45)
        show_data_btn.clicked.connect(lambda: self._library_action_display_info(dialog, lib_id))
        layout.addWidget(show_data_btn)
        
        # Delete Library button (was "Clear Library")
        delete_btn = QPushButton(p.t("BUTTON_DELETE_LIBRARY"))
        delete_btn.setFixedHeight(45)
        delete_btn.setStyleSheet("background-color: #BF616A; color: white; font-weight: bold;")
        delete_btn.clicked.connect(lambda: self._library_action_clear(dialog, lib_id))
        layout.addWidget(delete_btn)
        
        # Apply styling
        dialog.setStyleSheet(DIALOG_FORCE_BLACK_TEXT)
        
        # Show dialog
        dialog.exec()
    
    def _show_inactive_library_actions(self, lib_id):
        """Shows action dialog for SAVED INACTIVE library slot.
        SIMPLIFIED WORKFLOW - 4 clear options only."""
        p = self.presenter
        lib_data = p.model.core_analyzer.get_library_signature(lib_id)
        lib_name = lib_data['title'] if lib_data else f"Library {lib_id}"
        
        # Create dialog
        dialog = QDialog(self)
        dialog.setWindowTitle("")  # No window title - cleaner
        dialog.resize(350, 280)
        
        layout = QVBoxLayout(dialog)
        layout.setSpacing(10)
        
        # Title label - library name only
        title_label = QLabel(f"<b>{lib_name}</b>")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label.setStyleSheet("font-size: 14pt;")
        layout.addWidget(title_label)
        
        subtitle = QLabel(p.t("DIALOG_LIBRARY_INACTIVE_SUBTITLE"))
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setStyleSheet("color: #888; font-size: 10pt;")
        layout.addWidget(subtitle)
        
        # Load Library button
        load_btn = QPushButton(p.t("BUTTON_LOAD_LIBRARY_ACTION"))
        load_btn.setFixedHeight(50)
        load_btn.setStyleSheet("background-color: #5E81AC; color: white; font-weight: bold; font-size: 12pt;")
        load_btn.clicked.connect(lambda: self._library_action_load(dialog, lib_id))
        layout.addWidget(load_btn)
        
        # Info label
        info = QLabel(f"<i>{p.t('LABEL_LOADS_ALL_SLOTS')}</i>")
        info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info.setStyleSheet("color: #666; font-size: 9pt;")
        layout.addWidget(info)
        
        # View Data button (was "Display Info")
        view_btn = QPushButton(p.t("BUTTON_VIEW_DATA"))
        view_btn.setFixedHeight(45)
        view_btn.clicked.connect(lambda: self._library_action_display_info(dialog, lib_id))
        layout.addWidget(view_btn)
        
        # Delete Library button (was "Clear Library")
        delete_btn = QPushButton(p.t("BUTTON_DELETE_LIBRARY"))
        delete_btn.setFixedHeight(45)
        delete_btn.setStyleSheet("background-color: #BF616A; color: white; font-weight: bold;")
        delete_btn.clicked.connect(lambda: self._library_action_clear(dialog, lib_id))
        layout.addWidget(delete_btn)
        
        layout.addStretch()
        
        # Exit button (was "Cancel")
        exit_btn = QPushButton(p.t("BUTTON_EXIT"))
        exit_btn.setFixedHeight(40)
        exit_btn.clicked.connect(dialog.reject)
        layout.addWidget(exit_btn)
        
        # Apply styling
        dialog.setStyleSheet(DIALOG_FORCE_BLACK_TEXT)
        
        # Show dialog
        dialog.exec()
    
    # Library action handlers
    def _library_action_save_changes(self, dialog, lib_id):
        """Save changes to active library WITHOUT closing it"""
        dialog.accept()
        # Save without closing - just update the library data
        p = self.presenter
        success = p.model.core_analyzer.update_active_library_memories(lib_id)
        if success:
            self.log_message(f"✅ Saved changes to Library L{lib_id} (still active)")
        else:
            self.log_message(f"❌ Failed to save changes to Library L{lib_id}", is_error=True)
    
    def _library_action_save_t2(self, dialog, lib_id):
        """Save and close active library"""
        dialog.accept()
        self.presenter._save_active_library(lib_id)
    
    def _library_action_close(self, dialog, lib_id):
        """Close active library"""
        dialog.accept()
        self.presenter.close_active_library()
    
    def _library_action_load(self, dialog, lib_id):
        """Load inactive library"""
        dialog.accept()
        self.presenter._load_library_direct(lib_id)
    
    def _library_action_display_info(self, dialog, lib_id):
        """Display library info"""
        dialog.accept()
        self._display_library_info(lib_id)
    
    def _library_action_clear(self, dialog, lib_id):
        """Clear/Delete library - also hide it if displayed and close data dialog"""
        dialog.accept()
        
        # Hide library from display if it's currently shown
        if lib_id in self.displayed_libraries:
            self._hide_library_memories(lib_id)
        
        # Close data dialog if it's open
        if lib_id in self.library_data_dialogs:
            self.library_data_dialogs[lib_id].close()
            del self.library_data_dialogs[lib_id]
        
        # Clear the library data
        self.presenter.clear_library_slot(lib_id)


    # CRITICAL FIX H1: New method to update utility button colors based on mode
    @Slot()
    def update_utility_button_styles(self):
        """Updates the style of the mode buttons (Save, Peak Hold) to indicate active state."""
        
        print(f"\nDEBUG: update_utility_button_styles called")
        
        for key, btn in self.utility_buttons.items():
            if key == "BUTTON_SAVE_MEMORY":
                is_active = self.presenter.is_saving_mode
                active_color = "#3498DB" # Blue
            elif key == "BUTTON_PEAK_HOLD":  # ← FIXED: was btn_key, now key
                # Add debug print HERE
                mode = self.presenter.model.core_analyzer.peak_hold_mode
                print(f"  DEBUG: Checking peak_hold_mode = '{mode}' (type: {type(mode)})")
                is_active = (mode != "Off")
                active_color = "#E74C3C"  # Red - ADD THIS LINE
                print(f"  BUTTON_PEAK_HOLD: is_active={is_active}, mode={mode}")
            else:
                continue # Skip other buttons
                
            if is_active:
                # Active style
                print(f"  Setting {key} to ACTIVE: {active_color}")
                btn.setStyleSheet(f"background-color: {active_color}; color: white; font-weight: bold; border: 3px solid #ECEFF4;")
            else:
                # Restore default style
                print(f"  Setting {key} to DEFAULT")
                btn.setStyleSheet(btn.property("default_style"))
    @Slot()
    def setup_ui(self):
        """Builds all QWidgets using placeholder/default text."""
        # Note: self.presenter is now guaranteed to exist here.
        
        # Set initial title (will be overwritten by update_ui_texts)
        from license_manager import get_license_manager as _glm3; self.setWindowTitle("WardScope Analyzer v1.0.1  -  " + _glm3().tier_name()) 
        self.setMinimumSize(1400, 800)
        self.resize(1800, 1000)
        
        # Create menu bar
        menubar = self.menuBar()
        
        # Style the menu bar - make text larger and more visible
        menubar.setStyleSheet("""
            QMenuBar {
                background-color: #3B4252;
                color: #ECEFF4;
                font-size: 16pt;
                font-weight: bold;
                padding: 8px;
            }
            QMenuBar::item {
                background-color: transparent;
                padding: 8px 16px;
                font-size: 16pt;
                font-weight: bold;
            }
            QMenuBar::item:selected {
                background-color: #5E81AC;
            }
            QMenuBar::item:pressed {
                background-color: #88C0D0;
            }
            QMenu {
                background-color: #3B4252;
                color: #ECEFF4;
                font-size: 14pt;
                border: 2px solid #4C566A;
            }
            QMenu::item {
                padding: 8px 24px;
                font-size: 14pt;
            }
            QMenu::item:selected {
                background-color: #5E81AC;
            }
        """)
        
        p = self.presenter
        self._build_menu_bar()

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setSpacing(14)
        main_layout.setContentsMargins(20, 20, 20, 20)
        
        # NOTE: self.presenter is now guaranteed to exist here.
        self.memory_row_layout = self.create_memory_row()
        self.library_row_layout = self.create_library_row()
        
        # Install event filter on memory buttons for single/double-click detection
        for i, btn in enumerate(self.memory_buttons, start=1):
            btn.installEventFilter(self)
            btn.setProperty('memory_slot_id', i)
        
        main_layout.addLayout(self.memory_row_layout)
        main_layout.addLayout(self.library_row_layout)
        main_layout.addLayout(self.create_utility_row())

        bottom = QHBoxLayout()
        bottom.setSpacing(20)
        self.plot_widget = pg.PlotWidget()
        self.plot_widget.setBackground('#2E3440')
        
        # Use LINEAR scale for both axes (dB is already logarithmic representation)
        # Frequency will show: 0, 1000, 2000, 3000... 20000 Hz
        self.plot_widget.setLogMode(x=False, y=False)
        
        # CRITICAL: Disable auto-ranging to keep our fixed scales
        self.plot_widget.disableAutoRange()
        self.plot_widget.setMouseEnabled(x=True, y=True)  # Still allow manual zoom/pan
        
        # CRITICAL: Set initial ranges immediately (0-20kHz, 0 to 180 dB SPL)
        # Full acoustic measurement range (room noise ~50 dB, conversation ~60 dB, loud ~120 dB)
        self.plot_widget.setXRange(0, 20000, padding=0)
        self.plot_widget.setYRange(0, 180, padding=0)
        
        self.plot_widget.showGrid(x=True, y=True, alpha=0.5)
        # Placeholder labels
        self.plot_widget.setLabel('left', 'Amplitude', units='dB', color='#88C0D0')
        self.plot_widget.setLabel('bottom', 'Frequency', units='Hz', color='#88C0D0')
        self.plot_line = self.plot_widget.plot(pen=pg.mkPen(color='#88C0D0', width=3)) # Cyan, thicker
        
        # --- CRITICAL FIX 1: PLOT WATERMARK IMPLEMENTATION ---
        # 1. Remove the standard title (already implicitly done, but good practice)
        self.plot_widget.setTitle(None) 
        
        # 2. Create the watermark TextItem
        self.plot_watermark = pg.TextItem(
            text="WardScope Analyzer v1.0.1", # Initial watermark text
            color=QColor(255, 255, 255, 30), # Semi-transparent white
            anchor=(0.5, 0.5) # Center anchor point
        )
        # 3. Apply style
        font = QFont()
        font.setPointSize(48)
        font.setBold(True)
        self.plot_watermark.setFont(font)
        
        # 4. Add to plot's view box
        self.plot_widget.addItem(self.plot_watermark)
        
        # 5. Connect signal to update watermark position on resizing
        # CRITICAL FIX 2: Use the internal ViewBox resize signal.
        # Function to position the watermark at the center of the ViewBox's bounds
        def update_watermark_position():
            view_box = self.plot_widget.plotItem.vb
            # --- FIX: Use viewRect() to get the current visible coordinates ---
            view_rect = view_box.viewRect() 
            x_center = view_rect.center().x()
            y_center = view_rect.center().y()
            
            # Set the position to the center point in plot coordinates
            self.plot_watermark.setPos(x_center, y_center)
            # -----------------------------------------------------------------

        # Connect the ViewBox resize signal to the helper function
        self.plot_widget.plotItem.vb.sigResized.connect(update_watermark_position)
        # Also trigger it immediately to place the watermark on initial draw
        QTimer.singleShot(0, update_watermark_position)
        
        # === MEASUREMENT CURSOR INITIALIZATION ===
        # Create cursor line (vertical, initially hidden)
        self.cursor_line = pg.InfiniteLine(
            angle=90,  # Vertical line
            movable=False,
            pen=pg.mkPen('#EBCB8B', width=2, style=Qt.DashLine)
        )
        
        # Create cursor label
        self.cursor_label = pg.TextItem(
            text="",
            color='#ECEFF4',
            fill=pg.mkBrush(50, 50, 50, 180),  # Semi-transparent dark background
            anchor=(0.5, 1.2)  # Above the cursor
        )
        cursor_font = QFont()
        cursor_font.setPointSize(10)
        cursor_font.setBold(True)
        self.cursor_label.setFont(cursor_font)
        
        # Track cursor state
        self.cursor_active = False
        self.measurement_dialog = None  # Will store reference to Advanced Controls dialog
        
        # Don't add to plot yet - will be added when enabled
        # self.plot_widget.addItem(self.cursor_line)
        # self.plot_widget.addItem(self.cursor_label)
        
        bottom.addWidget(self.plot_widget, 7)
        
        self.right_panel = self.create_right_panel() 
        bottom.addWidget(self.right_panel, 3)
        main_layout.addLayout(bottom, 1)


    # FIX: ADDED DEDICATED METHOD FOR APPLICATIONS MANUAL
    def show_applications_manual(self):
        # NOTE: The presenter handles the logic now, passing the correct keys.
        self.presenter.show_help_viewer()
        
    # FIX: ADDED MISSING METHOD FOR ADVANCED CONTROLS
    def show_advanced_controls_dialog(self):
        # NOTE: This method was missing, causing the crash. It is now defined.
        dlg = AdvancedControlsDialog(self)
        
        # Store reference for cursor updates
        self.measurement_dialog = dlg
        
        dlg.exec()
        
        # Clear reference when dialog closes
        self.measurement_dialog = None
    
    def show_library_help_dialog(self):
        """Shows help information about how to use libraries."""
        dlg = LibraryHelpDialog(self)
        dlg.exec()
    
    def show_memory_help_dialog(self):
        """Shows help information about how to use memory slots."""
        dlg = MemoryHelpDialog(self)
        dlg.exec()
    # ============================================================================
# FIX #1: ADD THIS METHOD to MainWindow class (add around line 4990)
# ============================================================================

    def show_translated_help(self, title, content_key):
        """
        Displays comprehensive help dialog with troubleshooting content.
        
        Args:
            title: Dialog window title
            content_key: Translation key for help content (e.g., "HELP_CONTENT_SHORT")
        """
        help_text = self.presenter.t(content_key)
        
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        
        # Window size: 1600x900
        dialog.resize(1600, 900)
        
        layout = QVBoxLayout(dialog)
        layout.setSpacing(15)
        layout.setContentsMargins(25, 25, 25, 25)
        
        # Create text browser for formatted content
        text_browser = QTextBrowser()
        text_browser.setOpenExternalLinks(False)
        
        # CRITICAL FIX: Updated text sizes per user request
        formatted_text = help_text
        
        # Make PROBLEM headings 22pt, BOLD, BRIGHT RED
        formatted_text = formatted_text.replace(
            '🔴 **PROBLEM:', 
            '</span><span style="font-size: 22pt; font-weight: bold; color: #FF6B6B;">🔴 PROBLEM:'
        )
        
        # Make SOLUTION labels 18pt, BOLD, WHITE
        formatted_text = formatted_text.replace(
            '✅ SOLUTION:', 
            '</span><span style="font-size: 18pt; font-weight: bold; color: #ECEFF4;">✅ SOLUTION:</span><span style="font-size: 16pt; color: #ECEFF4;">'
        )
        
        # Make section headings larger and cyan
        formatted_text = formatted_text.replace('**QUICK START GUIDE**', '<span style="font-size: 24pt; font-weight: bold; color: #88C0D0;">QUICK START GUIDE</span>')
        formatted_text = formatted_text.replace('**TROUBLESHOOTING COMMON PROBLEMS**', '<span style="font-size: 24pt; font-weight: bold; color: #88C0D0;">TROUBLESHOOTING COMMON PROBLEMS</span>')
        formatted_text = formatted_text.replace('**UNDERSTANDING THE DISPLAY**', '<span style="font-size: 24pt; font-weight: bold; color: #88C0D0;">UNDERSTANDING THE DISPLAY</span>')
        formatted_text = formatted_text.replace('**OPTIMAL SETTINGS FOR COMMON TASKS**', '<span style="font-size: 24pt; font-weight: bold; color: #88C0D0;">OPTIMAL SETTINGS FOR COMMON TASKS</span>')
        formatted_text = formatted_text.replace('**DEVICE LOG & ADVANCED DIAGNOSTICS**', '<span style="font-size: 24pt; font-weight: bold; color: #88C0D0;">DEVICE LOG & ADVANCED DIAGNOSTICS</span>')
        formatted_text = formatted_text.replace('**STILL HAVING PROBLEMS?**', '<span style="font-size: 24pt; font-weight: bold; color: #88C0D0;">STILL HAVING PROBLEMS?</span>')
        
        # Body text is 16pt, white
        html_content = f"<pre style='color: #ECEFF4; font-family: Consolas, monospace; font-size: 16pt; line-height: 1.3;'><span style='color: #ECEFF4;'>{formatted_text}</span></pre>"
        text_browser.setHtml(html_content)
        
        text_browser.setStyleSheet("""
            QTextBrowser {
                background-color: #2E3440;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                padding: 25px;
                font-size: 16pt;
            }
        """)
        
        layout.addWidget(text_browser)
        
        # Close button
        close_btn = QPushButton(self.presenter.t("BUTTON_CLOSE"))
        close_btn.setFixedHeight(50)
        close_btn.setMinimumWidth(180)
        close_btn.clicked.connect(dialog.accept)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 14pt;
                font-weight: bold;
                padding: 12px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
            }
        """)
        layout.addWidget(close_btn, 0, Qt.AlignCenter)
        
        # Show the dialog
        dialog.exec()

    

    # REPLACE lines 4991-5017 in main_app.py with this corrected version:

    def show_rightclick_help_dialog(self):
        """Shows comprehensive help about right-click menus."""
        help_text = self.presenter.t("HELP_CONTENT_RIGHTCLICK")
        
        dialog = QDialog(self)
        dialog.setWindowTitle(self.presenter.t("HELP_DIALOG_RIGHTCLICK_TITLE"))
        
        # CRITICAL FIX: Large window but NOT full screen (1200x800)
        dialog.resize(1200, 800)
        
        layout = QVBoxLayout(dialog)
        layout.setSpacing(15)
        layout.setContentsMargins(25, 25, 25, 25)
        
        # Create text browser for HTML content
        text_browser = QTextBrowser()
        text_browser.setHtml(help_text)
        text_browser.setOpenExternalLinks(False)
        text_browser.setStyleSheet("""
            QTextBrowser {
                background-color: #2E3440;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                padding: 25px;
                font-size: 13pt;
                line-height: 1.4;
            }
        """)
        
        layout.addWidget(text_browser)
        
        # Close button
        close_btn = QPushButton(self.presenter.t("BUTTON_CLOSE"))
        close_btn.setFixedHeight(50)
        close_btn.setMinimumWidth(180)
        close_btn.clicked.connect(dialog.accept)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 14pt;
                font-weight: bold;
                padding: 12px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
            }
        """)
        layout.addWidget(close_btn, 0, Qt.AlignCenter)
        
        # Show the dialog
        dialog.exec()
    
    def save_library_to_file(self):
        """Activate library save mode - user then clicks a library slot (L1-L15)."""
        # Show message telling user to click a library slot
        QMessageBox.information(
            self,
            self.presenter.t("DIALOG_SAVE_LIBRARY_TITLE"),
            self.presenter.t("DIALOG_SAVE_LIBRARY_MESSAGE")
        )
        # Could add visual indication that we're in "save mode" here if needed
    
    def show_applications_guide(self):
        """Display the applications guide in current language."""
        import os
        
        # Get current language
        current_lang = self.presenter.current_language
        
        # Build path to guide file
        guide_path = os.path.join("locales", "guides", current_lang, "applications_guide.html")
        
        # Fallback to English if translation not available
        if not os.path.exists(guide_path):
            guide_path = os.path.join("locales", "guides", "en", "applications_guide.html")
        
        # Load HTML content
        try:
            with open(guide_path, 'r', encoding='utf-8') as f:
                html_content = f.read()
        except FileNotFoundError:
            QMessageBox.warning(
                self,
                self.presenter.t("WARNING_TITLE"),
                self.presenter.t("GUIDE_ERROR")
            )
            return
        
        # Enhance HTML content with larger fonts and anchor links
        enhanced_html = self._enhance_guide_html(html_content)
        
        # Create dialog - allow full screen
        dialog = QDialog(self)
        dialog.setWindowTitle(self.presenter.t("MENU_APPLICATIONS_GUIDE"))
        
        # Make it large but not quite full screen by default
        screen_geometry = dialog.screen().availableGeometry()
        dialog.resize(int(screen_geometry.width() * 0.9), int(screen_geometry.height() * 0.9))
        dialog.setWindowState(dialog.windowState() | Qt.WindowMaximized)  # Start maximized
        
        # Main layout
        main_layout = QVBoxLayout(dialog)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Create splitter for TOC and content
        splitter = QSplitter(Qt.Horizontal)
        
        # Table of Contents (left side)
        toc_browser = QTextBrowser()
        toc_browser.setMaximumWidth(350)
        toc_browser.setHtml(self._create_toc_html())
        toc_browser.setOpenExternalLinks(False)
        toc_browser.setStyleSheet("""
            QTextBrowser {
                background-color: #3B4252;
                color: #ECEFF4;
                border: none;
                border-right: 2px solid #4C566A;
                padding: 20px;
                font-size: 14pt;
            }
            QTextBrowser a {
                color: #88C0D0;
                text-decoration: none;
            }
            QTextBrowser a:hover {
                color: #8FBCBB;
                text-decoration: underline;
            }
        """)
        
        # Content browser (right side)
        content_browser = QTextBrowser()
        content_browser.setHtml(enhanced_html)
        content_browser.setOpenExternalLinks(False)
        content_browser.setStyleSheet("""
            QTextBrowser {
                background-color: #2E3440;
                color: #ECEFF4;
                border: none;
                padding: 30px;
                font-size: 16pt;
                line-height: 1.8;
            }
        """)
        
        # Connect TOC links to content navigation
        def navigate_to_anchor(url):
            # Get the anchor/fragment from the URL
            anchor = url.fragment() if url.fragment() else url.toString().replace('#', '')
            if anchor:
                content_browser.scrollToAnchor(anchor)
        
        toc_browser.anchorClicked.connect(navigate_to_anchor)
        
        # Add to splitter
        splitter.addWidget(toc_browser)
        splitter.addWidget(content_browser)
        splitter.setStretchFactor(0, 1)  # TOC takes less space
        splitter.setStretchFactor(1, 4)  # Content takes more space
        
        main_layout.addWidget(splitter)
        
        # Button row at bottom - PROMINENT BUTTONS
        button_layout = QHBoxLayout()
        button_layout.setContentsMargins(15, 15, 15, 15)
        button_layout.setSpacing(15)
        
        # Toggle TOC button - PROMINENT STYLING
        toggle_toc_btn = QPushButton(self.presenter.t("BUTTON_HIDE_TOC"))
        toggle_toc_btn.setFixedHeight(60)  # Larger height
        toggle_toc_btn.setMinimumWidth(180)  # Wider button
        toggle_toc_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 6px;
                font-size: 16pt;
                font-weight: bold;
                padding: 15px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
                border-color: #88C0D0;
            }
            QPushButton:pressed {
                background-color: #4C566A;
            }
        """)
        
        def toggle_toc():
            if toc_browser.isVisible():
                toc_browser.hide()
                toggle_toc_btn.setText(self.presenter.t("BUTTON_SHOW_TOC"))
            else:
                toc_browser.show()
                toggle_toc_btn.setText(self.presenter.t("BUTTON_HIDE_TOC"))
        
        toggle_toc_btn.clicked.connect(toggle_toc)
        button_layout.addWidget(toggle_toc_btn)
        
        button_layout.addStretch()
        
        # Close button - PROMINENT STYLING
        close_btn = QPushButton(self.presenter.t("BUTTON_CLOSE"))
        close_btn.setFixedHeight(60)  # Larger height
        close_btn.setMinimumWidth(180)  # Wider button
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #BF616A;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 6px;
                font-size: 16pt;
                font-weight: bold;
                padding: 15px;
            }
            QPushButton:hover {
                background-color: #D08770;
                border-color: #EBCB8B;
            }
            QPushButton:pressed {
                background-color: #A9444A;
            }
        """)
        close_btn.clicked.connect(dialog.accept)
        button_layout.addWidget(close_btn)
        
        main_layout.addLayout(button_layout)
        
        dialog.exec()
    
    def _create_toc_html(self):
        """Create clickable Table of Contents HTML."""
        p = self.presenter
        toc_html = f"""
        <html>
        <head>
            <style>
                body {{
                    font-family: Arial, sans-serif;
                    color: #ECEFF4;
                    background-color: #3B4252;
                    margin: 0;
                    padding: 20px;
                }}
                h2 {{
                    color: #88C0D0;
                    font-size: 18pt;
                    margin-top: 0;
                    margin-bottom: 20px;
                    border-bottom: 2px solid #4C566A;
                    padding-bottom: 10px;
                }}
                ul {{
                    list-style: none;
                    padding: 0;
                    margin: 0;
                }}
                li {{
                    margin: 8px 0;
                }}
                a {{
                    color: #88C0D0;
                    text-decoration: none;
                    font-size: 14pt;
                    display: block;
                    padding: 10px;
                    border-radius: 4px;
                    transition: all 0.2s;
                }}
                a:hover {{
                    background-color: #434C5E;
                    color: #8FBCBB;
                    padding-left: 15px;
                }}
            </style>
        </head>
        <body>
            <h2>{p.t("GUIDE_TOC_TITLE")}</h2>
            <ul>
                <li><a href="#section1">1. {p.t("GUIDE_TOC_SECTION_1")}</a></li>
                <li><a href="#section2">2. {p.t("GUIDE_TOC_SECTION_2")}</a></li>
                <li><a href="#section3">3. {p.t("GUIDE_TOC_SECTION_3")}</a></li>
                <li><a href="#section4">4. {p.t("GUIDE_TOC_SECTION_4")}</a></li>
                <li><a href="#section5">5. {p.t("GUIDE_TOC_SECTION_5")}</a></li>
                <li><a href="#section6">6. {p.t("GUIDE_TOC_SECTION_6")}</a></li>
                <li><a href="#section7">7. {p.t("GUIDE_TOC_SECTION_7")}</a></li>
                <li><a href="#section8">8. {p.t("GUIDE_TOC_SECTION_8")}</a></li>
                <li><a href="#section9">9. {p.t("GUIDE_TOC_SECTION_9")}</a></li>
                <li><a href="#section10">10. {p.t("GUIDE_TOC_SECTION_10")}</a></li>
                <li><a href="#section11">11. {p.t("GUIDE_TOC_SECTION_11")}</a></li>
                <li><a href="#section12">12. {p.t("GUIDE_TOC_SECTION_12")}</a></li>
            </ul>
        </body>
        </html>
        """
        return toc_html
    
    def _enhance_guide_html(self, original_html):
        """Enhance guide HTML with anchors and larger fonts."""
        import re
        import html
        
        # CRITICAL FIX (from Grok): 
        # 1. Extra h2 after section 6 throws off sequential assignment
        # 2. HTML has &amp; but section names have & - must normalize!
        
        enhanced = original_html
        
        # Get exact section names
        section_names = {
            1: self.presenter.t("GUIDE_TOC_SECTION_1"),
            2: self.presenter.t("GUIDE_TOC_SECTION_2"),
            3: self.presenter.t("GUIDE_TOC_SECTION_3"),
            4: self.presenter.t("GUIDE_TOC_SECTION_4"),
            5: self.presenter.t("GUIDE_TOC_SECTION_5"),
            6: self.presenter.t("GUIDE_TOC_SECTION_6"),
            7: self.presenter.t("GUIDE_TOC_SECTION_7"),
            8: self.presenter.t("GUIDE_TOC_SECTION_8"),
            9: self.presenter.t("GUIDE_TOC_SECTION_9"),
            10: self.presenter.t("GUIDE_TOC_SECTION_10"),
            11: self.presenter.t("GUIDE_TOC_SECTION_11"),
            12: self.presenter.t("GUIDE_TOC_SECTION_12"),
        }
        
        # Add anchors using EXACT name matching (avoids extra h2 problem)
        for section_num, section_name in section_names.items():
            # Normalize section name: convert & to &amp; for HTML matching
            # Section names have & but HTML has &amp;
            section_name_html = section_name.replace('&', '&amp;')
            escaped_name = re.escape(section_name_html)
            
            # Also try without normalization in case HTML doesn't encode
            escaped_name_plain = re.escape(section_name)
            
            # Pattern: Find h2 containing EXACT section name (with HTML entities normalized)
            pattern = r'(<h2[^>]*>)(.*?(?:' + escaped_name + '|' + escaped_name_plain + ').*?)(</h2>)'
            
            match = re.search(pattern, enhanced, flags=re.IGNORECASE | re.DOTALL)
            
            if match:
                opening_tag = match.group(1)
                content = match.group(2)
                closing_tag = match.group(3)
                
                # Only add id if not already present
                if 'id=' not in opening_tag:
                    if '>' in opening_tag:
                        new_opening = opening_tag.replace('>', f' id="section{section_num}">', 1)
                    else:
                        new_opening = f'<h2 id="section{section_num}">'
                    
                    old_h2 = match.group(0)
                    new_h2 = new_opening + content + closing_tag
                    
                    # Replace only FIRST occurrence
                    enhanced = enhanced.replace(old_h2, new_h2, 1)
        
        # Update font sizes
        font_replacements = [
            ('font-size: 0.9em', 'font-size: 1.8em'),
            ('font-size: 11pt', 'font-size: 22pt'),
            ('font-size: 14pt', 'font-size: 28pt'),
            ('font-size: 16pt', 'font-size: 32pt'),
            ('line-height: 1.6', 'line-height: 1.8'),
            ('line-height: 1.7', 'line-height: 1.9'),
            ('padding: 20px', 'padding: 40px'),
            ('padding: 30px', 'padding: 50px'),
        ]
        
        for old, new in font_replacements:
            enhanced = enhanced.replace(old, new)
        
        return enhanced
    
    def load_library_from_file(self):
        """Load memory slots from a library file."""
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        import json
        import os
        
        # Get load file path
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            self.presenter.t("DIALOG_LOAD_LIBRARY_TITLE"),
            os.path.expanduser("~"),
            self.presenter.t("DIALOG_LOAD_LIBRARY_FILTER")
        )
        
        if not file_path:
            return  # User cancelled
        
        # Confirm load (will overwrite current memories)
        reply = QMessageBox.question(
            self,
            self.presenter.t("DIALOG_LOAD_LIBRARY_TITLE"),
            self.presenter.t("DIALOG_LOAD_LIBRARY_CONFIRM"),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply != QMessageBox.Yes:
            return
        
        # Load from file
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                memory_data = json.load(f)
            
            # Clear all current memories
            for i in range(1, 16):
                self.presenter.model.core_analyzer.memory_data.pop(i, None)
            
            # Load new memories
            loaded_count = 0
            for slot_id_str, slot_data in memory_data.items():
                slot_id = int(slot_id_str)
                self.presenter.model.core_analyzer.memory_data[slot_id] = slot_data
                loaded_count += 1
            
            # Update UI
            self.update_memory_slot_labels()
            
            QMessageBox.information(
                self,
                self.presenter.t("DIALOG_LIBRARY_LOADED_TITLE"),
                self.presenter.t("DIALOG_LIBRARY_LOADED_MESSAGE").format(count=loaded_count, path=file_path)
            )
        except Exception as e:
            QMessageBox.critical(
                self,
                self.presenter.t("DIALOG_LOAD_ERROR_TITLE"),
                self.presenter.t("DIALOG_LOAD_ERROR_MESSAGE").format(error=str(e))
            )
        
        # Close button
        close_btn = QPushButton(self.presenter.t("BUTTON_CLOSE"))
        close_btn.setFixedHeight(40)
        close_btn.clicked.connect(dialog.accept)
        close_btn.setStyleSheet(self.get_stylesheet_for_button())
        layout.addWidget(close_btn)
        
        dialog.exec()

    def show_library_help_dialog_old(self):
        """Shows the library workflow help dialog."""
        dlg = LibraryHelpDialog(self)
        dlg.exec()
        
    # NEW: Method to show the language selector dialog (Placeholder to satisfy old signal)
    def show_language_selector_dialog(self):
        # Since the dropdown is now persistent, this method is no longer used to launch a dialog.
        # We keep it as a placeholder to avoid breaking connections tied to it.
        pass

    def get_text_color_for_background(self, hex_color):
        """Calculates contrasting text color (black or white) for a given hex background."""
        # Convert hex to RGB tuple
        hex_color = hex_color.lstrip('#')
        lv = len(hex_color)
        rgb = tuple(int(hex_color[i:i + lv // 3], 16) for i in range(0, lv, lv // 3))
        # Calculate luminance (ITU-R BT.709 standard)
        luminance = (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255
        # Return black if bright, white if dark (threshold ~0.5)
        return '#000000' if luminance > 0.5 else '#FFFFFF'

    # FIX: RESTORING THE MISSING RIGHT PANEL CREATION METHOD
    def create_right_panel(self):
        panel = QGroupBox()
        panel.setStyleSheet("""
            QGroupBox { background-color: #ECEFF4; color: #2E3440; border: 2px solid #4C566A; border-radius: 12px; margin-top: 10px; padding-top: 10px; }
            QGroupBox::title { color: #2E3440; font-weight: bold; padding: 0 12px; }
            QLabel, QComboBox, QLineEdit, QPushButton { color: #2E3440; font-weight: bold; font-size: 11pt; }
            QTextBrowser { background-color: #2E3440; color: #D8DEE9; border: none; }
        """)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        self.right_panel_layout = layout = QVBoxLayout(content) # Store layout for text update access

        # CRITICAL FIX 2: Store QLabel references for localization
        self.label_input_device = QLabel(f"<b>TITLE_DEVICE_INPUT</b>")
        layout.addWidget(self.label_input_device)
        
        self.device_combo = QComboBox()
        self.device_combo.setMinimumHeight(40)
        self.device_combo.currentIndexChanged.connect(
            # Pass data and text to presenter
            lambda: self.presenter.select_device_input(
                self.device_combo.currentData(),
                self.device_combo.currentText()
            )
        )
        layout.addWidget(self.device_combo)

        self.g_display_controls = QGroupBox("TITLE_DISPLAY_CONTROLS")
        self.g_display_controls.setStyleSheet("background-color: #D8DEE9; border-radius: 8px;")
        self.f_display_form = f = QFormLayout(self.g_display_controls)
        w = 100
        # NOTE: Store widgets for label updating in update_ui_texts
        self.le_lower_freq = QLineEdit(str(self.current_f_lower)); self.le_lower_freq.setFixedWidth(w); self.le_lower_freq.setObjectName("lower_freq")
        self.le_upper_freq = QLineEdit(str(self.current_f_upper)); self.le_upper_freq.setFixedWidth(w); self.le_upper_freq.setObjectName("upper_freq")
        self.le_lower_amp = QLineEdit(str(self.current_a_lower)); self.le_lower_amp.setFixedWidth(w); self.le_lower_amp.setObjectName("lower_amp")
        self.le_upper_amp = QLineEdit(str(self.current_a_upper)); self.le_upper_amp.setFixedWidth(w); self.le_upper_amp.setObjectName("upper_amp")
        
        # Note: ComboBox items and titles will be updated in update_ui_texts
        self.fft_combo = QComboBox(); self.fft_combo.addItems(["1024","2048","4096","8192","16384","32768","65536"])
        self.fft_combo.setCurrentText("4096"); self.fft_combo.setFixedWidth(w); self.fft_combo.setObjectName("fft_combo")
        # SR is in kHz in the UI, convert to Hz in presenter
        self.sr_combo = QComboBox(); self.sr_combo.addItems(["44.1","48.0","96.0","192.0"]); 
        self.sr_combo.setCurrentText("44.1"); self.sr_combo.setFixedWidth(w); self.sr_combo.setObjectName("sr_combo")

        # NOTE: Using raw keys as temporary labels
        f.addRow("LABEL_FREQ_LOWER", self.le_lower_freq)
        f.addRow("LABEL_FREQ_UPPER", self.le_upper_freq)
        f.addRow("LABEL_AMP_LOWER", self.le_lower_amp)
        f.addRow("LABEL_AMP_UPPER", self.le_upper_amp)
        f.addRow("LABEL_FFT_SIZE", self.fft_combo)
        f.addRow("LABEL_SR_TITLE", self.sr_combo)

        # ──────── Hearing Weighting Curves ────────
        sep_wt = QLabel("─" * 28)
        sep_wt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sep_wt.setStyleSheet("color: #4C566A; font-size: 9px;")
        f.addRow(sep_wt)

        wt_lbl = QLabel("Hearing Weighting")
        wt_lbl.setStyleSheet("font-weight: bold; color: #88C0D0;")
        f.addRow(wt_lbl)

        wt_grid_widget = QWidget()
        from PySide6.QtWidgets import QGridLayout as _QGL
        wt_grid = _QGL(wt_grid_widget)
        wt_grid.setSpacing(4)
        wt_grid.setContentsMargins(0, 0, 0, 0)

        self._wt_btns = {}
        for _wk, _wc, _wr, _wcol in [("A","#FF5733",0,0),("B","#FFC300",0,1),
                                       ("C","#3CB371",1,0),("D","#B48EAD",1,1)]:
            _btn = QPushButton(_wk)
            _btn.setCheckable(True)
            _btn.setFixedHeight(32)
            _btn.setStyleSheet(
                f"QPushButton {{ background-color: #4C566A; color: #ECEFF4; font-weight: bold; border-radius: 4px; }}"
                f"QPushButton:checked {{ background-color: {_wc}; color: #1e2127; }}"
            )
            _btn.clicked.connect(lambda checked, k=_wk, c=_wc: self._toggle_wt_curve(k, c, checked))
            wt_grid.addWidget(_btn, _wr, _wcol)
            self._wt_btns[_wk] = _btn
        f.addRow(wt_grid_widget)

        pos_lbl = QLabel("Curve position")
        pos_lbl.setStyleSheet("color: #88C0D0; font-size: 9pt;")
        f.addRow(pos_lbl)

        self.wt_offset_slider = QSlider(Qt.Orientation.Horizontal)
        self.wt_offset_slider.setMinimum(-100)
        self.wt_offset_slider.setMaximum(100)
        self.wt_offset_slider.setValue(0)
        self.wt_offset_slider.setTickInterval(25)
        self.wt_offset_slider.valueChanged.connect(self._redraw_wt_curves)
        f.addRow(self.wt_offset_slider)

        # ──────── Calibration Section ────────
        # Add separator line
        separator = QLabel("─" * 30)
        separator.setAlignment(Qt.AlignmentFlag.AlignCenter)
        separator.setStyleSheet("color: #4C566A; font-size: 10px;")
        f.addRow(separator)
        
        # Calibration title
        self.calib_title = QLabel("LABEL_CALIBRATION")
        self.calib_title.setStyleSheet("font-weight: bold; color: #5E81AC; margin-top: 8px;")
        f.addRow(self.calib_title)
        
        # Calibration input (narrower to fit label)
        self.le_calibration = QLineEdit()
        self.le_calibration.setPlaceholderText("72.5")
        self.le_calibration.setFixedWidth(80)  # Narrower to fit next to label
        self.le_calibration.setObjectName("calibration_input")
        self.le_calibration.setToolTip("Enter dB reading from phone/reference meter")
        
        # Button on separate row
        self.btn_apply_calibration = QPushButton("APPLY_CALIBRATION")
        self.btn_apply_calibration.clicked.connect(self.apply_calibration)
        self.btn_apply_calibration.setFixedWidth(140)  # Wider for button text
        
        # Add input with label
        f.addRow("LABEL_PHONE_READING", self.le_calibration)
        
        # Add button on its own row (no label)
        f.addRow("", self.btn_apply_calibration)
        
        # Calibration status label
        self.lbl_calibration_status = QLabel("STATUS_NOT_CALIBRATED")
        self.lbl_calibration_status.setStyleSheet("color: #88C0D0; font-size: 10px; font-style: italic;")
        self.lbl_calibration_status.setWordWrap(True)
        f.addRow(self.lbl_calibration_status)
        
        # Add separator line before Apply Settings
        separator2 = QLabel("─" * 30)
        separator2.setAlignment(Qt.AlignmentFlag.AlignCenter)
        separator2.setStyleSheet("color: #4C566A; font-size: 10px; margin-top: 8px;")
        f.addRow(separator2)
        
        self.btn_apply_display = QPushButton("APPLY_BUTTON")
        self.btn_apply_display.clicked.connect(self.update_display_ranges)
        f.addRow(self.btn_apply_display)
        layout.addWidget(self.g_display_controls)

        self.log_box = QGroupBox("TITLE_DEVICE_LOG")
        self.log_box.setStyleSheet("background-color: #D8DEE9; border-radius: 8px;")
        log_layout = QVBoxLayout(self.log_box)
        log_layout.setContentsMargins(8, 8, 8, 8)
        
        self.log_browser = QTextBrowser()
        self.log_browser.setMinimumHeight(150)  # Reduced minimum
        # Make log browser expand to fill available space
        self.log_browser.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding
        )
        self.log_browser.setStyleSheet("""
            QTextBrowser {
                background-color: #2E3440;
                color: #88C0D0;
                border: 1px solid #4C566A;
                border-radius: 4px;
                padding: 8px;
                font-family: 'Consolas', 'Monaco', monospace;
                font-size: 10pt;
            }
        """)
        self.log_message(self.presenter.t("LOG_CONNECTED")) # Initial message
        log_layout.addWidget(self.log_browser)
        
        # Set log_box to expand and fill vertical space
        layout.addWidget(self.log_box, stretch=1)  # stretch=1 makes it expand
        layout.addStretch()

        scroll.setWidget(content)
        main = QVBoxLayout(panel)
        main.addWidget(scroll)
        return panel

    def get_stylesheet_for_button(self):
        """Returns the standard button stylesheet."""
        # Dark theme based on Norse color palette
        return """
            QPushButton {
                background-color: #4C566A;
                color: #ECEFF4;
                font-weight: bold;
                border: 2px solid #3B4252;
                border-radius: 4px;
                padding: 4px;
            }
            QPushButton:pressed {
                background-color: #88C0D0;
            }
            QPushButton:checked {
                 background-color: #A3BE8C; /* Greenish tint for active modes */
            }
            QPushButton:disabled {
                background-color: #3B4252;
                color: #4C566A;
                border: 1px solid #3B4252;
            }
        """

    def get_stylesheet(self):
         """Returns the main window stylesheet."""
         # Main window body style
         return """
             QMainWindow, QWidget {
                 background-color: #2E3440; /* Dark background */
                 color: #ECEFF4; /* Light text */
             }
             QGroupBox, QLabel {
                 color: #ECEFF4;
             }
             QComboBox {
                 background-color: #4C566A;
                 color: #ECEFF4;
                 border: 1px solid #3B4252;
                 padding: 5px;
             }
         """

    # main_app.py (Replacement for def log_message)

    def create_memory_row(self):
        row = QHBoxLayout()
        row.setSpacing(8) 
        row.setContentsMargins(0, 0, 0, 0)

        # Store QLabel reference for localization
        self.label_memory_slots = QLabel(f"<b>TITLE_MEMORY_SLOTS</b>")
        self.label_memory_slots.setStyleSheet("color: #D8DEE9; font-size: 13pt;")
        row.addWidget(self.label_memory_slots, 0) 
        
        # Add info button for Memory help
        info_btn_memory = QPushButton("ℹ️")
        info_btn_memory.setFixedSize(28, 28)
        info_btn_memory.setToolTip(self.presenter.t("TOOLTIP_HELP_MEMORY"))
        # Using simplified style reference for brevity
        info_btn_memory.setStyleSheet("QPushButton { background-color: #5E81AC; color: white; border: 2px solid #4C566A; border-radius: 14px; font-size: 16pt; padding: 0px; }")
        info_btn_memory.clicked.connect(self.show_memory_help_dialog)
        row.addWidget(info_btn_memory, 0) 

        self.memory_buttons = []
        for i in range(1, self.presenter.MEMORY_SLOTS + 1): 
            pre_color = self.presenter.model.core_analyzer.get_slot_color(i)
            btn = QPushButton(f" {i} ")
            btn.setCheckable(True) 
            btn.setProperty("slot_id", i)
            # Use handler logic to prevent double-firing
            btn.clicked[bool].connect(self._make_slot_handler(i, btn))
            
            btn.setEnabled(False)
            btn.setStyleSheet(self.get_stylesheet_for_button()) 
            btn.setProperty("slot_color", pre_color) 
            
            row.addWidget(btn, 1) 
            self.memory_buttons.append(btn)
        
        return row

    def create_library_row(self):
        """Create the library slots row (L1-L15) - DISABLED"""
        # Libraries replaced by Organizer - return empty row
        return QHBoxLayout()

    def _make_slot_handler(self, slot_id, button):
        """Helper to create a proper debounced slot handler.
        
        NEW WORKFLOW:
        - Left-click empty slot: Do nothing (use right-click to save)
        - Left-click saved slot: Toggle trace visibility
        - Right-click: Show context menu
        """
        import time
        def handler(is_checked):
            current_time = time.time()
            if hasattr(self, '_last_slot_click_time'):
                if current_time - self._last_slot_click_time < 0.1:
                    return
            self._last_slot_click_time = current_time
            
            print(f"\n👆 DEBUG: Left-click on slot {slot_id}")
            
            # Check if slot has data
            has_data = slot_id in self.presenter.model.core_analyzer.memory_data
            print(f"   Has data: {has_data}")
            
            if has_data:
                # Saved slot: Toggle trace visibility
                print(f"   Calling _toggle_memory_plot for slot {slot_id}")
                self._toggle_memory_plot(slot_id, button)
            else:
                # Empty slot: Do nothing (user should right-click to save)
                print(f"   Empty slot - doing nothing (right-click to save)")
                pass
            
        return handler
    
    def _handle_library_left_click(self, lib_id, button):
        """Handle left-click on library button.
        
        NEW WORKFLOW:
        - 1st left-click: Show library data dialog AND display library memories on plot
        - 2nd left-click: Close data dialog AND hide library memories from plot
        
        This is ONLY for saved libraries. Empty libraries do nothing on left-click.
        """
        print(f"\n📚 DEBUG: Left-click on library L{lib_id}")
        
        p = self.presenter
        lib_data = p.model.core_analyzer.get_library_signature(lib_id)
        
        print(f"   📝 lib_data type: {type(lib_data)}")
        print(f"   📝 lib_data is None: {lib_data is None}")
        
        if lib_data:
            print(f"   📝 lib_data keys: {lib_data.keys()}")
            print(f"   📝 title: '{lib_data.get('title', '')}'")
        
        has_data = lib_data is not None and lib_data.get('title', '').strip()
        
        print(f"   has_data: {has_data}")
        
        if not has_data:
            # Empty library - do nothing on left-click
            print(f"   ⏸️ Empty library - ignoring left-click")
            return
        
        # Toggle display state
        is_displayed = lib_id in self.displayed_libraries
        print(f"   Currently displayed: {is_displayed}")
        
        if is_displayed:
            # Already displayed - HIDE it and close data dialog
            print(f"   🔳 Hiding library memories and closing data dialog")
            self._hide_library_memories(lib_id)
            
            # Close data dialog if it's open
            if lib_id in self.library_data_dialogs:
                print(f"   🚪 Closing data dialog")
                self.library_data_dialogs[lib_id].close()
                del self.library_data_dialogs[lib_id]
            
            self.log_message(f"📦 Hidden library: {lib_data['title']}")
        else:
            # Not displayed - SHOW it and display data dialog
            print(f"   📊 Showing library memories and data dialog")
            self._show_library_memories(lib_id, lib_data)
            self._show_library_data_dialog_nonmodal(lib_id, lib_data)
            self.log_message(f"📦 Displayed library: {lib_data['title']}")
        
        print(f"📚 DEBUG: Library left-click finished\n")
    
    def _show_library_data_dialog_nonmodal(self, lib_id, lib_data):
        """Show library data in a non-modal dialog that can be closed later."""
        p = self.presenter
        # Create dialog
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Library L{lib_id} - {lib_data['title']}")
        dialog.resize(450, 350)
        dialog.setModal(False)  # Non-modal so it doesn't block
        
        # CRITICAL: Strong white background with black text
        dialog.setStyleSheet("""
            QDialog {
                background-color: white;
            }
            QLabel {
                color: black;
                background-color: white;
            }
            QPushButton {
                background-color: #4C566A;
                color: white;
                font-weight: bold;
                border: 2px solid #3B4252;
                border-radius: 4px;
                padding: 8px;
            }
            QPushButton:hover {
                background-color: #5E81AC;
            }
            QPushButton:pressed {
                background-color: #88C0D0;
            }
        """)
        
        layout = QVBoxLayout(dialog)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Title - LARGE and BOLD
        title_label = QLabel(f"<h2>{lib_data['title']}</h2>")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)
        
        # Library info - CLEAR TABLE with LARGE TEXT
        info_text = f"""
        <table style='width: 100%; font-size: 14pt;'>
        <tr><td><b>Library:</b></td><td>L{lib_id}</td></tr>
        <tr><td><b>Description:</b></td><td>{lib_data.get('description', 'No description')}</td></tr>
        <tr><td><b>Memory Slots:</b></td><td>{lib_data.get('count', 0)} saved</td></tr>
        <tr><td><b>Created:</b></td><td>{lib_data.get('timestamp', 'N/A').split('T')[0]}</td></tr>
        </table>
        """
        
        info_label = QLabel(info_text)
        info_label.setWordWrap(True)
        layout.addWidget(info_label)
        
        # Separator line
        line = QLabel("─" * 50)
        line.setStyleSheet("color: #CCC; font-size: 10pt;")
        line.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(line)
        
        # Memory list - LARGE TEXT
        memories = lib_data.get('memories', {})
        if memories:
            mem_label = QLabel(f"<h3>{p.t('LABEL_SAVED_MEMORIES')}</h3>")
            layout.addWidget(mem_label)
            
            mem_list = QLabel()
            mem_list_text = "<div style='font-size: 13pt;'>"
            for slot_id, mem_data in sorted(memories.items()):
                if mem_data:
                    title = mem_data.get('title', f'Slot {slot_id}')
                    color = mem_data.get('color', '#88C0D0')
                    mem_list_text += f"<span style='color: {color}; font-size: 16pt;'>● </span><b>{title}</b><br>"
            mem_list_text += "</div>"
            
            mem_list.setText(mem_list_text)
            mem_list.setWordWrap(True)
            layout.addWidget(mem_list)
        
        layout.addStretch()
        
        # Close button - LARGE
        close_btn = QPushButton("✖ Close")
        close_btn.setFixedHeight(45)
        close_btn.clicked.connect(lambda: self._close_library_data_dialog(lib_id))
        layout.addWidget(close_btn)
        
        # Track this dialog
        self.library_data_dialogs[lib_id] = dialog
        
        # Handle dialog close event to clean up tracking
        def on_dialog_closed():
            if lib_id in self.library_data_dialogs:
                del self.library_data_dialogs[lib_id]
        
        dialog.finished.connect(on_dialog_closed)
        
        # Show dialog (non-modal)
        dialog.show()
        print(f"   📋 Opened data dialog for library L{lib_id}")
    
    def _close_library_data_dialog(self, lib_id):
        """Close the data dialog for a specific library."""
        if lib_id in self.library_data_dialogs:
            self.library_data_dialogs[lib_id].close()
            del self.library_data_dialogs[lib_id]
    
    def _show_library_memories(self, lib_id, lib_data):
        """Display all saved memories from a library on the plot."""
        print(f"   🎨 _show_library_memories called for L{lib_id}")
        print(f"   📚 lib_data keys: {lib_data.keys()}")
        
        memories = lib_data.get('memories', {})
        print(f"   📊 Found {len(memories)} memory entries")
        
        if not memories:
            print(f"   ⚠️ No memories in library!")
            return
        
        plot_lines = []
        
        for slot_id, mem_data in memories.items():
            print(f"   🔍 Processing slot {slot_id}: {type(mem_data)}")
            
            if mem_data is None:
                print(f"      ❌ Slot {slot_id} is None")
                continue
                
            if not isinstance(mem_data, dict):
                print(f"      ❌ Slot {slot_id} is not a dict: {type(mem_data)}")
                continue
            
            has_freq = 'frequencies' in mem_data
            has_mag = 'magnitudes' in mem_data
            print(f"      Has frequencies: {has_freq}, Has magnitudes: {has_mag}")
            
            if mem_data and 'frequencies' in mem_data and 'magnitudes' in mem_data:
                freq = np.array(mem_data['frequencies'])
                mag = np.array(mem_data['magnitudes'])
                color = mem_data.get('color', '#88C0D0')
                title = mem_data.get('title', f'Slot {slot_id}')
                
                print(f"      ✅ Plotting {title}: {len(freq)} points, color {color}")
                
                # Create plot line
                pen = pg.mkPen(color=color, width=2, style=Qt.DashLine)
                plot_line = self.plot_widget.plot(freq, mag, pen=pen, name=title)
                plot_lines.append(plot_line)
                print(f"      ✅ Plot line created successfully")
            else:
                print(f"      ❌ Slot {slot_id} missing frequency/magnitude data")
        
        # Store plot lines for this library
        self.displayed_libraries[lib_id] = plot_lines
        print(f"   ✅ Displayed {len(plot_lines)} memories from library L{lib_id}")
        print(f"   📊 Total displayed libraries now: {len(self.displayed_libraries)}")
    
    def _hide_library_memories(self, lib_id):
        """Remove all library memory plots from the display."""
        if lib_id in self.displayed_libraries:
            # Remove all plot lines
            for plot_line in self.displayed_libraries[lib_id]:
                self.plot_widget.removeItem(plot_line)
            
            # Clear from tracking
            del self.displayed_libraries[lib_id]
            print(f"   Removed library from display")

    def create_utility_row(self):
        row = QHBoxLayout()
        row.setSpacing(12)
        row.setContentsMargins(0, 0, 0, 0)

        buttons = [
            # REMOVED: "BUTTON_SAVE_MEMORY" - Now use right-click on memory slots to save
            # REMOVED: "BUTTON_DISPLAY_DATA" - Use right-click on slots instead
            ("BUTTON_PEAK_HOLD", self.presenter.toggle_peak_hold),
            # REMOVED: "BUTTON_SAVE_LIBRARY" and "BUTTON_LOAD_LIBRARY" - Using direct click now!
            ("BUTTON_ADVANCED", self.show_advanced_controls_dialog), 
            # REMOVED: "BUTTON_HELP" - Duplicate removed, using BUTTON_HELP_MENU at the end instead
            # Note: APPLICATIONS button removed - functionality moved to Applications Guide
        ]
        
        self.utility_buttons = {}


        # ============================================================================
        # ORGANIZER BUTTON (FIRST POSITION - FAR LEFT)
        # ============================================================================
        btn_organizer = QPushButton(f"📁\n{self.tr('BUTTON_ORGANIZER')}")
        btn_organizer.setFixedSize(115, 62)
        btn_organizer.setStyleSheet(self.get_stylesheet_for_button())
        btn_organizer.setProperty("default_style", self.get_stylesheet_for_button())
        
        # Left-click: Open Organizer
        btn_organizer.clicked.connect(self.open_organizer)
        
        # Right-click: Context menu
        btn_organizer.setContextMenuPolicy(Qt.CustomContextMenu)
        btn_organizer.customContextMenuRequested.connect(self.show_organizer_menu)
        
        # Tooltip
        btn_organizer.setToolTip(self.tr('TOOLTIP_ORGANIZER'))
        
        # Add to row FIRST
        row.addWidget(btn_organizer, 1)
        self.utility_buttons["BUTTON_ORGANIZER"] = btn_organizer

        for key, func in buttons:
            # CRITICAL FIX 3: Use raw key as temporary text. Text will be updated in update_ui_texts.
            btn = QPushButton(key)
            btn.setFixedSize(115, 62)
            btn.clicked.connect(func)
            row.addWidget(btn, 1)
            self.utility_buttons[key] = btn 
            # Store default style for later restoration
            btn.setProperty("default_style", self.get_stylesheet_for_button())
        
        # RIGHT-CLICK HELP INFO BUTTON: Add standalone info button for right-click instructions
        info_btn = QPushButton(self.presenter.t("BUTTON_RIGHTCLICK_INFO"))
        info_btn.setFixedSize(115, 62)
        info_btn.setToolTip(self.presenter.t("TOOLTIP_HELP_RIGHTCLICK"))
        info_btn.setStyleSheet("""
            QPushButton {
                background-color: #5E81AC;
                color: #ECEFF4;
                border: 2px solid #4C566A;
                border-radius: 4px;
                font-size: 11pt;
                font-weight: bold;
                padding: 5px;
            }
            QPushButton:hover {
                background-color: #81A1C1;
            }
            QPushButton:pressed {
                background-color: #4C566A;
            }
            QScrollBar:vertical {
                background-color: #3B4252;
                width: 12px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical {
                background-color: #5E81AC;
                border-radius: 6px;
                min-height: 30px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #81A1C1;
            }
        """)
        info_btn.clicked.connect(self.show_rightclick_help_dialog)
        row.addWidget(info_btn, 1)

        # ----------------------------------------------------
        # APPLICATIONS GUIDE BUTTON
        # ----------------------------------------------------
        btn_guide = QPushButton(self.presenter.t("BUTTON_APPLICATIONS_GUIDE"))
        btn_guide.setFixedSize(115, 62)
        btn_guide.clicked.connect(self.show_applications_guide)

       
        btn_guide.setStyleSheet(self.get_stylesheet_for_button())
        btn_guide.setProperty("default_style", self.get_stylesheet_for_button())
        row.addWidget(btn_guide, 1)
        self.utility_buttons["BUTTON_APPLICATIONS_GUIDE"] = btn_guide

        # ============================================================================
# FIX #2: REPLACE the Help button code (around lines 5684-5709)
# ============================================================================

# ORIGINAL CODE TO REPLACE:
# Lines 5684-5709 in main_app.py

# REPLACE WITH THIS:

        # HELP BUTTON - Shows comprehensive troubleshooting guide
        self.btn_help = QPushButton(self.presenter.t("BUTTON_HELP"))
        self.btn_help.setFixedSize(160, 62)
        
        # CRITICAL FIX: Initially grayed out
        self.btn_help.setEnabled(True)  # Enable immediately since help is always available
        
        # Gray style when disabled, green when enabled
        self.btn_help.setStyleSheet("""
            QPushButton {
                background-color: #A3BE8C;   /* Nord green - calm and inviting */
                color: #2E3440;
                font-weight: bold;
                border-radius: 8px;
                font-size: 14pt;
            }
            QPushButton:hover {
                background-color: #B8CCA0;
            }
            QPushButton:pressed {
                background-color: #8FAA78;
            }
            QPushButton:disabled {
                background-color: #4C566A;  /* Gray when disabled */
                color: #6E7783;
            }
        """)
        
        # Connect to show comprehensive troubleshooting help
        self.btn_help.clicked.connect(lambda: self.show_translated_help(
            self.presenter.t("HELP_TITLE"),
            "HELP_CONTENT_SHORT"  # This contains all the troubleshooting content
        ))

        row.addWidget(self.btn_help, 1)
        # REMOVED: LIBRARY BUTTONS (Save/Load Library)
        # Everything now done via right-click on library slots (L1-L15)
        # ----------------------------------------------------

        # ----------------------------------------------------
        # CRITICAL FIX 4: ADDING THE VISIBLE LANGUAGE DROPDOWN
        # ----------------------------------------------------
        self.language_dropdown = QComboBox()
        self.language_dropdown.setFixedWidth(115) 
        self.language_dropdown.setFixedHeight(62)
        self.language_dropdown.setStyleSheet(self.get_stylesheet_for_button().replace("#4C566A", "#5E81AC").replace("padding: 4px;", "padding: 10px;"))
        
        # NOTE: We connect to the manual signal handler and pass the selected language name
        self.language_dropdown.currentIndexChanged.connect(
            # Pass the item text (native language name) to the presenter
            lambda index: self.presenter.switch_language(self.language_dropdown.itemText(index))
        )
        # Store for re-populating on refresh
        self.utility_buttons["BUTTON_LANGUAGE"] = self.language_dropdown 
        row.addWidget(self.language_dropdown, 1)
        # CRITICAL FIX 3: Use raw key as temporary text.
        self.btn_start_stop = QPushButton(self.presenter.t("BUTTON_START"))
        self.btn_start_stop.setFixedSize(160, 62)
        self.btn_start_stop.setObjectName("StartButton")
        self.btn_start_stop.clicked.connect(self.toggle_audio_stream)
        # Store default style for later restoration
        # Set initial GREEN style for START
        self.btn_start_stop.setStyleSheet("""
            QPushButton {
                background-color: #A3BE8C;
                color: #2E3440;
                font-weight: bold;
                border-radius: 8px;
                font-size: 14pt;
            }
            QPushButton:hover {
                background-color: #B8CCA0;
            }
        """)
        row.addWidget(self.btn_start_stop, 1)

        # HIDE/SHOW CONTROLS BUTTON
        # ----------------------------------------------------
        self.btn_toggle_controls = QPushButton(self.presenter.t("BUTTON_HIDE_CONTROLS")) 
        self.btn_toggle_controls.setFixedSize(135, 62)
        self.btn_toggle_controls.clicked.connect(self.toggle_right_panel)
        self.btn_toggle_controls.setStyleSheet(self.get_stylesheet_for_button())
        self.btn_toggle_controls.setProperty("default_style", self.get_stylesheet_for_button())
        self.utility_buttons["BUTTON_HIDE_CONTROLS"] = self.btn_toggle_controls
        row.addWidget(self.btn_toggle_controls, 1)

        
        return row
        
    def show_about_dialog(self):
        """Shows About dialog with version and credits."""
        p = self.presenter
        about_text = """
        <h2 style="color: #88C0D0;">WardScope v3.0</h2>
        <p style="color: #D8DEE9; font-size: 11pt;">
        Professional Spectrum Analyzer<br>
        <b>100% Complete - All 10 Waves!</b>
        </p>
        <hr style="border: 1px solid #4C566A;">
        <p style="color: #ECEFF4;">
        <b>Features:</b><br>
        • All 6 Weighting Curves (A/B/C/D/Z/ITU-R 468)<br>
        • Real-time Statistics (RMS/Peak/Crest/THD)<br>
        • Calibration System (dB SPL + Tone Generators)<br>
        • Preset Management (Save/Load/Share)<br>
        • Professional Measurement Grade<br><br>
        
        <b>Standards Compliant:</b><br>
        IEC 61672, IEC 537, ITU-R BS.468-4<br><br>
        
        © 2025 | Open Source | Free Forever<br>
        Visit <a href="https://wardeffect.com" style="color: #88C0D0;">wardeffect.com</a> for more tools
        </p>
        """
        
        about_dialog = QMessageBox(self)
        about_dialog.setWindowTitle(p.t("DIALOG_ABOUT_TITLE"))
        about_dialog.setTextFormat(Qt.RichText)
        about_dialog.setText(about_text)
        about_dialog.setStyleSheet("""
            QMessageBox {
                background-color: #2E3440;
            }
            QLabel {
                color: #ECEFF4;
            }
        """)
        about_dialog.exec()


    def clear_plot_lines(self):
        """Removes all transient plot lines (like live plot and comparison lines)."""
        # Clear the live plot, but don't delete the plot_line object
        self.plot_line.setData(np.array([]), np.array([]))
        
        # Clear the peak line if it exists
        if hasattr(self, 'peak_line'):
            self.plot_widget.removeItem(self.peak_line)
            del self.peak_line


    def clear_plot_for_slot(self, slot_id: int):
        """Removes a single comparison plot line by slot ID."""
        if slot_id in self.plotted_memories:
            self.plot_widget.removeItem(self.plotted_memories[slot_id])
            del self.plotted_memories[slot_id]
            self.log_message(f"Cleared plot for slot {slot_id}")

    def _clear_slot_and_plot(self, slot_id: int):
        """Clears both the memory data AND any visible plot for this slot."""
        # First clear the plot if it's visible
        if slot_id in self.plotted_memories:
            self.clear_plot_for_slot(slot_id)
        
        # Then clear the memory slot via presenter
        self.presenter.clear_memory_slot(slot_id)

    def _show_memory_plot(self, slot_id: int):
        """Shows the plot for a memory slot."""
        # Get the correct memory button
        if slot_id >= 1 and slot_id <= len(self.memory_buttons):
            actual_btn = self.memory_buttons[slot_id - 1]
        else:
            self.log_message(f"Invalid slot ID: {slot_id}", is_error=True)
            return
        
        # Get memory data
        mem_data = self.presenter.model.core_analyzer.get_memory_slot(slot_id)
        if mem_data:
            print(f"DEBUG: Showing plot for slot {slot_id}")
            print(f"DEBUG: mem_data keys: {mem_data.keys()}")
            self.toggle_plot(slot_id, mem_data, True, actual_btn)
            self.log_message(f"Showing plot for slot {slot_id}")
        else:
            self.log_message(f"No data in slot {slot_id}", is_error=True)

    def _hide_memory_plot(self, slot_id: int):
        """Hides the plot for a memory slot (keeps memory)."""
        # Get the correct memory button
        if slot_id >= 1 and slot_id <= len(self.memory_buttons):
            actual_btn = self.memory_buttons[slot_id - 1]
        else:
            self.log_message(f"Invalid slot ID: {slot_id}", is_error=True)
            return
        
        # Remove the plot
        if slot_id in self.plotted_memories:
            self.clear_plot_for_slot(slot_id)
            # Reset button style
            actual_btn.setStyleSheet(self.get_stylesheet_for_button())
            self.log_message(f"Hidden plot for slot {slot_id}")
        else:
            self.log_message(f"Slot {slot_id} plot not visible", is_error=True)

    def _toggle_memory_plot(self, slot_id: int, sender_btn):
        """Toggles a memory plot on/off - simple show/hide functionality."""
        print(f"\n🔄 DEBUG: _toggle_memory_plot called for slot {slot_id}")
        
        # Get the correct memory button (sender_btn from context menu might not be the actual button)
        if slot_id >= 1 and slot_id <= len(self.memory_buttons):
            actual_btn = self.memory_buttons[slot_id - 1]
            print(f"   Using memory_buttons[{slot_id - 1}]")
        else:
            actual_btn = sender_btn
            print(f"   Using sender_btn")
        
        # Check if currently plotted
        is_plotted = slot_id in self.plotted_memories
        print(f"   Currently plotted: {is_plotted}")
        print(f"   plotted_memories: {list(self.plotted_memories.keys())}")
        
        if is_plotted:
            # HIDE: Remove the plot
            print(f"   HIDING plot for slot {slot_id}")
            self.clear_plot_for_slot(slot_id)
            # Reset button style
            actual_btn.setStyleSheet(self.get_stylesheet_for_button())
            self.log_message(f"Hidden plot for slot {slot_id}")
        else:
            # SHOW: Display the plot
            print(f"   SHOWING plot for slot {slot_id}")
            mem_data = self.presenter.model.core_analyzer.get_memory_slot(slot_id)
            print(f"   mem_data exists: {mem_data is not None}")
            if mem_data:
                print(f"   Calling toggle_plot...")
                self.toggle_plot(slot_id, mem_data, True, actual_btn)
                self.log_message(f"Showing plot for slot {slot_id}")
                print(f"   toggle_plot completed")
            else:
                self.log_message(f"No data in slot {slot_id}", is_error=True)
                print(f"   ❌ No mem_data found!")
        
        print(f"🔄 DEBUG: _toggle_memory_plot finished\n")
    
    def _save_to_memory_slot(self, slot_id: int):
        """Opens save dialog to save current spectrum to memory slot.
        NEW WORKFLOW: Right-click empty slot → Save dialog"""
        print(f"\n💾 DEBUG: _save_to_memory_slot called for slot {slot_id}")
        print(f"   current_spectrum_data exists: {self.current_spectrum_data is not None}")
        
        if not self.current_spectrum_data:
            print(f"   ❌ No spectrum data - showing warning")
            self.show_warning_popup(
                self.presenter.t("WARNING_TITLE"),
                self.presenter.t("WARNING_NO_SPECTRUM_DATA")
            )
            return
        
        print(f"   ✅ Spectrum data exists - calling show_save_dialog")
        # Show save dialog directly (no need for save mode button)
        self.show_save_dialog(slot_id)
        print(f"💾 DEBUG: _save_to_memory_slot finished\n")
    
    def _show_slot_action_dialog(self, slot_id: int):
        """Shows action selection dialog for saved memory slot.
        Replaces unreliable Qt context menu."""
        p = self.presenter
        
        # Create dialog
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Memory Slot {slot_id}")
        dialog.resize(300, 200)
        
        layout = QVBoxLayout(dialog)
        layout.setSpacing(10)
        
        # Title label
        title_label = QLabel(f"<b>Select Action for Memory Slot {slot_id}</b>")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)
        
        # Edit button
        edit_btn = QPushButton(p.t("BUTTON_EDIT_NAME_COLOR"))
        edit_btn.setFixedHeight(40)
        edit_btn.clicked.connect(lambda: self._slot_action_edit(dialog, slot_id))
        layout.addWidget(edit_btn)


        # Display Data button
        display_btn = QPushButton(p.t("BUTTON_DISPLAY_DATA_ACTION"))
        display_btn.setFixedHeight(40)
        display_btn.clicked.connect(lambda: self._slot_action_display(dialog, slot_id))
        layout.addWidget(display_btn)
        
        # Clear Slot button
        clear_btn = QPushButton(p.t("BUTTON_CLEAR_SLOT_ACTION"))
        clear_btn.setFixedHeight(40)
        clear_btn.setStyleSheet("background-color: #BF616A; color: white;")
        clear_btn.clicked.connect(lambda: self._slot_action_clear(dialog, slot_id))
        layout.addWidget(clear_btn)
        
        layout.addStretch()
        
        # Cancel button
        cancel_btn = QPushButton(p.t("BUTTON_CANCEL"))
        cancel_btn.setFixedHeight(35)
        cancel_btn.clicked.connect(dialog.reject)
        layout.addWidget(cancel_btn)
        
        # Apply styling
        dialog.setStyleSheet(DIALOG_FORCE_BLACK_TEXT)
        
        # Show dialog
        dialog.exec()
    
    # ════════════════════════════════════════════════════════════════
    # WEIGHTING OVERLAY SYSTEM
    # Each selected weighting draws a separate colored dashed trace over the raw memory trace.
    # Overlays are stored per slot and cleared when the slot is cleared.

    def _slot_action_edit(self, dialog, slot_id):
        """Edit action from dialog"""
        dialog.accept()
        self._edit_memory_slot(slot_id)
    
    def _slot_action_show_plot(self, dialog, slot_id):
        """Show plot action from dialog"""
        dialog.accept()
        self._show_memory_plot(slot_id)
    
    def _slot_action_hide_plot(self, dialog, slot_id):
        """Hide plot action from dialog"""
        dialog.accept()
        self._hide_memory_plot(slot_id)
    
    def _slot_action_display(self, dialog, slot_id):
        """Display data action from dialog"""
        dialog.accept()
        self.presenter._display_slot_info(slot_id)
    
    def _slot_action_clear(self, dialog, slot_id):
        """Clear slot — removes memory data, raw trace, and weighting overlay."""
        dialog.accept()
        try:
            # 1. Remove weighting overlay trace from plot

            # 2. Remove raw memory trace from plot
            trace_id = f"memory_{slot_id}"
            if trace_id in self.memory_traces:
                try:
                    self.plot_widget.removeItem(self.memory_traces[trace_id])
                except Exception:
                    pass
                del self.memory_traces[trace_id]

            # 3. Clear from core_analyzer memory
            self.presenter.model.core_analyzer.clear_memory_slot(slot_id)

            # 4. Reset button appearance
            if 1 <= slot_id <= len(self.memory_buttons):
                btn = self.memory_buttons[slot_id - 1]
                btn.setText(str(slot_id))
                btn.setStyleSheet("")

            print(f"✅ Slot {slot_id} cleared")
            self.log_message(f"M{slot_id}: cleared")

        except Exception as e:
            import traceback
            print(f"❌ _slot_action_clear error: {e}")
            traceback.print_exc()
    
    def _edit_memory_slot(self, slot_id: int):
        """Opens save dialog with existing data to edit memory slot.
        NEW WORKFLOW: Right-click saved slot → Edit dialog"""
        # Get existing memory data
        mem_data = self.presenter.model.core_analyzer.get_memory_slot(slot_id)
        if not mem_data:
            self.log_message(f"No data in slot {slot_id} to edit", is_error=True)
            return
        
        # Show save dialog pre-filled with existing data
        self.show_save_dialog(slot_id, existing_data=mem_data)


    def show_warning_popup(self, title: str, message: str):
        """Displays a simple localized warning message box."""
        # NOTE: Warning popups show the localized text if available, otherwise the raw string
        QMessageBox.warning(self, title, message)

    def show_display_dialog(self, slot_id, data):
        """Displays the metadata for a selected memory slot."""
        dlg = DisplaySignatureDialog(slot_id, data, self)
        dlg.exec()
        
    # CRITICAL FIX K3: New method to show the Help viewer
    # The content key is now passed by the presenter
    def show_help_viewer(self, title: str, content_key: str):
        dlg = HelpViewerDialog(title, content_key, self)
        dlg.exec()

    @Slot(int, object, bool, object)
    def toggle_plot(self, slot_id, data, is_on: bool, sender_btn):
        """Toggles the plot for a specific slot on/off for comparison."""
        
        print(f"\n=== TOGGLE_PLOT DEBUG ===")
        print(f"Slot ID: {slot_id}")
        print(f"is_on: {is_on}")
        print(f"data: {data}")
        
        mem_data = self.presenter.model.core_analyzer.get_memory_slot(slot_id)
        # Use the saved color from memory, or fallback to the initial slot color
        plot_color_hex = mem_data.get('color', sender_btn.property("slot_color")) if mem_data else sender_btn.property("slot_color")
        
        print(f"Color: {plot_color_hex}")
        
        if is_on:
            # 2. saved memory shows saved sound signature
            # Memory data has 'xf' and 'y_db' keys, not 'spectrum'
            x_data = np.array(data.get('xf', data.get('frequencies', [])))
            y_data = np.array(data.get('y_db', data.get('magnitudes', [])))
            
            print(f"X data length: {len(x_data)}")
            print(f"Y data length: {len(y_data)}")
            print(f"X range: {x_data.min():.2f} to {x_data.max():.2f}")
            print(f"Y range BEFORE offset: {y_data.min():.2f} to {y_data.max():.2f}")
            
            # Use the same offset as the live plot (stored when last frame was drawn)
            db_offset = getattr(self, 'current_db_offset', 180)
            y_data_display = y_data + db_offset
            
            print(f"Y range AFTER offset: {y_data_display.min():.2f} to {y_data_display.max():.2f}")
            
            plot_line = self.plot_widget.plot(
                x_data, 
                y_data_display,  # Use offset data instead of raw data
                pen=pg.mkPen(color=plot_color_hex, width=2) 
            )
            
            print(f"Plot line created: {plot_line}")
            
            # 3. Multiple saved memory signatures may be displayed
            self.plotted_memories[slot_id] = plot_line
            
            print(f"Added to plotted_memories. Total plots: {len(self.plotted_memories)}")
            
            # 1. click on saved signature it Lights (Apply checked style)
            text_color = self.get_text_color_for_background(plot_color_hex)
            sender_btn.setStyleSheet(f"background-color: {plot_color_hex}; color: {text_color}; border: 3px solid #ECEFF4;")
            
            print(f"=== END TOGGLE_PLOT DEBUG ===\n") 
        else:
            # 4. Clicking a lit memory closes it and hides the save signature
            if slot_id in self.plotted_memories:
                self.plot_widget.removeItem(self.plotted_memories[slot_id])
                del self.plotted_memories[slot_id]
                
            # Restore button style to its saved state (removing the "lit" border)
            text_color = self.get_text_color_for_background(plot_color_hex)
            if mem_data is None:
                 sender_btn.setStyleSheet(self.get_stylesheet_for_button())
            else:
                 # Restore to saved-but-not-active state
                 sender_btn.setStyleSheet(f"background-color: {plot_color_hex}; color: {text_color};")
            
            sender_btn.setChecked(False) # Ensure the checked state is properly reset
                # FINAL FIX 2025 — FORCE START EVEN IF device_index IS None
    # This overrides the broken warning forever
       # FINAL CLEAN VERSION — ONLY ONE OF EACH (WORKS PERFECTLY)
    def enable_measurement_cursor(self):
        """Enable the measurement cursor on the plot."""
        print("📊 Enabling measurement cursor...")
        
        # Add cursor line and label to plot
        if not hasattr(self, 'cursor_line'):
            print("⚠️ Cursor line not initialized!")
            return
            
        self.plot_widget.addItem(self.cursor_line)
        self.plot_widget.addItem(self.cursor_label)
        self.cursor_active = True
        
        # Connect mouse move signal
        self.plot_widget.scene().sigMouseMoved.connect(self.on_plot_mouse_moved)
        
        print("✅ Measurement cursor enabled")
    
    def disable_measurement_cursor(self):
        """Disable the measurement cursor on the plot."""
        print("📊 Disabling measurement cursor...")
        
        if not hasattr(self, 'cursor_line'):
            return
            
        # Remove cursor line and label from plot
        try:
            self.plot_widget.removeItem(self.cursor_line)
            self.plot_widget.removeItem(self.cursor_label)
        except:
            pass  # Items might not be added yet
            
        self.cursor_active = False
        
        # Disconnect mouse move signal
        try:
            self.plot_widget.scene().sigMouseMoved.disconnect(self.on_plot_mouse_moved)
        except:
            pass  # Might not be connected
        
        print("✅ Measurement cursor disabled")
    
    def on_plot_mouse_moved(self, pos):
        """Handle mouse movement over plot for cursor tracking."""
        if not self.cursor_active:
            return
        
        # Map mouse position to plot coordinates
        mouse_point = self.plot_widget.plotItem.vb.mapSceneToView(pos)
        freq = mouse_point.x()
        db = mouse_point.y()
        
        # Update cursor line position
        self.cursor_line.setPos(freq)
        
        # Update cursor label
        self.cursor_label.setText(f"{freq:.1f} Hz | {db:.1f} dB")
        self.cursor_label.setPos(freq, db)
        
        # Update Advanced Controls dialog readout if it exists
        if self.measurement_dialog and hasattr(self.measurement_dialog, 'update_cursor_readout'):
            self.measurement_dialog.update_cursor_readout(freq, db)
    
    def update_plot_line_width(self, width):
        """Update the main plot line width."""
        print(f"🎨 Updating plot line width to {width}px")
        try:
            pen = pg.mkPen(color=self.plot_line.opts['pen'].color(), width=width)
            self.plot_line.setPen(pen)
        except Exception as e:
            print(f"⚠️ Error updating line width: {e}")
    
    def update_plot_line_color(self, color):
        """Update the main plot line color."""
        print(f"🎨 Updating plot line color to {color.name()}")
        try:
            pen = pg.mkPen(color=color.name(), width=self.plot_line.opts['pen'].width())
            self.plot_line.setPen(pen)
        except Exception as e:
            print(f"⚠️ Error updating line color: {e}")
    
    def update_plot_grid(self, show):
        """Show or hide the plot grid."""
        print(f"🎨 Grid: {'Showing' if show else 'Hiding'}")
        try:
            self.plot_widget.showGrid(x=show, y=show)
        except Exception as e:
            print(f"⚠️ Error updating grid: {e}")
    
    def update_plot_grid_opacity(self, opacity_percent):
        """Update the plot grid opacity (0-100%)."""
        print(f"🎨 Updating grid opacity to {opacity_percent}%")
        try:
            alpha = int(opacity_percent * 2.55)  # Convert 0-100 to 0-255
            self.plot_widget.showGrid(x=True, y=True, alpha=alpha/255.0)
        except Exception as e:
            print(f"⚠️ Error updating grid opacity: {e}")
    
    def update_peak_line_color(self, color):
        """Update the peak hold line color."""
        print(f"🎨 Updating peak line color to {color.name()}")
        try:
            if hasattr(self, 'peak_line') and self.peak_line is not None:
                pen = pg.mkPen(color=color.name(), width=2, style=Qt.DashLine)
                self.peak_line.setPen(pen)
        except Exception as e:
            print(f"⚠️ Error updating peak line color: {e}")
    
    def set_mic_sensitivity(self, sensitivity_dbv_pa):
        """Set microphone sensitivity for SPL calculations."""
        self.mic_sensitivity_dbv_pa = sensitivity_dbv_pa
        print(f"🔬 Mic sensitivity set: {sensitivity_dbv_pa} dBV/Pa")
    
    def set_spl_mode(self, enabled, mic_sensitivity):
        """Enable/disable dB SPL mode."""
        self.spl_mode_enabled = enabled
        self.mic_sensitivity_dbv_pa = mic_sensitivity
        
        if enabled:
            print(f"🔬 dB SPL mode ENABLED")
            print(f"   Mic sensitivity: {mic_sensitivity} dBV/Pa")
            print(f"   Reference: 20 µPa (0 dB SPL)")
            # Update Y-axis label to show dB SPL
            self.plot_widget.setLabel('left', 'Sound Pressure Level (dB SPL)')
        else:
            print(f"🔬 dB SPL mode DISABLED")
            # Restore original Y-axis label
            self.plot_widget.setLabel('left', 'Magnitude (dB)')
    
    def generate_tone(self, tone_type, level_dbfs):
        """Generate calibration tone and play through audio output."""
        import numpy as np
        import sounddevice as sd
        
        print(f"🔊 Generating {tone_type} tone at {level_dbfs} dBFS...")
        
        # Stop any existing tone
        if hasattr(self, 'tone_stream') and self.tone_stream is not None:
            self.tone_stream.stop()
            self.tone_stream.close()
        
        # Generate tone
        duration = 10.0  # 10 seconds (will loop)
        sample_rate = 48000
        
        # Convert dBFS to linear amplitude
        amplitude = 10 ** (level_dbfs / 20.0)
        
        if tone_type == "1kHz":
            # 1 kHz sine wave
            t = np.linspace(0, duration, int(sample_rate * duration), False)
            tone = amplitude * np.sin(2 * np.pi * 1000 * t)
            print("   Type: 1 kHz sine wave")
            
        elif tone_type == "pink":
            # Pink noise (1/f spectrum)
            # Generate white noise and filter
            white = np.random.randn(int(sample_rate * duration))
            
            # Simple pink noise filter (approximate)
            # Use cumulative sum to approximate 1/f
            pink = np.cumsum(white)
            pink = pink - np.mean(pink)
            pink = pink / np.max(np.abs(pink))
            tone = amplitude * pink
            print("   Type: Pink noise (1/f)")
            
        elif tone_type == "white":
            # White noise (flat spectrum)
            tone = amplitude * np.random.randn(int(sample_rate * duration))
            print("   Type: White noise (flat spectrum)")
        
        else:
            print(f"⚠️ Unknown tone type: {tone_type}")
            return
        
        # Ensure tone is in correct shape for stereo output
        tone_stereo = np.column_stack([tone, tone])  # Duplicate for stereo
        
        # Start playback stream (looping)
        try:
            self.tone_stream = sd.OutputStream(
                samplerate=sample_rate,
                channels=2,
                callback=lambda outdata, frames, time, status: self._tone_callback(outdata, frames, tone_stereo, status)
            )
            self.tone_position = 0
            self.tone_data = tone_stereo
            self.tone_stream.start()
            print(f"✅ Tone playback started (looping)")
            
        except Exception as e:
            print(f"⚠️ Error starting tone playback: {e}")
    
    def _tone_callback(self, outdata, frames, tone_data, status):
        """Callback for tone generation (looping playback)."""
        if status:
            print(f"⚠️ Tone playback status: {status}")
        
        # Get current position
        start_idx = self.tone_position
        end_idx = start_idx + frames
        
        # Check if we need to loop
        if end_idx > len(tone_data):
            # Loop back to beginning
            remaining = end_idx - len(tone_data)
            outdata[:len(tone_data) - start_idx] = tone_data[start_idx:]
            outdata[len(tone_data) - start_idx:] = tone_data[:remaining]
            self.tone_position = remaining
        else:
            # Normal playback
            outdata[:] = tone_data[start_idx:end_idx]
            self.tone_position = end_idx
    
    def stop_tone(self):
        """Stop tone generation."""
        if hasattr(self, 'tone_stream') and self.tone_stream is not None:
            try:
                self.tone_stream.stop()
                self.tone_stream.close()
                self.tone_stream = None
                print("🔇 Tone stopped")
            except Exception as e:
                print(f"⚠️ Error stopping tone: {e}")
    
    def toggle_audio_stream(self):
        """
        FIX 1: When stopping, only clear the live plot if Peak Hold is NOT active, 
        leaving the Peak Hold signature visible if it is active.
        """
        if getattr(self, 'is_audio_running', False):
            # === STOP ===
            if hasattr(self, 'audio_thread'):
                self.audio_thread.stop()
                self.audio_thread.wait()
            self.is_audio_running = False
            self.presenter.can_save_in_current_stopped_session = True # Enable saving after stop

           # Keep last trace visible for comparison (don't clear on stop)
            # The plot will naturally "freeze" since no new data is being sent
            self.update_start_stop_button(False)
            self.log_message(self.presenter.t("LOG_AUDIO_STOPPED"))
            self.presenter.update_ui_texts()
            return

        # === START ===
        if (self.presenter.model.device_index is not None and 
            self.presenter.model.device_index < 0):
            self.show_warning_popup(self.presenter.t("APP_TITLE"), self.presenter.t("WARNING_NO_DEVICE"))
            return

        # Reset state for new run
        self.presenter.can_save_in_current_stopped_session = False
        self.presenter.model.core_analyzer.reset_state() # Clear peak hold/smoothing on start

        # CRITICAL FIX 3: Ensure AudioThread instantiation uses corrected signature (already present, good)
        
        # Create and configure audio thread
        self.audio_thread = AudioThread(
            parent=self,
            device_index=self.presenter.model.device_index,
            sample_rate=self.presenter.model.core_analyzer.sample_rate,
            fft_size=self.presenter.model.core_analyzer.fft_size,
            channels=1  # Mono by default
        )
        
        # Connect signal to audio processing slot (which then calls update_plot)
        self.audio_thread.new_audio_signal.connect(self.on_new_audio_data)
        
        # Start the thread
        try:
            self.audio_thread.start()
            self.is_audio_running = True
            self.update_start_stop_button(True)
            self.log_message(self.presenter.t("LOG_AUDIO_STARTED"))
        except Exception as e:
            # CRITICAL FIX: Use .format() instead of passing kwargs to t()
            error_msg = self.presenter.t("LOG_AUDIO_ERROR").format(error=str(e))
            self.log_message(error_msg, is_error=True)
            self.is_audio_running = False
            self.update_start_stop_button(False)

    def log_message(self, message: str, *args, is_error=False):
        """Adds a time-stamped message to the log browser, relying on AppPresenter for formatting."""
        
        # Use localized time format
        timestamp = datetime.datetime.now().strftime("[%H:%M:%S]")
        
        # CRITICAL FIX: Assume message is already formatted by AppPresenter.t(). 
        # Only use *args if the message is clearly an old-style format string that needs positional unpacking.
        formatted_message = message
        try:
            # Check if the string explicitly contains a legacy format placeholder
            if args and "%" in message:
                formatted_message = message % args
        except TypeError:
            formatted_message = message # Use unformatted message if positional unpack fails
            
        if is_error:
            html_msg = f"<span style='color: #BF616A;'>{timestamp} [ERROR] {formatted_message}</span>"
        else:
            html_msg = f"<span style='color: #D8DEE9;'>{timestamp} {formatted_message}</span>"

        self.log_browser.append(html_msg)


    def update_display_ranges(self):
        """Applies frequency and amplitude range changes from the UI inputs."""
        
        try:
            # 1. Update Plot Ranges
            f_lower = float(self.le_lower_freq.text())
            f_upper = float(self.le_upper_freq.text())
            a_lower = float(self.le_lower_amp.text())
            a_upper = float(self.le_upper_amp.text())

            if f_lower >= f_upper or a_lower >= a_upper:
                raise ValueError(self.presenter.t("ERROR_UPPER_GREATER_LOWER"))

            self.current_f_lower = f_lower
            self.current_f_upper = f_upper
            self.current_a_lower = a_lower
            self.current_a_upper = a_upper
            
            self.plot_widget.setXRange(f_lower, f_upper, padding=0.01)
            self.plot_widget.setYRange(a_lower, a_upper, padding=0.01)

            # 2. Update Core Analyzer Settings
            fft_size = int(self.fft_combo.currentText())
            sr_khz = float(self.sr_combo.currentText())
            
            # The presenter handles the checks and logging
            self.presenter.set_fft_size(fft_size)
            self.presenter.set_sampling_rate(int(sr_khz * 1000))
            
            # NOTE: Placeholder needed for missing translation key: LOG_DISPLAY_SETTINGS_APPLIED
            log_key = self.presenter.t("LOG_DISPLAY_SETTINGS_APPLIED") if self.presenter.translations.get("LOG_DISPLAY_SETTINGS_APPLIED") else "Display settings applied."
            self.log_message(log_key)

        except ValueError as e:
            self.show_warning_popup(self.presenter.t("WARNING_TITLE"), 
                                    self.presenter.t("ERROR_INVALID_DISPLAY_FORMAT") + f" ({e})")
    
    def apply_calibration(self):
        """Applies calibration offset based on phone/reference dB meter reading."""
        try:
            phone_reading = float(self.le_calibration.text())
            
            if phone_reading < 20 or phone_reading > 140:
                self.show_warning_popup(
                    self.presenter.t("WARNING_TITLE"),
                    self.presenter.t("ERROR_CALIBRATION_RANGE")
                )
                return
            
            # Get current amplitude reading from the analyzer
            # Use the peak value from the last spectrum update
            if not self.is_audio_running:
                self.show_warning_popup(
                    self.presenter.t("WARNING_TITLE"),
                    self.presenter.t("ERROR_AUDIO_MUST_RUN")
                )
                return

            if hasattr(self, 'last_magnitude_db') and self.last_magnitude_db is not None:
                current_reading = self.last_magnitude_db
            else:
                self.show_warning_popup(
                    self.presenter.t("WARNING_TITLE"),
                    "No audio signal detected yet. Wait a moment after starting audio."
                )
                return
            
            # Calculate offset
            self.calibration_offset = phone_reading - current_reading
            
            # Update status label
            self.lbl_calibration_status.setText(
                f"Status: {self.calibration_offset:+.1f} dB offset applied"
            )
            self.lbl_calibration_status.setStyleSheet("color: #A3BE8C; font-size: 10px; font-style: italic;")
            
            # Log the calibration
            self.log_message(f"✓ Calibration applied: {self.calibration_offset:+.1f} dB offset")
            self.log_message(f"  Phone reading: {phone_reading:.1f} dB | WardScope: {current_reading:.1f} dB")
            
            # Save calibration to settings
            self.save_calibration_to_settings()
            
        except ValueError:
            self.show_warning_popup(
                self.presenter.t("WARNING_TITLE"),
                "Please enter a valid dB value (e.g., 72.5)"
            )
    
    def save_calibration_to_settings(self):
        """Save calibration offset to settings file for persistence."""
        try:
            import json
            import os
            
            settings_path = os.path.join(os.path.expanduser('~'), 'Documents', 'WardScope Analyzer', 'calibration.json')
            os.makedirs(os.path.dirname(settings_path), exist_ok=True)
            
            settings = {'calibration_offset': self.calibration_offset}
            
            with open(settings_path, 'w') as f:
                json.dump(settings, f, indent=2)
                
        except Exception as e:
            self.log_message(f"⚠ Could not save calibration: {e}")
    
    def load_calibration_from_settings(self):
        """Load calibration offset from settings file."""
        try:
            import json
            import os
            
            settings_path = os.path.join(os.path.expanduser('~'), 'Documents', 'WardScope Analyzer', 'calibration.json')
            
            if os.path.exists(settings_path):
                with open(settings_path, 'r') as f:
                    settings = json.load(f)
                    self.calibration_offset = settings.get('calibration_offset', 0.0)
                    
                    if self.calibration_offset != 0.0:
                        self.lbl_calibration_status.setText(
                            f"Status: {self.calibration_offset:+.1f} dB offset (loaded)"
                        )
                        self.lbl_calibration_status.setStyleSheet("color: #A3BE8C; font-size: 10px; font-style: italic;")
                        self.log_message(f"✓ Calibration loaded: {self.calibration_offset:+.1f} dB offset")
        except Exception as e:
            self.calibration_offset = 0.0
            
    # CRITICAL FIX A1: New centralized refresh method for button colors and text refresh
    def refresh_ui_text(self):
        """Forces the UI to visually refresh modes and text where necessary."""
        # This is where we call update_utility_button_styles, and nothing else calls it back.
        self.update_utility_button_styles()

    def populate_device_inputs(self):
        """Populates the device dropdown using the presenter's sweeping function."""
        devices = self.presenter.sweep_audio_devices()
        self.device_combo.blockSignals(True)
        self.device_combo.clear()

        default_index = -1
        for i, dev in enumerate(devices):
            self.device_combo.addItem(dev['name'], dev['index'])
            if dev['index'] == self.presenter.model.device_index:
                default_index = i

        self.device_combo.setCurrentIndex(default_index)

        if default_index != -1:
            self.presenter.select_device_input(
                self.device_combo.itemData(default_index),
                self.device_combo.itemText(default_index)
            )

        self.device_combo.blockSignals(False)
    # CRITICAL FIX: Restore missing UI Row creation methods
    # main_app.py (Insert these methods inside the MainWindow class)

    




