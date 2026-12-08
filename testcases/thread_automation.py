import subprocess
import time
import os
import re
import shlex
from datetime import datetime
import multiprocessing
import csv
import threading 


# Constants for device types
DEVICE_TYPE_BOARD = "board"
DEVICE_TYPE_ADB = "adb"




def run_command(cmd, check=True):
    """使用线程安全地读取 stdout 和 stderr，解决 multiprocessing 序列化错误。"""
    print(f"$ {cmd}")
    process = subprocess.Popen(
        cmd, shell=True, 
        stdout=subprocess.PIPE, 
        stderr=subprocess.PIPE, 
        text=True, 
        encoding='utf-8', 
        errors='replace'
    )

    stdout_lines = []
    stderr_lines = []

    # 定义读取函数
    def read_stdout():
        for line in iter(process.stdout.readline, ''):
            if line:
                stdout_lines.append(line)
                print(line, end='') # 实时打印

    def read_stderr():
        for line in iter(process.stderr.readline, ''):
            if line:
                stderr_lines.append(line)
                print(line, end='') # 实时打印

    # 创建并启动线程
    t1 = threading.Thread(target=read_stdout)
    t2 = threading.Thread(target=read_stderr)
    t1.start()
    t2.start()

    # 等待进程结束和线程完成
    return_code = process.wait()
    t1.join()
    t2.join()

    full_stdout = "".join(stdout_lines)
    full_stderr = "".join(stderr_lines)

    if check and return_code != 0:
        raise Exception(f"Command failed: {cmd} with return code {return_code}\nStderr: {full_stderr}")

    return full_stdout, full_stderr


def get_docker_containers():
    """Get list of running Docker containers with Thread image."""
    cmd = "docker ps --filter 'ancestor=us-west2-docker.pkg.dev/pte-thread-artifacts/docker-thread/ot-posix' --format '{{.Names}}' | grep -v '^$'"
    try:
        names = run_command(cmd)[0].split("\n")
        return [name.strip() for name in names if name.strip()]
    except:
        return []


def get_latest_container():
    """Get the name of the latest running Docker container."""
    cmd = (
        "docker ps --latest --filter 'ancestor=us-west2-docker.pkg.dev/pte-thread-artifacts/docker-thread/ot-posix' "
        "--format '{{.Names}}' | grep -v '^$'"
    )
    try:
        name = run_command(cmd)[0]
        if name:
            return name
        else:
            raise Exception("No running Thread containers found.")
    except Exception as e:
        raise Exception(f"Failed to get latest container: {e}")


def get_adb_devices():
    """Get list of connected ADB devices."""
    cmd = "adb devices"
    output, _ = run_command(cmd) # Unpack stdout, ignore stderr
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
        output, _ = run_command(docker_cmd)
    elif device["type"] == DEVICE_TYPE_ADB:
        adb_cmd = f"adb -s {device['name']} shell ot-ctl {cmd}"
        output, _ = run_command(adb_cmd)
    else:
        raise Exception(f"Unsupported device type: {device['type']}")

    # --- Generic output processing ---
    
    # For `ipaddr mleid`, perform special, more robust parsing
    if cmd == "ipaddr mleid":
        mleid_line = ""
        for line in output.splitlines():
            # Look for a line starting with 'fd' which is characteristic of a MLEID
            if line.strip().startswith("fd"):
                mleid_line = line.strip()
                break # Found the first one, break out
        
        if not mleid_line:
            raise Exception("No MLEID address returned from 'ipaddr mleid' command. Check Thread network state.")
        
        # Use regex to validate the format of the found address line
        if not re.match(r'^fd[0-9a-f]{1,4}(:[0-9a-f]{1,4}){7}$', mleid_line):
            raise Exception(f"Invalid MLEID address format: '{mleid_line}' (expected 8 groups of 1-4 hex digits starting with 'fd')")
        
        return mleid_line # Return only the clean IP address

    # For `dataset active -x`, perform special cleaning
    if cmd == "dataset active -x":
        # Remove trailing "Done" and surrounding whitespace
        clean_output = re.sub(r'\s*Done\s*$', '', output, flags=re.MULTILINE).strip()
        return clean_output

    # For all other commands, use the generic cleaning method
    return output.replace("Done", "").strip()


