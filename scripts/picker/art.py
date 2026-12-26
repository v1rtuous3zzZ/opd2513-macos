"""Render the OPD2513 picker at its native 3392x2400. Store only flat-colour runs."""
import itertools, struct, sys, zlib
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

dest = Path(sys.argv[1])
fonts = Path('/mnt/c/Windows/Fonts')
BG = '#0e1219'
FG = '#f4f6fa'
MUTED = '#a1adbd'
ACCENT = ['#81caff', '#67e1be']
W, H = 1760, 324
parts = {}


def put(image, xy, text, size, fill=FG, face='msyh.ttc', align='left'):
    font = ImageFont.truetype(str(fonts/face), size)
    d = ImageDraw.Draw(image)
    x, y = xy
    x0,y0,x1,y1 = d.textbbox((0,0),text,font=font)
    if align=='center': x -= (x1-x0)//2
    if align=='right': x -= x1-x0
    x -= x0
    y -= (y0+y1)//2
    d.text((x,y),text,fill=fill,font=font)
    return x+x1


def panel_art(which, backing):
    # Original miniature landscapes drawn inside a monitor and a portrait tablet.
    s=3
    im=Image.new('RGB',(224*s,224*s),backing)
    d=ImageDraw.Draw(im)
    def box(shape,r,c):
        d.rounded_rectangle(tuple(v*s for v in shape),r*s,fill=c)
    def oval(shape,c):
        d.ellipse(tuple(v*s for v in shape),fill=c)
    tone=ACCENT[which]
    if which==0:
        box((95,160,129,188),4,tone)
        box((66,185,158,194),5,tone)
        box((4,30,220,169),17,tone)
        box((12,38,212,161),10,'#092242')
        a=Image.new('RGB',(192*s,115*s),'#29559e')
        sky=ImageDraw.Draw(a)
        sky.ellipse((72*s,-78*s,220*s,84*s),fill='#8bdeff')
        sky.ellipse((-80*s,20*s,134*s,220*s),fill='#468edf')
        sky.ellipse((57*s,47*s,303*s,247*s),fill='#153667')
        sky.ellipse((-65*s,80*s,190*s,224*s),fill='#1c579d')
        im.paste(a,(16*s,42*s))
    else:
        box((42,7,182,217),19,tone)
        box((50,15,174,209),12,'#082d32')
        a=Image.new('RGB',(116*s,186*s),'#128e83')
        sky=ImageDraw.Draw(a)
        sky.ellipse((-120*s,-20*s,94*s,210*s),fill='#3bc39b')
        sky.ellipse((40*s,-64*s,200*s,90*s),fill='#94efae')
        sky.ellipse((12*s,49*s,205*s,250*s),fill='#155261')
        sky.ellipse((-81*s,118*s,132*s,300*s),fill='#127e75')
        im.paste(a,(54*s,19*s))
        box((94,192,130,196),2,'#bcffeb')
    return im.resize((224,224),Image.Resampling.LANCZOS)


def card(which,active):
    accent=ACCENT[which]
    fill=['#162a40','#10322f'][which] if active else '#191f29'
    border=accent if active else '#2a333e'
    im=Image.new('RGB',(W,H),BG)
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((0,0,W-1,H-1),58,fill=fill,outline=border,width=5 if active else 3)
    im.paste(panel_art(which,fill),(62,50))
    name=('macOS','ColorOS')[which]
    put(im,(354,117),name,86,FG,'seguisb.ttf')
    put(im,(355,222),('27.3   /   V51','Android')[which],51,accent if active else MUTED,'segoeui.ttf')
    x,y=W-130,H//2
    d.ellipse((x-44,y-44,x+44,y+44),fill=accent if active else fill,outline=accent if active else '#586578',width=4)
    if active:
        d.line([(x-19,y-1),(x-5,y+13),(x+20,y-14)],fill='#112132',width=8,joint='curve')
    return im


def timer(n):
    im=Image.new('RGB',(112,112),BG)
    d=ImageDraw.Draw(im)
    d.ellipse((6,6,106,106),outline='#303e50',width=6)
    d.arc((6,6,106,106),start=-90,end=-90+60*n,fill='#bed5ef',width=6)
    put(im,(56,55),str(n),53,FG,'seguisb.ttf','center')
    return im


def centered(text,size,color):
    img=Image.new('RGB',(W,112),BG)
    put(img,(W//2,56),text,size,color,align='center')
    return img


header=Image.new('RGB',(W,150),BG)
put(header,(6,75),'选择启动系统',94,FG,'msyhbd.ttc')
parts['title']=header
for os,name in enumerate(['mac','android']):
    for on in (0,1): parts[name+str(on)]=card(os,on)
parts['help']=centered('音量键选择      ·      电源键确认',52,MUTED)
parts['mac_start']=centered('正在校验并启动 macOS',52,ACCENT[0])
parts['android_start']=centered('正在重启到 ColorOS',52,ACCENT[1])
parts['fail']=centered('校验未通过，稍后将重启到 ColorOS',46,'#ffbd80')
for n in range(1,7): parts['sec'+str(n)]=timer(n)

# One independent palette per sprite keeps the decoder small and bounded.
raw=bytearray()
entries=[]
for name,im in parts.items():
    pal=im.quantize(colors=128,method=Image.Quantize.MEDIANCUT,dither=Image.Dither.NONE)
    parts[name]=pal.convert('RGB')
    start=len(raw)
    palette=bytes(pal.getpalette()).ljust(384,b'\0')
    assert len(palette)==384
    raw.extend(palette)
    for value,seq in itertools.groupby(pal.tobytes()):
        count=sum(1 for _ in seq)
        while count:
            length=min(count,65535)
            raw.extend(struct.pack('<HB',length,value))
            count-=length
    entries.append(f'    {{{im.width},{im.height},{start},{len(raw)}}}')
(dest/'art.bin').write_bytes(raw)
(dest/'art.h').write_text('enum sprite_id { '+','.join('PIC_'+k for k in parts)+' };\n'
    'extern const u8 art_data['+str(len(raw))+'];\n'
    'static const struct picture {u32 width,height,start,end;} pics[]={\n'+',\n'.join(entries)+'\n};\n')
for os,name in enumerate(['mac','android']):
    canvas=Image.new('RGB',(3392,2400),BG)
    for label,dx,y in [('title',0,596),('sec5',1648,615),('mac'+str(1-os),0,862),
                       ('android'+str(os),0,1238),('help',0,1692)]:
        canvas.paste(parts[label],(816+dx,y))
    canvas.save(dest/(name+'.png'))
    canvas.resize((1018,720),Image.Resampling.LANCZOS).save(dest/(name+'-small.png'))
print('Picker graphics:',len(raw),'bytes')
checks = [zlib.crc32(im.tobytes('raw','BGRX')) for im in parts.values()]
(dest/'test-pixels.h').write_text('static const u32 pixel_crc[] = {'+','.join(hex(c)+'u' for c in checks)+'};\n')
