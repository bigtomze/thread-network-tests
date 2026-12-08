import subprocess
import time
import os
import re
import sys

# Constants for device types
DEVICE_TYPE_BOARD = "board"
DEVICE_TYPE_ADB = "adb"

def run_command(cmd, check=True):
    """Run a shell command, stream its output, and return it as a string."""
    print(f"$ {cmd}")
    try:
        process = subprocess.Popen(
            cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding='utf-8', errors='replace'
        )
        output_lines = []
        for line in iter(process.stdout.readline, ''):
            print(line, end='')
            output_lines.append(line)
        process.stdout.close()
        return_code = process.wait()
        output = "".join(output_lines)
        if check and return_code != 0:
            raise Exception(f"Command failed with return code {return_code}:\n{output}")
        return output
    except Exception as e:
        print(f"Error executing command: {cmd}\n{e}")
        if check:
            raise
        return ""

def get_docker_containers():
    """Get list of running Docker containers with Thread image."""
    cmd = "docker ps --filter 'ancestor=us-west2-docker.pkg.dev/pte-thread-artifacts/docker-thread/ot-posix' --format '{{.Names}}' | grep -v '^$'"
    try:
        names = run_command(cmd, check=False).split("\n")
        return [name.strip() for name in names if name.strip()]
    except:
        return []

def get_adb_devices():
    """Get list of connected ADB devices."""
    cmd = "adb devices"
    output = run_command(cmd)
    devices = []
    for line in output.split("\n")[1:]:
        if line.strip() and "device" in line:
            devices.append(line.split("\t")[0])
    return devices

def run_ot_ctl(cmd, device):
    """Run ot-ctl command on a specific device."""
    full_cmd = ""
    if device["type"] == DEVICE_TYPE_BOARD:
        ot_ctl_cmd = f"./build/posix/src/posix/ot-ctl {cmd}"
        full_cmd = f"docker exec {device['name']} bash -c 'cd /openthread && {ot_ctl_cmd}'"
    elif device["type"] == DEVICE_TYPE_ADB:
        full_cmd = f"adb -s {device['name']} shell ot-ctl {cmd}"
    else:
        raise Exception(f"Unsupported device type: {device['type']}")
    return run_command(full_cmd)

def initialize_devices():
    """Finds the adb (Server) and docker (Client) devices."""
    print("正在初始化設備...")
    adb_devices = get_adb_devices()
    if not adb_devices:
        print("❌ 錯誤：找不到已連接的 adb 設備。 সন")
        sys.exit(1)
    server_device_name = adb_devices[0]
    server_device = {"type": DEVICE_TYPE_ADB, "name": server_device_name}
    print(f"👉 找到 Server (ADB): {server_device_name}")

    docker_containers = get_docker_containers()
    if not docker_containers:
        print("❌ 錯誤：找不到正在運行的 Thread Docker 容器。 সন")
        sys.exit(1)
    client_device_name = docker_containers[0]
    client_device = {"type": DEVICE_TYPE_BOARD, "name": client_device_name}
    print(f"👉 找到 Client (Docker): {client_device_name}")
    
    print("-" * 40)
    print(f"👉 自動指派 Client: {client_device['name']} ({client_device['type']}) (Reference Device)")
    print(f"👉 自動指派 Server: {server_device['name']} ({server_device['type']}) (DUT)")
    print("-" * 40)
    return client_device, server_device

def setup_thread_network(client, server):
    """Creates a new Thread network with the Server as Leader and Client as Child."""
    print("[Setup] 正在建立 Thread 網絡 (Server: Leader, Client: Child)...")
    run_ot_ctl("factoryreset", client)
    run_ot_ctl("factoryreset", server)
    time.sleep(10) # 增加 10 秒等待，在 factoryreset 後給設備穩定時間
    run_ot_ctl("dataset init new", server)
    run_ot_ctl("dataset commit active", server)
    run_ot_ctl("ifconfig up", server)
    run_ot_ctl("thread start", server)
    
    print("[Server] 正在等待 Server 成為 Leader...")
    max_wait_time = 60 # 最多等待 60 秒
    check_interval = 3 # 每 3 秒檢查一次
    leader_found = False
    state = "detached" # Initialize state
    for i in range(0, max_wait_time + 1, check_interval): # +1 to ensure last check
        state = run_ot_ctl("state", server)
        if "leader" in state.lower():
            leader_found = True
            break
        print(f"  Server 狀態: {state.strip()} (已等待 {i} 秒)")
        time.sleep(check_interval)

    if not leader_found:
        raise Exception(f"Server 在 {max_wait_time} 秒內未能成為 Leader。當前狀態: {state.strip()}")
    print("[Server] Server 已成功成為 Leader。")
    dataset = run_ot_ctl("dataset active -x", server).strip().split('\n')[0]
    
    run_ot_ctl(f"dataset set active {dataset}", client)
    run_ot_ctl("ifconfig up", client)
    run_ot_ctl("thread start", client)

    print("[Client] 正在等待 Client 加入網絡...")
    client_joined = False
    state = "detached" # Initialize state
    for i in range(0, max_wait_time + 1, check_interval): # +1 to ensure last check
        state = run_ot_ctl("state", client)
        if "child" in state.lower() or "router" in state.lower():
            client_joined = True
            break
        print(f"  Client 狀態: {state.strip()} (已等待 {i} 秒)")
        time.sleep(check_interval)

    if not client_joined:
        raise Exception(f"Client 在 {max_wait_time} 秒內未能加入網絡。當前狀態: {state.strip()}")
    print("[Client] Client 已成功加入網絡。")

