#!/system/bin/sh
# HTC U Ultra charge limiter (Magisk service.d). Stop at HIGH%, resume at LOW%, never charge at >=45C.
# Uses HTC's charger_control (0=stop 1=enable). charging_enabled does NOT stick: the kernel turns it back on.
# charger_control reads back 0 always, so check real state with: dmesg | grep chg_en
# Usage: charge_limit.sh [HIGH LOW INTERVAL]
HIGH=${1:-60}; LOW=${2:-50}; INT=${3:-60}
B=/sys/class/power_supply/battery; SW=$B/charger_control; LOG=/data/adb/charge_limit.log
until [ -r $B/capacity ] && [ -w $SW ]; do sleep 5; done
want=0; last=
while :; do
  cap=$(cat $B/capacity); t=$(cat $B/temp)
  if [ "$cap" -ge "$HIGH" ]; then want=0; elif [ "$cap" -le "$LOW" ]; then want=1; fi
  set=$want; [ "$t" -ge 450 ] && set=0
  echo $set > $SW   # rewritten every loop in case replugging resets it
  if [ $set = 1 ] && [ "$(cat /sys/class/power_supply/usb/online)" = 1 ]; then echo chglimit > /sys/power/wake_lock
  else echo chglimit > /sys/power/wake_unlock 2>/dev/null; fi
  if [ "$set" != "$last" ]; then
    [ -f $LOG ] && [ "$(wc -c < $LOG)" -gt 100000 ] && : > $LOG
    echo "$(date '+%F %T') cap=$cap temp=$t charging=$set" >> $LOG; last=$set
  fi
  sleep $INT
done
