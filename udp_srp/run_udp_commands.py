import subprocess
import time
import os
import re
import shlex
from datetime import datetime

# Constants for device types
DEVICE_TYPE_BOARD = "board"
DEVICE_TYPE_ADB = "adb"


def run_command(cmd, check=True):
    """Run a shell command and stream its output."""
    print(f"$ {cmd}")
    process = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')

    output_lines = []
    for line in iter(process.stdout.readline, ''):
        print(line, end='')
        output_lines.append(line)

    process.stdout.close()
    return_code = process.wait()

    if check and return_code != 0:
        raise Exception(f"Command failed: {cmd} with return code {return_code}")

    return "".join(output_lines)


def get_docker_containers():
    """Get list of running Docker containers with Thread image."""
    cmd = "docker ps --filter 'ancestor=us-west2-docker.pkg.dev/pte-thread-artifacts/docker-thread/ot-posix' --format '{{.Names}}' | grep -v '^$'"
    try:
        names = run_command(cmd).split("\n")
        return [name.strip() for name in names if name.strip()]
    except:
        return []


def get_adb_devices():
    """Get list of connected ADB devices."""
    cmd = "adb devices"
    output = run_command(cmd)
    devices = []
    for line in output.split("\n")[1:]:
        if line.strip():
            device_id, status = line.split("\t")
            if status == "device":
                devices.append(device_id)
    return devices


def run_ot_ctl(cmd, device):
    """Run ot-ctl command on specified device (board or adb)."""
    if device["type"] == DEVICE_TYPE_BOARD:
        ot_ctl_cmd = f"./build/posix/src/posix/ot-ctl {cmd}"
        docker_cmd = f"docker exec {device['name']} bash -c 'cd /openthread && {ot_ctl_cmd}'"
        output = run_command(docker_cmd)
        if cmd == "dataset active -x":
            output = re.sub(r'\s*Done\s*$', '', output, flags=re.MULTILINE)
            output = output.strip()
        elif cmd == "ipaddr mleid":
            output = output.replace("Done", "").strip()
            if not output:
                raise Exception("No MLEID address returned. Check Thread network state.")
            if not re.match(r'^fd[0-9a-f]{1,4}(:[0-9a-f]{1,4}){7}$', output):
                raise Exception(f"Invalid MLEID address: {output} (expected 8 groups of 1-4 hex digits starting with 'fd')")
        return output
    elif device["type"] == DEVICE_TYPE_ADB:
        adb_cmd = f"adb -s {device['name']} shell ot-ctl {cmd}"
        output = run_command(adb_cmd)
        output = output.replace("Done", "").strip()
        if cmd == "ipaddr mleid":
            if not output:
                raise Exception("No MLEID address returned. Check Thread network state.")
            if not re.match(r'^fd[0-9a-f]{1,4}(:[0-9a-f]{1,4}){7}$', output):
                raise Exception(f"Invalid MLEID address: {output} (expected 8 groups of 1-4 hex digits starting with 'fd')")
        return output
    else:
        raise Exception(f"Unsupported device type: {device['type']}")


def clean_devices(devices):
    """Remove devices with non-running Docker containers."""
    running_containers = get_docker_containers()
    cleaned_devices = []
    removed = []
    for device in devices:
        if device["type"] == DEVICE_TYPE_ADB:
            cleaned_devices.append(device)
        elif device["type"] == DEVICE_TYPE_BOARD and device["name"] in running_containers:
            cleaned_devices.append(device)
        else:
            removed.append(device["name"])
    if removed:
        print(f"Removed non-running containers from device list: {', '.join(removed)}")
    return cleaned_devices


def identify_leader_child(devices, dataset_file="dataset.txt"):
    """Identify Leader and Child devices based on state and dataset."""
    leader = None
    child = None
    for device in devices:
        state = run_ot_ctl("state", device)
        if "leader" in state.lower():
            leader = device
        elif "child" in state.lower() or "router" in state.lower():
            child = device
    if not leader or not child:
        raise Exception("Could not identify Leader and Child devices. Ensure both are configured.")
    return leader, child


