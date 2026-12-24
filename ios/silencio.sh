#!/bin/zsh
# silencio.sh : every iOS simulator plays into "Steam Streaming Speakers", a virtual output that nobody hears, so the tests make no noise on
# the Mac (asked by the user on 24-12-2026) and the engines that need a real output keep working. The Mac's volume is not touched.
# It is read when a simulator starts: run it before booting, and again after creating or erasing one. `silencio.sh no` puts the sound back.
# Android: start the emulator with -no-audio.
D=~/Library/Developer/CoreSimulator/Devices; on=true; [[ $1 == no ]] || on=false
[[ $on == false && ! -d /Library/Audio/Plug-Ins/HAL/SteamStreamingSpeakers.driver ]] && { echo "silencio.sh: the silent output is gone, the simulators WILL be heard" >&2; exit 1 }
for d in $D/*-*-*(/N); do
  p=$d/data/var/run/com.apple.coresimulator.audio.plist; mkdir -p ${p:h}
  [[ -f $p ]] || plutil -create xml1 $p
  for k in "useHostDefaultOutputDevice -bool $on" "useHostDefaultInputDevice -bool $on"; do plutil -replace ${=k} $p; done
  [[ $on == true ]] && continue
  plutil -replace sim_output_device_uid -string SteamStreamingSpeakers_UID $p
  plutil -replace sim_input_device_uid -string BuiltInMicrophoneDevice $p   # never the headphones': using their microphone spoils what they play
done
exit 0
