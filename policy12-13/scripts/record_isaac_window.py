"""Record the Isaac Sim window pixmap from the composited VNC desktop."""
import ctypes as c
import signal
import subprocess
import sys
import time

window, width, height, output = sys.argv[1:5]
width, height = int(width), int(height)
x11 = c.CDLL("libX11.so.6")
composite = c.CDLL("libXcomposite.so.1")

def bind(library, name, result, *args):
    function = getattr(library, name)
    function.restype = result
    function.argtypes = args
    return function

ptr, xid, uint, integer = c.c_void_p, c.c_ulong, c.c_uint, c.c_int

class XImage(c.Structure):
    _fields_ = [(name, integer) for name in ("width", "height", "xoffset", "format")] + [
        ("data", ptr)
    ] + [(name, integer) for name in (
        "byte_order", "bitmap_unit", "bitmap_bit_order", "bitmap_pad", "depth",
        "bytes_per_line", "bits_per_pixel",
    )]

display = bind(x11, "XOpenDisplay", ptr, c.c_char_p)(None)
if not display:
    raise RuntimeError("Cannot open the VNC X display")
bind(composite, "XCompositeRedirectWindow", None, ptr, xid, integer)(display, int(window, 0), 0)
pixmap = bind(composite, "XCompositeNameWindowPixmap", xid, ptr, xid)(display, int(window, 0))
get_image = bind(x11, "XGetImage", c.POINTER(XImage), ptr, xid, integer, integer, uint, uint, xid, integer)
destroy_image = bind(x11, "XDestroyImage", integer, c.POINTER(XImage))
running = True

def stop(*_):
    global running
    running = False

signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)
fps = 15
with subprocess.Popen([
    "ffmpeg", "-hide_banner", "-nostdin", "-v", "warning", "-f", "rawvideo",
    "-pixel_format", "bgr0", "-video_size", f"{width}x{height}", "-framerate", str(fps),
    "-i", "-", "-c:v", "libx264", "-threads", "2", "-preset", "ultrafast",
    "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+frag_keyframe+empty_moov",
    "-g", str(fps), output,
], stdin=subprocess.PIPE) as encoder:
    deadline = time.monotonic()
    while running:
        image = get_image(display, pixmap, 0, 0, width, height, ~0, 2)
        if not image:
            raise RuntimeError("Cannot read the Isaac Sim window pixmap")
        try:
            frame = image.contents
            if frame.bits_per_pixel != 32 or frame.bytes_per_line != width * 4:
                raise RuntimeError("Unexpected Isaac Sim window pixel format")
            encoder.stdin.write(c.string_at(frame.data, frame.bytes_per_line * height))
        finally:
            destroy_image(image)
        deadline += 1 / fps
        time.sleep(max(0, deadline - time.monotonic()))
    encoder.stdin.close()
    if encoder.wait():
        raise RuntimeError("GUI video encoder failed")
