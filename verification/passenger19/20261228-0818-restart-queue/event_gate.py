"""Bounded stream of actual system-server event records; no policy mutations."""
import queue,re,subprocess,threading,time
def schedule(line,component,delay):
    return bool(re.search(r"am_schedule_service_restart:\s*\[0,"+re.escape(component)+","+str(delay)+r"\]",line))
def death(line,pid,pkg):
    return bool(re.search(r"am_proc_died:\s*\[0,"+str(pid)+","+re.escape(pkg)+r",",line))
def uid_stop(line,uid):
    return bool(re.search(r"am_uid_stopped:\s*"+str(uid)+r"\s*$",line))
def proc_start(line,uid,pkg):
    return bool(re.search(r"am_proc_start:\s*\[0,\d+,"+str(uid)+","+re.escape(pkg)+r",",line))
class Events:
    def __init__(self,adb,serial,path):
        self.path=path;self.lines=[];self.q=queue.Queue()
        self.p=subprocess.Popen([adb,"-s",serial,"logcat","-b","events","-v","threadtime","-T","1"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1)
        def reader():
            for line in self.p.stdout:self.q.put(line.rstrip("\n"))
        self.t=threading.Thread(target=reader,daemon=True);self.t.start()
    def wait(self,predicate,seconds):
        deadline=time.monotonic()+seconds
        while True:
            if predicate(self.lines):return True
            left=deadline-time.monotonic()
            if left<=0:return False
            try:self.lines.append(self.q.get(timeout=left))
            except queue.Empty:return False
    def close(self):
        if self.p.poll() is None:self.p.terminate()
        try:self.p.wait(timeout=2)
        except subprocess.TimeoutExpired:self.p.kill();self.p.wait(timeout=2)
        self.t.join(timeout=1)
        while not self.q.empty():self.lines.append(self.q.get_nowait())
        self.path.write_text("\n".join(self.lines)+"\n")
