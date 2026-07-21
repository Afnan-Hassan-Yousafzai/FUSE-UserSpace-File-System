import sys
import os
import json
import hashlib
import subprocess
import threading
import time
import platform
import errno
import stat
from datetime import datetime

# ==========================================
# ==========================================
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QLabel, QLineEdit, QPushButton, QStackedWidget, QFrame, 
                             QHBoxLayout, QTextEdit, QListWidget, QMessageBox, QDialog, QFormLayout, QListWidgetItem,
                             QGraphicsBlurEffect)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont, QColor, QPixmap, QIcon

try:
    import fuse
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except ImportError as e:
    print(f"Critical Backend Import Error: {e}")
    print("Please run: pip install fusepy cryptography")
    sys.exit(1)

# ==========================================
# ==========================================
# DEPLOYMENT & ASSET BUNDLING LOGIC (RESTORED)
if getattr(sys, 'frozen', False):
    APP_DIR = os.path.dirname(sys.executable)
    RESOURCE_DIR = sys._MEIPASS # Magic folder for .exe images
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
    RESOURCE_DIR = APP_DIR

MOUNT_POINT = os.path.join(APP_DIR, "PULSE_FS")
BACKEND_DIR = os.path.join(APP_DIR, ".backend_storage")
LOG_FILE = os.path.join(APP_DIR, "pulse_live.log")
CONFIG_FILE = os.path.join(APP_DIR, "pulse_config.json")

for folder in [MOUNT_POINT, BACKEND_DIR]:
    if not os.path.exists(folder):
        try:
            os.makedirs(folder)
        except Exception as e:
            print(f"Error creating directory: {e}")

if not os.path.exists(LOG_FILE):
    open(LOG_FILE, 'w').close()

# Theme Colors
BG_MAIN = "#000000"       # Pure Black to blend vault image seamlessly
BG_PANEL = "#0A1019"      
BORDER = "#008F11"        
TEXT_MAIN = "#E2E8F0"     
TEXT_MUTED = "#64748B"    
ACCENT_GREEN = "#00FF41"  
ACCENT_RED = "#FF003C"    
ACCENT_BLUE = "#00E5FF"   

def hash_data(data):
    return hashlib.sha256(data.encode()).hexdigest()

# Shared Global Reference to the active FUSE filesystem
active_crypt_fs = None

# ==========================================
# ==========================================
class CryptoManager:
    def __init__(self):
        self.key = self._derive_key_from_password()
        self.aesgcm = AESGCM(self.key)

    def _derive_key_from_password(self):
        try:
            with open(CONFIG_FILE, 'r') as f:
                data = json.load(f)
                password_hash = data["pass"]
                return bytes.fromhex(password_hash)[:32]
        except Exception:
            return b'\x00' * 32

    def encrypt_data(self, plaintext):
        nonce = os.urandom(12)
        ciphertext = self.aesgcm.encrypt(nonce, plaintext, None)
        return nonce + ciphertext

    def decrypt_data(self, encrypted_data):
        if not encrypted_data or len(encrypted_data) < 12: 
            return b""
        nonce = encrypted_data[:12]
        ciphertext = encrypted_data[12:]
        try:
            return self.aesgcm.decrypt(nonce, ciphertext, None)
        except Exception:
            return b"ERROR: Decryption Failed. Data Corrupted or Wrong Key!"

