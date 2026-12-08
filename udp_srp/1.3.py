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
    
    # Find Server (adb)
    adb_devices = get_adb_devices()
    if not adb_devices:
        print("❌ 錯誤：找不到已連接的 adb 設備。" )
        sys.exit(1)
    server_device_name = adb_devices[0]
    server_device = {"type": DEVICE_TYPE_ADB, "name": server_device_name}
    print(f"👉 找到 Server (ADB): {server_device_name}")

    # Find Client (docker)
    docker_containers = get_docker_containers()
    if not docker_containers:
        print("❌ 錯誤：找不到正在運行的 Thread Docker 容器。" )
        sys.exit(1)
    client_device_name = docker_containers[0]
    client_device = {"type": DEVICE_TYPE_BOARD, "name": client_device_name}
    print(f"👉 找到 Client (Docker): {client_device_name}")
    
    print("-" * 40)
    print(f"👉 自動指派 Client: {client_device['name']} ({client_device['type']})")
    print(f"👉 自動指派 Server: {server_device['name']} ({server_device['type']})")
    print("-" * 40)
    
    return client_device, server_device

def run_srp_test(client, server):
    """Runs the two SRP test cases."""
    print("--- 開始 SRP 測試案例 ---")
    test_case_1_passed = False

    try:
        # --- Test Case 1: Add a service ---
        print("\n--- 測試案例 1: 新增服務 ---")
        
        # 1. Reset devices to ensure a clean state
        print("[Client & Server] 正在恢復出廠設置...")
        run_ot_ctl("factoryreset", client)
        run_ot_ctl("factoryreset", server)
        time.sleep(5) # Wait for devices to restart

        # 2. Setup Server (Leader)
        print("[Server] 正在將 Server 設置為 Leader...")
        run_ot_ctl("dataset init new", server)
        run_ot_ctl("dataset commit active", server)
        run_ot_ctl("ifconfig up", server)
        run_ot_ctl("thread start", server)
        time.sleep(10) # Wait for the network to form
        
        state = run_ot_ctl("state", server)
        if "leader" not in state.lower():
            raise Exception(f"Server 未能成為 Leader，當前狀態: {state}")
        print("[Server] Server 已成功成為 Leader。" )
        dataset = run_ot_ctl("dataset active -x", server).strip().split('\n')[0]

        # 3. Setup Client (Child)
        print("[Client] 正在將 Client 設置為 Child...")
        run_ot_ctl(f"dataset set active {dataset}", client)
        run_ot_ctl("ifconfig up", client)
        run_ot_ctl("thread start", client)
        time.sleep(10) # Wait for the client to join
        state = run_ot_ctl("state", client)
        if "child" not in state.lower() and "router" not in state.lower():
             raise Exception(f"Client 未能加入網絡，當前狀態: {state}")
        print("[Client] Client 已成功加入網絡。" )

        # 4. Execute SRP test steps
        print("[Server] 正在啟用 SRP 伺服器...")
        run_ot_ctl("srp server enable", server)
        print("正在等待 8 秒，以便 SRP 伺服器完全啟動...")
        time.sleep(8) # 用戶要求的延遲
        # 驗證 server 狀態
        server_state = run_ot_ctl("srp server state", server)
        if "running" not in server_state:
            print(f"⚠️ 警告: SRP Server 狀態為 '{server_state.strip()}'，而不是 'running'。" )
        
        prefix_output = run_ot_ctl("prefix add fd61:a854:9f4b:1::/64 paros med", server)
        if "Done" not in prefix_output: raise Exception("添加前綴失敗")
        netdata_output = run_ot_ctl("netdata register", server)
        if "Done" not in netdata_output: raise Exception("註冊網絡數據失敗")
        
        # 5. Client registers services
        print("[Client] Client 正在註冊服務...")
        run_ot_ctl("srp client autostart enable", client)
        # srp client callback enable is not a valid command in ot-ctl
        # run_ot_ctl("srp client callback enable", client) 
        time.sleep(1)
        
        # Get Client's IP address dynamically
        ip_list_output = run_ot_ctl("ipaddr", client)
        ip_address = None
        for line in ip_list_output.splitlines():
            if line.startswith("fd61:a854:9f4b:1:"):
                ip_address = line.strip()
                break
        if not ip_address:
            raise Exception("在 Client 上找不到符合前綴的 IP 地址。" )
        print(f"[Client] 找到 IP 地址: {ip_address}")

        run_ot_ctl("srp client host name ot-host", client)
        run_ot_ctl(f"srp client host address {ip_address}", client)
        run_ot_ctl("srp client service add ot-service _ipps._tcp 12345", client)
        time.sleep(3) # Wait for registration to complete

        # 6. Verification
        print("[Verification] 正在驗證 Client 和 Server 狀態...")
        client_host_output = run_ot_ctl("srp client host", client)
        client_service_output = run_ot_ctl("srp client service", client)
        server_host_output = run_ot_ctl("srp server host", server)
        server_service_output = run_ot_ctl("srp server service", server)
        
        client_registered = "state:Registered" in client_host_output and "state:Registered" in client_service_output
        server_registered = "deleted: false" in server_host_output and "deleted: false" in server_service_output

        if client_registered and server_registered:
            print("\n--- 測試案例 1 結果: [PASS] ---")
            test_case_1_passed = True
        else:
            print("\n--- 測試案例 1 結果: [FAIL] ---")
            if not client_registered: print("  - Client 驗證失敗。" )
            if not server_registered: print("  - Server 驗證失敗。" )
            print("\n[Client Host Output]\n", client_host_output)
            print("\n[Client Service Output]\n", client_service_output)
            print("\n[Server Host Output]\n", server_host_output)
            print("\n[Server Service Output]\n", server_service_output)
        
        # --- Test Case 2: Remove a service ---
        if test_case_1_passed:
            print("\n--- 測試案例 2: 移除服務 ---")
            run_ot_ctl("srp client service remove ot-service _ipps._tcp", client)
            run_ot_ctl("srp client host remove 1", client)
            time.sleep(3) # Wait for removal to complete

            print("[Verification] 正在驗證 Server 狀態...")
            server_host_output = run_ot_ctl("srp server host", server)
            server_service_output = run_ot_ctl("srp server service", server)

            # "Done" should be the only non-empty line
            host_removed = len(server_host_output.replace("Done", "").strip()) == 0
            service_removed = len(server_service_output.replace("Done", "").strip()) == 0

            if host_removed and service_removed:
                print("\n--- 測試案例 2 結果: [PASS] ---")
            else:
                print("\n--- 測試案例 2 結果: [FAIL] ---")
                if not host_removed: print("  - Server host 未被清空。" )
                if not service_removed: print("  - Server service 未被清空。" )
                print("\n[Server Host Output]\n", server_host_output)
                print("\n[Server Service Output]\n", server_service_output)
        else:
            print("\n--- 因測試案例 1 失敗，跳過測試案例 2 ---")

    except Exception as e:
        print(f"\n❌ 測試過程中發生錯誤: {e}")
    finally:
        print("\n--- SRP 測試案例結束 ---")

if __name__ == "__main__":
    try:
        client, server = initialize_devices()
        run_srp_test(client, server)
    except Exception as e:
        print(f"❌ 腳本執行失敗: {e}")
        sys.exit(1)