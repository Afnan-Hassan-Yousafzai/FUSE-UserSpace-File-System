import os
import json
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# Config file se password hash uthane ke liye path
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(APP_DIR, "pulse_config.json")

class CryptoManager:
    def __init__(self):
        self.key = self._derive_key_from_password()
        self.aesgcm = AESGCM(self.key)

    def _derive_key_from_password(self):
        """
        No plain-text key files! We use the SHA-256 hash of the user's 
        Master Password from the config file and convert it into a 32-byte AES Key.
        """
        try:
            with open(CONFIG_FILE, 'r') as f:
                data = json.load(f)
                # SHA-256 is 64 hex characters. We take the first 32 bytes (64 hex chars)
                password_hash = data["pass"]
                return bytes.fromhex(password_hash)[:32]
        except Exception:
            # Safe fallback (All Zeroes) if config is missing during boot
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