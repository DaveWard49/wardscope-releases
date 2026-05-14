# app_presenter.py — COMPLETE, FINAL SYNCHRONIZED VERSION (REPAIRED)

import os
import json
import numpy as np
from weighting_module import apply_weighting, WEIGHTING_LABELS
import pyaudio
import datetime
import traceback
import re
from PySide6.QtWidgets import (
    QMessageBox, QFileDialog, QInputDialog, QDialog, QVBoxLayout,
    QScrollArea, QLabel, QPushButton
)
from PySide6.QtCore import Qt, QTimer, Signal, QObject, Slot
from core_analyzer import CoreAnalyzer 
from audio_thread import AudioThread 
from wmb_handler import WMBHandler
from wsp_handler import WSPHandler

# Base path for locales
LOCALE_DIR = 'locales'

# === MODEL (DATA AND LOGIC CONFIG) ===
class AppModel(QObject):
    """
    The Core Data/State Model for the application.
    Holds the instance of the calculation engine (CoreAnalyzer).
    """
    def __init__(self):
        super().__init__()
        self.core_analyzer = CoreAnalyzer() 
        
        self.device_index = None
        self.device_name = None
        
        # CRITICAL FIX 5: Added active library ID tracking
        self.active_library_id = None 
        
    @property
    def fft_size(self):
        return self.core_analyzer.fft_size
    @property
    def sample_rate(self):
        return self.core_analyzer.sample_rate
    @property
    def memory_data(self):
        return self.core_analyzer.memory_data
    @property
    def spectral_smoothing_factor(self):
        return self.core_analyzer.spectral_smoothing_factor