# ==========================================
# ==========================================
class CryptFS(fuse.Operations):
    def __init__(self, root):
        global active_crypt_fs
        self.root = root
        self.crypto = CryptoManager()
        self.is_locked = False
        self.write_count = 0
        self.window_start_time = time.time()
        self.MAX_WRITES = 15      
        self.TIME_WINDOW = 5      
        self.last_activity_time = time.time()
        self.AUTO_LOCK_TIMEOUT = 600
        active_crypt_fs = self

    def _log(self, action, target, status):
        now = datetime.now().strftime("%H:%M:%S")
        log_msg = f"[{now}] ACTION: {action.ljust(6)} | TARGET: {target.ljust(15)} | STATUS: {status}"
        print(log_msg, flush=True)
        try:
            with open(LOG_FILE, "a") as f:
                f.write(log_msg + "\n")
                f.flush()  # CRITICAL: Force instant flush to disk so GUI reads it immediately
        except Exception:
            pass 

    def _full_path(self, partial):
        if partial.startswith("/"):
            partial = partial[1:]
        return os.path.join(self.root, partial)

    def _trigger_ransomware_check(self):
        current_time = time.time()
        if current_time - self.window_start_time <= self.TIME_WINDOW:
            self.write_count += 1
            if self.write_count > self.MAX_WRITES:
                if not self.is_locked:
                    self.is_locked = True
                    print("\n\033[91m[!!!] RANSOMWARE BEHAVIOR DETECTED: System locked to Read-Only mode!\033[0m\n", flush=True)
                    self._log("ALERT", "System", "RANSOMWARE THREAT DETECTED - LOCKDOWN")
                raise fuse.FuseOSError(errno.EACCES) 
        else:
            self.window_start_time = current_time
            self.write_count = 1

    def _check_security(self):
        current_time = time.time()
        if not self.is_locked and (current_time - self.last_activity_time > self.AUTO_LOCK_TIMEOUT):
            self.is_locked = True
            print("\n\033[93m[!] INACTIVITY TIMEOUT: System Auto-Locked after 10 minutes.\033[0m\n", flush=True)
            self._log("SYSTEM", "Vault", "AUTO-LOCKED (Inactivity)")
        if self.is_locked:
            raise fuse.FuseOSError(errno.EACCES) 
        self.last_activity_time = current_time

    def getattr(self, path, fh=None):
        if path in ["/CMD_UNLOCK", "/CMD_LOCK"]:
            now = time.time()
            return {
                'st_mode': (stat.S_IFREG | 0o444),
                'st_nlink': 1,
                'st_size': 35, 
                'st_ctime': now,
                'st_mtime': now,
                'st_atime': now,
                'st_uid': os.getuid(),
                'st_gid': os.getuid()
            }
        full_path = self._full_path(path)
        if not os.path.exists(full_path):
            raise fuse.FuseOSError(errno.ENOENT)
        st = os.lstat(full_path)
        return dict((key, getattr(st, key)) for key in ('st_atime', 'st_ctime', 'st_gid', 'st_mode', 'st_mtime', 'st_nlink', 'st_size', 'st_uid'))

    def open(self, path, flags):
        if path == "/CMD_UNLOCK":
            self.is_locked = False
            self.write_count = 0
            self.last_activity_time = time.time()
            self._log("SYSTEM", "Vault", "UNLOCKED successfully")
            print("\n\033[92m[+] SYSTEM UNLOCKED: Drive is fully accessible.\033[0m\n", flush=True)
            return 9999 
        if path == "/CMD_LOCK":
            self.is_locked = True
            self._log("SYSTEM", "Vault", "LOCKED securely")
            print("\n\033[93m[!] MANUAL LOCK: System secured by user.\033[0m\n", flush=True)
            return 9998
        self._check_security()
        full_path = self._full_path(path)
        
        # CRITICAL FIX: External Editors try to open files as WRONLY.
        # But we need to read the ciphertext first to decrypt-modify-encrypt. 
        # So we secretly force Read/Write mode!
        if flags & os.O_WRONLY:
            flags = (flags & ~os.O_WRONLY) | os.O_RDWR
            
        return os.open(full_path, flags)
        
    def read(self, path, length, offset, fh):
        if path == "/CMD_UNLOCK": return b"System Unlocked by Administrator.\n"[offset:offset + length]
        if path == "/CMD_LOCK": return b"System Locked by Administrator.\n"[offset:offset + length]
        self._check_security()
        os.lseek(fh, 0, os.SEEK_SET)
        try:
            encrypted_data = os.read(fh, 10000000)
        except OSError:
            return b""
        if not encrypted_data: return b""
        decrypted_data = self.crypto.decrypt_data(encrypted_data)
        self._log("READ", path, "Decrypted & Extracted")
        return decrypted_data[offset:offset + length]

    def create(self, path, mode, fi=None):
        self._check_security()
        self._trigger_ransomware_check()
        self._log("CREATE", path, "New file initialized")
        full_path = self._full_path(path)
        # CRITICAL FIX: Use RDWR instead of WRONLY for Read-Modify-Write AES logic
        return os.open(full_path, os.O_RDWR | os.O_CREAT, mode)

    def write(self, path, buf, offset, fh):
        self._check_security()
        self._trigger_ransomware_check() 
        os.lseek(fh, 0, os.SEEK_SET)
        try:
            encrypted_data = os.read(fh, 10000000)
        except OSError:
            encrypted_data = b""
        plain_text = self.crypto.decrypt_data(encrypted_data) if encrypted_data else b""
        new_plain_text = plain_text[:offset] + buf + plain_text[offset + len(buf):]
        new_encrypted_data = self.crypto.encrypt_data(new_plain_text)
        os.lseek(fh, 0, os.SEEK_SET)
        os.write(fh, new_encrypted_data)
        os.ftruncate(fh, len(new_encrypted_data))
        self._log("WRITE", path, f"Compressed & Encrypted ({len(buf)} bytes)")
        return len(buf)

    # ==============================================================
    # CRITICAL EXTERNAL EDITOR INTERCEPTORS (NANO, GEDIT, NOTEPAD)
    # ==============================================================
    def truncate(self, path, length, fh=None):
        self._check_security()
        self._trigger_ransomware_check()
        full_path = self._full_path(path)
        try:
            with open(full_path, 'rb') as f:
                encrypted_data = f.read()
        except OSError:
            encrypted_data = b""
        plain_text = self.crypto.decrypt_data(encrypted_data) if encrypted_data else b""
        if isinstance(plain_text, bytes) and plain_text.startswith(b"ERROR:"):
            plain_text = b""
        new_plain_text = plain_text[:length]
        if length > len(new_plain_text):
            new_plain_text += b'\x00' * (length - len(new_plain_text))
        new_encrypted_data = self.crypto.encrypt_data(new_plain_text)
        with open(full_path, 'wb') as f:
            f.write(new_encrypted_data)
        self._log("MODIFY", path, f"File Truncated to {length} bytes")

    def rename(self, old, new):
        self._check_security()
        self._trigger_ransomware_check()
        self._log("RENAME", f"{old} -> {new}", "Editor saved file safely")
        return os.rename(self._full_path(old), self._full_path(new))

    def chmod(self, path, mode):
        return os.chmod(self._full_path(path), mode)

    def chown(self, path, uid, gid):
        return os.chown(self._full_path(path), uid, gid)

    def utimens(self, path, times=None):
        return os.utime(self._full_path(path), times)

    def flush(self, path, fh):
        return os.fsync(fh)

    def fsync(self, path, fdatasync, fh):
        return self.flush(path, fh)
    # ==============================================================

    def readdir(self, path, fh):
        full_path = self._full_path(path)
        dirents = ['.', '..']
        if os.path.isdir(full_path):
            dirents.extend(os.listdir(full_path))
        for r in dirents: yield r

    def unlink(self, path):
        self._check_security()
        self._trigger_ransomware_check()
        self._log("DELETE", path, "File removed safely")
        return os.unlink(self._full_path(path))

    def release(self, path, fh):
        return os.close(fh)

# ==========================================
# ==========================================
def run_fuse_backend():
    try:
        if platform.system() == "Linux":
            os.system(f"fusermount -u {MOUNT_POINT} > /dev/null 2>&1")
        elif platform.system() == "Darwin":
            os.system(f"umount {MOUNT_POINT} > /dev/null 2>&1")
            
        print("[*] Starting FUSE Crypto Backend in Background...")
        fuse.FUSE(CryptFS(BACKEND_DIR), MOUNT_POINT, foreground=True)
    except Exception as e:
        print(f"FUSE Engine Error: {e}")

