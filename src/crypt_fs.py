import os
import errno
import time
import stat
from datetime import datetime
import fuse as fuse
from src.crypto_manager import CryptoManager

class CryptFS(fuse.Operations):
    def __init__(self, root):
        self.root = root
        self.crypto = CryptoManager()
        
        # Security Variables
        self.is_locked = False
        
        # Ransomware Tripwire Variables
        self.write_count = 0
        self.window_start_time = time.time()
        self.MAX_WRITES = 15      
        self.TIME_WINDOW = 5      

        # Auto-Lock (Inactivity Timer) Variables
        self.last_activity_time = time.time()
        self.AUTO_LOCK_TIMEOUT = 600 # 600 seconds = 10 minutes

    # Live System Call Logger
    def _log(self, action, target, status):
        now = datetime.now().strftime("%H:%M:%S")
        log_msg = f"[{now}] ACTION: {action.ljust(6)} | TARGET: {target.ljust(15)} | STATUS: {status}"
        
        # Terminal pe print (for background testing)
        print(log_msg, flush=True)
        
        # Log file mein write (GUI ke liye)
        log_file_path = os.path.join(os.getcwd(), "ironvault_live.log")
        try:
            with open(log_file_path, "a") as f:
                f.write(log_msg + "\n")
        except Exception:
            pass # FUSE context mein exceptions ko chupana behtar hai

    def _full_path(self, partial):
        if partial.startswith("/"):
            partial = partial[1:]
        return os.path.join(self.root, partial)

    def _trigger_ransomware_check(self):
        """
        Universal Ransomware Check:
        Triggered on ANY modification (Create, Write, Delete).
        """
        current_time = time.time()
        if current_time - self.window_start_time <= self.TIME_WINDOW:
            self.write_count += 1
            if self.write_count > self.MAX_WRITES:
                if not self.is_locked:
                    self.is_locked = True
                    print("\n\033[91m[!!!] RANSOMWARE BEHAVIOR DETECTED: System locked to Read-Only mode!\033[0m\n", flush=True)
                    log_file_path = os.path.join(os.getcwd(), "ironvault_live.log")
                    try:
                        with open(log_file_path, "a") as log_f:
                            log_f.write("RANSOMWARE BEHAVIOR DETECTED\n")
                    except Exception:
                        pass
                # FUSE will return Permission Denied to the OS
                raise fuse.FuseOSError(errno.EACCES) 
        else:
            self.window_start_time = current_time
            self.write_count = 1

    # Core Security Checks (Call this on every operation)
    def _check_security(self):
        current_time = time.time()
        
        # 1. Inactivity Check
        if not self.is_locked and (current_time - self.last_activity_time > self.AUTO_LOCK_TIMEOUT):
            self.is_locked = True
            print("\n\033[93m[!] INACTIVITY TIMEOUT: System Auto-Locked after 10 minutes.\033[0m\n", flush=True)
            self._log("SYSTEM", "Vault", "AUTO-LOCKED (Inactivity)")

        # 2. Block Action if Locked
        if self.is_locked:
            raise fuse.FuseOSError(errno.EACCES) # Permission Denied

        # Update activity time since an action is happening
        self.last_activity_time = current_time

    # ==========================
    # FUSE OPERATIONS
    # ==========================

    def getattr(self, path, fh=None):
        # Admin Commands Faking (So OS tools like 'cat' can trigger them)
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
                'st_gid': os.getgid()
            }

        full_path = self._full_path(path)
        if not os.path.exists(full_path):
            raise fuse.FuseOSError(errno.ENOENT)
            
        st = os.lstat(full_path)
        return dict((key, getattr(st, key)) for key in ('st_atime', 'st_ctime', 'st_gid', 'st_mode', 'st_mtime', 'st_nlink', 'st_size', 'st_uid'))

    def open(self, path, flags):
        # 1. Handle GUI/Admin Commands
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

        # 2. Security Check for normal files
        self._check_security()

        full_path = self._full_path(path)
        return os.open(full_path, flags)
        
    def read(self, path, length, offset, fh):
        if path == "/CMD_UNLOCK":
            return b"System Unlocked by Administrator.\n"[offset:offset + length]
        if path == "/CMD_LOCK":
            return b"System Locked by Administrator.\n"[offset:offset + length]

        self._check_security()

        os.lseek(fh, 0, os.SEEK_SET)
        try:
            encrypted_data = os.read(fh, 10000000)
        except OSError:
            return b""
            
        if not encrypted_data:
            return b""
            
        decrypted_data = self.crypto.decrypt_data(encrypted_data)
        self._log("READ", path, "Decrypted & Extracted")
        return decrypted_data[offset:offset + length]

    def create(self, path, mode, fi=None):
        self._check_security()
        self._trigger_ransomware_check()  # <-- Tripwire attached here
        
        self._log("CREATE", path, "New file initialized")
        full_path = self._full_path(path)
        return os.open(full_path, os.O_WRONLY | os.O_CREAT, mode)

    def write(self, path, buf, offset, fh):
        self._check_security()
        self._trigger_ransomware_check() # <-- Tripwire attached here

        # Write & Encrypt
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

    def readdir(self, path, fh):
        # We allow reading directories even if locked, but accessing files inside will fail
        # This keeps the mount point alive without crashing the OS explorer
        full_path = self._full_path(path)
        dirents = ['.', '..']
        if os.path.isdir(full_path):
            dirents.extend(os.listdir(full_path))
        for r in dirents:
            yield r

    def unlink(self, path):
        self._check_security()
        self._trigger_ransomware_check() # <-- Tripwire attached here
        
        self._log("DELETE", path, "File removed safely")
        return os.unlink(self._full_path(path))

    def release(self, path, fh):
        return os.close(fh)