def start_thread_daemon():
    """Start Thread daemon using Docker and return the container name."""
    print("Starting Thread daemon in Docker container...")
    before_containers = get_docker_containers()
    docker_cmd = (
        "docker run -itd --device=/dev/ttyACM0 --device=/dev/net/tun "
        "--cap-add=NET_ADMIN --sysctl net.ipv6.conf.all.disable_ipv6=0 "
        "us-west2-docker.pkg.dev/pte-thread-artifacts/docker-thread/ot-posix "
        "./build/posix/src/posix/ot-daemon 'spinel+hdlc+uart:///dev/ttyACM0?uart-baudrate=1000000' "
        "--verbose -B eth0"
    )
    try:
        result = subprocess.run(docker_cmd, shell=True, capture_output=True, text=True)
        if result.returncode != 0:
            raise Exception(f"Docker run failed: {result.stderr}")
        container_id = result.stdout.strip()
        time.sleep(2)
        container_name = get_latest_container()
        if container_name in before_containers:
            print(f"Container {container_name} was already running.")
        else:
            print(f"Thread daemon started in container {container_name}.")
        return container_name
    except Exception as e:
        print(f"Failed to start Thread daemon: {e}")
        return None


def setup_leader(device, dataset_file="dataset.txt"):
    """Configure the device as a Thread Leader."""
    print(f"Configuring {device['name']} ({device['type']}) as Leader...")
    run_ot_ctl("factoryreset", device)
    if device["type"] == DEVICE_TYPE_ADB:
        _, _ = run_command(f"adb -s {device['name']} shell echo", check=False)
    time.sleep(5)
    # Force channel to 25 to avoid Wi-Fi interference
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
        print(f"iperf3 --timestamps -s -i 1 -B {ipaddr}")
        print(f"iperf3 --timestamps -6 -c {ipaddr} -u -b 20k -i 1 -t 43200 -l 1232")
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
        _, _ = run_command(f"adb -s {device['name']} shell echo", check=False)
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
        print(f"iperf3 --timestamps -s -i 1 -B {ipaddr}")
        print(f"iperf3 --timestamps -6 -c {ipaddr} -u -b 20k -i 1 -t 43200 -l 1232")
        return ipaddr
    else:
        raise Exception(f"Failed to join as Child. State: {state}")


def get_wifi_ipv6(device, interface="wlan0"):
    """Get the link-local IPv6 address for the specified Wi-Fi interface."""
    print(f"Retrieving IPv6 address for {device['name']} ({device['type']}) on {interface}...")
    if device["type"] == DEVICE_TYPE_BOARD:
        cmd = f"docker exec {device['name']} ip -f inet6 addr show {interface}"
    else:
        cmd = f"adb -s {device['name']} shell ip -f inet6 addr show {interface}"
    try:
        output, _ = run_command(cmd)
        for line in output.split("\n"):
            if "scope link" in line:
                match = re.search(r'inet6 (fe80::[0-9a-f:]+)/\d+\s+scope link', line)
                if match:
                    ip = match.group(1)
                    return f"{ip}%{interface}"
        raise Exception(f"No link-local IPv6 address found on {interface}")
    except Exception as e:
        raise Exception(f"Failed to retrieve IPv6 address: {e}")


def save_iperf_data_to_csv(data, filename="iperf_results.csv"):
    """Saves iperf results (bitrate and timestamp) to a CSV file."""
    with open(filename, 'w', newline='') as csvfile:
        csv_writer = csv.writer(csvfile)
        csv_writer.writerow(["Bitrate", "Timestamp"]) # Header
        for row in data:
            csv_writer.writerow(row)
    print(f"\niperf results saved to {filename}")


