"""Run the complete Lesson 69 Zero-Copy Interoperability pipeline end-to-end."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for script in [
    "01_write_delta_lakehouse.py",
    "02_uniform_iceberg_bridge.py",
    "04_cross_engine_and_streaming_demo.py",
]:
    print(f"\n=== Running {script} ===")
    subprocess.run([sys.executable, str(ROOT / script)], check=True)
print("\nAll steps completed cleanly! Start the live catalog server with:")
print("  python 03_interop_catalog_server.py")
