# thread-network-tests

本專案為 Thread（OpenThread）網路的自動化測試腳本與測試工具集合，主要用於測試與驗證受測裝置（DUT）在 Thread 網路中的各項功能與效能表現。控制端透過 ADB 控制實體裝置，或透過 Docker 容器模擬 Thread 節點。


---

## 專案目錄結構

| 檔案／資料夾路徑 | 說明 |
| :--- | :--- |
| `thread_network.py` | 選單式主程式，提供建立網路、效能測試（iperf3/ping6）、Wi-Fi/BT開關、CPU頻率調整與 Bugreport 抓取等整合功能 |
| `testcases/thread_automation.py` | Thread 自動化共用模組（ADB／Docker 裝置列舉、ot-ctl 指令、Leader/Child 設定、ping6／iperf3 測試），供 `testcases/1.1.py` import；內容與根目錄 `thread_network.py` 相同 |
| `bugreport/capture_bugreport.py` | 自動化擷取 Android 裝置 Bugreport 腳本（先將 logcat buffer 調整至 16M 後抓取） |
| `iperf/1.4.py` | 整合 ot-ctl 設定 Thread 網路，並透過 tmux 開啟 4 分割視窗執行 iperf 效能測試與監控的自動化腳本 |
| `iperf/iperf_test_minimal.py` | 無需 tmux 依賴的 iperf 測試腳本，改為直接透過 Python 背景程序（subprocess）管理與監控測試 |
| `serial/1.8.py` | 透過 Serial 串口（如 J-Link 設備，需 pyserial）與 ADB 混合控制 DUT 與 Reference 裝置的測試腳本 |
| `shell/cpu.sh` | Shell 輔助腳本，用於設定 ADB 裝置 CPU 頻率 |
| `shell/usbtoolkit.sh` | Shell 工具箱腳本，提供 ADB、Mainline、藍牙與 APK 安裝等互動式工具 |
| `testcases/1.1.py` | 測試案例執行器，包含 Thread 網路建立、加入、停止、路由（Router/MED/SED/Leader）與網路分割等測試案例 |
| `udp_srp/1.3.py` | SRP（Service Registration Protocol）新增與移除服務的測試案例腳本 |
| `udp_srp/1.5.py` | 雙向（DUT <-> Client） UDP 通訊與封包收發測試案例腳本 |
| `udp_srp/run_udp_commands.py` | 輔助執行 UDP 與 Thread 指令的命令工具模組 |

---

## 環境與需求

執行本專案腳本前，系統需預先安裝並配置以下環境：

* **Python 3**
* **adb** (Android Debug Bridge)
* **Docker** (需有 Thread/OpenThread 映像檔環境)
* **iperf3** (用於網路吞吐量測試)
* **tmux** (用於 `iperf/1.4.py` 的多視窗監控)
* **pyserial** (僅 `serial/1.8.py` 腳本需要：`pip install pyserial`)

---

## 主要用法說明

### 1. 選單式主程式 (`thread_network.py`)
為專案的核心互動式選單程式，整合大部分常用操作：
```bash
python3 thread_network.py
```
可進行以下操作：
* 執行 Docker Thread 容器
* 設定 Thread Leader / Child 節點
* 執行 1 分鐘 iperf3 測試或 Wi-Fi TX/RX 吞吐量測試
* 測試 Thread Latency (ping6)
* 關閉 Wi-Fi / 藍牙以避免干擾測試
* 設定 CPU 頻率或擷取 Bugreport

### 2. 測試案例執行器 (`testcases/1.1.py`)
用於執行標準化的 Thread 功能測試：
```bash
python3 testcases/1.1.py
```
包含測試項目：
* 測試 1.1.1 ~ 1.1.3：建立、加入與停止 Thread 網路
* 測試 1.1.4 ~ 1.1.7：不同角色（Router, MED, SED, Leader）的 Thread 路由 ping6 測試
* 測試 1.1.9 ~ 1.1.11：Leader 重置、網路分割與訊息轉發測試

---

## 補充說明與版本差異

### iperf 測試腳本版本差異 (`iperf/`)
* **`iperf/1.4.py`**：
  * **執行方式**：建立並開啟一個 tmux 虛擬終端機 Session。
  * **畫面佈局**：將畫面切分為 **4 個分割視窗（Panes）**，即時顯示各節點的 iperf server/client 輸出以及監控狀況。
* **`iperf/iperf_test_minimal.py`**：
  * **執行方式**：**不依賴 tmux**。
  * **管理機制**：改為直接由 Python 產生背景程序（Subprocess）管理 iperf 執行，並由腳本輪詢監控進程狀態，適合自動化 CI/CD 或無 GUI/tmux 的輕量環境。

### Shell 腳本注意事項 (`shell/`)
* **`shell/cpu.sh`** 與 **`shell/usbtoolkit.sh`**：主要供 `thread_network.py` 背景呼叫以批量設定 ADB 裝置狀態或輔助除錯使用。
