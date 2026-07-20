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
        
        # Ransomware Tripwire Variables
        self.is_locked = False
        self.write_count = 0
        self.window_start_time = time.time()
        self.MAX_WRITES = 15      # 15 files/writes
        self.TIME_WINDOW = 5      # 5 seconds ke andar

    # Pro Feature: Live System Call Logger
    def _log(self, action, target, status):
        now = datetime.now().strftime("%H:%M:%S")
        print(f"[{now}] ACTION: {action.ljust(6)} | TARGET: {target.ljust(15)} | STATUS: {status}", flush=True)

    def _full_path(self, partial):
        if partial.startswith("/"):
            partial = partial[1:]
        return os.path.join(self.root, partial)

    
    def readdir(self, path, fh):
        full_path = self._full_path(path)
        dirents = ['.', '..']
        if os.path.isdir(full_path):
            dirents.extend(os.listdir(full_path))
        for r in dirents:
            yield r

    def create(self, path, mode, fi=None):
        if self.is_locked: 
            raise fuse.FuseOSError(errno.EACCES) # Permission Denied
        self._log("CREATE", path, "New file initialized")
        full_path = self._full_path(path)
        return os.open(full_path, os.O_WRONLY | os.O_CREAT, mode)

    

    def write(self, path, buf, offset, fh):
        # 1. Pro Feature: Ransomware Tripwire Check
        if self.is_locked:
            raise fuse.FuseOSError(errno.EACCES)

        current_time = time.time()
        if current_time - self.window_start_time <= self.TIME_WINDOW:
            self.write_count += 1
            if self.write_count > self.MAX_WRITES:
                self.is_locked = True
                print("\n\033[91m[!!!] RANSOMWARE BEHAVIOR DETECTED: System locked to Read-Only mode!\033[0m\n", flush=True)
                raise fuse.FuseOSError(errno.EACCES)
        else:
            # Agar 5 seconds guzar gaye, toh counter reset kar do
            self.window_start_time = current_time
            self.write_count = 1

        # 2. File Write & Encrypt Logic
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

    def getattr(self, path, fh=None):
        # Admin file ki faking: OS ko lagay ke yeh real file hai
        if path == "/UNLOCK_SYSTEM":
            # Ek fake stat build kar rahe hain taake 'cat' command khush rahe
            now = time.time()
            return {
                'st_mode': (stat.S_IFREG | 0o444), # <-- FIX YAHAN HAI
                'st_nlink': 1,
                'st_size': 35, # Ek chote se message ke barabar bytes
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
        # Yahan asli unlocking hogi
        if self.is_locked:
                self.is_locked = False
                self.write_count = 0
                print("\n\033[92m[+] ADMIN OVERRIDE: System Unlocked successfully!\033[0m\n", flush=True)
                return 9999

        full_path = self._full_path(path)
        return os.open(full_path, flags)
        
    def read(self, path, length, offset, fh):
        # Jab `cat` file read karne ki koshish kare
        if path == "/UNLOCK_SYSTEM":
            message = b"System Unlocked by Administrator.\n"
            return message[offset:offset + length]

        # Normal file read logic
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

    def unlink(self, path):
        if self.is_locked:
            raise fuse.FuseOSError(errno.EACCES)
        self._log("DELETE", path, "File removed safely")
        return os.unlink(self._full_path(path))

    def release(self, path, fh):
        return os.close(fh)