# === PRESENTER (BUSINESS LOGIC) ===
class AppPresenter(QObject):
    new_plot_data = Signal(object, object, object)
    show_save_dialog_signal = Signal(int, str)
    show_library_save_dialog_signal = Signal(int, str)
    exit_save_mode_signal = Signal()
    exit_library_save_mode_signal = Signal()
    show_library_display_dialog_signal = Signal(dict) 

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.model = AppModel()
        self.translations = {}
        self.current_language = 'en'
        
        # Initialize WSP handler for mobile compatibility
        self.wsp_handler = WSPHandler()
        
        self.MEMORY_SLOTS = 20
        self.LIBRARY_SLOTS = 0
        # TEMP_SLOTS removed - not needed, users save current memories to empty library
        
        # Processing guard flag
        self._is_processing_save = False
        
        # Flag to track if library should be closed after saving
        self._close_library_after_save = False
        
        # Set initial core analyzer configuration
        self.model.core_analyzer.set_fft_size(4096)
        self.model.core_analyzer.sample_rate = 44100 

        # CRITICAL FIX 10: Load translation immediately, and trigger initial UI refresh from here
        self.load_translation(self.current_language) 
        # CRITICAL FIX 1: Trigger the new MainWindow.update_ui_texts method after initialization.
        QTimer.singleShot(0, self.view.update_ui_texts) 
        
        self.license_tier = 999 
        
        self.is_saving_mode = False 
        self.is_display_mode = False
        self.is_library_save_mode = False 
        self.is_library_load_mode = False 
        
        self.can_save_in_current_stopped_session = False 
        
        self.audio_thread = None
        
        # Connect internal signals
        self.new_plot_data.connect(self.view.update_plot)
        # CRITICAL FIX: Library save dialog connection moved to main_app.py __init__ to prevent double dialogs
        self.exit_save_mode_signal.connect(self._exit_saving_mode)
        # REMOVED: exit_library_save_mode_signal connection - no longer needed in ultra-simple system

    @property
    def core_config(self):
        return {
            'fft_window_name': self.model.core_analyzer.fft_window_name,
            'channel_mode_display': self.model.core_analyzer.channel_mode,
        }

    def load_translation(self, lang_code):
        # CRITICAL FIX 1: Set paths to reliably look inside the 'locales' directory.
        app_dir = os.path.dirname(__file__)
        en_path = os.path.join(app_dir, "locales", "en.json")
        target_path = os.path.join(app_dir, "locales", f"{lang_code}.json")
             
        # 1. Load English default first (guaranteed fallback)
        try:
            with open(en_path, "r", encoding="utf-8") as f:
                en_data = json.load(f)
                self.translations = en_data
                self.current_language = 'en'
                # CRITICAL FIX 3: Log success and entry count for debug verification
                print(f"LOG: Attempting to load English from: {en_path}")
                print(f"LOG: Translation dictionary loaded {len(self.translations)} entries from en.json.")
        except Exception as e:
            print(f"FATAL ERROR: Cannot load base en.json from {en_path}. Exception: {e}")
            self.translations = {}
            return # Cannot proceed if English base fails

        # 2. Attempt to load the requested target language (if not English)
        if lang_code != 'en':
            try:
                print(f"LOG: Attempting to load target language {lang_code} from: {target_path}")
                if os.path.exists(target_path):
                    with open(target_path, "r", encoding="utf-8") as f:
                        target_data = json.load(f)
                    
                    # Merge the target data over English defaults
                    self.translations.update(target_data)
                    self.current_language = lang_code
                    # Placeholder, relies on LOG_TRANSLATION_LOADED being in the language if successful
                    print(f"LOG: Loaded/merged {len(target_data)} entries for {lang_code}.")
                else:
                    print(f"LOG: Target file {target_path} not found. Sticking to English.")
                    
            except Exception as e:
                # If target language fails, we keep the English defaults loaded from above
                print(f"LOG: Translation loading failed for {lang_code}. Exception: {e}. Sticking to English.")
            
            
    def t(self, key, *args):
        """Retrieves and formats a translated string. Uses %s style format if args provided."""
        text = self.translations.get(key, key) # Fallback to key itself
        try:
            # Check if *args exist and if string contains %s placeholders
            if args and "%" in text:
                # Use simple formatting for safety
                return text % tuple(args)
            return text
        except TypeError:
            # Fallback if formatting fails (e.g., mismatch between args and placeholders)
            return text
            
    # CRITICAL FIX Q1: Centralized method to launch help/manual content
    def show_help_viewer(self):
        
        # CRITICAL FIX S3: Safely get sender text, default to empty string if sender is None or has no text property.
        sender = self.view.sender()
        # NOTE: We check for the localized button text used for the Applications button.
        sender_text = sender.text().replace('\n', ' ') if sender and hasattr(sender, 'text') else ""
        
        # Determine content and title based on the button clicked
        if self.t("BUTTON_HELP") in sender_text:
            # HELP button clicked: This must now contain all technical details (AI, Logs, etc.)
            title = self.t("TITLE_HELP_DIALOG")
            content_key = "HELP_CONTENT_SHORT" # This key now holds the full technical reference
        # CRITICAL FIX 1: Check for the new localized button text "Applications" 
        elif self.t("BUTTON_APPLICATIONS") in sender_text:
            # APPLICATIONS button clicked: This opens the full manual
            title = self.t("TITLE_APPLICATIONS") # Use the localized application title
            content_key = "APPLICATIONS_FULL" 
        else:
            # Default fallback for safety
            title = self.t("TITLE_HELP_DIALOG")
            content_key = "HELP_CONTENT_SHORT"

        # CRITICAL FIX S2: Pass the content key to the view's dialog launcher
        self.view.show_help_viewer(title, content_key)
        
    def get_raw_spectrum_for_save(self):
        """
        Retrieves the RAW, un-offset spectrum data (xf, y_db_raw_dbfs, peak_raw_dbfs)
        from the view's internal buffer, set by process_audio_data.
        """
        # CRITICAL FIX: Simply return the current spectrum data tuple from the view's buffer.
        return self.view.current_spectrum_data

    def load_all_locales_for_selector(self):
        # CRITICAL FIX: Hardcoded map for native names based on known translation files
        return {
            'en': 'English', 
            'ar': 'العربية', 
            'es': 'Español', 
            'fr': 'Français', 
            'de': 'Deutsch',
            'it': 'Italiano', 
            'pt': 'Português', 
            'ru': 'Русский', 
            'zh-CN': '简体中文', 
            'ja': '日本語', 
            'iw': 'עברית',
            'ko': '한국어', 
            'hi': 'हिन्दी', 
            'tr': 'Türkçe', 
            'pl': 'Polski', 
            'nl': 'Nederlands', 
            'sv': 'Svenska', 
            'da': 'Dansk', 
            'fi': 'Suomi', 
            'el': 'Ελληνικά', 
            'th': 'ไทย', 
            'vi': 'Tiếng Việt', 
            'id': 'Bahasa Indonesia',
            'ro': 'Română', 
            'hu': 'Magyar',
            'cs': 'Čeština', 
            'uk': 'Українська', 
            'fa': 'فارسی',
            'af': 'Afrikaans',
            'az': 'Azərbaycan',
            'bg': 'Български',
            'bn': 'বাংলা',
            'ceb': 'Cebuano',
            'cy': 'Cymraeg',
            'et': 'Eesti',
            'eu': 'Euskara',
            'ga': 'Gaeilge',
            'gl': 'Galego',
            'gu': 'ગુજરાતી',
            'he': 'עברית',
            'hr': 'Hrvatski',
            'hy': 'Հայերեն',
            'is': 'Íslenska',
            'ka': 'ქართული',
            'lt': 'Lietuvių',
            'lv': 'Latviešu',
            'mr': 'मराठी',
            'ms': 'Bahasa Melayu',
            'mt': 'Malti',
            'no': 'Norsk',
            'ps': 'پښتو',
            'sk': 'Slovenčina',
            'sl': 'Slovenščina',
            'sr': 'Српски',
            'ta': 'தமிழ்',
            'tl': 'Filipino',
            'ur': 'اردو',
            'zh-TW': '繁體中文',
'zh': '中文'
        }
        
    def switch_language(self, lang_name):
        # We need to map the display name (native name) back to the language code
        code_map = {name: code for code, name in self.load_all_locales_for_selector().items()}
        lang_code = code_map.get(lang_name) or self.current_language
        
        if lang_code:
            self.load_translation(lang_code)
            self.current_language = lang_code
            self.update_ui_texts()
            self.view.log_message(self.t("LOG_LANGUAGE_SWITCHED", lang_name))

    def update_ui_texts(self):
        """Triggers the view to update all label, button, and title texts."""
        if hasattr(self.view, 'update_ui_texts'):
            self.view.update_ui_texts() 
        
    def select_device_input(self, idx, name):
        if self.view.is_audio_running:
            self.view.show_warning_popup(self.t("APP_TITLE"), self.t("WARNING_STOP_FIRST"))
            self.view.device_combo.blockSignals(True)
            current_idx = self.view.device_combo.findData(self.model.device_index)
            self.view.device_combo.setCurrentIndex(current_idx if current_idx != -1 else 0)
            self.view.device_combo.blockSignals(False)
            return

        self.model.device_index = idx
        self.model.device_name = name
        self.view.log_message(self.t("LOG_INPUT_SELECTED", name))

    def sweep_audio_devices(self):
        """
        Scans all available audio input devices.
        Returns list of dicts: [{'index': int or None, 'name': str}, ...]
        Safely sets model.device_index and model.device_name to the system default.
        """
        import pyaudio

        p = pyaudio.PyAudio()
        device_list = []
        default_device_index = None
        default_device_name = "No Input Device"

        try:
            # Get the system default input device
            default_info = p.get_default_input_device_info()
            default_device_index = default_info['index']
            default_device_name = default_info.get('name', "System Default Microphone")
        except OSError:
            # No input devices available
            default_device_index = None
            default_device_name = "No Input Device"

        try:
            for i in range(p.get_device_count()):
                info = p.get_device_info_by_index(i)
                if info.get('maxInputChannels', 0) > 0:  # Only input devices
                    name = info.get('name', f"Device {i}")
                    device_list.append({'index': i, 'name': name})

                    # Update name if this is the default device
                    if i == default_device_index:
                        default_device_name = name

            # Fallback: if no default found but devices exist, use first one
            if default_device_index is None and device_list:
                default_device_index = device_list[0]['index']
                default_device_name = device_list[0]['name']

        except Exception as e:
            print(f"Warning: Error scanning audio devices: {e}")
            if not device_list:
                device_list = [{'index': None, 'name': "No Input Device Found"}]

        finally:
            p.terminate()

        # === CRITICAL: These lines are now SAFE because default_device_name is ALWAYS defined ===
        self.model.device_index = default_device_index
        self.model.device_name = default_device_name

        print(f"DEBUG: Found {len(device_list)} audio input device(s)")
        print(f"DEBUG: Default device set to: Index {default_device_index} — '{default_device_name}'")

        return device_list

    def toggle_audio_stream(self):
        if self.view.is_audio_running:
            self.stop_audio_thread()
            self.can_save_in_current_stopped_session = True 
            self.view.clear_plot_lines() # Clear the main plot to show only peak hold or saved lines
            self.view.update_start_stop_button(False) # Update button text
        else:
            if self.model.device_index is None or self.model.device_index == -1:
                self.view.show_warning_popup(self.t("APP_TITLE"), self.t("WARNING_NO_DEVICE"))
                return
            
            # Reset state for new run
            self.can_save_in_current_stopped_session = False
            self.model.core_analyzer.reset_state() # Clear peak hold/smoothing on start

            start_success = self.start_audio_thread()
            if start_success:
                self.view.is_audio_running = True
                self.view.update_start_stop_button(True) # Update button text
            
        self.update_ui_texts() # Force full UI refresh

    def start_audio_thread(self):
        try:
            # Use self.model.device_index. If this is None (System Default), it's handled by AudioThread.
            idx_to_use = self.model.device_index if self.model.device_index != -1 else None 

            self.audio_thread = AudioThread(
                device_index=idx_to_use,
                sample_rate=self.model.core_analyzer.sample_rate,
                fft_bins=self.model.core_analyzer.fft_size 
            )
            self.audio_thread.new_audio_signal.connect(self.process_audio_data)
            self.audio_thread.start()
            self.view.log_message(self.t("LOG_CONNECTED"))
            return True
        except Exception as e:
            self.view.log_message(self.t("LOG_ERROR_PREFIX", str(e)), is_error=True)
            self.view.is_audio_running = False
            self.update_ui_texts()
            return False

    def stop_audio_thread(self):
        if self.audio_thread and self.audio_thread.isRunning():
            self.view.log_message(self.t("LOG_STOPPING_AUDIO"))
            self.audio_thread.stop()
            self.audio_thread.wait()
            self.audio_thread = None
        self.view.log_message(self.t("LOG_STOPPED"))

    @Slot(object)
    def process_audio_data(self, data):
        if isinstance(data, dict) and data.get("type") == "error":
            self.view.log_message(self.t("LOG_ERROR_PREFIX", f"{data.get('code')}: {data.get('details')}"), is_error=True)
            self.stop_audio_thread()
            self.view.is_audio_running = False
            self.update_ui_texts()
            return
            
        if not self.view.is_audio_running:
            return

        xf, y_db, peak_output = self.model.core_analyzer.process_audio_data(data)
        self.view.current_spectrum_data = (xf, y_db, peak_output) 
        
        # Calculate statistics
        stats = self.model.core_analyzer.calculate_statistics(data, y_db)
        
        # Update measurement dialog if it exists
        if hasattr(self.view, 'measurement_dialog') and self.view.measurement_dialog is not None:
            if hasattr(self.view.measurement_dialog, 'update_statistics'):
                self.view.measurement_dialog.update_statistics(
                    stats['rms_db'],
                    stats['peak_db'],
                    stats['crest_factor'],
                    stats['thd_percent']
                )
        
        # Debug - print occasionally
        if not hasattr(self, '_plot_debug_counter'):
            self._plot_debug_counter = 0
        self._plot_debug_counter += 1
        if self._plot_debug_counter % 30 == 0:  # Every ~1 second
            print(f"DEBUG: Emitting plot data, peak_output={'None' if peak_output is None else 'array'}")
        
        self.new_plot_data.emit(xf, y_db, peak_output)


    def set_fft_size(self, size: int):
        try:
            self.model.core_analyzer.set_fft_size(size)
            self.view.log_message(self.t("LOG_FFT_SIZE_SET", size))
            
            # Check FFT/Sample Rate compatibility after changing FFT size
            self.check_fft_sample_rate_compatibility()
        except ValueError as e:
            self.view.show_warning_popup(self.t("WARNING_TITLE"), str(e))
            
    def set_sampling_rate(self, sr: int):
        VALID_SAMPLE_RATES = [8000, 11025, 16000, 22050, 44100, 48000, 96000, 192000]
        if sr not in VALID_SAMPLE_RATES:
            self.view.show_warning_popup(
                self.t("WARNING_TITLE"),
                f"Sample rate must be one of: {VALID_SAMPLE_RATES}. Got: {sr}"
            )
            return
        
        # Check if rate has changed
        rate_changed = self.model.core_analyzer.sample_rate != sr
        was_running = self.view.is_audio_running
        
        if rate_changed:
            self.model.core_analyzer.sample_rate = sr
            self.view.log_message(self.t("LOG_SAMPLING_RATE_CHANGE", self.model.core_analyzer.sample_rate/1000, sr/1000))
            
            # CRITICAL: Restart audio thread if running
            if was_running:
                self.stop_audio_thread()
                self.start_audio_thread()
                self.view.is_audio_running = True
                self.view.update_start_stop_button(True)
                self.view.log_message(self.t("LOG_AUDIO_RESTARTED_RATE_CHANGE"))
    
    def set_sample_rate(self, sr: int):
        """Alias for set_sampling_rate (for Advanced Controls compatibility)."""
        self.set_sampling_rate(sr)
        
        # Check for FFT/Sample Rate issues
        self.check_fft_sample_rate_compatibility()
    
    def check_fft_sample_rate_compatibility(self):
        """Warns user about potential FFT/Sample Rate issues."""
        sr = self.model.core_analyzer.sample_rate
        fft_size = self.model.core_analyzer.fft_size
        
        # Calculate key metrics
        nyquist_freq = sr / 2
        freq_resolution = sr / fft_size
        
        print(f"\n🔬 FFT/Sample Rate Analysis:")
        print(f"  Sample Rate: {sr} Hz")
        print(f"  FFT Size: {fft_size}")
        print(f"  Nyquist Frequency: {nyquist_freq} Hz")
        print(f"  Frequency Resolution: {freq_resolution:.2f} Hz/bin")
        
        # Warning 1: Very poor resolution (FFT too small for high sample rate)
        if sr >= 96000 and fft_size < 4096:
            warning = (
                f"⚠️ WARNING: Poor frequency resolution!\n\n"
                f"Sample Rate: {sr} Hz\n"
                f"FFT Size: {fft_size}\n"
                f"Resolution: {freq_resolution:.1f} Hz per bin\n\n"
                f"Recommendation: Increase FFT size to 4096 or 8192 for better detail at high sample rates."
            )
            print(f"⚠️ {warning}")
            self.view.log_message("⚠️ Poor frequency resolution - consider larger FFT size", is_error=True)
        
        # Warning 2: Overkill (large FFT with low sample rate wastes CPU)
        elif sr <= 22050 and fft_size >= 4096:
            warning = (
                f"ℹ️ NOTICE: FFT size may be unnecessarily large\n\n"
                f"Sample Rate: {sr} Hz\n"
                f"FFT Size: {fft_size}\n"
                f"Nyquist Limit: {nyquist_freq} Hz\n\n"
                f"A smaller FFT (2048) would be sufficient for this sample rate and save CPU."
            )
            print(f"ℹ️ {warning}")
            self.view.log_message(f"ℹ️ FFT {fft_size} is large for {sr} Hz - consider 2048 to save CPU")
        
        # Info: Good configuration
        elif (sr == 44100 and fft_size in [2048, 4096]) or \
             (sr == 48000 and fft_size in [2048, 4096]) or \
             (sr >= 96000 and fft_size >= 4096):
            print(f"✅ Good FFT/Sample Rate combination!")
            print(f"   Resolution: {freq_resolution:.2f} Hz - Well balanced")
        
        # Display Nyquist info
        if nyquist_freq < 20000:
            print(f"ℹ️ Note: Maximum displayable frequency is {nyquist_freq} Hz (Nyquist limit)")
            self.view.log_message(f"ℹ️ Nyquist limit: {nyquist_freq} Hz (max displayable frequency)")
        
        print("─" * 50)


    def set_fft_window_name(self, window_name: str):
        window_map = {
            self.t("FFT_RECT"): 'rectangular', 
            self.t("FFT_HANN"): 'hann', 
            self.t("FFT_HAMMING"): 'hamming', 
            self.t("FFT_BLACKMAN"): 'blackman',
        }
        core_name = window_map.get(window_name, window_name)
        
        if core_name:
            try:
                self.model.core_analyzer.set_fft_window(core_name)
                self.view.log_message(self.t("LOG_FFT_WINDOW_SET", window_name)) # Log the localized name
            except ValueError as e:
                self.view.show_warning_popup(self.t("WARNING_TITLE"), str(e))

    def set_channel_mode(self, mode_name: str):
        mode_map = {
            self.t("MODE_MONO_LR"): 'Mono', 
            self.t("MODE_LEFT"): 'Left', 
            self.t("MODE_RIGHT"): 'Right', 
            self.t("MODE_MID"): 'Mid', 
            self.t("MODE_SIDE"): 'Side'
        }
        core_name = mode_map.get(mode_name, mode_name)
        
        if core_name:
            try:
             self.model.core_analyzer.set_channel_mode(core_name)
             self.view.log_message(self.t("LOG_CHANNEL_MODE_SET", mode_name))
             self.view.current_channel_mode_display = mode_name
            except ValueError as e:
             self.view.show_warning_popup(self.t("WARNING_TITLE"), str(e))
    @Slot(int)
    def update_smoothing_factor(self, factor: int):
        # Factor is passed as 10x the actual value (e.g., 10 for 1.0, 100 for 10.0)
        actual_factor = float(factor) / 10.0
        self.model.core_analyzer.set_spectral_smoothing_factor(actual_factor)
        self.view.log_message(self.t("LOG_SMOOTHING_SET", f"{actual_factor:.1f}"))

    def toggle_peak_hold(self):
        print(f"\nDEBUG: toggle_peak_hold called")
        
        # Use only the canonical peak_hold_mode state
        current_mode = self.model.core_analyzer.peak_hold_mode
        is_active = (current_mode != "Off")
        
        print(f"  Current peak_hold_mode: {current_mode}")
        
        # Determine the new mode
        if is_active:
            new_mode = "Off"
        else:
            # If turning ON, use Infinite as the default mode
            new_mode = "Infinite"
            
        try:
            # Set the new mode (CoreAnalyzer handles all internal state)
            self.model.core_analyzer.set_peak_hold_mode(new_mode)
            
            # Remove peak line from plot if turning off
            if new_mode == "Off":
                self.model.core_analyzer.peak_hold_data = None
                self.new_plot_data.emit(np.array([0]), np.array([0]), None)
            
            log_key = "LOG_PEAK_HOLD_ENABLED" if new_mode != "Off" else "LOG_PEAK_HOLD_DISABLED"
            self.view.log_message(self.t(log_key))
            self.view.update_utility_button_styles()
            print(f"  New peak_hold_mode: {new_mode}")
            print(f"  toggle_peak_hold completed")
        except Exception as e:
            self.view.show_warning_popup(self.t("WARNING_TITLE"), str(e))
            print(f"ERROR setting peak hold mode: {e}")

    def toggle_save_mode(self):
        # If already ON, toggle OFF
        if self.is_saving_mode:
            self.is_saving_mode = False
            self.is_display_mode = False # Clear display mode just in case
            self.view.log_message(self.t("LOG_SAVE_MODE_TOGGLED", self.t('STATE_OFF')))
            self.view.update_utility_button_styles()
            return

        # NEW CHECK: Block saving if permission was not granted after last STOP
        if not self.can_save_in_current_stopped_session:
            self.view.show_warning_popup(self.t("WARNING_TITLE"), self.t("WARNING_RESTART_REQUIRED_SHORT"))
            return
            
        # 1. Toggle Mode ON
        self.is_saving_mode = True
        self.is_display_mode = False 
        self.is_library_save_mode = False
        self.is_library_load_mode = False
        
        # 2. Check State (Data and Stream)
        if self.view.is_audio_running:
            self.view.show_warning_popup(self.t("WARNING_TITLE"), self.t("WARNING_STOP_FIRST_SAVE"))
            self.is_saving_mode = False 
        elif self.view.current_spectrum_data is None:
            self.view.show_warning_popup(self.t("WARNING_TITLE"), self.t("WARNING_NO_STREAM_DATA"))
            self.is_saving_mode = False 
            
        # 3. Log and Update UI
        self.view.log_message(self.t("LOG_SAVE_MODE_TOGGLED", self.t('STATE_ON') if self.is_saving_mode else self.t('STATE_OFF')))
        self.view.update_utility_button_styles()
        
        # Show instructional warning immediately if mode is successfully ON
        if self.is_saving_mode:
             self.view.show_warning_popup(self.t("WARNING_TITLE"), self.t("WARNING_SELECT_SLOT"))


    def toggle_display_mode(self):
        # If already ON, toggle OFF
        if self.is_display_mode:
            self.is_display_mode = False
            self.is_saving_mode = False # Clear save mode just in case
            self.view.log_message(self.t("LOG_DISPLAY_MODE_TOGGLED", self.t('STATE_OFF')))
            self.view.update_utility_button_styles()
            return
            
        # Toggle Mode ON
        self.is_display_mode = True
        self.is_saving_mode = False 
        self.is_library_save_mode = False
        self.is_library_load_mode = False
        self.view.log_message(self.t("LOG_DISPLAY_MODE_TOGGLED", self.t('STATE_ON') if self.is_display_mode else self.t('STATE_OFF')))
        self.view.update_utility_button_styles()
    
    def enter_library_save_mode(self):
        """Enters library save mode - allows two-click save on empty library slots"""
        # Clear other modes
        self.is_saving_mode = False
        self.is_display_mode = False
        self.is_library_load_mode = False
        
        # Enter library save mode
        self.is_library_save_mode = True
        
        # Check if there are memories to save
        if len(self.model.core_analyzer.memory_data) == 0:
            self.view.show_warning_popup(
                self.t("WARNING_TITLE"),
                self.t("WARNING_NO_MEMORIES_TO_SAVE")
            )
            self.is_library_save_mode = False
            return
        
        # Log and update UI
        self.view.log_message(self.t("LOG_LIBRARY_SAVE_MODE_ENTERED"))
        self.view.update_utility_button_styles()
        
        # Show instruction
        self.view.show_warning_popup(
            self.t("WARNING_TITLE"),
            self.t("WARNING_SELECT_LIBRARY_SLOT")
        )

    def handle_memory_slot_click(self, slot_id: int, sender_btn, is_checked: bool):
        """Handles memory slot clicks - ONE save at a time, exits mode after save."""
        
        print(f"\n*** handle_memory_slot_click called for slot {slot_id} ***")
        print(f"*** _is_processing_save = {self._is_processing_save} ***")
        print(f"*** is_saving_mode = {self.is_saving_mode} ***")
        
        # GUARD: Prevent processing if already handling a save
        if self._is_processing_save:
            print(f"*** BLOCKED by processing guard! ***\n")
            sender_btn.setChecked(False)
            return
        
        # Uncheck button immediately
        sender_btn.blockSignals(True)
        sender_btn.setChecked(False)
        sender_btn.blockSignals(False)
        
        # SAVE MODE - Open dialog, mode will exit after save
        if self.is_saving_mode:
            print(f"*** Setting _is_processing_save = True ***")
            self._is_processing_save = True  # Set guard
            self._save_to_slot(slot_id)
            print(f"*** Returned from _save_to_slot ***\n")
            return
        
        # DISPLAY MODE
        elif self.is_display_mode:
            self._display_slot_info(slot_id)
            sender_btn.setChecked(False)
            return
        
        # DEFAULT: Toggle plot
        else:
            self._toggle_slot_plot(slot_id, sender_btn, is_checked)

    def _save_to_slot(self, slot_id: int):
        """Opens save dialog for the specified slot."""
        # Validate data exists
        if self.view.current_spectrum_data is None:
            self.view.show_warning_popup(self.t("WARNING_TITLE"), self.t("WARNING_NO_STREAM_DATA"))
            return
        
        # Get initial color for this slot
        mem_data = self.model.core_analyzer.get_memory_slot(slot_id)
        initial_color = mem_data.get('color', self.model.core_analyzer.get_slot_color(slot_id)) if mem_data else self.model.core_analyzer.get_slot_color(slot_id)
        
        # Show the save dialog
        self.show_save_dialog_signal.emit(slot_id, initial_color)
    
    @Slot(int, str, str, str)
    def receive_save_data(self, slot_id: int, title: str, description: str, color_hex: str,
                          gps_data=None, media_files=None):
        """Receives and processes save data — GPS and media consistent with Mobile and Organizer."""
       
        if not title.strip():
           self.view.log_message(self.t("LOG_ERROR_PREFIX", self.t("ERROR_TITLE_EMPTY")), is_error=True)
           self._is_processing_save = False
           self.is_saving_mode = False
           self.view.update_utility_button_styles()
           return    
        
        # CRITICAL FIX: Validate current_spectrum_data exists and is valid
        if self.view.current_spectrum_data is None:
            self.view.log_message("⚠️ No spectrum data to save! Click START and play audio first.", is_error=True)
            self._is_processing_save = False
            self.is_saving_mode = False
            self.view.update_utility_button_styles()
            return
        
        try:
            # Extract values from dictionary (not keys!)
            xf = self.view.current_spectrum_data['frequencies']
            y_db = self.view.current_spectrum_data['magnitudes']
            peak_output = self.view.current_spectrum_data['peak']
        except (TypeError, ValueError, KeyError) as e:
            self.view.log_message(f"⚠️ Invalid spectrum data: {e}", is_error=True)
            self._is_processing_save = False
            self.is_saving_mode = False
            self.view.update_utility_button_styles()
            return
        
        # CRITICAL FIX: Check if arrays are empty
        if xf is None or y_db is None or len(xf) == 0 or len(y_db) == 0:
            self.view.log_message("⚠️ No spectrum data to save! Click START and play audio first.", is_error=True)
            self._is_processing_save = False
            self.is_saving_mode = False
            self.view.update_utility_button_styles()
            return
        
        # Check if overwrite confirmation is needed
        if self.model.core_analyzer.get_memory_slot(slot_id) is not None:
            if not self.view.confirm_overwrite_slot(slot_id):
               self._is_processing_save = False
               self.is_saving_mode = False
               self.view.update_utility_button_styles()
               return

        # If Peak Hold is active, save the peak trace as the main spectrum
        peak_hold_active = self.model.core_analyzer.peak_hold_mode != "Off"
        if peak_hold_active and peak_output is not None:
            y_db_to_save = peak_output
        else:
            y_db_to_save = y_db

        success, message = self.model.core_analyzer.save_signature(
            slot_id, title, description, (xf, y_db_to_save, peak_output), color_hex,
            gps_data=gps_data, media_files=media_files
        )
        
        if success:
            self.view.log_message(self.t("LOG_SAVED", slot_id, title))
            self.can_save_in_current_stopped_session = False
            self.view.refresh_memory_slot_ui(slot_id)
            # Stamp the display offset so weighting overlays align correctly later
            saved_slot = self.model.core_analyzer.get_memory_slot(slot_id)
            if saved_slot is not None:
                saved_slot['db_offset'] = getattr(self.view, 'current_db_offset', 180)
        else:
            self.view.log_message(self.t("LOG_ERROR_PREFIX", message), is_error=True)

        # EXIT MODE after successful save
        self._is_processing_save = False
        self.is_saving_mode = False
        self.view.update_utility_button_styles()
            
    
    @Slot()
    def _exit_saving_mode(self):
        """Safely exits saving mode and refreshes UI."""
        self.is_saving_mode = False
        self.view.update_utility_button_styles()
        
    @Slot()
    def _on_save_dialog_cancelled(self):
         """Called when save dialog is cancelled - exits mode."""
         self._is_processing_save = False
         self.is_saving_mode = False
         self.view.update_utility_button_styles()
        
    def _display_slot_info(self, slot_id: int):
        data = self.model.core_analyzer.get_memory_slot(slot_id)
        if data is None:
            self.view.log_message(self.t("LOG_SLOT_EMPTY", slot_id))
        else:
            self.view.show_display_dialog(slot_id, data) 
        
        self.is_display_mode = False 
        self.view.update_utility_button_styles()

    def _toggle_slot_plot(self, slot_id: int, sender_btn, is_on: bool):
        """Toggles the plot for a specific memory slot for comparison."""
        data = self.model.core_analyzer.get_memory_slot(slot_id)
        if data is None:
            self.view.log_message(self.t("LOG_SLOT_EMPTY", slot_id))
            sender_btn.setChecked(False) 
            return
        
        # FIX: Check if slot is already being displayed
        is_currently_displayed = slot_id in self.view.plotted_memories
        
        # If already displayed, turn it OFF regardless of is_on parameter
        if is_currently_displayed:
            self.view.toggle_plot(slot_id, None, False, sender_btn)
            self.view.log_message(self.t("LOG_HIDDEN", data['title']))
            sender_btn.setChecked(False)
            return
        
        # Otherwise, display it
        plot_data = data['peak'] if data['peak'] is not None else data['y_db']
        xf_array = np.asarray(data['xf'])
        y_db_array = np.asarray(plot_data)

        self.view.toggle_plot(
            slot_id, 
            {'title': data['title'], 'spectrum': (xf_array, y_db_array)}, 
            True,  # Always True when turning on
            sender_btn
        )
        self.view.log_message(self.t("LOG_DISPLAYED", data['title']))
        sender_btn.setChecked(True)

    def clear_memory_slot(self, slot_id: int):
        """Clears a memory slot and updates UI."""
        if slot_id in self.model.core_analyzer.memory_data:
            if self.view.confirm_clear_slot(slot_id):
                self.model.core_analyzer.clear_memory_slot(slot_id)
                self.view.log_message(self.t("LOG_SLOT_CLEARED", slot_id))
                self.view.clear_plot_for_slot(slot_id)
                self.view.refresh_memory_slot_ui(slot_id)
                return True
        return False
        
    # === LIBRARY METHODS ===

    def handle_library_file_click(self, lib_id, sender_btn):
        """
        NEW TWO-CLICK LIBRARY SYSTEM:
        - In save mode: Click empty slot once → Active, click again → Save dialog
        - Not in save mode: Click does nothing (use right-click menu to load)
        """
        
        # Uncheck button immediately
        sender_btn.setChecked(False)
        
        # Check if in library save mode
        if self.is_library_save_mode:
            # Get library data
            lib_data = self.model.core_analyzer.get_library_signature(lib_id)
            
            # Case 1: Slot is already active → Show save dialog (second click)
            if lib_id == self.model.active_library_id:
                print(f"DEBUG: Second click on active library {lib_id} → Show save dialog")
                self._save_active_library(lib_id)
                return
            
            # Case 2: Slot is empty → Make it active (first click)
            if lib_data is None:
                print(f"DEBUG: First click on empty library {lib_id} → Make active")
                
                # If another library is active, deactivate it first
                if self.model.active_library_id is not None:
                    self.model.active_library_id = None
                
                # Activate this library
                self.model.active_library_id = lib_id
                self.view.refresh_library_slot_ui(lib_id)
                self.view.refresh_library_slot_ui()  # Refresh all to clear other active states
                self.view.log_message(self.t("LOG_LIBRARY_ACTIVATED", lib_id))
                
                # Show instruction
                self.view.show_warning_popup(
                    self.t("WARNING_TITLE"),
                    self.t("WARNING_CLICK_AGAIN_TO_SAVE")
                )
                return
            
            # Case 3: Slot is filled → Show warning
            else:
                self.view.show_warning_popup(
                    self.t("WARNING_TITLE"),
                    self.t("WARNING_LIBRARY_SLOT_OCCUPIED")
                )
                return
        
        # Not in save mode - click does nothing (use right-click menu to load)
        else:
            lib_data = self.model.core_analyzer.get_library_signature(lib_id)
            if lib_data is None:
                self.view.log_message(self.t("LOG_LIBRARY_EMPTY", lib_id))
            else:
                self.view.log_message(self.t("LOG_USE_RIGHTCLICK_TO_LOAD"))
            return


    def _save_active_library(self, lib_id):
        """Opens save dialog for the active library (for rename/new). Library stays active after save."""
        print(f"\nDEBUG: _save_active_library called for lib {lib_id}")
        # Get initial color
        lib_data = self.model.core_analyzer.get_library_signature(lib_id)
        initial_color = lib_data.get('color', self.model.core_analyzer.get_library_color(lib_id)) if lib_data else self.model.core_analyzer.get_library_color(lib_id)
        
        print(f"  → Emitting show_library_save_dialog_signal")
        # Show save dialog (will call receive_library_save_data with close_after_save=False)
        self.show_library_save_dialog_signal.emit(lib_id, initial_color)
    
    def save_active_library_and_exit(self, lib_id):
        """Saves active library and exits. For already-saved libraries, saves silently without dialog."""
        lib_data = self.model.core_analyzer.get_library_signature(lib_id)
        
        # Debug logging
        has_title = lib_data is not None and lib_data.get('title', '').strip()
        print(f"DEBUG: save_active_library_and_exit for lib {lib_id}")
        print(f"  lib_data exists: {lib_data is not None}")
        if lib_data:
            print(f"  title: '{lib_data.get('title', '')}'")
            print(f"  has_title (after strip): {bool(has_title)}")
        
        # If library already has a name, do SILENT SAVE and exit
        if has_title:
            title = lib_data['title'].strip()
            description = lib_data.get('description', '').strip()
            color_hex = lib_data.get('color', self.model.core_analyzer.get_library_color(lib_id))
            
            print(f"  → SILENT SAVE with title: '{title}'")
            
            # Save silently with current memories
            success, message = self.model.core_analyzer.save_library_signature(
                lib_id, 
                title, 
                description, 
                None,  # None = save entire memory bank
                color_hex 
            )
            
            if success:
                self.view.log_message(self.t("LOG_LIBRARY_SAVED", title))
                
                # Clear memory slots
                self.model.core_analyzer.memory_data.clear()
                self.model.core_analyzer.memory_slot_availability = {i: True for i in range(1, 16)}
                
                # Deactivate library
                self.model.active_library_id = None
                
                self.view.log_message(self.t("LOG_LIBRARY_CLOSED").format(lib_id=lib_id))
                self.view.clear_plots_and_refresh_all_slots()
                self.view.refresh_library_slot_ui(lib_id)
            else:
                self.view.log_message(self.t("LOG_ERROR_PREFIX", message), is_error=True)
        else:
            # New library with no name yet → Show dialog, then exit after save
            print(f"  → SHOW DIALOG (no title found)")
            initial_color = self.model.core_analyzer.get_library_color(lib_id)
            
            # Set flag to close after save
            self._close_library_after_save = True
            
            # Show save dialog
            self.show_library_save_dialog_signal.emit(lib_id, initial_color)
    
    def load_and_save_library(self, lib_id):
        """Saves an inactive library and exits WITHOUT loading it (no dialog!)."""
        print(f"\nDEBUG: load_and_save_library for lib {lib_id}")
        
        # Get library data
        lib_data = self.model.core_analyzer.get_library_signature(lib_id)
        
        if lib_data and lib_data.get('title'):
            # Library already exists - just save current state silently
            # NO NEED TO LOAD! Just update the library_data
            title = lib_data['title'].strip()
            description = lib_data.get('description', '').strip()
            color_hex = lib_data.get('color', self.model.core_analyzer.get_library_color(lib_id))
            
            print(f"  → Saving inactive library '{title}' without loading")
            
            # Save current memory state to this library
            success, message = self.model.core_analyzer.save_library_signature(
                lib_id,
                title,
                description,
                None,  # Save current memory state
                color_hex
            )
            
            if success:
                self.view.log_message(self.t("LOG_LIBRARY_SAVED", title))
                self.view.log_message(self.t("LOG_LIBRARY_CLOSED").format(lib_id=lib_id))
                self.view.refresh_library_slot_ui(lib_id)
            else:
                self.view.log_message(self.t("LOG_ERROR_PREFIX", message), is_error=True)
        else:
            # No library data - shouldn't happen
            print(f"  → ERROR: No library data for {lib_id}")
            self.view.log_message(self.t("ERROR_LIBRARY_NOT_FOUND"), is_error=True)

    def _save_active_library_silent(self, lib_id):
        """Saves library silently WITHOUT dialog (keeps existing name/description/color)."""
        lib_data = self.model.core_analyzer.get_library_signature(lib_id)
        
        # If library already exists with a name, do SILENT SAVE
        if lib_data is not None and lib_data.get('title'):
            title = lib_data['title']
            description = lib_data.get('description', '')
            color_hex = lib_data.get('color', self.model.core_analyzer.get_library_color(lib_id))
            
            # Save silently
            success, message = self.model.core_analyzer.save_library_signature(
                lib_id, 
                title, 
                description, 
                None,  # None = save entire memory bank
                color_hex 
            )
            
            if success:
                self.view.log_message(self.t("LOG_LIBRARY_SAVED_CHANGES").format(lib_id=lib_id))
                self.view.refresh_library_slot_ui(lib_id)
            else:
                self.view.log_message(self.t("LOG_ERROR_PREFIX", message), is_error=True)
        else:
            # New library with no name yet → show dialog
            self._save_active_library(lib_id)

    def save_and_close_active_library(self, lib_id):
        """Saves the active library and then closes it (clears all memory slots)."""
        # First, save the library
        lib_data = self.model.core_analyzer.get_library_signature(lib_id)
        
        if lib_data is not None and lib_data.get('title'):
            title = lib_data['title']
            description = lib_data.get('description', '')
            color_hex = lib_data.get('color', self.model.core_analyzer.get_library_color(lib_id))
            
            # Save all current memories to the library
            success, message = self.model.core_analyzer.save_library_signature(
                lib_id, 
                title, 
                description, 
                None,  # None = save entire memory bank
                color_hex 
            )
            
            if success:
                self.view.log_message(self.t("LOG_LIBRARY_SAVED_ALL").format(lib_id=lib_id))
                
                # Now close the library - clear all memory slots
                self.model.core_analyzer.memory_data.clear()
                self.model.core_analyzer.memory_slot_availability = {i: True for i in range(1, 16)}
                
                # Deactivate library
                self.model.active_library_id = None
                
                self.view.log_message(self.t("LOG_LIBRARY_CLOSED_CLEARED").format(lib_id=lib_id))
                self.view.clear_plots_and_refresh_all_slots()
                self.view.refresh_library_slot_ui(lib_id)
            else:
                self.view.log_message(self.t("LOG_ERROR_PREFIX", message), is_error=True)
        else:
            # New library with no name yet - can't save and close
            self.view.log_message(self.t("ERROR_LIBRARY_NO_NAME"), is_error=True)

    def _load_library_direct(self, lib_id):
        """Loads a library directly without mode toggles."""
        
        # Check if library exists and has saved data
        lib_data = self.model.core_analyzer.get_library_signature(lib_id)
        
        if lib_data is not None and lib_data.get('memories'):
            # Library has saved data - warn user before loading
            lib_title = lib_data['title']
            slot_count = lib_data.get('count', 0)
            
            # Check if user has current memories that would be lost
            current_memory_count = len(self.model.core_analyzer.memory_data)
            if current_memory_count > 0:
                # Warn: loading will replace current memories
                if not self.view.confirm_library_load(lib_title, slot_count):
                    self.view.log_message(self.t("LOG_LIBRARY_LOAD_CANCELLED"))
                    return
            
            # Load the library
            success, message = self.model.core_analyzer.load_library_into_state(lib_id)
            
            if success:
                self.model.active_library_id = lib_id
                self.view.log_message(self.t("LOG_LIBRARY_LOADED").format(lib_id=lib_id, lib_title=lib_data["title"]))
                self.view.clear_plots_and_refresh_all_slots()
            else:
                self.view.log_message(self.t("LOG_ERROR_PREFIX", message), is_error=True)
        else:
            # Empty library - just activate it, DON'T clear current memories!
            self.model.active_library_id = lib_id
            self.view.log_message(self.t("LOG_LIBRARY_ACTIVATED").format(lib_id=lib_id))
            self.view.refresh_library_slot_ui()  # Only refresh library buttons, not memory!



    # REMOVED: Old _display_library_info, _save_to_library, _load_from_library methods
    # Now using direct click behavior in handle_library_file_click

    @Slot(int, str, str, str)
    def receive_library_save_data(self, lib_id: int, title: str, description: str, color_hex: str):
        
        print(f"\nDEBUG: receive_library_save_data called")
        print(f"  lib_id: {lib_id}")
        print(f"  title: '{title}'")
        print(f"  active_library_id: {self.model.active_library_id}")
        print(f"  close_after_save flag: {self._close_library_after_save}")
        
        if not title.strip():
            # GROK FIX #3: Reset flag on error
            self._close_library_after_save = False
            self.view.show_warning_popup(self.t("WARNING_TITLE"), self.t("ERROR_TITLE_EMPTY"))
            return
            
        # Check if overwrite confirmation is needed
        # SKIP overwrite check if this is the ACTIVE library (user just clicked it to save/rename)
        lib_data = self.model.core_analyzer.get_library_signature(lib_id)
        if lib_data is not None and lib_id != self.model.active_library_id:
             if not self.view.confirm_overwrite_library(lib_id):
                 # GROK FIX #3: Reset flag on cancel
                 self._close_library_after_save = False
                 return

        # NOTE: Pass None for spectrum_data to signal saving the entire memory bank state
        success, message = self.model.core_analyzer.save_library_signature(
            lib_id, 
            title, 
            description, 
            None, 
            color_hex 
        )

        if success:
            print(f"  → Save successful!")
            print(f"  → Library data now has title: '{title}'")
            
            self.view.log_message(self.t("LOG_LIBRARY_SAVED", title))
            
            # In simple one-click system, ALWAYS clear memory slots after saving
            print(f"  → CLEARING memory slots after save")
            # Clear memory slots
            self.model.core_analyzer.memory_data.clear()
            self.model.core_analyzer.memory_slot_availability = {i: True for i in range(1, 16)}
            
            # Deactivate library if it was active
            if self.model.active_library_id == lib_id:
                self.model.active_library_id = None
                self.view.log_message(self.t("LOG_LIBRARY_CLOSED", lib_id))
            
            self.view.clear_plots_and_refresh_all_slots()
            
            print(f"  → Final active_library_id: {self.model.active_library_id}\n")
            
            self.view.refresh_library_slot_ui(lib_id)
        else:
            self.view.log_message(self.t("LOG_ERROR_PREFIX", message), is_error=True)



    def clear_library_slot(self, lib_id: int):
        """Clears a library slot and updates UI."""
        if lib_id in self.model.core_analyzer.library_data:
             if self.view.confirm_clear_library(lib_id):
                del self.model.core_analyzer.library_data[lib_id]
                if self.model.active_library_id == lib_id:
                     self.model.active_library_id = None
                     # If the active library is cleared, load an empty state to unlock all slots
                     self.model.core_analyzer.load_library_into_state(0)
                     self.view.clear_plots_and_refresh_all_slots() 
                     
                self.view.log_message(self.t("LOG_SLOT_CLEARED", lib_id))
                self.view.refresh_library_slot_ui(lib_id)
                return True
        return False
    
    def close_active_library(self):
        """Closes the active library and clears all memory slots (no confirmation - users learn!)"""
        if self.model.active_library_id is not None:
            lib_id = self.model.active_library_id
            
            print(f"DEBUG: Closing library {lib_id} (no confirmation)")
            
            # Clear all memory slots
            self.model.core_analyzer.memory_data.clear()
            self.model.core_analyzer.memory_slot_availability = {i: True for i in range(1, 16)}
            
            # Deactivate library
            self.model.active_library_id = None
            
            self.view.log_message(self.t("LOG_LIBRARY_CLOSED_CLEARED").format(lib_id=lib_id))
            self.view.clear_plots_and_refresh_all_slots()
            self.view.refresh_library_slot_ui()
            return True
        return False
        
    # === DEBUG / PRO METHODS ===

    def activate_pro_license_simulation(self):
        self.license_tier = 999 
        self.view.log_message(self.t("LOG_DEBUG_PRO_ACTIVATED"))
        self.view.populate_device_inputs() # Re-sweep devices in case PRO unlocked hidden ones
        self.view.update_ui_texts() # Force full UI refresh

    # CRITICAL FIX 1: New method to create all UI widgets (called once)
    @Slot()
    def setup_ui(self):
        """Builds all QWidgets using placeholder/default text."""
        # Note: self.presenter is now guaranteed to exist here.
        
        # Set initial title (will be overwritten by update_ui_texts)
        self.setWindowTitle(self.presenter.t("APP_TITLE")) 
        self.setMinimumSize(1400, 800)
        self.resize(1800, 1000)

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setSpacing(14)
        main_layout.setContentsMargins(20, 20, 20, 20)
        
        # NOTE: self.presenter is now guaranteed to exist here.
        self.memory_row_layout = self.create_memory_row()
        self.library_row_layout = self.create_library_row()
        
        main_layout.addLayout(self.memory_row_layout)
        main_layout.addLayout(self.library_row_layout)
        main_layout.addLayout(self.create_utility_row())

        bottom = QHBoxLayout()
        bottom.setSpacing(20)
        self.plot_widget = pg.PlotWidget()
        self.plot_widget.setBackground('#2E3440')
        self.plot_widget.showGrid(x=True, y=True, alpha=0.5)
        # Placeholder labels
        self.plot_widget.setLabel('left', 'Amplitude', units='dB', color='#88C0D0')
        self.plot_widget.setLabel('bottom', 'Frequency', units='Hz', color='#88C0D0')
        self.plot_line = self.plot_widget.plot(pen='#ECEFF4', width=2) # Main plot line (Light color)
        
        # --- CRITICAL FIX 1: PLOT WATERMARK IMPLEMENTATION ---
        # 1. Remove the standard title (already implicitly done, but good practice)
        self.plot_widget.setTitle(None) 
        
        # 2. Create the watermark TextItem
        self.plot_watermark = pg.TextItem(
            text=self.presenter.t("APP_TITLE"), # Placeholder text, will be updated in update_ui_texts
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
        self.populate_device_inputs()  # FIX: populate on startup, not just on PRO unlock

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

        # ── WEIGHTING SELECTOR ──────────────────────────────────
        self.current_weighting = 'None'  # State: currently selected weighting type
        self.weighting_combo = QComboBox()
        self.weighting_combo.setFixedWidth(w + 40)
        for key, label in WEIGHTING_LABELS.items():
            self.weighting_combo.addItem(label, key)  # display text, data = internal key
        self.weighting_combo.currentIndexChanged.connect(self._on_weighting_changed)

        # NOTE: Using raw keys as temporary labels
        f.addRow("LABEL_FREQ_LOWER", self.le_lower_freq)
        f.addRow("LABEL_FREQ_UPPER", self.le_upper_freq)
        f.addRow("LABEL_AMP_LOWER", self.le_lower_amp)
        f.addRow("LABEL_AMP_UPPER", self.le_upper_amp)
        f.addRow("LABEL_FFT_SIZE", self.fft_combo)
        f.addRow("LABEL_SR_TITLE", self.sr_combo)
        f.addRow("Weighting:", self.weighting_combo)
        
        self.btn_apply_display = QPushButton("APPLY_BUTTON")
        self.btn_apply_display.clicked.connect(self.update_display_ranges)
        f.addRow(self.btn_apply_display)
        layout.addWidget(self.g_display_controls)

        self.log_box = QGroupBox("TITLE_DEVICE_LOG")
        log_layout = QVBoxLayout(self.log_box)
        self.log_browser = QTextBrowser()
        self.log_browser.setMinimumHeight(220)
        self.log_message(self.presenter.t("LOG_CONNECTED")) # Initial message
        log_layout.addWidget(self.log_browser)
        layout.addWidget(self.log_box)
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
            QPushButton:hover {
                background-color: #5E81AC;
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

    def log_message(self, message: str, *args, is_error=False):
        """Adds a time-stamped message to the log browser."""
        
        # Use localized time format
        timestamp = datetime.datetime.now().strftime("[%H:%M:%S]")
        
        # Format the message using Python's old string formatting style for compatibility
        try:
             formatted_message = message % args
        except TypeError:
             formatted_message = message
             
        if is_error:
            html_msg = f"<span style='color: #BF616A;'>{timestamp} [ERROR] {formatted_message}</span>"
        else:
            html_msg = f"<span style='color: #D8DEE9;'>{timestamp} {formatted_message}</span>"

        self.log_browser.append(html_msg)


    def _on_weighting_changed(self):
        """Called when user changes the weighting combo. Re-renders all active memory traces."""
        self.current_weighting = self.weighting_combo.currentData()
        # Refresh every currently-displayed memory trace with the new weighting
        for slot_id, plot_line in list(self.plotted_memories.items()):
            self.plot_widget.removeItem(plot_line)
            data = self.presenter.model.core_analyzer.get_memory_slot(slot_id)
            if data is None:
                del self.plotted_memories[slot_id]
                continue
            raw_plot  = data['peak'] if data['peak'] is not None else data['y_db']
            xf_array  = np.asarray(data['xf'])
            y_raw     = np.asarray(raw_plot)
            y_display = apply_weighting(xf_array, y_raw, self.current_weighting)
            color_hex = data.get('color', '#88C0D0')
            self.plotted_memories[slot_id] = self.plot_widget.plot(
                xf_array, y_display,
                pen=pg.mkPen(color=color_hex, width=2)
            )

    def update_display_ranges(self):
        """Applies frequency and amplitude range changes from the UI inputs."""
        
        try:
            # 1. Update Plot Ranges
            f_lower = float(self.le_lower_freq.text())
            f_upper = float(self.le_upper_freq.text())
            a_lower = float(self.le_lower_amp.text())
            a_upper = float(self.le_upper_amp.text())

            if f_lower >= f_upper or a_lower >= a_upper:
                raise ValueError("Upper limit must be greater than lower limit.")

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
            # FIX: Select the device that matches the presenter's chosen default index
            if dev['index'] == self.presenter.model.device_index:
                default_index = i
                 
        self.device_combo.setCurrentIndex(default_index)
        
        # Manually trigger the selection logic for the default device
        if default_index != -1:
             self.presenter.select_device_input(
                 self.device_combo.currentData(), 
                 self.device_combo.currentText()
             )
        
        self.device_combo.blockSignals(False)


    # CRITICAL FIX: Restore missing UI Row creation methods
    def create_memory_row(self):
        row = QHBoxLayout()
        row.setSpacing(8) 
        row.setContentsMargins(0, 0, 0, 0)

        # CRITICAL FIX 2: Store QLabel reference for localization
        self.label_memory_slots = QLabel(f"<b>TITLE_MEMORY_SLOTS</b>")
        self.label_memory_slots.setStyleSheet("color: #D8DEE9; font-size: 13pt;")
        row.addWidget(self.label_memory_slots, 0) 

        self.memory_buttons = []
        # We must iterate from 1 to 15, assuming self.presenter.MEMORY_SLOTS is 15.
        for i in range(1, 16): 
            
            # Use a dummy color for creation, as presenter is now initialized
            pre_color = self.presenter.model.core_analyzer.get_slot_color(i)
            
            # Temporary text 
            btn = QPushButton(f" {i} ")
            btn.setCheckable(True) 
            btn.setProperty("slot_id", i)
            # This connection is safe now that self.presenter is initialized in __init__
            btn.clicked.connect(lambda is_checked, idx=i, btn=btn: self.presenter.handle_memory_slot_click(idx, btn, is_checked)) 
            
            btn.setEnabled(False)
            
            btn.setStyleSheet(self.get_stylesheet_for_button()) 
            btn.setProperty("slot_color", pre_color) 
            
            row.addWidget(btn, 1) 
            self.memory_buttons.append(btn)
        
        return row

    def create_library_row(self):
        row = QHBoxLayout()
        row.setSpacing(8)
        row.setContentsMargins(0, 0, 0, 0)

        # CRITICAL FIX 2: Store QLabel reference for localization
        self.label_available_libraries = QLabel(f"<b>TITLE_AVAILABLE_LIBRARIES</b>")
        self.label_available_libraries.setStyleSheet("color: #D8DEE9; font-size: 13pt;")
        row.addWidget(self.label_available_libraries, 0) 

        self.library_buttons = []
        # We must iterate from 1 to 15, assuming self.presenter.LIBRARY_SLOTS is 15.
        for i in range(15):
            lib_id = i + 1
            # Temporary text
            btn = QPushButton(str(lib_id))
            btn.setProperty("library_index", lib_id) # Store ID (1-based)
            # This connection is safe now that self.presenter is initialized in __init__
            btn.clicked.connect(lambda _, lid=lib_id, btn=btn: self.presenter.handle_library_file_click(lid, btn))
            
            btn.setEnabled(False)
            
            btn.setStyleSheet(self.get_stylesheet_for_button()) 
            
            # Placeholder color
            pre_color = self.presenter.model.core_analyzer.get_library_color(lib_id)
            btn.setProperty("lib_color", pre_color) 
            
            row.addWidget(btn, 1)
            self.library_buttons.append(btn)
            
        return row

    def create_utility_row(self):
        row = QHBoxLayout()
        row.setSpacing(12)
        row.setContentsMargins(0, 0, 0, 0)

        buttons = [
            # Connections are safe now that self.presenter is initialized
            ("BUTTON_SAVE_MEMORY", self.presenter.toggle_save_mode),
            ("BUTTON_DISPLAY_DATA", self.presenter.toggle_display_mode),
            ("BUTTON_PEAK_HOLD", self.presenter.toggle_peak_hold),
            ("BUTTON_SAVE_LIBRARY", self.presenter.toggle_library_save_mode),
            ("BUTTON_LOAD_LIBRARY", self.presenter.toggle_library_load_mode),
            ("BUTTON_ADVANCED", self.show_advanced_controls_dialog), 
            ("BUTTON_HELP", self.presenter.show_help_viewer),
            ("BUTTON_APPLICATIONS", self.presenter.show_help_viewer), # Mapped to show_help_viewer, presenter decides content
        ]
        
        self.utility_buttons = {}

        for key, func in buttons:
            # CRITICAL FIX 3: Use raw key as temporary text. Text will be updated in update_ui_texts.
            btn = QPushButton(key)
            btn.setFixedSize(115, 62)
            btn.clicked.connect(func)
            row.addWidget(btn, 1)
            self.utility_buttons[key] = btn 
            # Store default style for later restoration
            btn.setProperty("default_style", self.get_stylesheet_for_button())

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
        self.btn_start_stop.clicked.connect(self.presenter.toggle_audio_stream)
        # Store default style for later restoration
        self.btn_start_stop.setProperty("default_style", self.get_stylesheet_for_button())
        row.addWidget(self.btn_start_stop, 1)

        # CRITICAL FIX 3: Use raw key as temporary text.
        self.btn_toggle_controls = QPushButton(self.presenter.t("BUTTON_HIDE_CONTROLS")) 
        self.btn_toggle_controls.setFixedSize(135, 62)
        self.btn_toggle_controls.clicked.connect(self.toggle_right_panel)
        self.utility_buttons["BUTTON_HIDE_CONTROLS"] = self.btn_toggle_controls 
        row.addWidget(self.btn_toggle_controls, 1)

        # We must call the populator here immediately so the dropdown isn't empty on first draw
        QTimer.singleShot(0, self.populate_language_dropdown) 

        return row
    
    def toggle_right_panel(self):
        """Toggles the visibility of the right control panel."""
        is_visible = self.right_panel.isVisible()
        self.right_panel.setVisible(not is_visible)
        
        # Update button text
        new_text = self.presenter.t("BUTTON_SHOW_CONTROLS" if is_visible else "BUTTON_HIDE_CONTROLS").replace(" ", "\n")
        self.btn_toggle_controls.setText(new_text)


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
        
        mem_data = self.presenter.model.core_analyzer.get_memory_slot(slot_id)
        # Use the saved color from memory, or fallback to the initial slot color
        plot_color_hex = mem_data.get('color', sender_btn.property("slot_color")) if mem_data else sender_btn.property("slot_color")
        
        if is_on:
            # Apply weighting (display-only — stored data unchanged)
            xf_disp    = data['spectrum'][0]
            y_raw_disp = data['spectrum'][1]
            y_display  = apply_weighting(
                np.asarray(xf_disp),
                np.asarray(y_raw_disp),
                getattr(self, 'current_weighting', 'None')
            )
            plot_line = self.plot_widget.plot(
                xf_disp, y_display,
                pen=pg.mkPen(color=plot_color_hex, width=2)
            )
            # 3. Multiple saved memory signatures may be displayed
            self.plotted_memories[slot_id] = plot_line
            
            # 1. click on saved signature it Lights (Apply checked style)
            text_color = self.get_text_color_for_background(plot_color_hex)
            sender_btn.setStyleSheet(f"background-color: {plot_color_hex}; color: {text_color}; border: 3px solid #ECEFF4;") 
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

    def export_library_to_wmb(self, library_id):
        """Export first 5 memories from library to .wmb file"""
        
        # Get library data
        lib_data = self.model.core_analyzer.get_library_signature(library_id)
        
        if not lib_data:
            self.view.log_message(f"❌ Library L{library_id} is empty")
            return
        
        # Get library name
        lib_name = lib_data.get('title', f'Library_{library_id}')
        
        # Get memories
        available_memories = lib_data.get('memories', {})
        if not available_memories:
            self.view.log_message(f"❌ Library L{library_id} has no memories")
            return
        
        # Collect first 5 memories
        memories = []
        for slot in range(1, 6):
            if slot in available_memories:
                mem = available_memories[slot]
                memories.append(mem)
        
        if not memories:
            self.view.log_message(f"❌ No memories to export")
            return
        
        # Ask for filename
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        
        default_filename = f"{lib_name.replace(' ', '_')}_First5.wmb"
        filename, _ = QFileDialog.getSaveFileName(
            self.view,
            "Export Memory Bank",
            default_filename,
            "WardScope Files (*.wmb *.wsp);;All Files (*.*)"
        )
        
        if not filename:
            return
        
        if not filename.endswith('.wmb'):
            filename += '.wmb'
        
        # Export
        handler = WMBHandler()
        success = handler.export_bank(
            memories=memories,
            bank_name=lib_name,
            output_path=filename,
            description=lib_data.get('description', '')
        )
        
        if success:
            self.view.log_message(f"✅ Exported {len(memories)} memories to {filename}")
            
            msg = QMessageBox(self.view)
            msg.setIcon(QMessageBox.Information)
            msg.setWindowTitle("Export Successful")
            msg.setText(f"Exported {len(memories)} memories")
            msg.setInformativeText(f"File: {filename}\n\nReady for mobile!")
            msg.exec()
        else:
            self.view.log_message(f"❌ Export failed: {handler.last_error}")
 
    def import_wmb_to_library(self, library_id=None):
        """Import .wmb file to library"""
        
        # Select file
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        
        filename, _ = QFileDialog.getOpenFileName(
            self.view,
            "Import Memory Bank",
            "",
            "WardScope Files (*.wmb *.wsp);;All Files (*.*)"
        )
        
        if not filename:
            return
        
        # Import
        handler = WMBHandler()
        bank_data = handler.import_bank(filename)
        
        if not bank_data:
            self.view.log_message(f"❌ Import failed: {handler.last_error}")
            return
        
        # Get bank info
        bank_name = bank_data['bank_info']['name']
        memory_count = len(bank_data['memories'])
        
        # If no library specified, ask user
        if library_id is None:
            library_id = self._select_library_for_import(bank_name, memory_count)
            if library_id is None:
                return
        
        # Load memories
        for mem in bank_data['memories']:
            slot_id = mem['slot']
            self.model.core_analyzer.memory_data[slot_id] = mem
            self.model.core_analyzer.memory_slot_availability[slot_id] = True
        
        # Save library
        self.model.core_analyzer.save_library_signature(
            library_id,
            bank_name,
            bank_data['bank_info'].get('description', ''),
            None,
            '#88C0D0'
        )
        
        # Refresh UI
        self.view.refresh_library_slot_ui(library_id)
        self.view.refresh_memory_slot_ui()
        
        self.view.log_message(f"✅ Imported '{bank_name}' ({memory_count} memories) to Library L{library_id}")
        
        msg = QMessageBox(self.view)
        msg.setIcon(QMessageBox.Information)
        msg.setWindowTitle("Import Successful")
        msg.setText(f"Imported '{bank_name}'")
        msg.setInformativeText(f"{memory_count} memories loaded into Library L{library_id}")
        msg.exec()

    def _select_library_for_import(self, bank_name, memory_count):
        """Show dialog to select library for import"""
        
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton
        
        dialog = QDialog(self.view)
        dialog.setWindowTitle("Select Library")
        dialog.resize(400, 300)
        
        layout = QVBoxLayout(dialog)
        
        label = QLabel(f"Import '{bank_name}' ({memory_count} memories)\n\nSelect target library:")
        layout.addWidget(label)
        
        selected = [None]
        
        for i in range(1, 16):
            lib_data = self.model.core_analyzer.get_library_signature(i)
            if lib_data:
                btn_text = f"L{i}: {lib_data['title']}"
            else:
                btn_text = f"L{i}: Empty"
            
            btn = QPushButton(btn_text)
            btn.clicked.connect(lambda checked, lib_id=i: (
                selected.__setitem__(0, lib_id),
                dialog.accept()
            ))
            layout.addWidget(btn)
        
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(dialog.reject)
        layout.addWidget(cancel_btn)
        
        if dialog.exec() == QDialog.Accepted:
            return selected[0]
        return None
    
    # ========================================================================
    # WSP FILE IMPORT/EXPORT METHODS (Mobile ↔ PC Compatibility)
    # ========================================================================
    
    def import_wsp_to_memory(self, slot_id: int, wsp_file_path: str):
        """
        Import a .wsp file into a memory slot.
        
        Args:
            slot_id: Target memory slot (1-15)
            wsp_file_path: Path to .wsp file
            
        Returns:
            (success: bool, message: str)
        """
        # Import WSP file
        wsp_data = self.wsp_handler.import_project(wsp_file_path)
        
        if not wsp_data:
            return False, f"Import failed: {self.wsp_handler.last_error}"
        
        # Convert to memory format
        memory_data = self.wsp_handler.convert_to_memory_format(wsp_data)
        
        # Store in CoreAnalyzer
        self.model.core_analyzer.memory_data[slot_id] = memory_data
        self.model.core_analyzer.memory_slot_availability[slot_id] = True
        
        # Refresh UI
        if hasattr(self.view, 'refresh_memory_slot_ui'):
            self.view.refresh_memory_slot_ui()
        
        return True, f"Imported '{memory_data['title']}' to Memory {slot_id}"
    
    def export_memory_to_wsp(self, slot_id: int, output_path: str, copy_media: bool = True):
        """
        Export a memory slot to .wsp file.
        
        Args:
            slot_id: Memory slot to export (1-15)
            output_path: Where to save the .wsp file
            copy_media: If True, copy media files to output folder
            
        Returns:
            (success: bool, message: str)
        """
        # Get memory data
        memory_data = self.model.core_analyzer.get_memory_slot(slot_id)
        
        if not memory_data:
            return False, f"Memory slot {slot_id} is empty"
        
        # Export using WSP handler
        success = self.wsp_handler.export_project(memory_data, output_path, copy_media)
        
        if success:
            return True, f"Exported Memory {slot_id} to {output_path}"
        else:
            return False, f"Export failed: {self.wsp_handler.last_error}"
    
    def check_memory_missing_media(self, slot_id: int):
        """
        Check if any media files are missing for a memory slot.
        
        Returns:
            Dict with missing files: {'missing_photos': [], 'missing_videos': [], 'missing_audio': []}
        """
        memory_data = self.model.core_analyzer.get_memory_slot(slot_id)
        
        if not memory_data:
            return {'missing_photos': [], 'missing_videos': [], 'missing_audio': []}
        
        # Create temporary WSP structure for checking
        wsp_data = {'memory': memory_data}
        
        return self.wsp_handler.check_media_files_exist(wsp_data)


