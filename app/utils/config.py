from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[2]
STORAGE_ROOT = BASE_DIR / "storage" / "cases"
DEFAULT_CHUNK_SIZE = 1024 * 1024
ALLOWED_DISK_EXTENSIONS = {".img", ".dd", ".raw", ".bin"}
SLEUTHKIT_BIN_DIR_ENV = "SLEUTHKIT_BIN_DIR"
COMMON_SLEUTHKIT_BIN_DIRS = [
    Path.home() / "tools" / "sleuthkit-4.14.0-win32" / "sleuthkit-4.14.0-win32" / "bin",
    Path("C:/Program Files/Autopsy-4.22.1/bin"),
]
COMMON_TLDS = {
    "com",
    "net",
    "org",
    "edu",
    "gov",
    "io",
    "co",
    "in",
    "dev",
    "app",
    "info",
}