def setup_leader(device, dataset_file="dataset.txt"):
    """Configure the device as a Thread Leader."""
    print(f"Configuring {device['name']} ({device['type']}) as Leader...")
    run_ot_ctl("factoryreset", device)
    if device["type"] == DEVICE_TYPE_ADB:
        run_command(f"adb -s {device['name']} shell echo", check=False)
    time.sleep(5)
    print("Forcing channel to 25 to avoid Wi-Fi/BT interference...")
    run_ot_ctl("channel 25", device)
    time.sleep(1)
    run_ot_ctl("dataset init new", device)
    run_ot_ctl("dataset commit active", device)
    run_ot_ctl("ifconfig up", device)
    run_ot_ctl("thread start", device)
    time.sleep(12)
    state = run_ot_ctl("state", device)
    if "leader" in state.lower():
        print("Leader configured successfully.")
        dataset = run_ot_ctl("dataset active -x", device)
        if not re.match(r'^[0-9a-fA-F]+$', dataset):
            raise Exception(f"Invalid dataset generated: {dataset}")
        with open(dataset_file, "w") as f:
            f.write(dataset)
        ipaddr = run_ot_ctl("ipaddr mleid", device)        
        return ipaddr
    else:
        raise Exception(f"Failed to become Leader. State: {state}")


def setup_child(device, dataset_file="dataset.txt"):
    """Configure the device as a Thread Child."""
    if not os.path.exists(dataset_file):
        raise Exception(f"Dataset file {dataset_file} not found. Please setup Leader first.")
    print(f"Configuring {device['name']} ({device['type']}) as Child...")
    run_ot_ctl("factoryreset", device)
    if device["type"] == DEVICE_TYPE_ADB:
        run_command(f"adb -s {device['name']} shell echo", check=False)
    time.sleep(5)
    with open(dataset_file, "r") as f:
        dataset = f.read().strip()
    dataset = dataset.replace("Done", "").strip()
    if not re.match(r'^[0-9a-fA-F]+$', dataset):
        raise Exception(f"Invalid dataset in {dataset_file}: {dataset}")
    run_ot_ctl(f"dataset set active {dataset}", device)
    run_ot_ctl("dataset commit active", device)
    run_ot_ctl("ifconfig up", device)
    run_ot_ctl("thread start", device)
    time.sleep(12)
    state = run_ot_ctl("state", device)
    if "child" in state.lower() or "router" in state.lower():
        print("Child configured successfully.")
        ipaddr = run_ot_ctl("ipaddr mleid", device)
        return ipaddr
    else:
        raise Exception(f"Failed to join as Child. State: {state}")


def run_ping6_test(source_device, dest_ip, size=64, count=1):
    """Run ping6 test from source to destination IP over Thread."""
    start_time = datetime.now().strftime("%H:%M:%S")
    print(f"Running ping6 test from {source_device['name']} ({source_device['type']}) to {dest_ip} with packet size {size} bytes...")

    ping6_paths = [
        "/system/bin/ping6",
        "ping6",
        "/data/local/tmp/ping6",
        "/usr/bin/ping6"
    ]
    ping6_cmd_path = None
    for path in ping6_paths:
        if source_device["type"] == DEVICE_TYPE_BOARD:
            check_cmd = f"docker exec {source_device['name']} bash -c '{path} -c 1 {dest_ip}'"
        else:
            check_cmd = f"adb -s {source_device['name']} shell {path} -c 1 {dest_ip}"
        try:
            output = run_command(check_cmd)
            print(f"Ping6 found at {path}: {output}")
            ping6_cmd_path = path
            break
        except Exception as e:
            print(f"Failed to run {path} on {source_device['name']}: {e}")
            continue
    
    if not ping6_cmd_path:
        raise Exception(
            f"ping6 not found on {source_device['name']}. "
            f"Tried paths: {', '.join(ping6_paths)}. "
            "Please ensure ping6 is installed and accessible."
        )

    if source_device["type"] == DEVICE_TYPE_BOARD:
        ping_cmd = (
            f"docker exec {source_device['name']} bash -c "
            f