def run_iperf3_test(server_device, client_device, duration=60):
    """運行 iperf3 測試並精準抓取 receiver (接收端) 的 Bitrate。"""
    print(f"Starting iperf3 server on {server_device['name']}...")
    server_ip = run_ot_ctl("ipaddr mleid", server_device)
    
    # 啟動伺服器端
    if server_device["type"] == DEVICE_TYPE_BOARD:
        server_cmd = f"docker exec -d {server_device['name']} bash -c 'iperf3 --timestamps -s -i 1 -B {server_ip}'"
    else:
        server_cmd = f"adb -s {server_device['name']} shell 'nohup iperf3 --timestamps -s -i 1 -B {server_ip} > /dev/null 2>&1 &'"
    
    run_command(server_cmd, check=False)
    time.sleep(3)

    processed_iperf_data = []

    def execute_test(mode_name, is_reverse):
        rev_flag = "-R" if is_reverse else ""
        print(f"\nRunning {mode_name} iperf3 client on {client_device['name']}...")
        
        if client_device["type"] == DEVICE_TYPE_BOARD:
            cmd = f"docker exec {client_device['name']} bash -c 'iperf3 --timestamps {rev_flag} -6 -c {server_ip} -u -b 90k -i 1 -t {duration} -l 1232'"
        else:
            cmd = f"adb -s {client_device['name']} shell \"iperf3 --timestamps {rev_flag} -6 -c {server_ip} -u -b 90k -i 1 -t {duration} -l 1232\""
        
        stdout, _ = run_command(cmd)

        # 修正：精準抓取報表末尾包含 "receiver" 的那一行
        try:
            lines = stdout.splitlines()
            for line in lines:
                if "receiver" in line:
                    bitrate_match = re.search(r'([\d.]+)\s+Kbits/sec', line)
                    jitter_match = re.search(r'([\d.]+)\s+ms', line)
                    
                    bitrate_val = bitrate_match.group(1) if bitrate_match else "0.0"
                    jitter_val = jitter_match.group(1) if jitter_match else "0.000"
                    
                    # 根據測試模式存入數據
                    processed_iperf_data.append({
                        'type': 'TX' if not is_reverse else 'RX', # 正向測試結果存為 TX 行數據，反向存為 RX
                        'bitrate': bitrate_val,
                        'jitter': jitter_val,
                        'timestamp': datetime.now().strftime("%a %b %d %H:%M:%S %Y"),
                        'full_line': line.strip()
                    })
                    print(f"DEBUG: 擷取到 {mode_name} 接收速率: {bitrate_val} Kbits/sec")
        except Exception as e:
            print(f"解析 {mode_name} 摘要失敗: {e}")

    # 1. 跑正向測試 (對應表格第一行 TX)
    execute_test("forward", False)
    # 2. 跑反向測試 (對應表格第二行 RX)
    execute_test("reverse", True)

    # 清理伺服器
    if server_device["type"] == DEVICE_TYPE_BOARD:
        run_command(f"docker exec {server_device['name']} pkill iperf3", check=False)
    else:
        run_command(f"adb -s {server_device['name']} shell killall iperf3", check=False)

    return processed_iperf_data
def run_wifi_iperf3_test(server_device, client_device, duration=120):
    """Run iperf3 test between server and client over Wi-Fi."""
    print(f"Starting iperf3 server on {server_device['name']} ({server_device['type']})...")
    server_ip = get_wifi_ipv6(server_device, interface="wlan0")
    print(f"Server IP: {server_ip}")
    
    if server_device["type"] == DEVICE_TYPE_BOARD:
        server_cmd = (
            f"docker exec -d {server_device['name']} bash -c "
            f"'iperf3 --timestamps -s -i 1'"
        )
    else:
        server_cmd = (
            f"adb -s {server_device['name']} shell iperf3 --timestamps -s -i 1"
        )
        run_command(server_cmd, check=False)
        time.sleep(2)

    print(f"Running iperf3 client on {client_device['name']} ({client_device['type']})...")
    if client_device["type"] == DEVICE_TYPE_BOARD:
        forward_cmd = (
            f"docker exec {client_device['name']} bash -c "
            f"'iperf3 --timestamps -c {server_ip} -i 1 -t {duration} -6'"
        )
        reverse_cmd = (
            f"docker exec {client_device['name']} bash -c "
            f"'iperf3 --timestamps -c {server_ip} -i 1 -t {duration} -6 -R'"
        )
    else:
        forward_cmd = (
            f"adb -s {client_device['name']} shell "
            f"iperf3 --timestamps -c {server_ip} -i 1 -t {duration} -6"
        )
        reverse_cmd = (
            f"adb -s {client_device['name']} shell "
            f"iperf3 --timestamps -c {server_ip} -i 1 -t {duration} -6 -R"
        )
    try:
        forward_result, _ = run_command(forward_cmd)
        print(f"Forward iperf3 Output: {forward_result}")
        reverse_result, _ = run_command(reverse_cmd)
        print(f"Reverse iperf3 Output: {reverse_result}")
    except Exception as e:
        print(f"Wifi iperf3 test failed: {e}")


