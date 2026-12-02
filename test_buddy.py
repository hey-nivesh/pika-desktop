import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import threading
import time
import tkinter as tk
import unittest
from unittest.mock import patch

import buddy_events


class BuddyApprovals(unittest.TestCase):
    def test_real_dialog_decisions(self):
        module = runpy.run_path(str(Path(__file__).with_name("buddy.pyw")))
        buddy_type = module["Buddy"]
        with TemporaryDirectory() as scratch:
            base = Path(scratch)
            run = base / "test-run"
            (run / "prompts").mkdir(parents=True)
            (run / "prompts/1.json").write_text(json.dumps({"action": "Test gesture"}))
            buddy_events.publish(base / ".background-worker.json", {"run": str(run)})
            namespace = buddy_type.__init__.__globals__
            with patch.dict(namespace, {"BASE": base, "HOME_DIR": base}), patch.object(buddy_events,"launch"):
                root = tk.Tk()
                root.withdraw()
                try:
                    gui = buddy_type(root)
                    for label, expected in (("Decline", False), ("Approve", True)):
                        result = []
                        thread = threading.Thread(target=lambda: result.append(buddy_events.approve(run,1,1)), daemon=True)
                        thread.start()
                        deadline = time.monotonic()+5
                        while not gui.request or gui.tab!="Approval":
                            root.update()
                            if time.monotonic()>deadline:
                                self.fail("Approval prompt was not displayed")
                            time.sleep(.02)
                        buttons = [child for frame in gui.panel.winfo_children()
                                   for child in frame.winfo_children() if isinstance(child,tk.Button)]
                        next(b for b in buttons if b.cget("text")==label).invoke()
                        thread.join(3)
                        self.assertEqual(result,[expected])
                        gui.poll()
                finally:
                    root.destroy()


if __name__=="__main__":
    unittest.main()
