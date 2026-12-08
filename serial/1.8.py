import serial
import time
import re
import subprocess
import sys
import argparse

# This script now controls the DUT via ADB and the REF device via Serial.
BAUD_RATE = 115200
SERIAL_TIMEOUT = 1  # Short timeout for individual reads

def discover_ref_port():
    """
    Discovers a single connected J-Link serial device to be used as the REF device.
    """
    print("Discovering J-Link serial port for REF device...")
    try:
        cmd = "ls -1 /dev/serial/by-id/ | grep 'J-Link'"
        output = subprocess.check_output(cmd, shell=True, text=True).strip()
        ports = [p for p in output.split('\n') if p]
        
        if not ports:
            print("Error: No J-Link devices found.")
            return None
            
        if len(ports) > 1:
            print(f"Warning: Found {len(ports)} J-Link devices. Using the first one: {ports[0]}")
        
        ref_port = f"/dev/serial/by-id/{ports[0]}"
        print(f"Auto-discovered Reference (REF) port: {ref_port}")
        return ref_port

    except subprocess.CalledProcessError:
        print("Error: No J-Link devices found in /dev/serial/by-id/.")
        return None

def send_adb_command(command, timeout=10, check_exit_code=True):
    """
    Sends a command to the DUT via 'adb shell'.
    Returns the command's output.
    """
    # Using 'ot-ctl' as discovered.
    # For commands that might fail (like ping), we can set check_exit_code=False.
    adb_cmd = f"adb shell {command}"
    print(f"CMD -> DUT (ADB): {command}")
    try:
        result = subprocess.run(
            adb_cmd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=check_exit_code
        )
        response = result.stdout.strip()
        if result.stderr and not response:
             response = result.stderr.strip()
        print(f"RSP <- DUT (ADB):\n{response}")
        return response
    except FileNotFoundError:
        print("Error: 'adb' command not found. Is Android Debug Bridge installed and in your PATH?")
        sys.exit(1)
    except subprocess.CalledProcessError as e:
        print(f"ADB command '{command}' failed:")
        print(f"Stderr: {e.stderr.strip()}")
        return e.stderr.strip()
    except subprocess.TimeoutExpired:
        print(f"ADB command '{command}' timed out.")
        return ""

def configure_dut_via_adb():
    """Configures the DUT via ADB to create a Thread network and returns the dataset."""
    print("\n--- Configuring DUT (via ADB) ---")
    
    send_adb_command("ot-ctl factoryreset")
    time.sleep(3)

    commands = [
        "ot-ctl dataset init new",
        "ot-ctl dataset commit active",
        "ot-ctl ifconfig up",
        "ot-ctl thread start"
    ]
    for command in commands:
        response = send_adb_command(command)
        if not check_response(response, "Done"):
            print(f"DUT command '{command}' failed.")
            return None

    print("Waiting for DUT to become 'leader'...")
    start_time = time.time()
    is_leader = False
    while time.time() - start_time < 30:
        state_response = send_adb_command("ot-ctl state")
        if check_response(state_response, "leader"):
            print("Device is now in 'leader' state.")
            is_leader = True
            break
        time.sleep(2)
    
    if not is_leader:
        print("Timeout! DUT failed to enter 'leader' state.")
        return None

    response = send_adb_command("ot-ctl dataset active -x")
    dataset_match = re.search(r"^[0-9a-fA-F]{50,}$", response, re.MULTILINE)
    if dataset_match:
        dataset = dataset_match.group(0)
        print(f"Extracted DUT active dataset: {dataset}")
        return dataset
    else:
        print("Failed to extract DUT active dataset.")
        return None

def ping_test_from_dut(ip_address):
    """Executes a ping6 test from the DUT to the REF device."""
    if not ip_address:
        print("Ping test skipped: Invalid IP address.")
        return False
    
    # Command as requested by the user, executed on the DUT.
    ping_command = f"ping6 -c 1 -i 1 -s 128 {ip_address}"
    
    print(f"\n--- Starting Ping Test from DUT to {ip_address} ---")
    # We set check_exit_code=False because ping returns non-zero on failure,
    # which we want to handle as a test result, not a script error.
    response = send_adb_command(ping_command, timeout=20, check_exit_code=False)

    # Check for success in the response string.
    if response and ("0% packet loss" in response or "1 received" in response):
         return True
    else:
         return False

