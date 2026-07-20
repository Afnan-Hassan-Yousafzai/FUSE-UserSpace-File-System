import sys
import os
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QLabel, QLineEdit, QPushButton, QStackedWidget, QFrame, QHBoxLayout)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont, QIcon

# FUSE Mount Point Path (Tumhare folder ke hisab se)
MOUNT_POINT = "mount_point"

class IronVaultGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("IronVault - Advanced Control Center")
        self.setFixedSize(600, 400)
        self.setStyleSheet("background-color: #050505; color: #00FF41; font-family: 'Consolas', 'Courier New', monospace;")
        
        # Stacked Widget to switch between Login and Dashboard
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        
        self.init_login_screen()
        self.init_dashboard()
        
        self.stack.addWidget(self.login_widget)
        self.stack.addWidget(self.dashboard_widget)

    def init_login_screen(self):
        self.login_widget = QWidget()
        layout = QVBoxLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        # Logo / Title
        title = QLabel("I R O N V A U L T")
        title.setStyleSheet("font-size: 32px; font-weight: bold; color: #00FF41; letter-spacing: 5px;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        subtitle = QLabel("SECURE KERNEL ENCRYPTION ENGINE")
        subtitle.setStyleSheet("font-size: 10px; color: #008F11;")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        # Password Input
        self.pass_input = QLineEdit()
        self.pass_input.setPlaceholderText("Enter Master Key...")
        self.pass_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.pass_input.setFixedWidth(300)
        self.pass_input.setStyleSheet("""
            QLineEdit {
                background-color: #111; border: 1px solid #00FF41; 
                padding: 10px; color: #00FF41; font-size: 14px;
            }
            QLineEdit:focus { border: 1px solid #00FF41; background-color: #222; }
        """)
        
        # Login Button
        self.login_btn = QPushButton("INITIALIZE DECRYPTION")
        self.login_btn.setFixedWidth(300)
        self.login_btn.setStyleSheet("""
            QPushButton {
                background-color: #00FF41; color: #050505; 
                font-weight: bold; padding: 12px; font-size: 14px; border: none;
            }
            QPushButton:hover { background-color: #008F11; color: white; }
        """)
        self.login_btn.clicked.connect(self.authenticate)
        
        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: red; font-size: 12px;")
        self.error_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(30)
        layout.addWidget(self.pass_input, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.error_label)
        layout.addWidget(self.login_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        self.login_widget.setLayout(layout)

    def init_dashboard(self):
        self.dashboard_widget = QWidget()
        layout = QVBoxLayout()
        
        # Header
        header = QLabel("SYSTEM STATUS: ONLINE")
        header.setStyleSheet("font-size: 18px; font-weight: bold; background: #00FF41; color: #050505; padding: 5px;")
        header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        # Stats Frame
        stats_frame = QFrame()
        stats_frame.setStyleSheet("border: 1px solid #00FF41; padding: 10px;")
        stats_layout = QVBoxLayout()
        
        self.status_label = QLabel("VAULT STATUS: [ UNLOCKED ]")
        self.status_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #00FF41;")
        
        algo_label = QLabel("ENCRYPTION: AES-128 (CBC) + ZLIB Compression")
        algo_label.setStyleSheet("color: #008F11;")
        
        stats_layout.addWidget(self.status_label)
        stats_layout.addWidget(algo_label)
        stats_frame.setLayout(stats_layout)
        
        # Lock Button
        self.lock_btn = QPushButton("ENGAGE MANUAL LOCKDOWN")
        self.lock_btn.setStyleSheet("""
            QPushButton {
                background-color: #FF003C; color: white; 
                font-weight: bold; padding: 15px; font-size: 16px; border: none;
            }
            QPushButton:hover { background-color: #990024; }
        """)
        self.lock_btn.clicked.connect(self.lock_vault)

        layout.addWidget(header)
        layout.addSpacing(20)
        layout.addWidget(stats_frame)
        layout.addStretch()
        layout.addWidget(self.lock_btn)
        
        self.dashboard_widget.setLayout(layout)

    def trigger_fuse_command(self, cmd_file):
        """Python ke zariye FUSE backend ki magic files ko trigger karna"""
        try:
            path = os.path.join(MOUNT_POINT, cmd_file)
            with open(path, "r") as f:
                f.read()
            return True
        except Exception as e:
            return False

    def authenticate(self):
        password = self.pass_input.text()
        # Abhi ke liye simple password check rakhte hain, next phase mein isko Hash karenge
        if password == "admin123":
            self.error_label.setText("")
            self.pass_input.setText("")
            
            # FUSE backend ko unlock command bhejo
            self.trigger_fuse_command("CMD_UNLOCK")
            
            # Dashboard par switch karo
            self.stack.setCurrentIndex(1)
        else:
            self.error_label.setText("[!] ACCESS DENIED: Invalid Master Key")

    def lock_vault(self):
        # FUSE backend ko lock command bhejo
        self.trigger_fuse_command("CMD_LOCK")
        
        # Wapis lock screen par le jao
        self.stack.setCurrentIndex(0)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = IronVaultGUI()
    window.show()
    sys.exit(app.exec())