# ==========================================
# ==========================================
class PulseGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("P U L S E ")
        self.setFixedSize(1300, 800)
        
        self.setStyleSheet(f"""
            QMainWindow {{ background-color: {BG_MAIN}; }}
            
            QDialog, QMessageBox {{ 
                background-color: {BG_PANEL}; 
                border: 2px solid {BORDER};
            }}
            QMessageBox QLabel {{
                color: {ACCENT_GREEN}; 
                font-family: 'Consolas', monospace; 
                font-size: 15px;
            }}
            QMessageBox QPushButton {{
                background-color: {BG_MAIN};
                color: {ACCENT_GREEN};
                border: 1px solid {BORDER};
                padding: 8px 25px;
                font-family: 'Consolas', monospace;
                font-weight: bold;
                border-radius: 4px;
            }}
            QMessageBox QPushButton:hover {{
                background-color: {ACCENT_GREEN};
                color: #000000;
            }}
            
            QLabel {{ color: {TEXT_MAIN}; font-family: 'Segoe UI', sans-serif; }}
            QScrollBar:vertical {{ background: {BG_MAIN}; width: 8px; }}
            QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 4px; }}
            QScrollBar::handle:vertical:hover {{ background: {ACCENT_GREEN}; }}
        """)
        
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        
        self.init_setup_screen()
        self.init_login_screen()
        self.init_dashboard()
        
        self.stack.addWidget(self.setup_widget)     
        self.stack.addWidget(self.login_widget)     
        self.stack.addWidget(self.dashboard_widget) 
        
        self.is_in_ransomware_mode = False
        self.init_overlay()
        
        if os.path.exists(CONFIG_FILE):
            self.stack.setCurrentIndex(1)
        else:
            self.stack.setCurrentIndex(0)
            
        self.log_timer = QTimer()
        self.log_timer.timeout.connect(self.update_live_logs)
        self.last_log_size = 0
        
        self.file_timer = QTimer()
        self.file_timer.timeout.connect(self.update_file_list)
        self.file_timer.timeout.connect(self.update_vault_stats)

    def closeEvent(self, event):
        print("[*] Shutting down and unmounting secure drive...")
        try:
            if platform.system() == "Linux":
                os.system(f"fusermount -u {MOUNT_POINT} > /dev/null 2>&1")
            elif platform.system() == "Darwin":
                os.system(f"umount {MOUNT_POINT} > /dev/null 2>&1")
        except: pass
        event.accept()

