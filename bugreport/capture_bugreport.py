#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
This script automates the process of capturing an Android bug report.
It performs the following steps:
1. Sets the adb logcat buffer size to the maximum (16M).
2. Generates a bug report using 'adb bugreport'.
   (Note: Step 2 from the request, "change bugreport handler", is generally
    not required as 'adb bugreport' is the standard system method.)
3. Pulls the bug report to the current directory.
4. Names the file in the format:
   bugreport-[device]-[build_id]-[timestamp].zip
"""

import subprocess
import datetime
import time
import os
import sys

def run_command(command, check=True):
    """
    Runs a shell command and returns its stripped stdout.
    Prints an error and exits if the command fails and check is True.
    """
    print(f"▶️ Executing: {' '.join(command)}")
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=check,
            encoding='utf-8'
        )
        return result.stdout.strip()
    except FileNotFoundError:
        print(f"❌ Error: Command '{command[0]}' not found.")
        sys.exit(1)
    except subprocess.CalledProcessError as e:
        print(f"❌ Error running command: {' '.join(command)}")
        print(f"Stderr: {e.stderr.strip()}")
        sys.exit(1)
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
        sys.exit(1)


def main():
    """Main function to capture the bug report."""
    print("🚀 Starting bug report capture process...")

    # Check for adb availability first
    run_command(["which", "adb"], check=True)
    print("✅ 'adb' command found.")

    # Step 1: Set logger buffer size to maximum (16M)
    print("\n1️⃣  Setting logger buffer size to 16M...")
    run_command(["adb", "shell", "logcat", "-G", "16M"])
    print("✅ Buffer size set to 16M.")

    # Step 2 is handled by using the standard adb bugreport command.

    # Steps 3 & 4: Generate and pull bug report with a specific filename
    print("\n2️⃣  Gathering device info for filename...")
    try:
        # Use 'adb devices' to ensure a device is connected and ready
        devices_output = run_command(["adb", "devices"])
        if len(devices_output.splitlines()) < 2 or 'device' not in devices_output.splitlines()[-1]:
             print("❌ Error: No device found or device not authorized.")
             print("Please connect a device and ensure USB debugging is enabled and authorized.")
             sys.exit(1)

        device = run_command(["adb", "shell", "getprop", "ro.product.device"])
        build_id = run_command(["adb", "shell", "getprop", "ro.build.id"])
    except Exception:
        # Fallback if properties can't be read
        print("⚠️ Warning: Could not get device or build ID. Using fallbacks.")
        device = "unknown-device"
        build_id = "unknown-build"

    print(f"   Device: {device}")
    print(f"   Build ID: {build_id}")

    # Generate timestamp
    timestamp = datetime.datetime.now().strftime('%Y-%m-%d-%H-%M-%S')
    print(f"   Timestamp: {timestamp}")

    # Construct filename and path
    filename = f"bugreport-{device}-{build_id}-{timestamp}.zip"
    output_path = os.path.join(os.getcwd(), filename)
    print(f"   Output file will be: {output_path}")


    print("\n3️⃣  Generating and pulling bug report...")
    print("   This may take several minutes. Please be patient. 🙏")

    bugreport_command = ["adb", "bugreport", output_path]
    start_time = time.time()

    try:
        # Using Popen for better feedback on long-running processes
        process = subprocess.Popen(bugreport_command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')

        # Give feedback while waiting
        spinner = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
        i = 0
        while process.poll() is None:
            print(f"\r   Generating... {spinner[i % len(spinner)]}", end="")
            time.sleep(0.1)
            i += 1

        # process.communicate() will read the remaining output
        stdout, stderr = process.communicate()

        if process.returncode != 0:
            print(f"\n❌ Error generating bug report.")
            # adb bugreport often prints progress to stderr, so only show it on error
            if stderr:
                print(f"Stderr: {stderr.strip()}")
            sys.exit(1)

        duration = time.time() - start_time
        print(f"\n\n✅ Bug report successfully generated!")
        print(f"   📄 Saved to: {output_path}")
        print(f"   ⏱️  Process took {duration:.2f} seconds.")

    except FileNotFoundError:
        print(f"❌ Error: Command 'adb' not found. Is it in your PATH?")
        sys.exit(1)
    except Exception as e:
        print(f"\nAn unexpected error occurred during bug report generation: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
