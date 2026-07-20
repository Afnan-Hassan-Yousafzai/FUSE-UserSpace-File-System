import os
import sys
from fuse import FUSE
# src folder se apni main file import karenge (jo hum agle step mein banayenge)
from src.crypt_fs import CryptFS 

def main():
    # Folders define kar rahe hain
    mount_point = "mount_point"
    backend_storage = ".backend_storage"

    # Agar folders system mein nahi hain toh unhe automatically bana do
    if not os.path.exists(mount_point):
        os.makedirs(mount_point)
    if not os.path.exists(backend_storage):
        os.makedirs(backend_storage)

    print(f"[*] Starting CryptFS...")
    print(f"[*] Mount Point: {mount_point} (Yahan normal files dikhengi)")
    print(f"[*] Backend Storage: {backend_storage} (Yahan encrypted files save hongi)")
    print("[*] Press Ctrl+C to stop the File System")

    # FUSE engine ko start karna (foreground=True taake errors terminal par nazar aayen)
    # CryptFS class hum next code mein likhenge
    FUSE(CryptFS(backend_storage), mount_point, nothreads=True, foreground=True)

if __name__ == '__main__':
    main()