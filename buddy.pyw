"""Windows floating video assistant."""
import json
import math
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from threading import Thread
import time
import tkinter as tk


import re
from buddy_chat import answer, browser_window
from pika_music import open_music
from buddy_art import KEY, paint
from agent import MODELS, ollama
from buddy_events import BASE, ROOT, publish

HOME_DIR = Path(os.environ["LOCALAPPDATA"]) / "LocalVideoAgent"
INK, PANEL, PAPER, GOLD = "#11100f", "#292521", "#fff1e0", "#ff963c"


def read(path, default):
    try:
        return json.loads(path.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return default


def ask_local(messages):
    try:
        models = ollama("tags")["models"]
    except OSError:
        subprocess.Popen(["ollama","serve"], creationflags=subprocess.CREATE_NO_WINDOW,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for attempt in range(20):
            time.sleep(.5)
            try:
                models = ollama("tags")["models"]
                break
            except OSError:
                if attempt == 19:
                    raise
    names = {model["name"] for model in models}
    model = next((name for name in MODELS if name in names), None)
    if not model:
        raise ValueError("Install one of the configured Qwen models in Ollama.")
    return ollama("chat", {"model":model,"messages":messages,"stream":False}, 300)["message"]["content"]


class Buddy:
    def __init__(self, root):
        self.root = root
        root.title("Pika Companion")
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg=INK)
        self.messages, self.history, self.events = [], [], Queue()
        self.run, self.request, self.panel = None, None, None
        self.busy = self.chatting = False
        self.phase=tk.StringVar(value="")
        self.source_mode=tk.StringVar(value="Auto")
        self.last_browser=None
        self.hidden=False
        self.offset = 0
        self.status = tk.StringVar(value="Ready when you are.")
        HOME_DIR.mkdir(parents=True,exist_ok=True)
        self.config = HOME_DIR / "buddy-position.json"
        root.configure(bg=KEY)
        root.attributes("-transparentcolor",KEY)
        self.art=tk.Canvas(root,width=140,height=78,bg=KEY,highlightthickness=0,bd=0,cursor="hand2")
        self.art.pack()
        self.hover=tk.Toplevel(root)
        self.hover.withdraw()
        self.hover.overrideredirect(True)
        self.hover.attributes("-topmost",True)
        self.music_pending=False
        self.hover.configure(bg=INK,padx=4,pady=4,highlightthickness=1,highlightbackground="#725035")
        self.button(self.hover,"Ask me anything",lambda:self.open("Chat")).pack(side="left")
        self.button(self.hover,"Start video",self.start).pack(side="left")
        self.button(self.hover,"♫  Music",self.music).pack(side="left",padx=(3,0))
        self.menu=tk.Menu(root,tearoff=False,bg=INK,fg=PAPER,activebackground=GOLD,activeforeground=INK)
        self.menu.add_command(label="Hide Pika",command=self.hide)
        self.menu.add_command(label="Activity",command=lambda:self.open("Activity"))
        self.menu.add_command(label="Quit Pika",command=root.destroy)
        self.art.bind("<Button-3>",lambda e:self.menu.tk_popup(e.x_root,e.y_root))
        self.art.bind("<ButtonPress-1>",self.grab)
        self.art.bind("<B1-Motion>",self.drag)
        self.art.bind("<ButtonRelease-1>",self.drop)
        self.art.bind("<Enter>",self.reveal)
        self.dragging=False
        self.hover_until=0
        root.update_idletasks()
        pos=read(self.config,{})
        self.move(pos.get("x",root.winfo_screenwidth()-root.winfo_width()-24),
                  pos.get("y",root.winfo_screenheight()-root.winfo_height()-64))
        self.poll()
        self.animate()

    def button(self,parent,text,fn):
        accent=text in ("Ask","Approve","Start video")
        base=GOLD if accent else PANEL
        b=tk.Button(parent,text=text,command=fn,bg=base,fg=INK if accent else PAPER,
                    activebackground="#ffc382",activeforeground=INK,relief="flat",bd=0,
                    padx=10,pady=4,font=("Segoe UI Semibold",9),cursor="hand2")
        def fade(target):
            if getattr(b,"fade_job",None):
                b.after_cancel(b.fade_job)
            start=b.winfo_rgb(b.cget("bg"))
            end=b.winfo_rgb(target)
            def frame(step):
                color="#"+"".join(f"{round((s+(e-s)*step/5)/257):02x}" for s,e in zip(start,end))
                b.configure(bg=color)
                b.fade_job=b.after(16,frame,step+1) if step<5 else None
            frame(1)
        b.bind("<Enter>",lambda _:fade("#ffb063" if accent else "#49392c"))
        b.bind("<Leave>",lambda _:fade(base))
        return b

    def music(self):
        if self.music_pending:
            return
        self.music_pending=True
        self.hover.withdraw()
        self.log("Opening Spotify in Brave…")
        def launch():
            try:
                message=open_music()
            except (OSError,subprocess.SubprocessError) as exc:
                message=str(exc)
            self.events.put(("music",message))
        Thread(target=launch,daemon=True).start()
    def move(self,x,y):
        # Windows virtual desktop bounds also cover monitors to the left of the primary.
        import ctypes
        metric=ctypes.windll.user32.GetSystemMetrics
        x=max(metric(76),min(int(x),metric(76)+metric(78)-self.root.winfo_width()))
        y=max(metric(77),min(int(y),metric(77)+metric(79)-self.root.winfo_height()))
        self.root.geometry(f"+{x}+{y}")

    def grab(self,e):
        self.dx=e.x_root-self.root.winfo_x()
        self.dy=e.y_root-self.root.winfo_y()

    def drag(self,e):
        self.dragging=True
        self.hover.withdraw()
        self.move(e.x_root-self.dx,e.y_root-self.dy)

    def drop(self,e):
        self.dragging=False
        publish(self.config,{"x":self.root.winfo_x(),"y":self.root.winfo_y()})

    def install_taskbar(self):
        import ctypes
        # The mascot is a transparent tool window. Give the shell a separate,
        # normal top-level window that survives withdrawing the mascot.
        w=self.taskbar=tk.Toplevel(self.root)
        w.title("Pika")
        w.configure(bg=INK)
        w.geometry("180x56")
        w.iconbitmap(str(ROOT/"assets/pika.ico"))
        self.button(w,"Show Pika",self.restore_taskbar).pack(fill="both",expand=True)
        w.protocol("WM_DELETE_WINDOW",w.iconify)
        w.update_idletasks()
        user=ctypes.windll.user32
        hwnd=user.GetParent(w.winfo_id())
        style=user.GetWindowLongW(hwnd,-20)
        user.SetWindowLongW(hwnd,-20,(style | 0x40000) & ~0x80)
        w.iconify()
        def selected(event):
            if event.widget is w and w.state()=="normal":
                w.after_idle(self.restore_taskbar)
        w.bind("<Map>",selected)

    def restore_taskbar(self):
        self.taskbar.iconify()
        self.restore()

    def hide(self):
        self.hidden=True
        self.hover.withdraw()
        if self.panel:
            self.panel.withdraw()
        self.root.withdraw()

    def restore(self):
        self.hidden=False
        self.root.deiconify()
        self.root.lift()
        if self.request:
            self.open("Approval")
        elif self.panel:
            self.panel.deiconify()

    def reveal(self,event=None):
        if self.dragging or self.hidden:
            return
        popup=self.hover
        popup.update_idletasks()
        width,height=popup.winfo_reqwidth(),popup.winfo_reqheight()
        x=self.root.winfo_x()+(self.root.winfo_width()-width)//2
        y=self.root.winfo_y()-height+4
        import ctypes
        metric=ctypes.windll.user32.GetSystemMetrics
        x=max(metric(76),min(x,metric(76)+metric(78)-width))
        if y<metric(77):
            y=self.root.winfo_y()+self.root.winfo_height()-3
        popup.geometry(f"+{x}+{y}")
        if not popup.winfo_ismapped():
            popup.attributes("-alpha",.35)
            popup.deiconify()
            for delay,alpha in ((20,.58),(40,.78),(60,.93),(80,1.0)):
                popup.after(delay,lambda opacity=alpha:popup.attributes("-alpha",opacity))
        self.hover_until=time.monotonic()+.45

    def animate(self):
        if self.hidden:
            self.root.after(250,self.animate)
            return
        t=time.monotonic()
        px,py=self.root.winfo_pointerxy()
        def inside(w):
            return (w.winfo_ismapped() and w.winfo_rootx()<=px<w.winfo_rootx()+w.winfo_width()
                    and w.winfo_rooty()<=py<w.winfo_rooty()+w.winfo_height())
        hovered=inside(self.art) or inside(self.hover)
        if hovered:
            self.hover_until=t+.45
        if self.dragging or (not hovered and t>self.hover_until):
            self.hover.withdraw()
        mode="thinking" if self.chatting else "working" if self.busy else "idle"
        phase=self.phase.get()
        paint(self.art,t,"searching" if phase in ("Reading page","Searching","Researching") else mode,hovered)
        if self.chatting:
            self.art.create_text(101,7,text=phase,fill=GOLD,font=("Segoe UI Semibold",8),tags="pet")
        self.root.after(65,self.animate)

    def log(self,line):
        self.history=(self.history+[line])[-120:]
        self.status.set(line)
        if self.panel and self.tab=="Activity":
            self.showtext("\n\n".join(self.history))

    def start(self):
        result=subprocess.Popen([str(Path(sys.executable).with_name("python.exe")),str(ROOT/"start")],
                                cwd=ROOT,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        Thread(target=lambda:self.events.put(("status",result.communicate()[0].strip())),daemon=True).start()
        self.status.set("Starting video worker…")

    def poll(self):
        self.last_browser=browser_window() or self.last_browser
        signal=HOME_DIR/"show-buddy"
        if signal.exists():
            signal.unlink(missing_ok=True)
            self.restore()
        owner=read(BASE/".background-worker.json",{})
        if owner.get("run"):
            run=Path(owner["run"])
            if run!=self.run:
                self.run,self.offset,self.request=run,0,None
                self.history=[]
            try:
                with (run/"activity.jsonl").open("rb") as f:
                    f.seek(self.offset)
                    for line in f:
                        if not line.endswith(b"\n"):
                            break
                        item=json.loads(line)
                        self.log(item["time"]+"  "+item["message"])
                        self.busy=not any(word in item["message"].lower() for word in ("finished","stopped","declined","error"))
                        self.offset+=len(line)
            except (OSError,ValueError):
                pass
            req=read(run/"approval.json",None)
            if req!=self.request:
                self.request=req
                if req and not self.hidden:
                    self.open("Approval")
                elif not self.hidden and self.panel and self.tab=="Approval":
                    self.open("Activity")
        try:
            while True:
                kind,value=self.events.get_nowait()
                if kind=="tray":
                    if value=="quit":
                        self.root.destroy()
                        return
                    if value=="music":
                        self.music()
                    elif value=="chat":
                        self.restore()
                        self.open("Chat")
                    elif self.hidden:
                        self.restore()
                    else:
                        self.hide()
                elif kind=="music":
                    self.music_pending=False
                    self.log(value)
                elif kind=="phase":
                    self.phase.set(value)
                elif kind=="status":
                    self.log(value)
                else:
                    self.chatting=False
                    self.phase.set("")
                    self.messages.append({"role":"assistant","content":value})
                    self.status.set("Your answer is ready in chat.")
                    if not self.hidden and self.panel and self.tab=="Chat":
                        self.render_chat()
        except Empty:
            pass
        self.root.after(750,self.poll)

    def close_panel(self):
        if self.panel:
            self.panel.destroy()
        self.panel=None

    def showtext(self,text):
        self.text.configure(state="normal")
        self.text.delete("1.0","end")
        self.text.insert("end",text)
        if self.tab=="Chat":
            self.text.tag_configure("speaker",foreground=GOLD,font=("Segoe UI Semibold",10),spacing1=5,spacing3=3)
            for number, line in enumerate(text.splitlines(),1):
                if line in ("Pika","You"):
                    self.text.tag_add("speaker",f"{number}.0",f"{number}.end")
        self.text.configure(state="disabled")
        self.text.see("end")

    def copy_reply(self,reply):
        self.root.clipboard_clear()
        self.root.clipboard_append(reply)

    def render_chat(self):
        w=self.text
        w.configure(state="normal")
        w.delete("1.0","end")
        w.tag_configure("role",foreground=GOLD,font=("Segoe UI Semibold",10),spacing1=7,spacing3=3)
        w.tag_configure("heading",foreground=PAPER,font=("Segoe UI Semibold",12),spacing1=6)
        w.tag_configure("bold",font=("Segoe UI Semibold",10))
        w.tag_configure("code",font=("Consolas",9),foreground="#ffbf81")
        if not self.messages:
            w.insert("end","What would you like to know?")
        w.tag_configure("question",background="#30251c",lmargin1=9,lmargin2=9,rmargin=8,spacing1=4,spacing3=4)
        for message in self.messages:
            bot=message["role"]=="assistant"
            value=message["content"]
            w.insert("end",("Pika" if bot else "You")+"  ","role")
            if bot:
                w.window_create("end",window=self.button(w,"Copy",lambda v=value:self.copy_reply(v)))
            w.insert("end","\n")
            start=w.index("end-1c")
            fenced=False
            for line in value.splitlines():
                if line.startswith("```"):
                    fenced=not fenced
                elif fenced:
                    w.insert("end",line+"\n","code")
                elif re.match(r"^#{1,6} ",line):
                    w.insert("end",line.lstrip("# ")+"\n","heading")
                else:
                    line=re.sub(r"^(\s*)[-*] ",r"\1• ",line)
                    for part in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)",line):
                        if part.startswith("**") and part.endswith("**"):
                            w.insert("end",part[2:-2],"bold")
                        elif part.startswith("`") and part.endswith("`"):
                            w.insert("end",part[1:-1],"code")
                        else:
                            w.insert("end",part)
                    w.insert("end","\n")
            if not bot:
                w.tag_add("question",start,"end-1c")
            w.insert("end","\n")
        w.configure(state="disabled")
        w.see("end")

    def open(self,tab):
        if self.hidden:
            return
        self.close_panel()
        self.tab=tab
        win=self.panel=tk.Toplevel(self.root)
        win.title("Pika · "+tab)
        win.attributes("-topmost",True)
        win.configure(bg=INK)
        win.protocol("WM_DELETE_WINDOW",self.close_panel)
        win.update_idletasks()
        import ctypes
        hwnd=ctypes.windll.user32.GetParent(win.winfo_id())
        for attr,val in ((20,1),(35,0x0f1011),(36,0x3c96ff)):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd,attr,ctypes.byref(ctypes.c_int(val)),4)
        x=max(0,min(self.root.winfo_x(),self.root.winfo_screenwidth()-404))
        y=max(0,self.root.winfo_y()-400)
        win.geometry(f"460x430+{min(x,max(0,self.root.winfo_screenwidth()-460))}+{y}")
        win.minsize(365,290)
        tabs=tk.Frame(win,bg=INK)
        tabs.pack(fill="x",padx=12,pady=10)
        for name in ["Chat","Activity"]+(["Approval"] if self.request else []):
            tab_button=self.button(tabs,name,lambda n=name:self.open(n))
            if name==tab:
                tab_button.configure(fg=GOLD,bg="#33251c")
            tab_button.pack(side="left",padx=2)
        glow=tk.Canvas(win,height=2,bd=0,highlightthickness=0,bg=INK)
        glow.pack(fill="x",padx=8)
        def shine(event):
            glow.delete("all")
            for i in range(64):
                v=1-abs(i-24)/44
                color=f"#{int(75+175*v):02x}{int(41+122*v):02x}{int(20+63*v):02x}"
                glow.create_rectangle(event.width*i/64,0,event.width*(i+1)/64+1,2,fill=color,outline="")
        glow.bind("<Configure>",shine)
        body=tk.Frame(win,bg="#1a1816")
        body.pack(fill="both",expand=True,padx=12)
        self.text=tk.Text(body,wrap="word",bg="#1a1816",fg=PAPER,font=("Segoe UI",10),
                          selectbackground="#81471f",selectforeground=PAPER,
                          padx=16,pady=14,spacing2=2,relief="flat",highlightthickness=0,height=5)
        scrollbar=tk.Canvas(body,width=5,bg=INK,highlightthickness=0)
        scrollbar.pack(side="right",fill="y")
        def scrollmark(first,last):
            h=max(1,scrollbar.winfo_height())
            scrollbar.delete("all")
            scrollbar.create_rectangle(1,h*float(first),4,max(h*float(last),h*float(first)+3),fill="#93572d",outline="")
        scrollbar.bind("<Button-1>",lambda e:self.text.yview_moveto(e.y/max(1,scrollbar.winfo_height())))
        scrollbar.bind("<B1-Motion>",lambda e:self.text.yview_moveto(e.y/max(1,scrollbar.winfo_height())))
        self.text.configure(yscrollcommand=scrollmark)
        self.text.pack(fill="both",expand=True)
        row=tk.Frame(win,bg=INK)
        row.pack(fill="x",padx=12,pady=12)
        if tab=="Approval" and self.request:
            req=self.request
            self.showtext(req["question"]+"\n\n"+req["detail"])
            for label,decision in (("Approve",True),("Decline",False)):
                self.button(row,label,lambda d=decision:self.decide(req,d)).pack(side="left",padx=3)
        elif tab=="Activity":
            self.showtext("\n\n".join(self.history) or "Waiting for the next video run.")
            if self.run:
                self.button(row,"Open run folder",lambda:os.startfile(self.run)).pack(side="left")
        else:
            self.render_chat()
            modes=tk.OptionMenu(tabs,self.source_mode,"Auto","Local","Web","Deep","Page")
            modes.configure(bg=PANEL,fg=PAPER,activebackground=GOLD,highlightthickness=0,bd=0)
            modes["menu"].configure(bg=PANEL,fg=PAPER)
            modes.pack(side="right")
            tk.Label(tabs,textvariable=self.phase,bg=INK,fg=GOLD,font=("Segoe UI",9)).pack(side="right")
            entry=tk.Entry(row,font=("Segoe UI",10),bg=PANEL,fg=PAPER,insertbackground=GOLD,relief="flat",highlightthickness=1,highlightbackground="#5e4532",highlightcolor=GOLD)
            entry.pack(side="left",fill="x",expand=True,ipady=4)
            entry.bind("<Return>",lambda e:self.send(entry))
            self.button(row,"Ask",lambda:self.send(entry)).pack(side="right")
            entry.focus_set()

    def decide(self,req,approved):
        if read(self.run/"approval.json",None)!=req:
            self.status.set("That approval has expired.")
            return
        publish(self.run/f"decision-{req['id']}.json",approved)
        self.open("Activity")

    def send(self,entry):
        query=entry.get().strip()
        if not query or self.chatting:
            return
        self.chatting=True
        self.phase.set("Thinking")
        self.messages.append({"role":"user","content":query})
        entry.delete(0,"end")
        self.render_chat()
        self.status.set("Qwen is thinking…")
        history=self.messages[:-1]
        mode=self.source_mode.get()
        window=self.last_browser
        def reply():
            try:
                text=answer(query,mode,window,history,ask_local,lambda phase:self.events.put(("phase",phase)))
                self.events.put(("reply",text))
            except Exception as exc:
                self.events.put(("reply",str(exc)))
        Thread(target=reply,daemon=True).start()


if __name__=="__main__":
    import msvcrt
    HOME_DIR.mkdir(parents=True,exist_ok=True)
    with (HOME_DIR/"buddy.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except PermissionError:
            if "--show" in sys.argv:
                (HOME_DIR/"show-buddy").touch()
            sys.exit(0)
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Pika.Local.Companion")
        window=tk.Tk()
        window.iconbitmap(str(ROOT/"assets/pika.ico"))
        buddy=Buddy(window)
        from buddy_tray import start_tray
        buddy.install_taskbar()
        tray=start_tray(buddy.events)
        try:
            window.mainloop()
        finally:
            tray.stop()








