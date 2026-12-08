#!/bin/bash

# read a single char as input command, 只要按一個字元就執行，不用再按 Enter
read_char() {
  stty -icanon -echo
  eval "$1=\$(dd bs=1 count=1 2>/dev/null)"
  stty icanon echo
}

# Exit shell script
exit_script() {
  exit
}

# Select device from multiple connected devices
select_device() {
  echo "可用設備："
  devices=$(adb devices | grep -E 'device$' | cut -f1)
  if [ -z "$devices" ]; then
    echo "錯誤：未找到任何設備，請連接設備並確保已授權 ADB！"
    exit 1
  fi

  mapfile -t device_array < <(echo "$devices")
  for i in "${!device_array[@]}"; do
    echo "$((i+1))) ${device_array[$i]}"
  done

  while true; do
    read -p "選擇設備 (1-${#device_array[@]})： " choice
    if [[ "$choice" =~ ^[0-9]+$ ]] && [ "$choice" -ge 1 ] && [ "$choice" -le "${#device_array[@]}" ]; then
      device_id="${device_array[$((choice-1))]}"
      echo "已選擇設備：$device_id"
      break
    else
      echo "無效選擇，請輸入 1 到 ${#device_array[@]} 的數字！"
    fi
  done
}

# Show information
show_information() {
  local device_id="$1"
  echo -n "Product: "
  adb -s "$device_id" shell getprop "ro.build.product"

  echo -n "Model: "
  adb -s "$device_id" shell getprop "ro.product.model"

  echo -n "ROM: "
  rom=$(adb -s "$device_id" shell getprop "ro.product.build.id")
  rom_mode=$(adb -s "$device_id" shell getprop "ro.product.build.type")
  echo "$rom ($rom_mode)"

  echo -n "Hardware version: "
  adb -s "$device_id" shell getprop "ro.boot.revision"

  echo -n "Display: "
  adb -s "$device_id" shell wm size

  echo -n "DSN: "
  adb -s "$device_id" shell getprop "ro.serialno"

  echo -n "IMEI: "
  adb -s "$device_id" shell "service call iphonesubinfo 4 | cut -c 52-66 | tr -d '.[:space:]'"
  echo "" #補一個換行 IMEI 格式不一樣

  echo -n "DRAM: "
  adb -s "$device_id" shell getprop "ro.boot.hardware.ddr"

  echo -n "UFS: "
  adb -s "$device_id" shell getprop "ro.boot.hardware.ufs"

  echo -n "SIM card: "
  sim_check=$(adb -s "$device_id" shell getprop "gsm.sim.state" 2>/dev/null)
  if [[ "$sim_check" = "LOADED" ]]; then
    operator=$(adb -s "$device_id" shell getprop "gsm.sim.operator.alpha" 2>/dev/null)
    echo "$sim_check ($operator)"
  else
    echo "$sim_check"
  fi

  echo
}

