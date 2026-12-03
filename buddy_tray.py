import pystray
from PIL import Image, ImageDraw


def artwork():
    image = Image.new("RGBA", (64,64))
    d = ImageDraw.Draw(image)
    d.rounded_rectangle((2,2,61,61), radius=15, fill="#121110", outline="#ec7625",width=3)
    d.polygon([(10,12),(26,23),(39,22),(54,10),(50,34),(46,47),(33,54),(18,48),(13,34)],fill="#ff962f")
    d.polygon([(10,12),(21,19),(13,23)],fill="#5a301c")
    d.polygon([(54,10),(51,24),(45,18)],fill="#5a301c")
    for x in (21,39):
        d.ellipse((x,32,x+5,39),fill="#161310")
        d.point((x+1,33),fill="#fff4dc")
    d.line((29,44,32,46,35,43),fill="#472916",width=2)
    return image


def start_tray(events):
    def action(name):
        return lambda icon,item: events.put(("tray",name))
    tray=pystray.Icon("AgentBuddy",artwork(),"Pika",pystray.Menu(
        pystray.MenuItem("Show / hide Pika",action("toggle"),default=True),
        pystray.MenuItem("Ask me anything",action("chat")),
        pystray.MenuItem("Music · Liked Songs",action("music")),
        pystray.MenuItem("Quit Pika",action("quit"))))
    tray.run_detached()
    return tray


