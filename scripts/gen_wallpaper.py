from PIL import Image, ImageDraw, ImageFilter
import math

W,H=1280,720
img=Image.new('RGB',(W,H))
px=img.load()
for y in range(H):
    t=y/(H-1)
    r=int(9+7*t); g=int(15+13*t); b=int(30+20*t)
    for x in range(W): px[x,y]=(r,g,b)

glow=Image.new('RGBA',(W,H),(0,0,0,0))
d=ImageDraw.Draw(glow)
for cx,cy,rad,col,alpha in [(1080,140,480,(34,211,238),58),
                            (220,580,500,(129,140,248),52),
                            (700,340,420,(59,130,246),42)]:
    for k in range(80,0,-1):
        rr=rad*k//80
        a=int(alpha*((1-k/80)**2.2))
        if a>0: d.ellipse((cx-rr,cy-rr,cx+rr,cy+rr),fill=(*col,a))
glow=glow.filter(ImageFilter.GaussianBlur(70))
img=Image.alpha_composite(img.convert('RGBA'),glow)

grid=Image.new('RGBA',(W,H),(0,0,0,0))
gd=ImageDraw.Draw(grid)
for y in range(24,H,32):
    for x in range(24,W,32): gd.ellipse((x,y,x+1,y+1),fill=(180,215,255,18))
img=Image.alpha_composite(img,grid)

rib=Image.new('RGBA',(W,H),(0,0,0,0))
rd=ImageDraw.Draw(rib)
for amp,phase,col,alpha,y0 in [(52,0.0,(56,189,248),48,480),(70,1.4,(129,140,248),36,530),(38,2.7,(34,211,238),28,600)]:
    pts=[(x, y0+amp*math.sin(x/230.0+phase)+22*math.cos(x/97.0+phase)) for x in range(0,W+8,8)]
    rd.line(pts,fill=(*col,alpha),width=3)
rib=rib.filter(ImageFilter.GaussianBlur(1.5))
img=Image.alpha_composite(img,rib)
out=r'[YOUR_PC_USERPROFILE]\AppData\Local\Temp\opencode\wallpaper_modern.png'
img.convert('RGB').save(out,optimize=True)
print('SAVED')

