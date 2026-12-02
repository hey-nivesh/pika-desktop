"""Draw the desktop companion in layers so its eyes, ears and paws can move independently."""
import math

KEY = "#01fe02"
LINE = "#281b15"
YELLOW = "#ff9f38"
GOLD = "#df6b1d"
CREAM = "#ffe0a1"


def paint(c, t, mode, hover):
    c.delete("pet")
    def shape(points, fill, stroke=LINE, width=1.4, smooth=True):
        c.create_polygon(points, fill=fill, outline=stroke, width=width,
                         smooth=smooth, splinesteps=18, tags="pet")
    def oval(x,y,w,h,color):
        c.create_oval(x,y,x+w,y+h,fill=color,outline="",tags="pet")
    def line(points,color=LINE,width=1.3):
        c.create_line(points, fill=color,width=width,smooth=True,capstyle="round",tags="pet")

    working = mode == "working"
    breath = math.sin(t*2)*.9
    nod = math.sin(t*(8 if working else 2))*(1.2 if working else .55)
    lift = -2 if hover else 0
    dy = breath+nod+lift - (1.7 if mode=="thinking" else 0)
    twitch = 2.8*max(0,math.cos(t*1.5))**16
    # Blanket drapes behind the sitter, with a stationary hem on the desk.
    shape((26,72,32,46,42,17+breath,64,7+breath,84,11+breath,99,26,
           109,48,121,64,137,71,123,75,98,74,79,70), "#242321")
    shape((82,16,96,27,109,53,125,66,108,61,98,50), "#383330","",0)
    line((96,42,104,65,118,71),"#d87930")
    shape((33,63,28,47,19,36,27,33,39,38,57,54,78,51,92,57,90,73,42,74),GOLD)
    # Left ear and its dark tip.
    shape((49,28+dy,40,19+dy,21,21+dy-twitch,18,24+dy-twitch,
           25,31+dy,40,34+dy),YELLOW)
    shape((18,24+dy-twitch,20,21+dy-twitch,29,21+dy-twitch,
           26,26+dy,28,31+dy,23,29+dy),"#241e1a","",0)
    shape((38,33+dy,48,21+dy,62,19+dy,74,23+dy,84,36+dy,89,51+dy,
           84,63+dy,75,68+dy,56,70+dy,41,62+dy,35,50+dy),YELLOW)
    shape((69,28+dy,57,16+dy,55,11+dy+twitch,61,12+dy+twitch,
           76,19+dy,81,34+dy),YELLOW)
    shape((56,11+dy+twitch,61,12+dy+twitch,67,15+dy,65,22+dy,62,21+dy),
          "#241e1a","",0)
    oval(37,48+dy,7,8,"#f16a24"); oval(67,48+dy,8,8,"#f16a24")
    blink=t%4.7<.18
    for x in (43,61):
        y=43+dy
        if blink:
            line((x-2,y+2,x,y+1,x+2,y+2))
        else:
            oval(x-2,y-2,4.5,5.5,LINE); oval(x-1+(1 if hover or mode=="thinking" else 0),y-1.7 if mode=="thinking" else y-1,1.7,1.7,"#fff5d4")
    oval(51,48+dy,2.4,1.8,LINE)
    line((50,53+dy,52,52+dy,54,53+dy),LINE,1)
    if mode=="thinking":
        for j in range(3):
            oval(87+j*4,11-j*2+math.sin(t*3-j),2.4,2.4,LINE)
    if mode=="searching":
        x=77+math.sin(t*3)*3
        c.create_oval(x,47,x+9,56,outline="#ffde99",width=2,tags="pet")
        line((x+8,55,x+13,60),"#f58c30",2)
    # Alternating paws tap the keyboard while the body stays seated.
    for i,x in enumerate((54,72)):
        tap=max(0,math.sin(t*9+i*math.pi))*3 if working else breath*.45
        shape((x+6,56+dy,x+8,58+dy,x+4,66-tap,x-1,68-tap,x-4,65-tap,x,61+dy),YELLOW)
    shape((22,68,69,67,90,70,79,74,34,74),"#302b28",smooth=False)
    for j in range(2):
        line((54,68+j*1.7,77,69+j*1.4),"#aa622f",.8)
    shape((21,49,57,51,60,53,66,71,64,73,29,71,26,69), "#252626",width=1.6)
    line((23,50,39,51,55,52),"#ed9852",1)
    line((28,67,32,70,61,72),"#49413a",1)
    oval(41,59,3.7,4.4,"#ff9c43")
    shape((5,63,18,64,17,70,14,73,8,72),CREAM)
    line((6,64,12,66,17,64),"#87451e")
    for i in range(2):
        sy=59-(t*5+i*4)%7
        sx=10+3*i+math.sin(t*2+i)
        line((sx,sy+4,sx+1,sy+2,sx,sy),"#d79e67",1)



