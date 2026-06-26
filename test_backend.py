import time
import sys

print("Starting simulated backend server...", flush=True)

for i in range(1, 6):
    time.sleep(2)
    print(f"[INFO] Server running... tick {i}", flush=True)
    
print("Backend server finished.", flush=True)