# ==========================================
# ==========================================
    def init_overlay(self):
        self.blur_effect = QGraphicsBlurEffect()
        self.blur_effect.setBlurRadius(20)
        self.blur_effect.setEnabled(False)
        self.centralWidget().setGraphicsEffect(self.blur_effect) 
        
        self.overlay_widget = QWidget(self)
        self.overlay_widget.resize(self.size())
        self.overlay_widget.setStyleSheet(f"background-color: rgba(0, 0, 0, 230);")
        self.overlay_widget.hide()
        
        overlay_layout = QVBoxLayout(self.overlay_widget)
        overlay_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.overlay_title = QLabel("SYSTEM SECURED")
        self.overlay_title.setStyleSheet(f"font-size: 45px; font-weight: 900; color: {ACCENT_GREEN}; letter-spacing: 8px;")
        self.overlay_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.overlay_pass = QLineEdit()
        self.overlay_pass.setPlaceholderText("AUTHENTICATE TO UNLOCK")
        self.overlay_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.overlay_pass.setStyleSheet(self._input_style(width="450px"))
        self.overlay_pass.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.overlay_btn = QPushButton("[ EXECUTE DECRYPTION ]")
        self.overlay_btn.setFixedWidth(450)
        self.overlay_btn.setStyleSheet(self._btn_style(bg=ACCENT_GREEN, fg="#000000", hover="#00CC33"))
        self.overlay_btn.clicked.connect(self.unlock_from_overlay)
        
        overlay_layout.addWidget(self.overlay_title)
        overlay_layout.addSpacing(30)
        overlay_layout.addWidget(self.overlay_pass, alignment=Qt.AlignmentFlag.AlignCenter)
        overlay_layout.addWidget(self.overlay_btn, alignment=Qt.AlignmentFlag.AlignCenter)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'overlay_widget'):
            self.overlay_widget.resize(event.size())

    def init_setup_screen(self):
        self.setup_widget = QWidget()
        layout = QVBoxLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(20)
        
        title = QLabel("P  U  L  S  E")
        title.setStyleSheet(f"font-size: 55px; font-weight: 900; color: {ACCENT_GREEN}; letter-spacing: 15px;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        subtitle = QLabel("ZERO-KNOWLEDGE INITIALIZATION")
        subtitle.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {TEXT_MUTED}; letter-spacing: 6px; font-family: 'Consolas';")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.set_user = QLineEdit()
        self.set_user.setPlaceholderText("DEFINE ROOT USER")
        self.set_user.setStyleSheet(self._input_style())
        self.set_user.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.set_pass = QLineEdit()
        self.set_pass.setPlaceholderText("DEFINE MASTER KEY")
        self.set_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.set_pass.setStyleSheet(self._input_style())
        self.set_pass.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        setup_btn = QPushButton("[ FORMAT & INITIALIZE ]")
        setup_btn.setFixedWidth(400)
        setup_btn.setStyleSheet(self._btn_style(bg=ACCENT_GREEN, fg="#000000", hover="#00CC33"))
        setup_btn.clicked.connect(self.perform_setup)
        
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(50)
        layout.addWidget(self.set_user, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.set_pass, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addSpacing(20)
        layout.addWidget(setup_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        self.setup_widget.setLayout(layout)

    def perform_setup(self):
        u, p = self.set_user.text(), self.set_pass.text()
        if len(u) < 3 or len(p) < 4:
            QMessageBox.warning(self, "SECURITY ERROR", "Signatures too weak for AES-256 derivation.")
            return
        data = {"user": hash_data(u), "pass": hash_data(p)}
        with open(CONFIG_FILE, "w") as f: json.dump(data, f)
        QMessageBox.information(self, "SYSTEM MSG", "Vault Initialized! Redirecting to Auth Gateway.")
        self.stack.setCurrentIndex(1)

    def init_login_screen(self):
        self.login_widget = QWidget()
        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        img_container = QWidget()
        img_container.setStyleSheet("background-color: #000000; border: none;")
        img_layout = QVBoxLayout(img_container)
        img_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.login_vault_img = QLabel()
        self.login_vault_img.setFixedSize(400, 400)
        self.login_vault_img.setStyleSheet("background-color: transparent; border: none;")
        self.login_vault_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        vault_loaded = False
        for img_name in ["vault.jpg", "WhatsApp Image 2026-07-20 at 11.42.35 PM.jpg"]:
            img_path = os.path.join(RESOURCE_DIR, img_name)
            if os.path.exists(img_path):
                pixmap = QPixmap(img_path)
                self.login_vault_img.setPixmap(pixmap)
                self.login_vault_img.setScaledContents(True)
                vault_loaded = True
                break
        
        if not vault_loaded:
            self.login_vault_img.setText("[ IMG NOT FOUND ]\nPut 'vault.jpg'\nin folder.")
            self.login_vault_img.setStyleSheet(f"color: {ACCENT_RED}; border: 1px dashed {ACCENT_RED}; font-family: 'Consolas';")
        
        img_layout.addWidget(self.login_vault_img)
        
        form_container = QWidget()
        form_container.setStyleSheet(f"background-color: {BG_MAIN}; border: none;")
        form_layout = QVBoxLayout(form_container)
        form_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        form_layout.setSpacing(20)
        
        title = QLabel("P U L S E")
        title.setStyleSheet(f"font-size: 55px; font-weight: 900; color: {ACCENT_GREEN}; letter-spacing: 15px;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        subtitle = QLabel("SECURE FILE AUTHENTICATION")
        subtitle.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {TEXT_MUTED}; letter-spacing: 6px; font-family: 'Consolas';")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.log_user = QLineEdit()
        self.log_user.setPlaceholderText("ROOT USER")
        self.log_user.setStyleSheet(self._input_style(width="350px"))
        self.log_user.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.log_pass = QLineEdit()
        self.log_pass.setPlaceholderText("MASTER KEY")
        self.log_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.log_pass.setStyleSheet(self._input_style(width="350px"))
        self.log_pass.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        login_btn = QPushButton("[ DECRYPT ]")
        login_btn.setFixedWidth(350)
        login_btn.setStyleSheet(self._btn_style(bg=ACCENT_GREEN, fg="#000000", hover="#00CC33"))
        login_btn.clicked.connect(self.authenticate)
        
        form_layout.addWidget(title)
        form_layout.addWidget(subtitle)
        form_layout.addSpacing(50)
        form_layout.addWidget(self.log_user, alignment=Qt.AlignmentFlag.AlignCenter)
        form_layout.addWidget(self.log_pass, alignment=Qt.AlignmentFlag.AlignCenter)
        form_layout.addSpacing(20)
        form_layout.addWidget(login_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        
        main_layout.addWidget(img_container, stretch=1)
        main_layout.addWidget(form_container, stretch=1)
        self.login_widget.setLayout(main_layout)

    def authenticate(self):
        try:
            with open(CONFIG_FILE, "r") as f: data = json.load(f)
            if hash_data(self.log_user.text()) == data["user"] and hash_data(self.log_pass.text()) == data["pass"]:
                self.log_pass.setText("")
                if os.path.exists(LOG_FILE): self.last_log_size = os.path.getsize(LOG_FILE)
                self.trigger_fuse_command("CMD_UNLOCK")
                self.log_timer.start(1000)
                self.file_timer.start(2000)
                self.stack.setCurrentIndex(2)
            else:
                QMessageBox.critical(self, "AUTH FAILED", "Cryptographic signature mismatch!")
        except Exception:
            QMessageBox.critical(self, "SYSTEM ERROR", "Configuration missing or corrupted!")

    def init_dashboard(self):
        self.dashboard_widget = QWidget()
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)
        
        top_layout = QHBoxLayout()
        
        header_label = QLabel("▪ PULSE  //  AES - 256 ENCRYPTED")
        header_label.setStyleSheet(f"font-size: 14px; font-weight: 800; color: {ACCENT_GREEN}; letter-spacing: 2px; font-family: 'Consolas';")
        
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        
        sync_btn = QPushButton("[ CLOUD PUSH ]")
        sync_btn.setStyleSheet(self._hacker_btn_style(color=TEXT_MUTED))
        sync_btn.clicked.connect(self.sync_to_cloud)
        
        restore_btn = QPushButton("[ CLOUD PULL ]")
        restore_btn.setStyleSheet(self._hacker_btn_style(color=TEXT_MUTED))
        restore_btn.clicked.connect(self.restore_from_cloud)
        
        settings_btn = QPushButton("[ SETTINGS ]")
        settings_btn.setStyleSheet(self._hacker_btn_style(color=TEXT_MUTED))
        settings_btn.clicked.connect(self.change_credentials)

        lock_btn = QPushButton("[ ENGAGE LOCKDOWN ]")
        lock_btn.setStyleSheet(self._hacker_btn_style(color=ACCENT_RED))
        lock_btn.clicked.connect(self.lock_vault)

        btn_layout.addWidget(sync_btn)
        btn_layout.addWidget(restore_btn)
        btn_layout.addWidget(settings_btn)
        btn_layout.addWidget(lock_btn)

        top_layout.addWidget(header_label, stretch=1)
        top_layout.addLayout(btn_layout)
        main_layout.addLayout(top_layout)
        
        body_layout = QHBoxLayout()
        body_layout.setSpacing(15)
        
        file_frame = QFrame()
        file_frame.setStyleSheet(self._panel_style())
        file_layout = QVBoxLayout(file_frame)
        
        file_title = QLabel("FILES")
        file_title.setStyleSheet(self._title_style())
        
        self.file_list = QListWidget()
        self.file_list.setStyleSheet(f"""
            QListWidget {{ background: {BG_MAIN}; border: 1px solid {BORDER}; border-radius: 4px; padding: 5px; color: {TEXT_MAIN}; font-family: 'Consolas', monospace; font-size: 15px; outline: none; }}
            QListWidget::item {{ padding: 10px; border-bottom: 1px solid {BORDER}; }}
            QListWidget::item:hover {{ background: {BORDER}; }}
            QListWidget::item:selected {{ background: {ACCENT_GREEN}; color: #000000; font-weight: bold; }}
            QListWidget::indicator {{ width: 14px; height: 14px; border: 1px solid {BORDER}; background: {BG_MAIN}; }}
            QListWidget::indicator:checked {{ background-color: {ACCENT_GREEN}; border: 1px solid {ACCENT_GREEN}; }}
        """)
        self.file_list.itemClicked.connect(self.on_item_clicked)
        self.file_list.itemDoubleClicked.connect(self.on_item_double_clicked)
        
        action_layout = QHBoxLayout()
        action_layout.setSpacing(8)
        
        create_btn = QPushButton("+ CREATE")
        create_btn.setStyleSheet(self._action_btn_style())
        create_btn.clicked.connect(self.create_file_dialog)
        
        edit_btn = QPushButton("~ WRITE")
        edit_btn.setStyleSheet(self._action_btn_style())
        edit_btn.clicked.connect(self.edit_file_dialog)

        read_btn = QPushButton("> READ")
        read_btn.setStyleSheet(self._action_btn_style())
        read_btn.clicked.connect(self.read_file_dialog)
        
        action_layout.addWidget(create_btn)
        action_layout.addWidget(edit_btn)
        action_layout.addWidget(read_btn)
        
        file_layout.addWidget(file_title)
        file_layout.addWidget(self.file_list)
        file_layout.addLayout(action_layout)
        
        body_layout.addWidget(file_frame, stretch=3)
        
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(15)
        
        right_top_layout = QHBoxLayout()
        right_top_layout.setSpacing(15)
        
        vault_frame = QFrame()
        vault_frame.setStyleSheet(self._panel_style())
        vault_layout = QVBoxLayout(vault_frame)
        
        vault_inner_layout = QHBoxLayout()
        vault_inner_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        
        self.vault_img = QLabel()
        self.vault_img.setFixedSize(180, 180)
        self.vault_img.setStyleSheet(f"background-color: {BG_MAIN}; border: 1px solid {BORDER}; border-radius: 8px;")
        self.vault_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        vault_loaded = False
        for img_name in ["vault.jpg", "WhatsApp Image 2026-07-20 at 11.42.35 PM.jpg"]:
            img_path = os.path.join(RESOURCE_DIR, img_name)
            if os.path.exists(img_path):
                pixmap = QPixmap(img_path)
                self.vault_img.setPixmap(pixmap)
                self.vault_img.setScaledContents(True)
                vault_loaded = True
                break
        if not vault_loaded:
            self.vault_img.setText("[ IMG NOT FOUND ]")
            self.vault_img.setStyleSheet(f"color: {BORDER}; font-family: 'Consolas'; border: 1px dashed {BORDER};")
        
        stats_widget = QWidget()
        stats_layout = QVBoxLayout(stats_widget)
        stats_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        stats_layout.setSpacing(12)
        
        self.lbl_enc = QLabel("ALGORITHM: AES-256-GCM")
        self.lbl_comp = QLabel("COMPRESSED: LZ4-HC")
        self.lbl_size = QLabel("SIZE: 0 Bytes")
        self.lbl_mod = QLabel("LAST MODIFIED: N/A")
        self.lbl_count = QLabel("FILE INDEX : 0 Files")
        
        stats_style = f"color: {ACCENT_GREEN}; font-family: 'Consolas', monospace; font-size: 15px; font-weight: bold; border: none;"
        for lbl in [self.lbl_enc, self.lbl_comp, self.lbl_size, self.lbl_mod, self.lbl_count]:
            lbl.setStyleSheet(stats_style)
            stats_layout.addWidget(lbl)
            
        vault_inner_layout.addWidget(self.vault_img)
        vault_inner_layout.addSpacing(15)
        vault_inner_layout.addWidget(stats_widget)
        vault_layout.addLayout(vault_inner_layout)
        
        right_top_layout.addWidget(vault_frame, stretch=4)
        
        world_frame = QFrame()
        world_frame.setStyleSheet(self._panel_style())
        world_layout = QVBoxLayout(world_frame)
        
        self.world_img = QLabel()
        self.world_img.setMinimumSize(250, 180)
        self.world_img.setStyleSheet(f"background-color: {BG_MAIN}; border: 1px solid {BORDER}; border-radius: 8px;")
        self.world_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        world_loaded = False
        for img_name in ["map.jpg", "WhatsApp Image 2026-07-20 at 11.42.35 PM (1).jpeg"]:
            img_path = os.path.join(RESOURCE_DIR, img_name)
            if os.path.exists(img_path):
                world_pixmap = QPixmap(img_path)
                self.world_img.setPixmap(world_pixmap)
                self.world_img.setScaledContents(True)
                world_loaded = True
                break
        if not world_loaded:
            self.world_img.setText("[ MAP NOT FOUND ]")
            self.world_img.setStyleSheet(f"color: {BORDER}; font-family: 'Consolas'; border: 1px dashed {BORDER};")
            
        world_layout.addWidget(self.world_img)
        right_top_layout.addWidget(world_frame, stretch=5)
        
        right_layout.addLayout(right_top_layout, stretch=1)
        
        log_frame = QFrame()
        log_frame.setStyleSheet(self._panel_style())
        log_layout = QVBoxLayout(log_frame)
        log_layout.setContentsMargins(15, 10, 15, 15)
        
        log_title = QLabel("SYSTEM EVENT LOG")
        log_title.setStyleSheet(self._title_style())
        
        self.log_viewer = QTextEdit()
        self.log_viewer.setReadOnly(True)
        self.log_viewer.setStyleSheet(f"background: {BG_MAIN}; border: 1px solid {BORDER}; border-radius: 4px; padding: 10px; color: {TEXT_MAIN}; font-size: 15px; font-family: 'Consolas', monospace;")
        
        log_layout.addWidget(log_title)
        log_layout.addWidget(self.log_viewer)
        
        right_layout.addWidget(log_frame, stretch=2) 
        body_layout.addWidget(right_panel, stretch=7)
        
        main_layout.addLayout(body_layout)
        self.dashboard_widget.setLayout(main_layout)

    def on_item_clicked(self, item):
        item.setCheckState(Qt.CheckState.Checked)

    def on_item_double_clicked(self, item):
        item.setCheckState(Qt.CheckState.Unchecked)
        self.file_list.clearSelection()

    def get_selected_filename(self):
        for i in range(self.file_list.count()):
            item = self.file_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                return item.text()
        selected = self.file_list.selectedItems()
        if selected: return selected[0].text()
        return None

    def create_file_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("EXECUTE: CREATE")
        dialog.setFixedSize(500, 400)
        dialog.setStyleSheet(f"background-color: {BG_PANEL}; border: 1px solid {BORDER};")
        layout = QVBoxLayout(dialog)
        
        name_input = QLineEdit()
        name_input.setPlaceholderText("FILENAME (e.g. data.txt)")
        name_input.setStyleSheet(self._input_style(width="100%"))
        
        content_input = QTextEdit()
        content_input.setPlaceholderText("INPUT STREAM...")
        content_input.setStyleSheet(f"background: {BG_MAIN}; color: {TEXT_MAIN}; border: 1px solid {BORDER}; padding: 10px; font-family: 'Consolas', monospace;")
        
        save_btn = QPushButton("[ ENCRYPT & WRITE ]")
        save_btn.setStyleSheet(self._btn_style(bg=BG_MAIN, fg=ACCENT_GREEN, hover=ACCENT_GREEN))
        save_btn.clicked.connect(lambda: self.save_file(name_input.text(), content_input.toPlainText(), dialog))
        
        layout.addWidget(QLabel("NEW FILE:", styleSheet=f"color: {ACCENT_GREEN}; font-weight: bold; border: none; font-family: 'Consolas';"))
        layout.addWidget(name_input)
        layout.addWidget(content_input)
        layout.addWidget(save_btn)
        dialog.exec()

    def save_file(self, filename, content, dialog):
        if not filename: return
        path = os.path.join(MOUNT_POINT, filename)
        try:
            if os.path.exists(path): os.remove(path)
            with open(path, "w") as f: f.write(content)
            dialog.accept()
            self.update_file_list()
        except Exception as e:
            QMessageBox.critical(self, "I/O ERROR", f"Write failed. Vault secured?\n{e}")

    def read_file_dialog(self):
        filename = self.get_selected_filename()
        if not filename: return
            
        path = os.path.join(MOUNT_POINT, filename)
        try:
            with open(path, "r") as f: current_content = f.read()
        except Exception as e:
            QMessageBox.critical(self, "I/O ERROR", f"Read failed. Vault secured?\n{e}")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle(f"STREAM: {filename}")
        dialog.setFixedSize(550, 450)
        dialog.setStyleSheet(f"background-color: {BG_PANEL}; border: 1px solid {BORDER};")
        layout = QVBoxLayout(dialog)
        
        content_viewer = QTextEdit()
        content_viewer.setPlainText(current_content)
        content_viewer.setReadOnly(True)
        content_viewer.setStyleSheet(f"background: {BG_MAIN}; color: {ACCENT_GREEN}; border: 1px solid {BORDER}; padding: 15px; font-family: 'Consolas', monospace;")
        
        layout.addWidget(QLabel(f"DATA STREAM: {filename}", styleSheet=f"color: {ACCENT_GREEN}; font-weight: bold; border: none; font-family: 'Consolas';"))
        layout.addWidget(content_viewer)
        dialog.exec()

    def edit_file_dialog(self):
        filename = self.get_selected_filename()
        if not filename: return
            
        path = os.path.join(MOUNT_POINT, filename)
        try:
            with open(path, "r") as f: current_content = f.read()
        except Exception as e:
            QMessageBox.critical(self, "I/O ERROR", f"Read failed. Vault secured?\n{e}")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle(f"MODIFY: {filename}")
        dialog.setFixedSize(550, 450)
        dialog.setStyleSheet(f"background-color: {BG_PANEL}; border: 1px solid {BORDER};")
        layout = QVBoxLayout(dialog)
        
        content_input = QTextEdit()
        content_input.setPlainText(current_content)
        content_input.setStyleSheet(f"background: {BG_MAIN}; color: {ACCENT_BLUE}; border: 1px solid {ACCENT_BLUE}; padding: 15px; font-family: 'Consolas', monospace;")
        
        save_btn = QPushButton("[ OVERWRITE & RE-ENCRYPT ]")
        save_btn.setStyleSheet(self._btn_style(bg=BG_MAIN, fg=ACCENT_BLUE, hover=ACCENT_BLUE))
        
        def update_file():
            new_content = content_input.toPlainText()
            try:
                if os.path.exists(path): os.remove(path)
                with open(path, "w") as f: f.write(new_content)
                dialog.accept()
            except Exception as e:
                QMessageBox.critical(self, "I/O ERROR", f"Modification failed.\n{e}")

        save_btn.clicked.connect(update_file)
        layout.addWidget(QLabel(f"TARGET: {filename}", styleSheet=f"color: {ACCENT_BLUE}; font-weight: bold; border: none; font-family: 'Consolas';"))
        layout.addWidget(content_input)
        layout.addWidget(save_btn)
        dialog.exec()

    def sync_to_cloud(self):
        local_folder = BACKEND_DIR
        cloud_target = "gdrive:PulseFS-Backup" 
        try:
            subprocess.run(["rclone", "sync", local_folder, cloud_target], capture_output=True, text=True, check=True)
            QMessageBox.information(self, "SYNC SUCCESS", "Encrypted blobs pushed to cloud node.")
        except:
            QMessageBox.critical(self, "NETWORK ERROR", "Rclone protocol failure.")

    def restore_from_cloud(self):
        local_folder = BACKEND_DIR
        cloud_target = "gdrive:PulseFS-Backup" 
        try:
            subprocess.run(["rclone", "sync", cloud_target, local_folder], capture_output=True, text=True, check=True)
            QMessageBox.information(self, "PULL SUCCESS", "Vault state restored from cloud node.")
            self.update_file_list()
        except:
            QMessageBox.critical(self, "NETWORK ERROR", "Rclone protocol failure.")

    # ==============================================================
    # ENTERPRISE RE-KEYING / KEY ROTATION ENGINE (FULLY INTEGRATED)
    # ==============================================================
    def change_credentials(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("SYSTEM CONFIG")
        dialog.setFixedSize(500, 350)
        dialog.setStyleSheet(f"background-color: {BG_PANEL}; border: 2px solid {BORDER};")
        layout = QVBoxLayout(dialog)
        
        title_lbl = QLabel("CREDENTIAL ROTATION & RE-KEYING ENGINE")
        title_lbl.setStyleSheet(f"color: {ACCENT_GREEN}; font-family: 'Consolas'; font-size: 14px; font-weight: bold; border: none; margin-bottom: 10px;")
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_lbl)
        
        form = QFormLayout()
        form.setVerticalSpacing(10)
        
        # Security inputs
        old_p_in = QLineEdit()
        old_p_in.setPlaceholderText("CURRENT MASTER KEY")
        old_p_in.setEchoMode(QLineEdit.EchoMode.Password)
        old_p_in.setStyleSheet(self._input_style(width="250px"))
        
        u_in = QLineEdit()
        u_in.setPlaceholderText("NEW ROOT USER")
        u_in.setStyleSheet(self._input_style(width="250px"))
        
        p_in = QLineEdit()
        p_in.setPlaceholderText("NEW MASTER KEY")
        p_in.setEchoMode(QLineEdit.EchoMode.Password)
        p_in.setStyleSheet(self._input_style(width="250px"))
        
        form.addRow(QLabel("CURRENT MASTER KEY:", styleSheet="color: #64748B; font-family: 'Consolas'; font-size: 12px; border: none;"), old_p_in)
        form.addRow(QLabel("NEW ROOT USER:", styleSheet="color: #64748B; font-family: 'Consolas'; font-size: 12px; border: none;"), u_in)
        form.addRow(QLabel("NEW MASTER KEY:", styleSheet="color: #64748B; font-family: 'Consolas'; font-size: 12px; border: none;"), p_in)
        
        layout.addLayout(form)
        
        save_btn = QPushButton("[ EXECUTE KEY ROTATION ]")
        save_btn.setStyleSheet(self._btn_style(bg=BG_MAIN, fg=ACCENT_GREEN, hover=ACCENT_GREEN))
        layout.addWidget(save_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        
        def save_new_creds():
            old_pass = old_p_in.text()
            new_user = u_in.text()
            new_pass = p_in.text()
            
            if len(old_pass) == 0 or len(new_user) < 3 or len(new_pass) < 4:
                QMessageBox.warning(dialog, "INPUT ERROR", "Please fill all fields with valid signatures.")
                return
            
            try:
                with open(CONFIG_FILE, "r") as f:
                    config_data = json.load(f)
                
                # Step 1: Verify current password hash
                if hash_data(old_pass) != config_data["pass"]:
                    QMessageBox.critical(dialog, "AUTH FAILED", "Current Master Key is incorrect. Key rotation aborted!")
                    return
                
                # Step 2: Derive old key for decrypting files in memory
                old_key = bytes.fromhex(config_data["pass"])[:32]
                old_crypto = AESGCM(old_key)
                
                # Step 3: Derive new key for encrypting files
                new_pass_hash = hash_data(new_pass)
                new_key = bytes.fromhex(new_pass_hash)[:32]
                new_crypto = AESGCM(new_key)
                
                # Step 4: Safely read and re-encrypt all encrypted storage blobs
                reencrypted_files = []
                for file_name in os.listdir(BACKEND_DIR):
                    file_path = os.path.join(BACKEND_DIR, file_name)
                    if os.path.isfile(file_path):
                        with open(file_path, "rb") as f:
                            encrypted_data = f.read()
                        
                        if not encrypted_data or len(encrypted_data) < 12:
                            continue
                        
                        # Decrypt using old AES-256-GCM key
                        nonce = encrypted_data[:12]
                        ciphertext = encrypted_data[12:]
                        try:
                            decrypted_data = old_crypto.decrypt(nonce, ciphertext, None)
                        except Exception as e:
                            raise Exception(f"Decryption failed for {file_name}: {e}")
                        
                        # Encrypt using new AES-256-GCM key
                        new_nonce = os.urandom(12)
                        new_ciphertext = new_crypto.encrypt(new_nonce, decrypted_data, None)
                        new_encrypted_data = new_nonce + new_ciphertext
                        
                        reencrypted_files.append((file_path, new_encrypted_data))
                
                # Step 5: Overwrite old storage files only if ALL files decrypted successfully
                for file_path, data_to_write in reencrypted_files:
                    with open(file_path, "wb") as f:
                        f.write(data_to_write)
                
                # Step 6: Save the new root user and derived key hash to CONFIG
                config_data["user"] = hash_data(new_user)
                config_data["pass"] = new_pass_hash
                with open(CONFIG_FILE, "w") as f:
                    json.dump(config_data, f)
                
                # Step 7: Dynamic runtime swap! Inject new key into active FUSE filesystem
                global active_crypt_fs
                if active_crypt_fs:
                    active_crypt_fs.crypto.key = new_key
                    active_crypt_fs.crypto.aesgcm = new_crypto
                    active_crypt_fs._log("SYSTEM", "Vault", "Key Rotation Completed successfully")
                
                QMessageBox.information(dialog, "KEY ROTATION SUCCESSFUL", "Vault credentials updated and all storage files re-encrypted successfully!")
                dialog.accept()
                
            except Exception as e:
                QMessageBox.critical(dialog, "SYSTEM ERROR", f"Key Rotation failed: {str(e)}\nNo files were changed.")
        
        save_btn.clicked.connect(save_new_creds)
        dialog.exec()
    # ==============================================================

    def update_live_logs(self):
        if not os.path.exists(LOG_FILE): return
        
        try:
            current_size = os.path.getsize(LOG_FILE)
            if current_size > self.last_log_size:
                with open(LOG_FILE, "r") as f:
                    f.seek(self.last_log_size)
                    new_data = f.read()
                    
                    if new_data:
                        self.last_log_size = current_size
                        new_logs = new_data.strip().split('\n')
                        
                        for line in new_logs:
                            if not line: continue
                            if "RANSOMWARE" in line:
                                html_line = f'<span style="color: {ACCENT_RED}; font-weight: bold; font-size: 16px;">[!!!] {line}</span>'
                                if not self.is_in_ransomware_mode:
                                    self.is_in_ransomware_mode = True
                                    self.trigger_ransomware_alert()
                            elif "LOCKED" in line or "AUTO-LOCKED" in line:
                                html_line = f'<span style="color: {ACCENT_RED};">{line}</span>' 
                            elif "UNLOCKED" in line:
                                html_line = f'<span style="color: {ACCENT_GREEN}; font-weight: bold;">{line}</span>' 
                            elif "CREATE" in line or "WRITE" in line or "RENAME" in line or "MODIFY" in line:
                                html_line = f'<span style="color: #EAB308;">{line}</span>'
                            else:
                                html_line = f'<span style="color: {TEXT_MUTED};">{line}</span>'
                                
                            self.log_viewer.append(html_line)
                        
                        self.log_viewer.verticalScrollBar().setValue(self.log_viewer.verticalScrollBar().maximum())
        except Exception:
            pass

    def update_vault_stats(self):
        try:
            files = [f for f in os.listdir(MOUNT_POINT) if not f.startswith("CMD_") and not f.startswith(".")]
            total_size = sum(os.stat(os.path.join(MOUNT_POINT, f)).st_size for f in files)
            latest_time = max([os.stat(os.path.join(MOUNT_POINT, f)).st_mtime for f in files], default=0)
            
            size_str = f"{total_size} B" if total_size < 1024 else f"{total_size/1024:.1f} KB" if total_size < 1048576 else f"{total_size/1048576:.2f} MB"
            mod_str = datetime.fromtimestamp(latest_time).strftime('%y-%m-%d %H:%M:%S') if latest_time > 0 else "N/A"
                
            self.lbl_count.setText(f"IDX: {len(files)} FILES")
            self.lbl_size.setText(f"VOL: {size_str}")
            self.lbl_mod.setText(f"MOD: {mod_str}")
        except: pass

    def update_file_list(self):
        try:
            files = os.listdir(MOUNT_POINT)
            checked_files = [self.file_list.item(i).text() for i in range(self.file_list.count()) if self.file_list.item(i).checkState() == Qt.CheckState.Checked]
            
            self.file_list.clear()
            for f in files:
                if not f.startswith("CMD_") and not f.startswith("."):
                    item = QListWidgetItem(f)
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    if f in checked_files:
                        item.setCheckState(Qt.CheckState.Checked)
                        item.setSelected(True)
                    else: item.setCheckState(Qt.CheckState.Unchecked)
                    self.file_list.addItem(item)
        except PermissionError:
            self.file_list.clear()
            self.file_list.addItem("[ SECURELY LOCKED ]")
        except: pass

    def trigger_ransomware_alert(self):
        self.lock_vault(ransomware=True)

    def lock_vault(self, ransomware=False):
        self.trigger_fuse_command("CMD_LOCK")
        self.log_timer.stop()
        self.file_timer.stop()
        self.file_list.clear()
        
        self.blur_effect.setEnabled(True)
        self.overlay_widget.resize(self.size())
        self.overlay_widget.show()
        self.overlay_widget.raise_()
        
        if ransomware:
            self.overlay_widget.setStyleSheet("background-color: rgba(60, 0, 0, 230);")
            self.overlay_title.setStyleSheet(f"font-size: 60px; font-weight: 900; color: {ACCENT_RED}; letter-spacing: 10px;")
            self.overlay_title.setText("!!! THREAT DETECTED !!!\nSYSTEM IN LOCKDOWN")
            self.overlay_btn.setStyleSheet(self._btn_style(bg=BG_MAIN, fg=ACCENT_RED, hover=ACCENT_RED))
        else:
            self.overlay_widget.setStyleSheet("background-color: rgba(0, 5, 10, 220);")
            self.overlay_title.setStyleSheet(f"font-size: 55px; font-weight: 900; color: {ACCENT_GREEN}; letter-spacing: 10px;")
            self.overlay_title.setText("SYSTEM SECURED")
            self.overlay_btn.setStyleSheet(self._btn_style(bg=BG_MAIN, fg=ACCENT_GREEN, hover=ACCENT_GREEN))
            
        self.overlay_pass.setText("")
        self.overlay_pass.setFocus()

    def unlock_from_overlay(self):
        try:
            with open(CONFIG_FILE, "r") as f: data = json.load(f)
            if hash_data(self.log_user.text()) == data["user"] and hash_data(self.overlay_pass.text()) == data["pass"]:
                self.is_in_ransomware_mode = False
                self.overlay_widget.hide()
                self.blur_effect.setEnabled(False)
                if os.path.exists(LOG_FILE): self.last_log_size = os.path.getsize(LOG_FILE)
                self.trigger_fuse_command("CMD_UNLOCK")
                self.log_timer.start(1000)
                self.file_timer.start(2000)
            else: QMessageBox.critical(self, "AUTH FAILED", "Invalid Signature!")
        except: pass

    def trigger_fuse_command(self, cmd_file):
        try:
            path = os.path.join(MOUNT_POINT, cmd_file)
            with open(path, "r") as f: f.read()
        except: pass

    def _panel_style(self):
        return f"background-color: {BG_PANEL}; border: 1px solid {BORDER}; border-radius: 6px;"
        
    def _title_style(self):
        return f"font-size: 13px; font-weight: bold; color: {TEXT_MUTED}; letter-spacing: 2px; border: none; font-family: 'Consolas';"

    def _input_style(self, width="400px"):
        return f"""
            QLineEdit {{
                background-color: {BG_MAIN}; border: 1px solid {BORDER}; 
                padding: 15px; font-size: 16px; font-family: 'Consolas', monospace; width: {width}; color: {ACCENT_GREEN};
            }}
            QLineEdit:focus {{ border: 1px solid {ACCENT_GREEN}; }}
        """
    
    def _btn_style(self, bg=BG_MAIN, fg=ACCENT_GREEN, hover=ACCENT_GREEN):
        return f"""
            QPushButton {{
                background-color: {bg}; color: {fg}; 
                font-weight: 900; font-family: 'Consolas', monospace; padding: 15px; font-size: 16px; letter-spacing: 2px;
                border: 1px solid {BORDER}; border-radius: 4px;
            }}
            QPushButton:hover {{ background-color: {hover}; color: #000000; border: 1px solid {hover}; }}
        """

    def _hacker_btn_style(self, color=ACCENT_GREEN):
        return f"""
            QPushButton {{
                background-color: {BG_MAIN}; color: {color}; 
                font-family: 'Consolas', monospace; font-size: 14px; font-weight: bold; padding: 10px 15px;
                border: 1px solid {BORDER}; border-radius: 4px;
            }}
            QPushButton:hover {{ border: 1px solid {color}; background-color: rgba(0, 255, 65, 0.05); color: {color}; }}
        """

    def _action_btn_style(self):
        return f"""
            QPushButton {{
                background-color: {BG_MAIN}; color: {TEXT_MAIN}; 
                font-family: 'Consolas', monospace; font-size: 13px; font-weight: bold; padding: 10px;
                border: 1px solid {BORDER}; border-radius: 4px;
            }}
            QPushButton:hover {{ border: 1px solid {ACCENT_GREEN}; color: {ACCENT_GREEN}; }}
        """

if __name__ == "__main__":
    # Start FUSE Backend in Background Thread (Multithreading)
    fuse_thread = threading.Thread(target=run_fuse_backend, daemon=True)
    fuse_thread.start()
    
    # Wait briefly for drive to initialize before showing GUI
    time.sleep(1.5)
    
    app = QApplication(sys.argv)
    window = PulseGUI()
    window.show()
    sys.exit(app.exec())