"""ear: a recorder that outlives the window. It reads the path of a sound from its stdin, and writes there what the microphone hears, as 16 kHz of 16 bits, until the file NAME.on beside it goes or nobody touched that for 10 s. It holds a lock on the sound while it writes."""
import base64, contextlib, ctypes as c, fcntl, json, os, select, shutil, subprocess, sys, time

class Form(c.Structure):
  _fields_ = [("rate", c.c_double)] + [(name, c.c_uint32) for name in ("id", "flags", "packet", "frames", "frame", "channels", "bits", "none")]
class Buffer(c.Structure):
  _fields_ = [("most", c.c_uint32), ("data", c.c_void_p), ("size", c.c_uint32), ("user", c.c_void_p), ("packets", c.c_uint32), ("each", c.c_void_p), ("count", c.c_uint32)]
HEARD = c.CFUNCTYPE(None, c.c_void_p, c.c_void_p, c.POINTER(Buffer), c.c_void_p, c.c_uint32, c.c_void_p)

class Mac:
  """The input that the person chose in macOS, by AudioQueue. Made, it hears nothing yet, and its light is on only from begin() to end()."""
  def __init__(self):
    self.box, self.queue, self.took, self.last = c.CDLL("/System/Library/Frameworks/AudioToolbox.framework/AudioToolbox"), c.c_void_p(), HEARD(self.take), 0
    self.sure(self.box.AudioQueueNewInput(c.byref(Form(16000, 0x6C70636D, 12, 2, 1, 2, 1, 16, 0)), self.took, None, None, None, 0, c.byref(self.queue)))
  def sure(self, code):
    if code: sys.exit(f"macOS gives no microphone ({code}): choose an input in System Settings, Sound")
  def take(self, _user, _queue, buffer, *_):
    self.file.write(c.string_at(buffer.contents.data, buffer.contents.size))
    self.last = time.monotonic()
    self.box.AudioQueueEnqueueBuffer(self.queue, buffer, 0, None)
  def begin(self, file):
    self.file, self.last = file, time.monotonic()
    for one in [c.POINTER(Buffer)() for _ in range(6)]:
      self.sure(self.box.AudioQueueAllocateBuffer(self.queue, 1600, c.byref(one)))
      self.sure(self.box.AudioQueueEnqueueBuffer(self.queue, one, 0, None))
    self.sure(self.box.AudioQueueStart(self.queue, None))
  def hears(self): return time.monotonic() - self.last < 3
  def end(self):
    self.box.AudioQueueFlush(self.queue)  # what it holds still comes first
    self.box.AudioQueueStop(self.queue, True)

class Linux:
  WAYS = ["parec", "--format=s16le", "--rate=16000", "--channels=1", "--latency-msec=50"], ["pw-record", "--format=s16", "--rate=16000", "--channels=1", "-"], ["arecord", "-qtraw", "-fS16_LE", "-r16000", "-c1"]
  def __init__(self): self.way = next((way for way in self.WAYS if shutil.which(way[0])), None) or sys.exit("no recorder stands here: run sudo apt install pulseaudio-utils")
  def begin(self, file): self.child = subprocess.Popen(self.way, stdout=file, stderr=subprocess.DEVNULL)
  def hears(self): return self.child.poll() is None
  def end(self): self.child.terminate(); self.child.wait()

def wanted(sound):
  try: return time.time() - os.stat(sound[:-3] + "on").st_mtime < 10
  except FileNotFoundError: return False

if __name__ == "__main__":
  if "OPENS" in os.environ: sys.exit("this page shows another machine: press 🎤 under it to speak")
  one = Mac() if sys.platform == "darwin" else Linux()
  if sys.argv[1:] == ["-"]:  # for a session of another machine: the sound goes there by the window, until it shuts stdin
    into, out = os.pipe()
    os.set_blocking(into, False)
    def sends():
      with contextlib.suppress(BlockingIOError):
        if piece := os.read(into, 1 << 20): print(json.dumps({"sound": base64.b64encode(piece).decode()}), flush=True)
    with open(out, "wb", 0) as file:
      one.begin(file)
      while not select.select([sys.stdin], [], [], 0.1)[0] and one.hears(): sends()
      one.end()
      sends()
  elif wanted(path := sys.stdin.readline().strip()):
    with open(path, "ab", 0) as file:
      fcntl.flock(file, fcntl.LOCK_EX)
      one.begin(file)
      while wanted(path) and one.hears(): time.sleep(0.03)
      one.end()