def interactive_mode():
    """Lists available serial ports and opens one with picocom."""
    print("Finding available serial ports...")
    try:
        cmd = "ls -1 /dev/serial/by-id/ | grep 'J-Link'"
        output = subprocess.check_output(cmd, shell=True, text=True)
        ports = output.strip().split('\n')
    except subprocess.CalledProcessError:
        print("No J-Link devices found in /dev/serial/by-id/")
        sys.exit(1)

    if not ports or not ports[0]:
        print("No J-Link devices found.")
        sys.exit(1)

    print("\nAvailable J-Link ports:")
    for i, port_name in enumerate(ports):
        print(f"  {i}: {port_name}")

    try:
        choice = int(input(f"\nEnter the number of the port to connect to (0-{len(ports)-1}): "))
        if not 0 <= choice < len(ports):
            raise ValueError
    except (ValueError, EOFError):
        print("Invalid selection.")
        sys.exit(1)

    selected_port_name = ports[choice]
    full_port_path = f"/dev/serial/by-id/{selected_port_name}"
    
    picocom_cmd = f"picocom -b 115200 {full_port_path}"
    print(f"\nExecuting: {picocom_cmd}")
    print(">>> To exit picocom, press Ctrl+A then Ctrl+X <<<")
    
    try:
        subprocess.run(picocom_cmd, shell=True, check=True)
    except subprocess.CalledProcessError as e:
        print(f"picocom exited with an error: {e}")
    except FileNotFoundError:
        print("Error: 'picocom' command not found. Please make sure it is installed.")
        print("You can usually install it with: sudo apt-get install picocom")

def open_serial(port):
    """Opens the serial port connection."""
    try:
        ser = serial.Serial(port, BAUD_RATE, timeout=SERIAL_TIMEOUT, rtscts=True)
        print(f"Successfully connected to {port}")
        ser.reset_input_buffer()
        ser.reset_output_buffer()
        ser.write(b"\r\n")
        time.sleep(0.5)
        initial_response = ser.read(ser.in_waiting).decode(errors='ignore')
        if ">" not in initial_response:
            print(f"Warning: No initial prompt '>' from {port}. Device might be busy or unresponsive.")
        return ser
    except serial.SerialException as e:
        print(f"Cannot connect to {port}: {e}")
        sys.exit(1)

def send_command(ser, command, timeout=10):
    """Sends a command to the REF device and returns the full response."""
    ser.reset_input_buffer()
    print(f"CMD -> {ser.port}: {command}")
    ser.write(f"{command}\r\n".encode())
    response = ""
    start_time = time.time()
    while time.time() - start_time < timeout:
        if ser.in_waiting > 0:
            response_chunk = ser.read(ser.in_waiting).decode(errors='ignore')
            response += response_chunk
            if ">" in response_chunk:
                break
        time.sleep(0.1)
    print(f"RSP <- {ser.port}:\n{response.strip()}")
    return response.strip()

def check_response(response, expected):
    """Checks if the response contains the expected content."""
    return expected.lower() in response.lower()

def wait_for_state(ser, expected_state, timeout=30):
    """Polls the REF device state until it matches the expected state or times out."""
    print(f"Waiting for REF device {ser.port} to enter '{expected_state}' state...")
    start_time = time.time()
    while time.time() - start_time < timeout:
        response = send_command(ser, "state")
        if expected_state.lower() in response.lower():
            print(f"REF device is now in '{expected_state}' state.")
            return True
        time.sleep(2)
    print(f"Timeout! REF device failed to enter '{expected_state}' state within {timeout} seconds.")
    return False

def configure_reference_device(ser, dataset):
    """Configures the reference device as an SSED child node."""
    print("\n--- Configuring Reference Device ---")
    send_command(ser, "factoryreset")
    time.sleep(3)
    commands = [
        f"dataset set active {dataset}", "dataset commit active", "ifconfig up", "thread start",
        "mode -", "csl period 500000", "csl timeout 30"
    ]
    for command in commands:
        if not check_response(send_command(ser, command), "Done"):
            print(f"Reference device command '{command}' failed.")
            return None
    if not wait_for_state(ser, "child"):
        return None
    response = send_command(ser, "ipaddr mleid")
    ip_match = re.search(r"^(fd[0-9a-f:]+)", response, re.MULTILINE)
    if ip_match:
        ip_address = ip_match.group(1)
        print(f"Extracted MLEID IP: {ip_address}")
        return ip_address
    else:
        print("Failed to extract MLEID IP address.")
        return None

def main():
    parser = argparse.ArgumentParser(description="Thread CSL Test Script (DUT via ADB, REF via Serial).")
    parser.add_argument('--ref', default=None, help='REF device serial port (if not specified, will auto-discover).')
    parser.add_argument('--interactive', action='store_true', help='Open an interactive picocom session to a selected device.')
    args = parser.parse_args()

    if args.interactive:
        interactive_mode()
        sys.exit(0)

    dataset = configure_dut_via_adb()
    if not dataset:
        print("\nDUT configuration or dataset extraction failed.")
        sys.exit(1)

    ref_port = args.ref
    if not ref_port:
        ref_port = discover_ref_port()
        if not ref_port:
            sys.exit(1)

    ref_ser = open_serial(ref_port)

    try:
        ip_address = configure_reference_device(ref_ser, dataset)
        if not ip_address:
            print("\nReference device configuration failed.")
            return

        print("\nWaiting for network to stabilize (20 seconds)...")
        time.sleep(20)

        if ping_test_from_dut(ip_address):
            print("\n✅ Ping Test SUCCESSFUL!")
        else:
            print("\n❌ Ping Test FAILED!")

    finally:
        if 'ref_ser' in locals() and ref_ser and ref_ser.is_open:
            ref_ser.close()
            print(f"Serial port {ref_port} closed.")

if __name__ == "__main__":
    main()