def save_combined_results_to_file(ping_summary, iperf_data, filename="combined_results.txt"):
    """
    Saves combined ping and iperf results to a formatted text file.
    Format:
    TX\t<avg_rtt>\t<packet_loss_percent>\t<ping_timestamp>\t"<full_ping_summary>"
    RX\t<bitrate>\t<jitter>\t<iperf_timestamp>\t"<full_iperf_line>"
    """
    with open(filename, 'w') as f:
        # Write Ping Data (TX)
        if ping_summary and ping_summary.get('avg') is not None:
            ping_timestamp_str = ping_summary['start_time_obj'].strftime("%a %b %d %H:%M:%S %Y")
            full_ping_summary_str = ping_summary['full_output'].replace('\n', ' ').strip()
            f.write(f"TX\t{ping_summary['avg']}\t{ping_summary['loss']}\t{ping_timestamp_str}\t\"{full_ping_summary_str}\"\n")

        # Write Iperf Data (RX)
        for iperf_entry in iperf_data:
            f.write(f"RX\t{iperf_entry['bitrate']}\t{iperf_entry['jitter']}\t{iperf_entry['timestamp']}\n")
    print(f"\nCombined results saved to {filename}")


def save_iperf_latency_to_csv(ping_summary, iperf_data, selected_coex_scenario, filename="iperf_latency_results.csv"):
    """
    將結果儲存為符合 PKK4 表格格式的 CSV 文件。
    """
    file_exists = os.path.exists(filename)
    
    with open(filename, 'a', newline='') as csvfile:
        # 使用 tab 或逗號作為分隔符，建議使用逗號以符合標準 CSV
        csv_writer = csv.writer(csvfile)
        
        # 1. 寫入標題列 (僅在文件不存在時)
        if not file_exists:
            csv_writer.writerow(["PKK4", "", "KPI", "Throughput", "Timestamps", "Latency"])

        # 提取 iperf 的 TX 和 RX 數據
        iperf_tx = next((item for item in iperf_data if item['type'] == 'TX'), None)
        iperf_rx = next((item for item in iperf_data if item['type'] == 'RX'), None)

        # 2. 寫入 TX 行 (包含 Ping 延遲詳情)
        if ping_summary and ping_summary.get('avg') is not None:
            ping_start_time = ping_summary['start_time_obj'].strftime('%H:%M:%S')
            
            # 格式化 Latency 欄位的多行文字
            latency_detail = (
                f"{ping_summary['transmitted']} packets transmitted, {ping_summary['received']} received, {ping_summary['loss']}% packet loss\n"
                f"RTT min/avg/max/mdev = {ping_summary['min']}/{ping_summary['avg']}/{ping_summary['max']}/{ping_summary['mdev']} ms\n"
                f"Start time:{ping_start_time}"
            )
            
            csv_writer.writerow([
                selected_coex_scenario,                # PKK4 欄位
                "TX",                                  # 類型
                "7",                                   # KPI 固定為 7
                iperf_tx['bitrate'] if iperf_tx else "", # Throughput
                iperf_tx['timestamp'] if iperf_tx else "", # Timestamps
                latency_detail                         # Latency 詳情
            ])

        # 3. 寫入 RX 行
        if iperf_rx:
            csv_writer.writerow([
                "",                                    # PKK4 欄位留空
                "RX",                                  # 類型
                "3.5",                                 # KPI 固定為 3.5
                iperf_rx['bitrate'],                   # Throughput
                iperf_rx['timestamp'],                 # Timestamps
                ""                                     # Latency 欄位留空
            ])
            
    print(f"\n結果已成功紀錄至表格格式: {filename}")

