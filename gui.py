import sys
import os
import json
import hashlib
import subprocess
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QLabel, QLineEdit, QPushButton, QStackedWidget, QFrame, 
                             QHBoxLayout, QTextEdit, QListWidget, QMessageBox, QDialog, QFormLayout, QListWidgetItem,
                             QGraphicsBlurEffect)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont

# Constants
MOUNT_POINT = "mount_point"
LOG_FILE = "ironvault_live.log"
CONFIG_FILE = "pulse_config.json"

def hash_data(data):
    return hashlib.sha256(data.encode()).hexdigest()

class PulseGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Pulse - Premium Control Center")
        self.setFixedSize(900, 650)
        
        # True Premium Slate & Indigo Enterprise Styling
        self.setStyleSheet("""
            QMainWindow { background-color: #0B0F19; }
            QMessageBox, QDialog { background-color: #111827; color: #F8FAFC; }
            QLabel { color: #F8FAFC; font-family: 'Segoe UI', system-ui, sans-serif; }
            QScrollBar:vertical { background: #0B0F19; width: 10px; }
            QScrollBar::handle:vertical { background: #334155; border-radius: 5px; }
            QScrollBar::handle:vertical:hover { background: #475569; }
        """)
        
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        
        # Initialize Screens
        self.init_setup_screen()
        self.init_login_screen()
        self.init_dashboard()
        
        self.stack.addWidget(self.setup_widget)     # Index 0
        self.stack.addWidget(self.login_widget)     # Index 1
        self.stack.addWidget(self.dashboard_widget) # Index 2
        
        # Ransomware and Overlay State
        self.is_in_ransomware_mode = False
        self.init_overlay()
        
        # Check if setup is needed
        if os.path.exists(CONFIG_FILE):
            self.stack.setCurrentIndex(1) # Go to Login
        else:
            self.stack.setCurrentIndex(0) # Go to Setup
            
        # Timers for Background Tasks
        self.log_timer = QTimer()
        self.log_timer.timeout.connect(self.update_live_logs)
        self.last_log_size = 0
        
        self.file_timer = QTimer()
        self.file_timer.timeout.connect(self.update_file_list)

    # ==========================================
    # SCREEN 1: SETUP SCREEN (First Time)
    # ==========================================
    def init_setup_screen(self):
        self.setup_widget = QWidget()
        layout = QVBoxLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(15)
        
        title = QLabel("P U L S E")
        title.setStyleSheet("font-size: 40px; font-weight: bold; color: #3B82F6; letter-spacing: 8px;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        subtitle = QLabel("SECURE INITIALIZATION")
        subtitle.setStyleSheet("font-size: 13px; color: #94A3B8; letter-spacing: 2px;")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.set_user = QLineEdit()
        self.set_user.setPlaceholderText("Create Username")
        self.set_user.setStyleSheet(self._input_style())
        
        self.set_pass = QLineEdit()
        self.set_pass.setPlaceholderText("Create Master Password")
        self.set_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.set_pass.setStyleSheet(self._input_style())
        
        setup_btn = QPushButton("Initialize Secure Vault")
        setup_btn.setFixedWidth(300)
        setup_btn.setStyleSheet(self._btn_style())
        setup_btn.clicked.connect(self.perform_setup)
        
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(30)
        layout.addWidget(self.set_user, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.set_pass, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addSpacing(10)
        layout.addWidget(setup_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        self.setup_widget.setLayout(layout)

    def perform_setup(self):
        u, p = self.set_user.text(), self.set_pass.text()
        if len(u) < 3 or len(p) < 4:
            QMessageBox.warning(self, "Error", "Username/Password too short!")
            return
        
        data = {"user": hash_data(u), "pass": hash_data(p)}
        with open(CONFIG_FILE, "w") as f:
            json.dump(data, f)
            
        QMessageBox.information(self, "Success", "Vault Initialized! Please Login.")
        self.stack.setCurrentIndex(1)

    # ==========================================
    # SCREEN 2: LOGIN SCREEN
    # ==========================================
    def init_login_screen(self):
        self.login_widget = QWidget()
        layout = QVBoxLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(15)
        
        title = QLabel("P U L S E")
        title.setStyleSheet("font-size: 40px; font-weight: bold; color: #3B82F6; letter-spacing: 8px;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        subtitle = QLabel("ENTERPRISE ENCRYPTION ENGINE")
        subtitle.setStyleSheet("font-size: 12px; color: #94A3B8; letter-spacing: 2px;")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.log_user = QLineEdit()
        self.log_user.setPlaceholderText("Username")
        self.log_user.setStyleSheet(self._input_style())
        
        self.log_pass = QLineEdit()
        self.log_pass.setPlaceholderText("Master Password")
        self.log_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.log_pass.setStyleSheet(self._input_style())
        
        login_btn = QPushButton("Decrypt & Mount")
        login_btn.setFixedWidth(300)
        login_btn.setStyleSheet(self._btn_style())
        login_btn.clicked.connect(self.authenticate)
        
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(30)
        layout.addWidget(self.log_user, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.log_pass, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addSpacing(10)
        layout.addWidget(login_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        self.login_widget.setLayout(layout)

    def authenticate(self):
        try:
            with open(CONFIG_FILE, "r") as f:
                data = json.load(f)
            
            if hash_data(self.log_user.text()) == data["user"] and hash_data(self.log_pass.text()) == data["pass"]:
                self.log_pass.setText("")
                
                # ---> YEH LINES ADD KARNI HAIN <---
                # Fast-forward log reader to the end of the file so old attacks are ignored
                if os.path.exists(LOG_FILE):
                    self.last_log_size = os.path.getsize(LOG_FILE)
                else:
                    self.last_log_size = 0
                # ----------------------------------
                
                self.trigger_fuse_command("CMD_UNLOCK")
                self.log_timer.start(1000)
                self.file_timer.start(2000)
                self.stack.setCurrentIndex(2)
            else:
                QMessageBox.critical(self, "Auth Failed", "Invalid Credentials!")
        except Exception as e:
            QMessageBox.critical(self, "Error", "Config file corrupted or missing!")

    # ==========================================
    # SCREEN 3: DASHBOARD
    # ==========================================
    def init_dashboard(self):
        self.dashboard_widget = QWidget()
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(24, 24, 24, 24)
        main_layout.setSpacing(20)
        
        # --- Top Header & Controls ---
        top_layout = QHBoxLayout()
        
        header_frame = QFrame()
        header_frame.setStyleSheet("background: #111827; border-radius: 8px; border: 1px solid #1E293B;")
        header_layout = QHBoxLayout(header_frame)
        header_label = QLabel("🔵 SYSTEM ONLINE  |  AES-128 SECURED")
        header_label.setStyleSheet("font-size: 13px; font-weight: bold; color: #3B82F6; border: none;")
        header_layout.addWidget(header_label)
        
        sync_btn = QPushButton("☁️ Cloud Sync")
        sync_btn.setStyleSheet(self._btn_style(bg="#1E293B", fg="#F8FAFC", hover="#334155"))
        sync_btn.clicked.connect(self.sync_to_cloud)
        
        restore_btn = QPushButton("⬇️ Cloud Restore")
        restore_btn.setStyleSheet(self._btn_style(bg="#1E293B", fg="#F8FAFC", hover="#334155"))
        restore_btn.clicked.connect(self.restore_from_cloud)
        
        settings_btn = QPushButton("⚙️ Credentials")
        settings_btn.setStyleSheet(self._btn_style(bg="#1E293B", fg="#F8FAFC", hover="#334155"))
        settings_btn.clicked.connect(self.change_credentials)

        top_layout.addWidget(header_frame, stretch=4)
        top_layout.addSpacing(10)
        top_layout.addWidget(sync_btn, stretch=1)
        top_layout.addWidget(restore_btn, stretch=1)
        top_layout.addWidget(settings_btn, stretch=1)
        main_layout.addLayout(top_layout)
        
        # --- Middle Layout (Files + Logs) ---
        mid_layout = QHBoxLayout()
        mid_layout.setSpacing(20)
        
        # 1. File Viewer Box
        file_frame = QFrame()
        file_frame.setStyleSheet("background: #111827; border-radius: 12px; border: 1px solid #1E293B;")
        file_layout = QVBoxLayout(file_frame)
        file_layout.setSpacing(12)
        
        file_title = QLabel("Vault Contents")
        file_title.setStyleSheet("font-weight: 600; color: #F8FAFC; font-size: 15px; border: none;")
        
        self.file_list = QListWidget()
        # Premium styling that prevents deselection bug when losing focus
        self.file_list.setStyleSheet("""
            QListWidget { background: #0B0F19; border-radius: 8px; border: 1px solid #1E293B; padding: 5px; color: #F8FAFC; font-size: 13px; outline: none; }
            QListWidget::item { padding: 8px; border-radius: 6px; margin-bottom: 2px; }
            QListWidget::item:hover { background: #1E293B; }
            QListWidget::item:selected { background: #3B82F6; color: #FFFFFF; }
            QListWidget::item:selected:!active { background: #3B82F6; color: #FFFFFF; }
            QListWidget::indicator { width: 16px; height: 16px; border: 1px solid #94A3B8; border-radius: 4px; }
            QListWidget::indicator:checked { background-color: #3B82F6; border: 1px solid #3B82F6; }
        """)
        
        # Connect click events for Checkbox logic
        self.file_list.itemClicked.connect(self.on_item_clicked)
        self.file_list.itemDoubleClicked.connect(self.on_item_double_clicked)
        
        # File Action Buttons
        file_actions_layout = QHBoxLayout()
        create_file_btn = QPushButton("Create")
        create_file_btn.setStyleSheet(self._btn_style(bg="#10B981", fg="#FFFFFF", hover="#059669"))
        create_file_btn.clicked.connect(self.create_file_dialog)
        
        read_file_btn = QPushButton("👁️ Read")
        read_file_btn.setStyleSheet(self._btn_style(bg="#3B82F6", fg="#FFFFFF", hover="#2563EB"))
        read_file_btn.clicked.connect(self.read_file_dialog)
        
        edit_file_btn = QPushButton("✏️ Edit")
        edit_file_btn.setStyleSheet(self._btn_style(bg="#6366F1", fg="#FFFFFF", hover="#4F46E5"))
        edit_file_btn.clicked.connect(self.edit_file_dialog)
        
        file_actions_layout.addWidget(create_file_btn)
        file_actions_layout.addWidget(read_file_btn)
        file_actions_layout.addWidget(edit_file_btn)
        
        file_layout.addWidget(file_title)
        file_layout.addWidget(self.file_list)
        file_layout.addLayout(file_actions_layout)
        mid_layout.addWidget(file_frame, stretch=4)
        
        # 2. Logs Box
        log_frame = QFrame()
        log_frame.setStyleSheet("background: #111827; border-radius: 12px; border: 1px solid #1E293B;")
        log_layout = QVBoxLayout(log_frame)
        
        log_title = QLabel("System Activity Log")
        log_title.setStyleSheet("font-weight: 600; color: #F8FAFC; font-size: 15px; border: none;")
        
        self.log_viewer = QTextEdit()
        self.log_viewer.setReadOnly(True)
        self.log_viewer.setStyleSheet("background: #0B0F19; border: 1px solid #1E293B; border-radius: 8px; padding: 10px; color: #94A3B8; font-size: 11px; font-family: 'Consolas', monospace;")
        
        log_layout.addWidget(log_title)
        log_layout.addWidget(self.log_viewer)
        mid_layout.addWidget(log_frame, stretch=5)
        
        main_layout.addLayout(mid_layout)
        
        # --- Footer (Lock Button) ---
        self.lock_btn = QPushButton("Engage Secure Lockdown")
        self.lock_btn.setStyleSheet(self._btn_style(bg="#EF4444", fg="white", hover="#DC2626"))
        self.lock_btn.setFixedHeight(45)
        self.lock_btn.clicked.connect(self.lock_vault)
        main_layout.addWidget(self.lock_btn)
        
        self.dashboard_widget.setLayout(main_layout)

    # ==========================================
    # OVERLAY & BLUR LOGIC
    # ==========================================
    def init_overlay(self):
        # Blur Effect for the Dashboard
        self.blur_effect = QGraphicsBlurEffect()
        self.blur_effect.setBlurRadius(15)
        self.stack.setGraphicsEffect(self.blur_effect)
        self.blur_effect.setEnabled(False)
        
        # Full Screen Overlay Widget
        self.overlay_widget = QWidget(self)
        self.overlay_widget.hide()
        
        overlay_layout = QVBoxLayout(self.overlay_widget)
        overlay_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.overlay_title = QLabel("SYSTEM LOCKED")
        self.overlay_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.overlay_pass = QLineEdit()
        self.overlay_pass.setPlaceholderText("Enter Master Password to Unlock")
        self.overlay_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.overlay_pass.setStyleSheet(self._input_style(width="350px"))
        self.overlay_pass.returnPressed.connect(self.unlock_from_overlay)
        
        self.overlay_btn = QPushButton("VERIFY & UNLOCK")
        self.overlay_btn.setFixedWidth(350)
        self.overlay_btn.clicked.connect(self.unlock_from_overlay)
        
        overlay_layout.addWidget(self.overlay_title)
        overlay_layout.addSpacing(20)
        overlay_layout.addWidget(self.overlay_pass, alignment=Qt.AlignmentFlag.AlignCenter)
        overlay_layout.addWidget(self.overlay_btn, alignment=Qt.AlignmentFlag.AlignCenter)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'overlay_widget'):
            self.overlay_widget.resize(self.size())

    def unlock_from_overlay(self):
        try:
            with open(CONFIG_FILE, "r") as f:
                data = json.load(f)
            
            if hash_data(self.overlay_pass.text()) == data["pass"]:
                self.overlay_pass.setText("")
                self.is_in_ransomware_mode = False
                self.overlay_widget.hide()
                self.blur_effect.setEnabled(False)
                
                self.trigger_fuse_command("CMD_UNLOCK")
                self.log_timer.start(1000)
                self.file_timer.start(2000)
            else:
                QMessageBox.warning(self, "Access Denied", "Invalid Password!")
        except Exception as e:
            QMessageBox.critical(self, "Error", "Config file missing!")

    # ==========================================
    # FILE CHECKBOX LOGIC
    # ==========================================
    def on_item_clicked(self, item):
        # Single click checks the box
        item.setCheckState(Qt.CheckState.Checked)

    def on_item_double_clicked(self, item):
        # Double click unchecks the box
        item.setCheckState(Qt.CheckState.Unchecked)
        self.file_list.clearSelection()

    def get_selected_filename(self):
        # 1. Prefer items that are Checked by the user
        for i in range(self.file_list.count()):
            item = self.file_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                return item.text().replace("📄 ", "").strip()
        
        # 2. Fallback to just highlighted/selected item
        selected = self.file_list.selectedItems()
        if selected:
            return selected[0].text().replace("📄 ", "").strip()
        return None

    # ==========================================
    # DASHBOARD ACTIONS (FILES & CLOUD)
    # ==========================================
    def create_file_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Create New Encrypted File")
        dialog.setFixedSize(500, 400)
        layout = QVBoxLayout(dialog)
        
        name_input = QLineEdit()
        name_input.setPlaceholderText("Filename (e.g. secure_data.txt)")
        name_input.setStyleSheet(self._input_style(width="100%"))
        
        content_input = QTextEdit()
        content_input.setPlaceholderText("Enter file contents here...")
        content_input.setStyleSheet("background: #0B0F19; color: #F8FAFC; border: 1px solid #1E293B; border-radius: 6px; padding: 10px;")
        
        save_btn = QPushButton("Encrypt & Save")
        save_btn.setStyleSheet(self._btn_style())
        save_btn.clicked.connect(lambda: self.save_file(name_input.text(), content_input.toPlainText(), dialog))
        
        layout.addWidget(QLabel("New File Details:", styleSheet="color: #94A3B8; font-weight: bold;"))
        layout.addWidget(name_input)
        layout.addWidget(content_input)
        layout.addWidget(save_btn)
        dialog.exec()

    def read_file_dialog(self):
        filename = self.get_selected_filename()
        if not filename:
            QMessageBox.warning(self, "No Selection", "Please check/select a file from the list to read.")
            return
            
        path = os.path.join(MOUNT_POINT, filename)
        try:
            with open(path, "r") as f:
                current_content = f.read()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not read file. Is Vault locked?\n{e}")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle(f"Viewing: {filename}")
        dialog.setFixedSize(550, 450)
        layout = QVBoxLayout(dialog)
        
        info_label = QLabel(f"Read-Only Mode: {filename}")
        info_label.setStyleSheet("font-weight: 600; color: #3B82F6;")
        
        content_viewer = QTextEdit()
        content_viewer.setPlainText(current_content)
        content_viewer.setReadOnly(True)
        content_viewer.setStyleSheet("background: #0B0F19; color: #94A3B8; border: 1px solid #1E293B; border-radius: 6px; padding: 15px; font-size: 13px;")
        
        close_btn = QPushButton("Close")
        close_btn.setStyleSheet(self._btn_style(bg="#1E293B", hover="#334155"))
        close_btn.clicked.connect(dialog.accept)
        
        layout.addWidget(info_label)
        layout.addWidget(content_viewer)
        layout.addWidget(close_btn)
        dialog.exec()

    def edit_file_dialog(self):
        filename = self.get_selected_filename()
        if not filename:
            QMessageBox.warning(self, "No Selection", "Please check/select a file from the list to edit.")
            return
            
        path = os.path.join(MOUNT_POINT, filename)
        try:
            with open(path, "r") as f:
                current_content = f.read()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not read file. Is Vault locked?\n{e}")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle(f"Editing: {filename}")
        dialog.setFixedSize(550, 450)
        layout = QVBoxLayout(dialog)
        
        info_label = QLabel(f"Modifying File: {filename}")
        info_label.setStyleSheet("font-weight: 600; color: #6366F1;")
        
        content_input = QTextEdit()
        content_input.setPlainText(current_content)
        content_input.setStyleSheet("background: #0B0F19; color: #F8FAFC; border: 1px solid #3B82F6; border-radius: 6px; padding: 15px; font-size: 13px;")
        
        save_btn = QPushButton("Save & Re-Encrypt")
        save_btn.setStyleSheet(self._btn_style(bg="#6366F1", hover="#4F46E5"))
        
        def update_file():
            new_content = content_input.toPlainText()
            try:
                # FUSE Smart Overwrite: Delete first to prevent Truncate/Read-Only errors
                if os.path.exists(path):
                    os.remove(path)
                with open(path, "w") as f:
                    f.write(new_content)
                QMessageBox.information(self, "Success", "File modified and re-encrypted successfully!")
                dialog.accept()
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to save changes.\n{e}")

        save_btn.clicked.connect(update_file)
        
        layout.addWidget(info_label)
        layout.addWidget(content_input)
        layout.addWidget(save_btn)
        dialog.exec()

    def save_file(self, filename, content, dialog):
        if not filename: return
        path = os.path.join(MOUNT_POINT, filename)
        try:
            # FUSE Smart Overwrite: Delete first to prevent Truncate/Read-Only errors
            if os.path.exists(path):
                os.remove(path)
            with open(path, "w") as f:
                f.write(content)
            QMessageBox.information(self, "Success", "File encrypted and saved!")
            dialog.accept()
            self.update_file_list()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not write file. Is Vault locked?\n{e}")

    def sync_to_cloud(self):
        local_folder = ".backend_storage" 
        cloud_target = "gdrive:PulseFS-Backup" 
        
        QMessageBox.information(self, "Syncing", "Syncing encrypted vault to Google Drive... Please wait.")
        
        try:
            subprocess.run(
                ["rclone", "sync", local_folder, cloud_target], 
                capture_output=True, 
                text=True, 
                check=True
            )
            QMessageBox.information(self, "Success", "All encrypted data safely synced to Cloud!")
            
        except subprocess.CalledProcessError as e:
            QMessageBox.critical(self, "Sync Failed", f"Make sure rclone is configured.\nError: {e.stderr}")

    def restore_from_cloud(self):
        local_folder = ".backend_storage" 
        cloud_target = "gdrive:PulseFS-Backup" 
        
        confirm = QMessageBox.question(self, "Confirm Restore", "This will overwrite your local vault with the cloud backup. Are you sure?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        
        if confirm == QMessageBox.StandardButton.Yes:
            QMessageBox.information(self, "Restoring", "Pulling encrypted vault from Google Drive... Please wait.")
            
            try:
                # Command is inverted: rclone sync cloud local
                subprocess.run(
                    ["rclone", "sync", cloud_target, local_folder], 
                    capture_output=True, 
                    text=True, 
                    check=True
                )
                QMessageBox.information(self, "Success", "All encrypted data safely restored from Cloud!")
                self.update_file_list()
                
            except subprocess.CalledProcessError as e:
                QMessageBox.critical(self, "Restore Failed", f"Make sure rclone is configured.\nError: {e.stderr}")

    def change_credentials(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Update Credentials")
        layout = QFormLayout(dialog)
        
        u_in = QLineEdit(); u_in.setStyleSheet(self._input_style(width="250px"))
        p_in = QLineEdit(); p_in.setEchoMode(QLineEdit.EchoMode.Password); p_in.setStyleSheet(self._input_style(width="250px"))
        
        save_btn = QPushButton("Update Credentials")
        save_btn.setStyleSheet(self._btn_style())
        
        def save_new_creds():
            if len(u_in.text()) < 3 or len(p_in.text()) < 4:
                QMessageBox.warning(dialog, "Error", "Credentials too short!")
                return
            with open(CONFIG_FILE, "w") as f:
                json.dump({"user": hash_data(u_in.text()), "pass": hash_data(p_in.text())}, f)
            QMessageBox.information(self, "Updated", "Credentials updated. Please remember them!")
            dialog.accept()
            
        save_btn.clicked.connect(save_new_creds)
        layout.addRow(QLabel("New Username:"), u_in)
        layout.addRow(QLabel("New Password:"), p_in)
        layout.addWidget(save_btn)
        dialog.exec()

    # ==========================================
    # BACKGROUND WORKERS & SECURITY
    # ==========================================
    def update_live_logs(self):
        if not os.path.exists(LOG_FILE): return
        current_size = os.path.getsize(LOG_FILE)
        
        if current_size > self.last_log_size:
            with open(LOG_FILE, "r") as f:
                f.seek(self.last_log_size)
                new_logs = f.read()
                self.log_viewer.append(new_logs.strip())
                
                # --- RANSOMWARE DETECTION TRIGGER ---
                if "RANSOMWARE BEHAVIOR DETECTED" in new_logs and not self.is_in_ransomware_mode:
                    self.is_in_ransomware_mode = True
                    self.trigger_ransomware_alert()
                    
            self.last_log_size = current_size
            self.log_viewer.verticalScrollBar().setValue(self.log_viewer.verticalScrollBar().maximum())

    def trigger_ransomware_alert(self):
        self.lock_vault(ransomware=True)

    def update_file_list(self):
        try:
            files = os.listdir(MOUNT_POINT)
            
            # Save currently checked items so they don't get unselected on timer refresh
            checked_files = []
            for i in range(self.file_list.count()):
                item = self.file_list.item(i)
                if item.checkState() == Qt.CheckState.Checked:
                    checked_files.append(item.text())
            
            self.file_list.clear()
            for f in files:
                if not f.startswith("CMD_") and not f.startswith("."):
                    item_text = f"📄 {f}"
                    item = QListWidgetItem(item_text)
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    
                    # Restore checkbox state if it was checked before
                    if item_text in checked_files:
                        item.setCheckState(Qt.CheckState.Checked)
                        item.setSelected(True)
                    else:
                        item.setCheckState(Qt.CheckState.Unchecked)
                        
                    self.file_list.addItem(item)
                    
        except PermissionError:
            self.file_list.clear()
            self.file_list.addItem("[ SECURELY LOCKED ]")
        except Exception:
            pass

    def lock_vault(self, ransomware=False):
        self.trigger_fuse_command("CMD_LOCK")
        self.log_timer.stop()
        self.file_timer.stop()
        self.file_list.clear()
        
        # Apply Blur & Show Overlay
        self.blur_effect.setEnabled(True)
        self.overlay_widget.show()
        self.overlay_widget.raise_() # Bring to front
        
        if ransomware:
            self.overlay_widget.setStyleSheet("background-color: rgba(50, 0, 0, 220);")
            self.overlay_title.setStyleSheet("font-size: 40px; font-weight: bold; color: #EF4444; letter-spacing: 4px;")
            self.overlay_title.setText("!!! RANSOMWARE DETECTED !!!\nSYSTEM IN LOCKDOWN")
            self.overlay_btn.setStyleSheet(self._btn_style(bg="#EF4444", fg="white", hover="#DC2626"))
        else:
            self.overlay_widget.setStyleSheet("background-color: rgba(11, 15, 25, 200);")
            self.overlay_title.setStyleSheet("font-size: 40px; font-weight: bold; color: #3B82F6; letter-spacing: 4px;")
            self.overlay_title.setText("SYSTEM LOCKED")
            self.overlay_btn.setStyleSheet(self._btn_style(bg="#3B82F6", fg="white", hover="#2563EB"))

    def trigger_fuse_command(self, cmd_file):
        try:
            path = os.path.join(MOUNT_POINT, cmd_file)
            with open(path, "r") as f: f.read()
        except: pass

    # ==========================================
    # STYLING HELPERS
    # ==========================================
    def _input_style(self, width="300px"):
        return f"""
            QLineEdit {{
                background-color: #0B0F19; border: 1px solid #1E293B; 
                border-radius: 6px; padding: 12px; font-size: 14px; width: {width}; color: #F8FAFC;
            }}
            QLineEdit:focus {{ border: 1px solid #3B82F6; background-color: #111827; }}
        """
    
    def _btn_style(self, bg="#3B82F6", fg="#FFFFFF", hover="#2563EB"):
        return f"""
            QPushButton {{
                background-color: {bg}; color: {fg}; 
                font-weight: bold; padding: 12px 18px; font-size: 13px; 
                border-radius: 6px; border: none;
            }}
            QPushButton:hover {{ background-color: {hover}; }}
            QPushButton:pressed {{ background-color: #1D4ED8; }}
        """

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = PulseGUI()
    window.show()
    sys.exit(app.exec())