install_all_apks() {
  local device_id="$1"
  local apk_dir="$HOME/Documents/USBToolKit_240723-20241211T070829Z-001/USBToolKit_240723/apk"

  if [ ! -d "$apk_dir" ]; then
    echo "錯誤：APK 目錄不存在：$apk_dir"
    return 1
  fi

  for apk_file in "$apk_dir"/*.apk; do
    if [ -f "$apk_file" ]; then
      echo "正在安裝：$apk_file"
      adb -s "$device_id" install -r "$apk_file"
      if [ $? -ne 0 ]; then
        echo "錯誤：安裝 $apk_file 失敗！"
      fi
    fi
  done

  echo "所有 APK 安裝完成。"
}

# Install apks
Install_apks() {
  local device_id="$1"
  while true; do
    echo "================= Install APKs =================="
    echo "0) Install all APKs"
    echo "1) Install MIDI Keyboard"
    echo "2) Install MIDI Synth Ex"
    echo "3) Install Joystick Controller Tester"
    echo "4) Install Camera Apps"
    echo "5) Install AndSysTools"
    echo "6) Install [Mainline] trainengineer"
    echo "7) Install Camera dependent app"
    echo "8) Install GO_LIVECAST app"
    echo "9) Install Qubii Pro"
    echo "o) Install OboeTester"
    echo "n) Install NeutronMusicPlayer"
    echo "h) Install HP Printer"
    echo "f) Install foobar2000"
    echo "s) Install Speedtest"
    echo "r) Install Revo scan"
    echo "t) Install Time memo"
    echo "v) APK Version Check"
    echo "q) Quit"
    echo "================================================="

    read_char char
    echo "$char"
    if [[ "$char" = $'\e' ]]; then exit_script; fi # 按 ESC 結束程式

    case "$char" in
    q | Q)
      break
      ;;
    0)
      local apk_dir="$HOME/Documents/USBToolKit_240723-20241211T070829Z-001/USBToolKit_240723/apk"
      
      if [ ! -d "$apk_dir" ]; then
        echo "錯誤：APK 目錄不存在：$apk_dir"
        return 1
      fi
      
      for apk_file in "$apk_dir"/*.apk; do
      	if [ -f "$apk_file" ]; then
      	  echo "正在安裝：$apk_file"
      	  adb -s "$device_id" install -r "$apk_file"
      	  if [ $? -ne 0 ]; then
      	    echo "錯誤：安裝 $apk_file 失敗！"
      	  fi
      	fi
      done
      
      echo "所有 APK 安裝完成"
      ;;
    1)
      main_name=$(ls ~/USBToolKit/apk | grep -i 'MIDI Keyboard')
      adb -s "$device_id" install ~/USBToolKit/apk/"$main_name"
      ;;
    2)
      main_name=$(ls ~/USBToolKit/apk | grep -i 'MIDI Synth Ex')
      adb -s "$device_id" install ~/USBToolKit/apk/"$main_name"
      ;;
    3)
      adb -s "$device_id" install ~/USBToolKit/apk/gjoystick.apk
      ;;
    4)
      main_name=$(ls ~/USBToolKit/apk | grep -i 'USB Camera')
      adb -s "$device_id" install ~/USBToolKit/apk/"$main_name"
      ;;
    5)
      ~/USBToolKit/apk/AndSysTools-1.7-m30t31-all-exp0/install_AndSysTools.py -p
      ;;
    6)
      adb -s "$device_id" install ~/USBToolKit/apk/trainengineer.apk
      ;;
    7)
      main_name=$(ls ~/USBToolKit/apk | grep -i 'ASUS 360 CAMERA')
      adb -s "$device_id" install ~/USBToolKit/apk/"$main_name"
      sleep 1
      main_name=$(ls ~/USBToolKit/apk | grep -i 'FLIR ONE')
      adb -s "$device_id" install ~/USBToolKit/apk/"$main_name"
      ;;
    8)
      main_name=$(ls ~/USBToolKit/apk | grep -i 'GO_LIVECAST')
      adb -s "$device_id" install ~/USBToolKit/apk/"$main_name"
      ;;
    9)
      main_name=$(ls ~/USBToolKit/apk | grep -i 'Qubii Pro')
      adb -s "$device_id" install ~/USBToolKit/apk/"$main_name"
      ;;
    o)
      adb -s "$device_id" install ~/Documents/USBToolKit_240723-20241211T070829Z-001/USBToolKit_240723/apk/OboeTester_v2_7_5.apk
      ;;
    n)
      if [ -f ~/USBToolKit/apk/NeutronMusicPlayer2.21.1.apk ]; then
        adb -s "$device_id" install -t ~/USBToolKit/apk/NeutronMusicPlayer2.21.1.apk
        sleep 5
        adb -s "$device_id" shell input tap 290 1425
        sleep 1
        adb -s "$device_id" shell input tap 290 1500
      else
        echo "Error: NeutronMusicPlayer2.21.1.apk not found in ~/USBToolKit/apk/"
      fi
      ;;
    h | H)
      main_name=$(ls ~/USBToolKit/apk | grep -i 'HP Print Service Plugin')
      adb -s "$device_id" install ~/USBToolKit/apk/"$main_name"
      ;;
    f | F)
      main_name=$(ls ~/USBToolKit/apk | grep -i 'foobar2000')
      adb -s "$device_id" install ~/USBToolKit/apk/"$main_name"
      adb -s "$device_id" push ~/USBToolKit/spcific_file/* /storage/emulated/0/Music/
      adb -s "$device_id" shell am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///storage/emulated/0/Music
      ;;
    t | T)
      main_name=$(ls ~/USBToolKit/apk | grep -i 'Time Memo')
      adb -s "$device_id" install ~/USBToolKit/apk/"$main_name"
      ;;
    s | S)
      adb -s "$device_id" install ~/USBToolKit/apk/"Speedtest by Ookla_v4.5.37.apk"
      ;;
    r | R)
      adb -s "$device_id" install ~/USBToolKit/apk/"RevoScan_V5.4.0_no_google.apk"
      ;;
    v | V)
      ~/USBToolKit/Check_Version.sh
      ;;
    *)
      echo "unknown command -> $char"
      ;;
    esac

    if [[ "$char" = $'c' ]]; then clear; fi # 按 c 整潔頁面
  done
}

# Copy Phone Camera file to MAC
Copy_Phone_Camera_file_to_MAC() {
  local device_id="$1"
  while true; do
    echo "======== Copy Phone Camera file to MAC ========="
    echo "1) Show all files in camera folder"
    echo "2) Pull specific file to BugReport"
    echo "q) Quit"
    echo "================================================="

    read_char char
    echo "$char"
    if [[ "$char" = $'\e' ]]; then exit_script; fi # 按 ESC 結束程式

    case "$char" in
    q | Q)
      break
      ;;
    1)
      adb -s "$device_id" shell ls -t /storage/emulated/0/DCIM/Camera
      ;;
    2)
      files_count=$(adb -s "$device_id" shell ls -t /storage/emulated/0/DCIM/Camera | wc -l) # 取得檔案數
      while true; do
        echo "======= Select the file number to download ======="
        for ((i = 1; i <= files_count; i++)); do
          current_file=$(adb -s "$device_id" shell ls -t /storage/emulated/0/DCIM/Camera | head -n "$i" | tail -n 1)
          echo "$i) $current_file"
        done
        echo "q) Quit"
        echo "================================================="

        read_char char
        echo "$char"
        if [[ "$char" = $'\e' ]]; then exit_script; fi # 按 ESC 結束程式

        case "$char" in
        q | Q)
          break
          ;;
        *)
          if [ "$char" -ge 1 ] && [ "$char" -le "$files_count" ]; then
            current_file=$(adb -s "$device_id" shell ls -t /storage/emulated/0/DCIM/Camera | head -n "$char" | tail -n 1)
            adb -s "$device_id" pull /storage/emulated/0/DCIM/Camera/"$current_file" ~/BugReport
          fi
          ;;
        esac

        if [[ "$char" = $'c' ]]; then clear; fi # 按 c 整潔頁面
      done
      ;;
    *)
      echo "unknown command -> $char"
      ;;
    esac

    if [[ "$char" = $'c' ]]; then clear; fi # 按 c 整潔頁面
  done
}

# Bug report Options
Bugreport_options() {
  local device_id="$1"
  while true; do
    echo "=============== Bugrepot Options ================"
    echo "1) Show all zip files in bugreport folder"
    echo "2) Pull the latest *.zip file to BugReport"
    echo "d) Delete all files in bugreport folder"
    echo "q) Quit"
    echo "================================================="

    read_char char
    echo "$char"
    if [[ "$char" = $'\e' ]]; then exit_script; fi # 按 ESC 結束程式

    case "$char" in
    q | Q)
      break
      ;;
    1)
      output=$(adb -s "$device_id" shell ls -t /data/user_de/0/com.android.shell/files/bugreports/ | grep '.zip')
      if [[ "$output" = "" ]]; then
        echo "Empty"
      else
        adb -s "$device_id" shell ls -t /data/user_de/0/com.android.shell/files/bugreports/ | grep '.zip'
      fi
      ;;
    2)
      latest_output=$(adb -s "$device_id" shell ls -t /data/user_de/0/com.android.shell/files/bugreports/ | grep '.zip' | head -1)
      if [[ "$output" = "" ]]; then
        echo "There is no zip file"
      else
        echo "The latest file is : $latest_output"
        adb -s "$device_id" pull /data/user_de/0/com.android.shell/files/bugreports/"$latest_output" ~/BugReport
      fi
      ;;
    d | D)
      echo "Delete bugreport finish"
      adb -s "$device_id" shell "rm /data/user_de/0/com.android.shell/files/bugreports/*"
      ;;
    *)
      echo "unknown command -> $char"
      ;;
    esac

    if [[ "$char" = $'c' ]]; then clear; fi # 按 c 整潔頁面
  done
}

Delete_files_on_DUT() {
  local device_id="$1"
  echo "Do you sure want to delete all files on DUT and enter 'Copy apps & data' wizard ? [y/n]"
  read_char yn
  if [[ "$yn" = $'\e' ]]; then exit_script; fi
  case "$yn" in
  [Yy]*)
    adb -s "$device_id" root && adb -s "$device_id" shell am broadcast -a com.google.android.gms.phenotype.FLAG_OVERRIDE \
      --es package com.google.android.apps.pixelmigrate \
      --es user '\*' \
      --esa flags Eu9__backup_allow_repeated_d2d_transfer_for_stress_testing \
      --esa values true \
      --esa types boolean \
      com.google.android.gms

    adb -s "$device_id" shell am force-stop com.google.android.apps.restore
    adb -s "$device_id" shell am force-stop com.google.android.apps.pixelmigrate

    array=("Alarms" "Audiobooks" "DCIM" "Documents" "Download" "Movies" "Music" "Notifications" "Pictures" "Podcasts" "Recordings" "Ringtones")
    for i in "${array[@]}"; do
      echo "Delete all files in $i"
      adb -s "$device_id" shell rm -rf storage/emulated/0/"$i"/*
    done
    adb -s "$device_id" shell am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///storage/emulated/0/

    adb -s "$device_id" shell am start -a "com.google.android.apps.pixelmigrate.ACTION_SINGLE_RUN_D2D"
    ;;
  esac
}

# data_transfer
data_transfer() {
  local device_id="$1"
  TEST_FILE="./testfile.bin"
  PULLED_FILE="./testfile_pulled.bin"
  DUT_PATH="/sdcard/Download/testfile.bin"

  trap 'echo ; return 0' SIGINT

  while true; do
    echo "請輸入功能選項："
    echo " 1 - 檢查裝置連線 (adb devices)"
    echo " 2 - 生成測試檔案 (指定大小)"
    echo " 3 - 推送檔案到 DUT"
    echo " 4 - 從 DUT 拉取檔案"
    echo " 5 - 檢查檔案是否一致"
    echo " 6 - 刪除手機上的測試檔案"
    echo " 7 - 刪除電腦上的測試檔案"
    echo " 按 Ctrl+C 回到menu"
    read -p "輸入選項 (1-7)： " OPTION

    case $OPTION in
    1)
      echo "檢查裝置連線..."
      adb -s "$device_id" devices
      echo ""
      ;;
    2)
      echo "請輸入檔案大小（單位：MB，例如 600）："
      read SIZE
      if ! [[ "$SIZE" =~ ^[0-9]+$ ]]; then
        echo "錯誤：請輸入有效的數字！"
      else
        echo "生成 ${SIZE}MB 測試檔案..."
        dd if=/dev/zero of="$TEST_FILE" bs=1M count="$SIZE"
        echo "檔案生成完成：$TEST_FILE"
      fi
      echo ""
      ;;
    3)
      if [ ! -f "$TEST_FILE" ]; then
        echo "錯誤：測試檔案 $TEST_FILE 不存在，請先執行選項 2 生成檔案！"
      else
        echo "推送檔案到 DUT 的 Downloads 目錄..."
        adb -s "$device_id" push "$TEST_FILE" "$DUT_PATH"
        if [ $? -eq 0 ]; then
          echo "推送成功。"
        else
          echo "錯誤：推送失敗，可能是裝置未連接或無權限！"
        fi
      fi
      echo ""
      ;;
    4)
      echo "從 DUT 的 Downloads 目錄拉取檔案..."
      adb -s "$device_id" pull "$DUT_PATH" "$PULLED_FILE"
      if [ $? -eq 0 ]; then
        echo "拉取成功。"
      else
        echo "錯誤：拉取失敗，可能是裝置未連接或檔案不存在！"
      fi
      echo ""
      ;;
    5)
      if [ ! -f "$TEST_FILE" ] || [ ! -f "$PULLED_FILE" ]; then
        echo "錯誤：缺少原始檔案或拉取檔案，請先完成推送和拉取！"
      else
        echo "驗證檔案完整性..."
        echo "原始檔案大小：$(stat -c %s "$TEST_FILE") bytes"
        echo "拉取檔案大小：$(stat -c %s "$PULLED_FILE") bytes"
        echo "比較檔案差異："
        cmp "$TEST_FILE" "$PULLED_FILE"
        if [ $? -eq 0 ]; then
          echo "成功：檔案一致，未損壞。"
        else
          echo "錯誤：檔案損壞，差異如上所示。"
        fi
      fi
      echo ""
      ;;
    6)
      echo "刪除手機上的測試檔案..."
      adb -s "$device_id" shell rm "$DUT_PATH"
      if [ $? -eq 0 ]; then
        echo "成功刪除：$DUT_PATH"
      else
        echo "錯誤：無法刪除 $DUT_PATH，可能檔案不存在或無權限。"
      fi
      echo ""
      ;;
    7)
      echo "刪除電腦上的測試檔案..."
      rm -f "$TEST_FILE" "$PULLED_FILE"
      if [ $? -eq 0 ]; then
        echo "成功刪除：$TEST_FILE 和 $PULLED_FILE"
      else
        echo "錯誤：無法刪除檔案，可能檔案不存在。"
      fi
      echo ""
      ;;
    *)
      echo "錯誤：請輸入 1-7 的有效選項！"
      echo ""
      ;;
    esac
  done
}

# mainline
install_mainline_modules() {
  local device_id="$1"
  local DOWNLOADS_DIR="$HOME/Downloads/mainline"
  local BUNDLETOOL="$DOWNLOADS_DIR/bundletool-all-1.18.0.jar"
  local STATE_FILE="$HOME/.mainline_install_state"

  cd "$DOWNLOADS_DIR" || { echo "錯誤：無法切換到 $DOWNLOADS_DIR"; return 1; }

  if [ ! -f "$BUNDLETOOL" ]; then echo "錯誤：找不到 $BUNDLETOOL"; return 1; fi

  mapfile -t ZIP_FILES < <(find . -maxdepth 1 -name "*.zip" | sort)
  local TOTAL_FILES=${#ZIP_FILES[@]}

  if [ "$TOTAL_FILES" -eq 0 ]; then
    echo "錯誤：在 $DOWNLOADS_DIR 中找不到 .zip 檔案！"
    rm -f "$STATE_FILE"
    return 1
  fi

  local INDEX=0
  if [ -f "$STATE_FILE" ]; then
    INDEX=$(cat "$STATE_FILE")
  else
    echo "0" > "$STATE_FILE"
  fi

  if ! [[ "$INDEX" =~ ^[0-9]+$ ]]; then INDEX=0; fi

  if [ "$INDEX" -ge "$TOTAL_FILES" ]; then
    echo "所有 mainline 模組均已成功安裝。"
    rm -f "$STATE_FILE"
    echo "按任意鍵返回主選單..."
    read_char dummy
    return 0
  fi

  echo "-------------------------------------------------"
  echo "進度：$((INDEX + 1)) / $TOTAL_FILES"
  local CURRENT_FILE="${ZIP_FILES[$INDEX]}"
  echo "正在安裝：$CURRENT_FILE"
  java -jar "$BUNDLETOOL" install-multi-apks --enable-rollback --update-only --apks-zip="$CURRENT_FILE" --device-id="$device_id"

  if [ $? -ne 0 ]; then
    echo "錯誤：安裝 $CURRENT_FILE 失敗。安裝中止。"
    return 1
  fi

  local NEXT_INDEX=$((INDEX + 1))
  echo "$NEXT_INDEX" > "$STATE_FILE"

  if [ "$NEXT_INDEX" -lt "$TOTAL_FILES" ]; then
    echo "安裝成功。裝置將會重啟以繼續下一個安裝。"
    adb -s "$device_id" reboot
    echo "正在等待裝置重新連線..."
    adb -s "$device_id" wait-for-device
    echo "裝置已重新連線，正在等待開機完成..."
    local boot_completed=0
    local timeout=300 # 5 minutes timeout
    local elapsed=0
    while [ $boot_completed -eq 0 ]; do
      boot_completed=$(adb -s "$device_id" shell getprop sys.boot_completed | tr -d '\r')
      if [ "$boot_completed" != "1" ]; then
        boot_completed=0
        sleep 5
        elapsed=$((elapsed + 5))
        if [ $elapsed -ge $timeout ]; then
          echo "錯誤：等待開機超時！"
          return 1
        fi
      fi
    done
    echo "裝置已完全開機。將在 5 秒後自動繼續..."
    sleep 5
    install_mainline_modules "$device_id"
  else
    echo "所有 mainline 模組均已成功安裝。"
    rm -f "$STATE_FILE"
    echo "按任意鍵返回主選單..."
    read_char dummy
  fi
}

# 自動化 ADB 無線連線
setup_adb_wireless() {
  local device_id="$1"
  echo "檢查設備連線狀態..."
  adb -s "$device_id" devices | grep -q device
  if [ $? -ne 0 ]; then
    echo "錯誤：設備未連線，請插入 USB 並確保設備已授權！"
    return 0
  fi

  echo "啟用 TCP/IP 模式"
  adb -s "$device_id" tcpip 5555
  if [ $? -ne 0 ]; then
    echo "錯誤：啟用 TCP/IP 模式失敗，請檢查設備狀態！"
    return 0
  fi
  sleep 2

  echo "獲取設備 IP 地址"
  ip_output=$(adb -s "$device_id" shell ip addr show wlan0)
  echo "$ip_output"

  if echo "$ip_output" | grep -q "state DOWN"; then
    echo "錯誤：設備 Wi-Fi 未連線，嘗試啟用 Wi-Fi..."
    adb -s "$device_id" shell svc wifi enable
    sleep 5
    ip_output=$(adb -s "$device_id" shell ip addr show wlan0)
    if echo "$ip_output" | grep -q "state DOWN"; then
      echo "錯誤：Wi-Fi 仍未連線，請手動連接到網路後重試。"
      return 0
    fi
  fi

  device_ip=$(echo "$ip_output" | grep -o "inet [0-9.]\+/" | cut -d' ' -f2 | cut -d'/' -f1)
  if [ -z "$device_ip" ]; then
    echo "錯誤：無法獲取設備 IP 地址，請確保設備連接到 Wi-Fi！"
    return 0
  fi
  echo "設備 IP: $device_ip"

  echo "拔掉 USB 線後，嘗試連接到 $device_ip:5555"
  sleep 2
  adb -s "$device_id" connect "$device_ip:5555"
  if [ $? -ne 0 ]; then
    echo "錯誤：無線連線失敗，請檢查網路或設備狀態！"
    return 0
  fi

  echo "檢查無線連線狀態"
  adb -s "$device_id" devices
}

# 功能：執行自訂 ADB 命令
run_adb_command() {
  local device_id="$1"
  trap 'echo "返回主選單"; return 0' SIGINT
  while true; do
    echo ""
    echo "輸入 ADB 命令（按 Ctrl+C 返回主選單）："
    read -p "> " adb_cmd
    echo ""
    if [ -n "$adb_cmd" ]; then
      echo "執行：adb -s $device_id $adb_cmd"
      adb -s "$device_id" $adb_cmd
    else
      echo "請輸入有效的 ADB 命令！"
    fi
  done
}

# 自動登入 Google Play Store
auto_login_google_play() {
  local device_id="$1"
  echo "正在自動登入 Google Play Store"

  # 嘗試解鎖設備
  adb -s "$device_id" shell input keyevent 82  # 模擬菜單鍵解鎖
  sleep 2

  # 啟動 Play Store
  echo "啟動 Play Store"
  adb -s "$device_id" shell am start -n com.android.vending/.AssetBrowserActivity
  sleep 2  # 確保應用啟動

  # 點擊「Sign In」按鈕
  echo "點擊 'Sign In' 按鈕"
  adb -s "$device_id" shell input tap 500 1600
  sleep 10  # 延長等待登入頁面載入

  # 點擊帳號輸入框
  echo "點擊帳號輸入框"
  adb -s "$device_id" shell input tap 500 900
  sleep 1

  # 輸入 Google 帳號
  echo "輸入 Google 帳號"
  adb -s "$device_id" shell input text "pqmpt2usb"
  sleep 1
  adb -s "$device_id" shell input keyevent 66
  sleep 8

  # 點擊密碼輸入框
  echo "點擊密碼輸入框"
  adb -s "$device_id" shell input tap 500 900
  sleep 1

  # 輸入密碼
  echo "輸入密碼"
  adb -s "$device_id" shell input text "Pqm\@pt2usb"
  sleep 1
  adb -s "$device_id" shell input keyevent 66
  sleep 5

  # 模擬右下角點擊驗證
  echo "執行右下角三次點擊驗證"
  adb -s "$device_id" shell input tap 900 2260
  sleep 4
  adb -s "$device_id" shell input tap 900 2260
  sleep 4
  adb -s "$device_id" shell input tap 900 2260
  sleep 5

  # 返回主畫面
  echo "返回主畫面"
  adb -s "$device_id" shell input keyevent 3

  echo "done"
}

# mainline menu options
mainline_menu_options() {
  local device_id="$1"
  while true; do
    echo "================= Mainline Options =============="
    echo "1) Install Mainline Modules"
    echo "2) Push trainengineer.apk to DUT"
    echo "q) Quit"
    echo "================================================="

    read_char char
    echo "$char"
    if [[ "$char" = $'\e' ]]; then exit_script; fi # 按 ESC 結束程式

    case "$char" in
    q | Q)
      break
      ;;
    1)
      rm -f "$HOME/.mainline_install_state"
      echo "將開始連續安裝 mainline 模組，此過程將會自動重啟裝置多次。"
      install_mainline_modules "$device_id"
      ;;
    2)
      echo "推送 trainengineer.apk 到 DUT..."
      local apk_path="$HOME/Documents/USBToolKit_240723-20241211T070829Z-001/USBToolKit_240723/apk/trainengineer.apk"
      local dut_path="/sdcard/Download/trainengineer.apk"
      if [ -f "$apk_path" ]; then
        adb -s "$device_id" push "$apk_path" "$dut_path"
        if [ $? -eq 0 ]; then
          echo "成功推送 $apk_path 到 $dut_path。"
        else
          echo "錯誤：推送 $apk_path 失敗！"
        fi
      else
        echo "錯誤：檔案不存在：$apk_path"
      fi
      ;;
    *)
      echo "unknown command -> $char"
      ;;
    esac

    if [[ "$char" = $'c' ]]; then clear; fi # 按 c 整潔頁面
  done
}


# Bluetooth Options
bluetooth_options() {
  local device_id="$1"
  while true; do
    echo "================ Bluetooth Options ================"
    echo "1) Enable Bluetooth"
    echo "2) Disable Bluetooth"
    echo "3) Open Bluetooth settings on device for manual scanning"
    echo "4) List bonded devices"
    echo "5) Pair with a device"
    echo "6) Unbond a device"
    echo "7) Connect to a bonded device"
    echo "8) Disconnect from a device"
    echo "q) Quit"
    echo "================================================="

    read_char char
    echo "$char"
    if [[ "$char" = $'\e' ]]; then break; fi

    case "$char" in
      1)
        adb -s "$device_id" shell svc bluetooth enable
        echo "Bluetooth enabled."
        ;;
      2)
        adb -s "$device_id" shell svc bluetooth disable
        echo "Bluetooth disabled."
        ;;
      3)
        echo "Launching Bluetooth settings on the device for manual scanning. Please observe the device screen to find devices and then return to this menu."
        adb -s "$device_id" shell am start -n com.android.settings/.Settings\$BluetoothSettingsActivity
        ;;
      4)
        echo "Bonded devices:"
        adb -s "$device_id" shell dumpsys bluetooth_manager | grep "Bonded devices" -A 20 | grep -E "Address:|Name:" | sed 'N;s/\n/ /'
        ;;
      5)
        read -p "Enter device MAC address to pair: " mac_address
        if [ -n "$mac_address" ]; then
          adb -s "$device_id" shell cmd bluetooth_manager pair "$mac_address"
          echo "Pairing command sent. Please confirm on both devices if required."
        else
          echo "Invalid MAC address."
        fi
        ;;
      6)
        read -p "Enter device MAC address to unbond: " mac_address
        if [ -n "$mac_address" ]; then
          adb -s "$device_id" shell cmd bluetooth_manager unbond "$mac_address"
          echo "Unbond command sent."
        else
          echo "Invalid MAC address."
        fi
        ;;
      7)
        read -p "Enter device MAC address to connect: " mac_address
        if [ -n "$mac_address" ]; then
          # This is a placeholder, as direct connect is not simple.
          # For many devices, connection happens automatically after pairing.
          # Or, one might need to use specific profile connection commands.
          # For now, we inform the user.
          echo "Direct connection via a single command is complex and profile-dependent."
          echo "Typically, connection to standard devices (like headphones) is automatic after pairing."
          echo "You may need to manually connect from the device's Bluetooth settings."
        else
          echo "Invalid MAC address."
        fi
        ;;
      8)
        read -p "Enter device MAC address to disconnect: " mac_address
        if [ -n "$mac_address" ]; then
          adb -s "$device_id" shell cmd bluetooth_manager disconnect "$mac_address"
          echo "Disconnect command sent."
        else
          echo "Invalid MAC address."
        fi
        ;;
      q | Q)
        break
        ;;
      *)
        echo "unknown command -> $char"
        ;;
    esac
    echo ""
  done
}

# Display main menu page，顯示主功能選單
page_main() {
  local device_id="$1"
  while true; do
    echo "=================== Main Menu ==================="
    echo " 0  Select Device"
    echo " 1  Show speed type"
    echo " 2  Enable some useful settings and copy basic files"
    echo " 3  Bugreport options"
    echo " 4  Copy Phone Camera file to MAC"
    echo " 6  Install APKs"
    echo " 7  data_transfer"
    echo " 8  mainline"
    echo " 9  Setup ADB wireless mode"
    echo " a  Run custom ADB command"
    echo " b  Bluetooth options"
    echo " d  adb devices"
    echo " h  home"
    echo " r  Restart adb root"
    echo " i  Phone information"
    echo " c  Clean Terminal"
    echo " e  Delete files on DUT"
    echo " k  Skip initial wizard"
    echo " esc  exit program!"
    echo "================================================="

    read_char char
    echo "$char"
    if [[ "$char" = $'\e' ]]; then exit_script; fi # 按 ESC 結束程式

    case "$char" in
    0)
      select_device
      ;;
    r | R)
      echo "Restart adb"
      adb -s "$device_id" kill-server
      adb -s "$device_id" root
      ;;
    1)
      adb -s "$device_id" shell cat /sys/class/udc/*/current_speed
      ;;
    2)
      echo "啟用 root 模式..."
      timeout 5 adb -s "$device_id" root
      if [ $? -ne 0 ]; then
        echo "錯誤：無法啟用 root 模式，請檢查設備連線！"
      else
        adb -s "$device_id" devices | grep -q device || {
          echo "錯誤：設備未連線！"
          continue
        }
        echo "嘗試跳過初始設定..."
        timeout 5 adb -s "$device_id" shell am start -a com.android.setupwizard.FOUR_CORNER_EXIT || echo "FOUR_CORNER_EXIT 不可用，跳過此步。"
        sleep 1
        echo "1. Modify screen timeout to 30 minutes"
        timeout 5 adb -s "$device_id" shell settings put system screen_off_timeout 1800000 || echo "錯誤：設置螢幕超時失敗！"
        echo "2. Enable development mode"
        timeout 5 adb -s "$device_id" shell settings put global development_settings_enabled 1 || echo "錯誤：啟用開發模式失敗！"
        echo "3. Modify Bugreport configs"
        timeout 5 adb -s "$device_id" shell settings put global bugreport_in_power_menu 1 || echo "錯誤：設置 bugreport 選項失敗！"
        timeout 5 adb -s "$device_id" shell settings put global custom_bugreport_handler_user 0 || echo "錯誤：設置 bugreport 用戶失敗！"
        timeout 5 adb -s "$device_id" shell settings put global custom_bugreport_handler_app com.android.shell || echo "錯誤：設置 bugreport 應用失敗！"
        echo "4. Enable wifi and connect to 'GoogleGuest'"
        if ! python3 ~/Documents/USBToolKit_240723-20241211T070829Z-001/USBToolKit_240723/py_kit/wifi.py "$device_id" 2>/dev/null; then
          echo "錯誤：Wi-Fi 設置失敗！請手動檢查或確保設備已 root。"
        fi
        sleep 5
        echo "5. google play auto login"
        auto_login_google_play "$device_id"
        echo "6. Copy basic files to DUT Download folder"
        BASIC_FILES_DIRS=(
          "$HOME/USBToolKit/basic_files"
          "$HOME/USBToolKit/flac_audio"
          "$HOME/USBToolKit/audio"
          "$HOME/Documents/USBToolKit_240723-20241211T070829Z-001/USBToolKit_240723/basic_files"
        )
        for dir in "${BASIC_FILES_DIRS[@]}"; do
          echo "檢查目錄：$dir"
          ls -l "$dir" 2>/dev/null || echo "警告：$dir 不存在或無權限，跳過。"
          for file in "$dir"/*; do
            if [ ! -f "$file" ]; then
              echo "警告：$file 不存在或不是檔案，跳過。"
              continue
            fi
            filename=$(basename "$file")
            echo "處理檔案：$filename"
            adb -s "$device_id" shell "[ -f \"/storage/emulated/0/Download/$filename\" ]" >/dev/null 2>&1
            if [ $? -ne 0 ]; then
              echo "推送 $filename 到 DUT..."
              push_output=$(adb -s "$device_id" push "$file" "/storage/emulated/0/Download/$filename" 2>&1)
              if echo "$push_output" | grep -q "error"; then
                echo "錯誤：推送 $filename 失敗！詳細訊息："
                echo "$push_output"
                echo "請檢查設備權限、空間或檔案名稱，按 Enter 繼續，或 Ctrl+C 退出。"
                read -r
              else
                echo "成功推送 $filename。"
              fi
            else
              echo "$filename 已存在，跳過推送。"
            fi
          done
        done
        adb -s "$device_id" shell am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///storage/emulated/0/Download
        echo "選項 2 執行完成。"
      fi
      ;;
    3)
      if [ ! -d ~/BugReport ]; then
        mkdir ~/BugReport
      fi
      Bugreport_options "$device_id"
      ;;
    4)
      if [ ! -d ~/BugReport ]; then
        mkdir ~/BugReport
      fi
      Copy_Phone_Camera_file_to_MAC "$device_id"
      ;;
    6)
      Install_apks "$device_id"
      ;;
    7)
      data_transfer "$device_id"
      ;;
    8)
      mainline_menu_options "$device_id"
      ;;
    9)
      setup_adb_wireless "$device_id"
      ;;
    a | A)
      run_adb_command "$device_id"
      ;;
    b | B)
      bluetooth_options "$device_id"
      ;;
    d)
      adb devices
      ;;
    h | H)
      adb -s "$device_id" shell input keyevent 3
      ;;
    i | I)
      show_information "$device_id"
      ;;
    e | E)
      Delete_files_on_DUT "$device_id"
      ;;
    k | K)
      adb -s "$device_id" shell am start -a com.android.setupwizard.FOUR_CORNER_EXIT
      echo "Skip setup wizard"
      ;;
    *)
      echo "unknown command -> $char"
      ;;
    esac

    if [[ "$char" = $'c' ]]; then clear; fi # 按 c 整潔頁面
    if [[ "$char" = $'q' ]]; then clear; fi # 按 q 整潔頁面
  done
}

# Main Thread Start Here，程式從這裡開始執行
adb kill-server # 有些指令需要 root 才能執行
adb root
select_device # 初始選擇設備
page_main "$device_id" # 開始執行主畫面