def run_ping6_test(source_device, dest_device, size=64):
    """Run ping6 test from source to destination device over Thread."""
    ping_start_datetime = datetime.now()
    start_time = ping_start_datetime.strftime("%H:%M:%S")
    print(f"Running ping6 test from {source_device['name']} ({source_device['type']}) to {dest_device['name']} ({dest_device['type']}) with packet size {size} bytes...")
    dest_ip = run_ot_ctl("ipaddr mleid", dest_device)
    print(f"Destination IP: {dest_ip}")

    # Verify ping6 availability
    ping6_paths = [
        "/system/bin/ping6",  # Preferred path based on your output
        "ping6",  # Default path
        "/data/local/tmp/ping6",  # Common custom path for Android
        "/usr/bin/ping6"  # Alternative path
    ]
    ping6_cmd_path = None
    for path in ping6_paths:
        if source_device["type"] == DEVICE_TYPE_BOARD:
            check_cmd = f"docker exec {source_device['name']} bash -c '{path} -c 1 {dest_ip}'"
        else:
            check_cmd = f"adb -s {source_device['name']} shell {path} -c 1 {dest_ip}"
        try:
            output, _ = run_command(check_cmd)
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

    # Run ping6
    if source_device["type"] == DEVICE_TYPE_BOARD:
        ping_cmd = (
            f"docker exec {source_device['name']} bash -c "
            f"'{ping6_cmd_path} -c 100 -i 1 -s {size} {dest_ip}'"
        )
    else:
        ping_cmd = (
            f"adb -s {source_device['name']} shell "
            f"{ping6_cmd_path} -c 100 -i 1 -s {size} {dest_ip}"
        )
    try:
        ping_output, _ = run_command(ping_cmd)
        
        # Parse ping6 summary
        summary = {}
        for line in ping_output.split("\n"):
            if "packets transmitted" in line:
                match = re.search(r'(\d+) packets transmitted, (\d+) received, ([\d.]+)% packet loss', line)
                if match:
                    summary['transmitted'] = match.group(1)
                    summary['received'] = match.group(2)
                    summary['loss'] = match.group(3)
            if "rtt min/avg/max/mdev" in line:
                match = re.search(r'rtt min/avg/max/mdev = ([\d.]+)/([\d.]+)/([\d.]+)/([\d.]+) ms', line)
                if match:
                    summary['min'] = match.group(1)
                    summary['avg'] = match.group(2)
                    summary['max'] = match.group(3)
                    summary['mdev'] = match.group(4)
        
        # Print results
        print(f"\n============ Ping6 Test Results (size: {size}) ============")
        print(f"{size} bytes")
        if 'transmitted' in summary:
            print(f"{summary['transmitted']} packets transmitted, {summary['received']} received, {summary['loss']}% packet loss")
        if 'min' in summary:
            print(f"RTT min/avg/max/mdev = {summary['min']}/{summary['avg']}/{summary['max']}/{summary['mdev']} ms")
        
        print(f"Start time:{start_time}")
        
        summary['start_time_obj'] = ping_start_datetime
        summary['full_output'] = ping_output
        return summary
    except Exception as e:
        print(f"Ping6 test failed: {e}")
        return {}


