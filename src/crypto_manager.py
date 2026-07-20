import os
import zlib
from cryptography.fernet import Fernet

class CryptoManager:
    def __init__(self, key_path="keys/master.key"):
        self.key_path = key_path
        self.fernet = None
        self._initialize_key()

    def _initialize_key(self):
        os.makedirs(os.path.dirname(self.key_path), exist_ok=True)
        if os.path.exists(self.key_path):
            with open(self.key_path, "rb") as key_file:
                self.fernet = Fernet(key_file.read())
                print("[+] Security Engine: Master Key Loaded.")
        else:
            key = Fernet.generate_key()
            with open(self.key_path, "wb") as key_file:
                key_file.write(key)
            self.fernet = Fernet(key)
            print("[+] Security Engine: New Master Key Generated.")

    def encrypt_data(self, data: bytes) -> bytes:
        if not data:
            return b""
        # Pura data pehle COMPRESS (zip) hoga, phir ENCRYPT hoga
        compressed_data = zlib.compress(data)
        return self.fernet.encrypt(compressed_data)

    def decrypt_data(self, data: bytes) -> bytes:
        if not data:
            return b""
        try:
            # Pura data pehle DECRYPT hoga, phir un-zip (DECOMPRESS) hoga
            decrypted_data = self.fernet.decrypt(data)
            return zlib.decompress(decrypted_data)
        except Exception as e:
            print(f"[!] Security Engine Error: {e}")
            return data