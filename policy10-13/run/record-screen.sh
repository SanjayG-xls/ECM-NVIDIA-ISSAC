#!/usr/bin/env bash
set -euo pipefail
info=$(xwininfo -id "$1")
read -r x y w h < <(awk '/Absolute upper-left X/{x=$NF} /Absolute upper-left Y/{y=$NF} /Width:/{w=$NF} /Height:/{h=$NF} END{print x,y,w,h}' <<< "$info")
read -r sw sh < <(xdpyinfo | awk '/dimensions:/{split($2,d,"x"); print d[1],d[2]; exit}')
(( x >= 0 )) || x=0
(( y >= 0 )) || y=0
(( x+w <= sw )) || w=$((sw-x))
(( y+h <= sh )) || h=$((sh-y))
exec ffmpeg -hide_banner -nostdin -loglevel warning -f x11grab -draw_mouse 0 -framerate 12 -video_size "$((w/2*2))x$((h/2*2))" -i "${DISPLAY}+${x},${y}" -c:v libx264 -threads 2 -preset ultrafast -crf 21 -pix_fmt yuv420p -movflags +frag_keyframe+empty_moov -g 12 "$4"