def capture_bugreport(device):
    """Generate and pull a bug report from a selected ADB device."""
    if device['type'] != DEVICE_TYPE_ADB:
        raise Exception("Bug reports can only be captured from ADB devices.")

    print(f"🚀 Starting bug report capture for {device['name']}...")

    # Step 1: Set logger buffer size
    print("1️⃣  Setting logger buffer size to 256M")
    _, _ = run_command(f"adb -s {device['name']} shell logcat -G 256M")
    print("✅ Buffer size set.")

    # Step 2: Gather info for filename
    print("\n2️⃣  Gathering device info...")
    try:
        product_device = run_command(f"adb -s {device['name']} shell getprop ro.product.device")[0].strip()
        build_id = run_command(f"adb -s {device['name']} shell getprop ro.build.id")[0].strip()
    except Exception as e:
        print(f"⚠️ Warning: Could not get device properties: {e}. Using fallbacks.")
        product_device = "unknown-device"
        build_id = "unknown-build"

    timestamp = datetime.now().strftime('%Y-%m-%d-%H-%M-%S')
    filename = f"bugreport-{product_device}-{build_id}-{timestamp}.zip"
    output_path = os.path.join(os.getcwd(), filename)

    print(f"   Device: {product_device}")
    print(f"   Build ID: {build_id}")
    print(f"   Output file will be: {output_path}")

    # Step 3: Generate and pull bug report
    print("\n3️⃣  Generating bug report...")
    print("   This may take several minutes. Please be patient. 🙏")
    
    bugreport_cmd = f"adb -s {device['name']} bugreport {output_path}"
    
    try:
        process = subprocess.Popen(bugreport_cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')
        
        spinner = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
        i = 0
        while process.poll() is None:
            print(f"\r   Generating... {spinner[i % len(spinner)]}", end="")
            time.sleep(0.1)
            i += 1
        
        stdout, stderr = process.communicate()

        if process.returncode != 0:
            if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
                print(f"\n❌ Error generating bug report.")
                if stderr:
                    print(f"Stderr: {stderr.strip()}")
                return

        print(f"\n\n✅ Bug report successfully generated!")
        print(f"   📄 Saved to: {output_path}")

    except Exception as e:
        print(f"\nAn unexpected error occurred: {e}")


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


def select_device(devices):
    """Prompt user to select a device, ensuring only running containers are shown."""
    devices = clean_devices(devices)
    if not devices:
        raise Exception("No valid devices available. Run option 1 to start a Docker container or connect an ADB device.")
    print("\nAvailable devices:")
    for i, device in enumerate(devices, 1):
        print(f"{i}. {device['name']} ({device['type']})")
    while True:
        choice = input("Select device (1-{})".format(len(devices)))
        if choice.isdigit() and 1 <= int(choice) <= len(devices):
            return devices[int(choice) - 1]
        print("Invalid choice.")


def identify_leader_child(devices, dataset_file="dataset.txt"):
    """Identify Leader and Child devices based on state and dataset."""
    leader = None
    child = None
    for device in devices:
        state = run_ot_ctl("state", device)
        if "leader" in state.lower():
            leader = device
        elif "child" in state.lower() or "router" in state.lower():
            if os.path.exists(dataset_file):
                child = device
    if not leader or not child:
        raise Exception("Could not identify Leader and Child devices. Ensure both are configured.")
    return leader, child


def prepare_device_for_performance_test():
    """Set up device for performance testing by disabling interfering features."""
    adb_devices = get_adb_devices()
    if not adb_devices:
        print("No ADB devices found.")
        return

    for device_name in adb_devices:
        print(f"\nPreparing device {device_name} for performance testing...")
        
        # Disable BT & WiFi
        print("--> Disabling Bluetooth and Wi-Fi...")
        run_command(f"adb -s {device_name} shell cmd bluetooth_manager disable", check=False)
        run_command(f"adb -s {device_name} shell cmd wifi set-wifi-enabled disabled", check=False)
        
        # Disable BT/WiFi scanning
        print("--> Disabling Bluetooth and Wi-Fi scanning...")
        run_command(f"adb -s {device_name} shell settings put global ble_scan_always_enabled 0", check=False)
        run_command(f"adb -s {device_name} shell settings put global wifi_scan_always_enabled 0", check=False)
        
        # Disable thermal control
        print("--> Disabling thermal control...")
        run_command(f"adb -s {device_name} shell setprop persist.vendor.disable.thermal.control 1", check=False)
        
        # Disable settings intelligence
        print("--> Disabling settings intelligence...")
        run_command(f"adb -s {device_name} shell am force-stop com.google.android.settings.intelligence", check=False)
        
        # Check BT status
        print("--> Waiting for Bluetooth to turn off...")
        run_command(f"adb -s {device_name} shell cmd bluetooth_manager wait-for-state:STATE_OFF", check=False)
        
        # Disable device idle
        print("--> Disabling device idle (Doze mode)...")
        run_command(f"adb -s {device_name} shell dumpsys deviceidle disable", check=False)
        
        # Disable ot-daemon log
        print("--> Suppressing ot-daemon logs...")
        run_command(f"adb -s {device_name} shell setprop log.tag.ot-daemon SUPPRESS", check=False)
        
        # Disable bluetooth snoop log
        print("--> Disabling Bluetooth snoop log...")
        run_command(f"adb -s {device_name} shell setprop persist.bluetooth.btsnooplogmode disabled", check=False)

        print(f"✅ Device {device_name} preparation complete.")

def initialize_devices():
    """Initialize all connected ADB devices with specified commands."""
    prepare_device_for_performance_test()


def disable_wifi_bt():
    """Disable Wi-Fi and Bluetooth on all connected ADB devices."""
    adb_devices = get_adb_devices()
    if not adb_devices:
        print("No ADB devices found.")
        return

    for device_name in adb_devices:
        device = {"type": DEVICE_TYPE_ADB, "name": device_name}
        print(f"Disabling Wi-Fi and Bluetooth on {device['name']} ({device['type']})...")

        # Disable Wi-Fi
        run_command(f"adb -s {device['name']} shell cmd wifi set-wifi-enabled disabled")
        print(f"Wi-Fi disabled on {device['name']}.")

        # Disable Bluetooth
        run_command(f"adb -s {device['name']} shell cmd bluetooth_manager disable")
        print(f"Bluetooth disabled on {device['name']}.")

        # Disable BLE scan always enabled
        run_command(f"adb -s {device['name']} shell settings put global ble_scan_always_enabled 0")
        print(f"Disabled BLE scan always enabled on {device['name']}.")


def set_cpu_frequency_all_devices():
    """Set CPU frequency for all connected ADB devices by running cpu.sh."""
    run_command("bash cpu.sh")


def _capture_bugreports_after_delay_task(device_names, delay_seconds):
    """The task to be run in a background process."""
    import time

    print(f"Background task started. Will capture bug reports in {delay_seconds / 3600} hours.")
    time.sleep(delay_seconds)
    print("Capturing bug reports...")

    for device_name in device_names:
        device = {"type": "adb", "name": device_name}
        try:
            print(f"Capturing bug report for {device['name']}...")
            capture_bugreport(device)
            print(f"Successfully captured bug report for {device['name']}.")
        except Exception as e:
            print(f"Error capturing bug report for {device['name']}: {e}")


def capture_bugreport_all_devices_delayed():
    """Starts background processes to capture bug reports from all devices ."""
    adb_devices = get_adb_devices()
    if not adb_devices:
        print("No ADB devices found.")
        return

    for i in range(1, 3):
        delay = i * 6 * 60 * 60
        
        device_names = [d for d in adb_devices]

        process = multiprocessing.Process(target=_capture_bugreports_after_delay_task, args=(device_names, delay))
        process.daemon = True
        process.start()
    
        print(f"Started a background process (PID: {process.pid}) to capture bug reports from all connected devices in {i * 4} hours.")
    
    print("\nYou can continue using this terminal. The bug reports will be saved automatically.")
    print("IMPORTANT: Do not close this terminal, or the background processes will be terminated.")


def copy_files_to_download_folder(device_id):
    """Copies files from /home/yongze/Thread/basic to the DUT's Download folder."""
    source_dir = "/home/yongze/Thread/basic"
    if not os.path.isdir(source_dir):
        print(f"Source directory {source_dir} not found.")
        return

    files_to_copy = os.listdir(source_dir)
    if not files_to_copy:
        print(f"No files found in {source_dir}.")
        return

    print(f"Copying {len(files_to_copy)} files to device {device_id}...")
    for filename in files_to_copy:
        source_file = os.path.join(source_dir, filename)
        if os.path.isfile(source_file):
            quoted_source_file = shlex.quote(source_file)
            run_command(f"adb -s {device_id} push {quoted_source_file} /storage/emulated/0/Download/")
    print("--- File copy finished ---")

def skip_initial_setup(device_id):
    """Skip initial setup wizard and configure device."""
    print("跳過初始設定 (Bringing to home screen)")
    # This command is more reliable than the FOUR_CORNER_EXIT intent, as it simply brings the device to the home screen.
    run_command(f'adb -s "{device_id}" shell am start -c android.intent.category.HOME -a android.intent.action.MAIN', check=False)
    time.sleep(1)
    print("1. Modify screen timeout to 30 minutes")
    run_command(f'timeout 5 adb -s "{device_id}" shell settings put system screen_off_timeout 1800000 ', check=False)
    print("2. Enable development mode")
    run_command(f'timeout 5 adb -s "{device_id}" shell settings put global development_settings_enabled 1 ', check=False)
    copy_files_to_download_folder(device_id)


def main_menu():
    """Display main menu and handle user input."""
    devices = []
    containers = get_docker_containers()
    for container in containers:
        devices.append({"type": DEVICE_TYPE_BOARD, "name": container, "id": container})
    
    # Get ADB devices and attempt to restart adbd as root
    adb_devices = get_adb_devices()
    if adb_devices:
        print("\nAttempting to restart ADB as root on all connected devices...")
        for device_id in adb_devices:
            print(f"--> For device: {device_id}")
            run_command(f"adb -s {device_id} root", check=False)
        
        print("\nWaiting for devices to reconnect...")
        time.sleep(5) # Wait for devices to come back online after adb root
        
        # Refresh the device list as serials should remain the same
        adb_devices = get_adb_devices()
        print("Device list refreshed.")

    for device_id in adb_devices:
        devices.append({"type": DEVICE_TYPE_ADB, "name": device_id, "id": device_id})

    if not devices:
        print("No devices found (no Docker containers or ADB devices). Starting with empty device list.")

    dataset_file = "dataset.txt"

    while True:
        print("\n=== Thread Network Automation Menu ===")
        print("0. Skip initial setup")
        print("1. docker run")
        print("2. Setup Leader")
        print("3. Setup Child")
        print("4. Run iperf3 Test (1 Minute)")
        print("5. Thread Latency")
        print("6. Wifi TX/RX Throughput")
        print("7. Exit")
        print("8. disable Wifi / BT")
        print("9. Capture Bug Report")
        print("a. Set CPU Frequency for all devices")
        print("b. Capture Bug Reports every 6 hours")
        print("c. Thread Latency Test (64, 128, 512, 1232 bytes)")
        print("d. 痛みを感じる")
        print("e. Prepare Device for Performance Test")
        choice = input("Enter your choice (0-9, a-e): ")

        try:
            if choice == "0":
                adb_devices_list = get_adb_devices()
                if not adb_devices_list:
                    print("No ADB devices found.")
                else:
                    for device_id in adb_devices_list:
                        skip_initial_setup(device_id)
                    run_command(f'adb -s "{device_id}" shell am start -a com.android.setupwizard.FOUR_CORNER_EXIT', check=False)
                    time.sleep(3)
            elif choice == "1":
                container_name = start_thread_daemon()
                if container_name:
                    devices = clean_devices(devices)
                    if not any(d['name'] == container_name for d in devices):
                        devices.append({"type": DEVICE_TYPE_BOARD, "name": container_name, "id": container_name})
                        print(f"Added new container {container_name} to devices list.")
            elif choice == "2":
                device = select_device(devices)
                leader_ip = setup_leader(device, dataset_file)
                print(f"Leader IP: {leader_ip}")
            elif choice == "3":
                device = select_device(devices)
                child_ip = setup_child(device, dataset_file)
                print(f"Child IP: {child_ip}")
            elif choice == "4":
                leader, child = identify_leader_child(devices, dataset_file)
                print(f"Running iperf3 test: Leader ({leader['name']}) as server, Child ({child['name']}) as client...")
                run_iperf3_test(leader, child, duration=60)
            elif choice == "5":
                leader, child = identify_leader_child(devices, dataset_file)
                print(f"Running ping6 test: Child ({child['name']}) pings Leader ({leader['name']})...")
                run_ping6_test(child, leader)
            elif choice == "6":
                print("Select server device:")
                server_device = select_device(devices)
                print("Select client device:")
                client_device = select_device(devices)
                run_wifi_iperf3_test(server_device, client_device, duration=120)
            elif choice == "7":
                print("Exiting")
                break
            elif choice == "8":
                disable_wifi_bt()
            elif choice == "9":
                adb_devices_list = [d for d in devices if d['type'] == DEVICE_TYPE_ADB]
                if not adb_devices_list:
                    print("No ADB devices found. Cannot capture bug report.")
                else:
                    device = select_device(adb_devices_list)
                    capture_bugreport(device)
            elif choice == "a":
                set_cpu_frequency_all_devices()
            elif choice == "b":
                capture_bugreport_all_devices_delayed()
            elif choice == "c":
                leader, child = identify_leader_child(devices, dataset_file)
                packet_sizes = [64, 128, 512, 1232]
                for size in packet_sizes:
                    run_ping6_test(child, leader, size=size)                   
            elif choice == "d":
                coex_options = [
                    "Coex with A2DP",
                    "Coex with LE audio media",
                    "Coex with 5 BR/EDR devices connected",
                    "Coex with 3 LE devices connected",
                    "Coex with HID",
                    "Coex with HOGP",
                    "Coex with OPP TX",
                    "Coex with OPP RX",
                ]
                
                print("\nSelect a Coexistence Scenario:")
                for i, option in enumerate(coex_options, 1):
                    print(f"{i}. {option}")
                
                selected_coex_scenario = "" # Initialize here
                while True:
                    try:
                        coex_choice = input("Enter your choice (1-8): ")
                        coex_index = int(coex_choice) - 1
                        if 0 <= coex_index < len(coex_options):
                            selected_coex_scenario = coex_options[coex_index]
                            print(f"Selected scenario: {selected_coex_scenario}")
                            break
                        else:
                            print("Invalid choice. Please enter a number between 1 and 8.")
                    except ValueError:
                        print("Invalid input. Please enter a number.")

                leader, child = identify_leader_child(devices, dataset_file)
                print(f"Running ping6 test and iperf3 test")
                ping_results = run_ping6_test(leader, child)
                iperf_results = run_iperf3_test(leader, child, duration=60)
                
                save_iperf_latency_to_csv(ping_results, iperf_results, selected_coex_scenario)
            elif choice == "e":
                initialize_devices()
            else:
                print("Invalid choice. Please enter 0-9, a-e.")
        except Exception as e:
            print(f"Error: {e}")


if __name__ == "__main__":
    csv_filename = "iperf_latency_results.csv"
    if os.path.exists(csv_filename):
        os.remove(csv_filename)
        print(f"Refreshed: Deleted existing {csv_filename}")
    main_menu()