def get_mleid_addr(device):
    """Gets the Mesh-Local EID of a device."""
    print(f"正在獲取 {device['name']} 的 MLEID 地址...")
    output = run_ot_ctl("ipaddr", device)
    for line in output.splitlines():
        # A simple check for a Thread-spec MLEID address (not fe80::)
        if line.startswith("fd"):
            print(f"找到 IP 地址: {line.strip()}")
            return line.strip()
    raise Exception(f"在 {device['name']} 上找不到 fd.. 開頭的地址。 সন")

def run_udp_tests(client, server):
    """Runs the two UDP test cases."""
    print("---" + " 開始 UDP 測試案例 ---")

    # --- Test Case 1: DUT (Server) -> Reference (Client) ---
    try:
        print("\n---" + " 測試案例 1: DUT -> Client ---")
        setup_thread_network(client, server)

        print("[Client] 正在打開 UDP 並綁定端口 1212...")
        run_ot_ctl("udp open", client)
        run_ot_ctl("udp bind :: 1212", client)
        client_ip = get_mleid_addr(client)
        server_ip_for_log = get_mleid_addr(server)

        print("[Server] 正在打開 UDP，連接到 Client 並發送消息...")
        run_ot_ctl("udp open", server)
        run_ot_ctl(f"udp connect {client_ip} 1212", server)
        run_ot_ctl("udp send helloworld", server)

        print("[Verification] 正在 Client 上監聽消息 (等待 5 秒)...")
        listen_cmd = f"docker exec {client['name']} timeout 5 bash -c 'cd /openthread && ./build/posix/src/posix/ot-ctl'"
        listen_output = run_command(listen_cmd, check=False)
        
        expected_string = "10 bytes from"
        if "helloworld" in listen_output and expected_string in listen_output:
            print("\n---" + " 測試案例 1 結果: [PASS] ---")
            print(f"  Client 成功接收到消息。 সন")
        else:
            print("\n---" + " 測試案例 1 結果: [FAIL] ---")
            print(f"  Client 未接收到預期消息 '{expected_string} helloworld'。 সন")
            print(f"  接收到的輸出:\n{listen_output.strip()}")

    except Exception as e:
        print(f"\n❌ 測試案例 1 過程中發生錯誤: {e}")

    # --- Test Case 2: Reference (Client) -> DUT (Server) ---
    try:
        print("\n---" + " 測試案例 2: Client -> DUT ---")
        setup_thread_network(client, server)
        
        print("[Server] 正在打開 UDP 並綁定端口 1212...")
        run_ot_ctl("udp open", server)
        run_ot_ctl("udp bind :: 1212", server)
        server_ip = get_mleid_addr(server)

        print("[Client] 正在打開 UDP，連接到 Server 並發送消息...")
        run_ot_ctl("udp open", client)
        run_ot_ctl(f"udp connect {server_ip} 1212", client)
        run_ot_ctl("udp send helloworld", client)

        print("[Verification] 正在 Server 上監聽消息 (等待 20 秒)...")
        listen_cmd = f"adb -s {server['name']} shell timeout 20 ot-ctl"
        listen_output = run_command(listen_cmd, check=False)

        expected_string = "10 bytes from"
        if "helloworld" in listen_output and expected_string in listen_output:
            print("\n---" + " 測試案例 2 結果: [PASS] ---")
            print(f"  Server 成功接收到消息。 সন")
        else:
            print("\n---" + " 測試案例 2 結果: [FAIL] ---")
            print(f"  Server 未接收到預期消息 '{expected_string} helloworld'。 সন")
            print(f"  接收到的輸出:\n{listen_output.strip()}")

    except Exception as e:
        print(f"\n❌ 測試案例 2 過程中發生錯誤: {e}")

    finally:
        print("\n---" + " UDP 測試案例結束 ---")


if __name__ == "__main__":
    try:
        client_device, server_device = initialize_devices()
        run_udp_tests(client_device, server_device)
    except Exception as e:
        print(f"❌ 腳本執行失敗: {e}")
        sys.exit(1)
