#!/bin/bash
set -x

FREQUENCY=883000

# Get all connected device serial numbers
DEVICES=$(adb devices | grep -w "device" | cut -f1)

if [ -z "$DEVICES" ]; then
    echo "No ADB devices found."
    exit 1
fi

function set_cpu_frequency {
   serial_num=$1

   echo "Setting CPU frequency for $serial_num"

   for ((i=0; i<=7; i++ ))
   do
        adb -s $serial_num shell "echo userspace > /sys/devices/system/cpu/cpu$i/cpufreq/scaling_governor"
        adb -s $serial_num shell "echo $FREQUENCY > /sys/devices/system/cpu/cpu$i/cpufreq/scaling_max_freq"
        adb -s $serial_num shell "echo $FREQUENCY > /sys/devices/system/cpu/cpu$i/cpufreq/scaling_min_freq"
        adb -s $serial_num shell "cat /sys/devices/system/cpu/cpu$i/cpufreq/scaling_available_frequencies"                               
        adb -s $serial_num shell "cat /sys/devices/system/cpu/cpu$i/cpufreq/scaling_cur_freq"
    done
}

for device in $DEVICES; do
    set_cpu_frequency $device
done
