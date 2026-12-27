"""Draw the sample sweaters, stitch by stitch, and write sample_data/.

The images ship with the repo, so you only need this to change them.
Needs: pip install cairocffi (and the cairo system library)
"""

import csv
import io
import math
import random
from itertools import product
from pathlib import Path

import cairocffi as c
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "sample_data"
W, H = 720, 760


def curve(P, n=20):
    # centripetal catmull-rom
    P=[(2*P[0][0]-P[1][0],2*P[0][1]-P[1][1])]+P+[(2*P[-1][0]-P[-2][0],2*P[-1][1]-P[-2][1])]
    out=[]
    for i in range(1,len(P)-2):
        p0,p1,p2,p3=P[i-1:i+3]
        d=lambda a,b:max(math.dist(a,b)**.5,1e-3)
        t0=0;t1=d(p0,p1);t2=t1+d(p1,p2);t3=t2+d(p2,p3)
        for k in range(n):
            t=t1+(t2-t1)*k/n
            L=lambda a,b,ta,tb:tuple(((tb-t)*a[j]+(t-ta)*b[j])/(tb-ta) for j in(0,1))
            A1=L(p0,p1,t0,t1);A2=L(p1,p2,t1,t2);A3=L(p2,p3,t2,t3)
            out.append(L(L(A1,A2,t0,t2),L(A2,A3,t1,t3),t1,t2))
    return out+[P[-2]]


def mix(a,b,t):return tuple(a[i]+(b[i]-a[i])*t for i in range(3))


def hexc(h):return tuple(int(h[i:i+2],16)/255 for i in(1,3,5))


def leaf(x,cx,cy,w,h,ang,col,sh):
    x.save();x.translate(cx,cy);x.rotate(ang)
    x.move_to(0,-h);x.curve_to(w,-h*.5,w,h*.5,0,h);x.curve_to(-w,h*.5,-w,-h*.5,0,-h)
    x.set_source_rgb(*mix(col,(0,0,0),1-sh) if sh<1 else mix(col,(1,1,1),sh-1));x.fill_preserve()
    x.set_line_width(.7);x.set_source_rgba(*mix(col,(0,0,0),.55),.55);x.stroke()
    x.move_to(-w*.15,-h*.6);x.line_to(w*.1,h*.5);x.set_line_width(w*.35);x.set_line_cap(1);x.set_source_rgba(1,1,1,.13*sh);x.stroke();x.restore()


def panel(x,quad,nc,nr,sty,yarn,yarn2,seed,part):
    """quad: tl,tr,br,bl"""
    R=random.Random(seed);tl,tr,br,bl=quad
    def P(u,v):
        a=(tl[0]+(tr[0]-tl[0])*u,tl[1]+(tr[1]-tl[1])*u);b=(bl[0]+(br[0]-bl[0])*u,bl[1]+(br[1]-bl[1])*u)
        return a[0]+(b[0]-a[0])*v,a[1]+(b[1]-a[1])*v
    x.save();x.move_to(*tl);x.line_to(*tr);x.line_to(*br);x.line_to(*bl);x.close_path()
    if sty=='lace':x.set_source_rgba(*mix(yarn,(0,0,0),.45),.92)
    else:x.set_source_rgb(*mix(yarn,(0,0,0),.38))
    x.fill()
    ang=math.atan2(bl[0]+br[0]-tl[0]-tr[0],bl[1]+br[1]-tl[1]-tr[1])
    rib=5;hh=math.dist(P(.5,0),P(.5,1))/nr
    top=[]
    for r in range(nr):
        for q in range(nc):
            u=(q+.5)/nc;v=(r+.5)/nr;w=math.dist(P(0,v),P(1,v))/nc
            cx,cy=P(u,v);col=yarn;edge=1-.30*abs(2*u-1)**3;sh=edge*R.uniform(.95,1.04);purl=False
            k=q-nc//2
            if r>=nr-rib: purl=q%2==1
            elif sty=='rib': purl=k%4 in(2,3)
            elif sty=='cable':
                m=(k+5)%13
                if m in(0,1,8,9,10,11,12) and not m in(10,11): purl=True
                elif not(1<=q-m+2 and q-m+7<=nc-2): purl=q%2==0
                elif 2<=m<=7:
                    ph=(r%12)/12;half=(m-2)//3
                    a=math.sin(2*math.pi*r/12)*1.9
                    off=(1 if half==0 else -1)*a+(0)
                    front=(half==0)==((r//6)%2==0)
                    base=4.5+(m-2-half*3-1)*.95+(-1.5 if half==0 else 1.5)*math.cos(math.pi*r/6)
                    slope=(1 if half==0 else -1)*math.sin(math.pi*r/6)*.55
                    cx,cy=P((q-m+base+.5)/nc,v)
                    top.append((front,cx,cy,w,sh*(1.1 if front else .82),slope));
                    continue
            elif sty=='lace':
                m=(k+ (4 if (r//8)%2 else 0))%8;rr=r%8
                if (rr in(2,) and m in(3,5)) or (rr==4 and m in(2,6)) or (rr==6 and m==4):
                    x.save();x.translate(cx,cy);x.scale(w*.62,hh*.62);x.arc(0,0,1,0,7);x.restore();x.set_operator(c.OPERATOR_CLEAR);x.fill();x.set_operator(c.OPERATOR_OVER);continue
            elif sty=='color':
                d=r if part=='body' else r+2
                if d<27:
                    a=abs((k%8)-4);b=abs(d%9-4)
                    if (a+b<=3 and a+b!=1) or d%9==8 and k%2==0: col=yarn2
            if purl:
                x.save();x.translate(cx,cy);x.rotate(-ang);x.scale(w*.55,hh*.42);x.arc(0,0,1,0,7);x.restore()
                x.set_source_rgb(*mix(col,(0,0,0),.27+.1*(1-edge)));x.fill()
                x.arc(cx,cy-hh*.1,w*.3,math.pi,2*math.pi);x.set_line_width(1);x.set_source_rgba(1,1,1,.10);x.stroke();continue
            for s in(-1,1):leaf(x,cx+s*w*.25,cy,w*.29,hh*.82,-ang-s*.38,col,sh*(1.05 if s<0 else .95))
    for f in(False,True):
        for (fr,cx,cy,w,sh,sl) in top:
            if fr==f:
                for s in(-1,1):leaf(x,cx+s*w*.25,cy,w*.33,hh*.9,-ang-s*.34-sl,yarn,min(sh,1.12)*(1.05 if s<0 else .95))
    x.restore()


def ribband(x,pts,w,col,st=7):
    # ribbed trim following a polyline
    p=curve(pts);d=0;last=None
    x.set_line_cap(0);x.set_line_join(1);x.set_line_width(w);x.set_source_rgb(*mix(col,(0,0,0),.45));x.new_path()
    for a in p:x.line_to(*a)
    x.stroke()
    for a,b in zip(p,p[1:]):
        L=math.dist(a,b)
        if L<.01:continue
        while d<L:
            t=d/L;px,py=a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t;nx,ny=-(b[1]-a[1])/L,(b[0]-a[0])/L
            x.move_to(px-nx*w*.46,py-ny*w*.46);x.line_to(px+nx*w*.46,py+ny*w*.46);x.set_line_width(st*.62);x.set_line_cap(1);x.set_source_rgb(*mix(col,(1,1,1),.04));x.stroke();d+=st
        d-=L


def sweater(sty,yarn,yarn2='#f3ead8',neck='crew',card=False,seed=1,hem=690):
    y1,y2=hexc(yarn),hexc(yarn2);s=c.ImageSurface(c.FORMAT_ARGB32,W,H);x=c.Context(s);cx=W/2
    for sd in(-1,1):
        q=[(cx+sd*146,111),(cx+sd*216,140),(cx+sd*318,600),(cx+sd*226,622)]
        if sd<0:q=[q[1],q[0],q[3],q[2]]
        # shoulder cap
        panel(x,q,19 if sty!='cable' else 13,62,sty,y1,y2,seed+sd,'sleeve')
    # shadow of sleeves on body
    x.push_group()
    panel(x,[(cx-168,84),(cx+168,84),(cx+186,hem),(cx-186,hem)],52,round((hem-84)/7.77),sty,y1,y2,seed,'body')
    # shoulders slope + neck cut
    x.set_operator(c.OPERATOR_CLEAR)
    for sd in(-1,1):
        x.move_to(cx+sd*60,60);x.line_to(cx+sd*60,84);x.line_to(cx+sd*172,122);x.line_to(cx+sd*240,122);x.line_to(cx+sd*240,60);x.close_path();x.fill()
    if neck=='crew':x.save();x.translate(cx,80);x.scale(68,44);x.arc(0,0,1,0,7);x.restore();x.fill()
    if neck=='v':x.move_to(cx-66,70);x.line_to(cx+66,70);x.line_to(cx,262);x.close_path();x.fill()
    x.set_operator(c.OPERATOR_OVER)
    x.pop_group_to_source();x.paint()
    if neck=='crew':
        ribband(x,[(cx-70,76),(cx-56,58),(cx,50),(cx+56,58),(cx+70,76)],18,mix(y1,(0,0,0),.25))
        ribband(x,[(cx-72,74),(cx-58,106),(cx,126),(cx+58,106),(cx+72,74)],22,y1)
    if neck=='turtle':
        for i in range(17):
            u=(i-8)/8;xx=cx+u*70
            x.set_line_cap(1);x.set_line_width(7);x.set_source_rgb(*mix(y1,(0,0,0),.08+.25*abs(u)**3));x.move_to(xx,22+4*u*u);x.line_to(xx*1.0,98-8*u*u);x.stroke()
        x.set_line_width(3);x.set_source_rgba(*mix(y1,(0,0,0),.6),.5);x.move_to(cx-73,92);x.curve_to(cx-40,108,cx+40,108,cx+73,92);x.stroke()
    if neck=='v':
        ribband(x,[(cx-64,78),(cx-40,58),(cx,52),(cx+40,58),(cx+64,78)],16,mix(y1,(0,0,0),.28))
        if card:
            ribband(x,[(cx+68,74),(cx+40,170),(cx+6,266),(cx+2,300),(cx+2,(300+hem)/2),(cx+2,hem)],26,y1)
            ribband(x,[(cx-68,74),(cx-40,170),(cx-10,262),(cx,282)],24,y1)
            for by in range(312,hem-10,62):
                x.arc(cx+3,by+2,9.5,0,7);x.set_source_rgba(0,0,0,.35);x.fill();x.arc(cx+2,by,9,0,7);x.set_source_rgb(.93,.88,.78);x.fill()
                for a,b in((-3,-3),(3,3),(3,-3),(-3,3)):x.arc(cx+2+a,by+b,1.2,0,7);x.set_source_rgb(.3,.25,.2);x.fill()
        else:ribband(x,[(cx-68,74),(cx-34,170),(cx,268),(cx+34,170),(cx+68,74)],22,y1)
    s.flush()
    buf=io.BytesIO();s.write_to_png(buf);buf.seek(0)
    return Image.open(buf).convert('RGBA')


ADJECTIVE = {"stockinette": "Plain", "rib": "Ribbed", "cable": "Cabled", "colorwork": "Colorwork", "lace": "Lace"}
LEVEL = {"stockinette": "Beginner friendly", "rib": "Beginner friendly", "cable": "Medium",
         "colorwork": "Hard", "lace": "Hard"}
SKILL = {"stockinette": "Stockinette", "rib": "Ribbing", "cable": "Cables",
         "colorwork": "Stranded colorwork", "lace": "Lace"}
DRAW = {"stockinette": "plain", "colorwork": "color"}
NECK = {"crew": "crew", "v-neck": "v", "turtleneck": "turtle"}
YARN = ["#e2d3b5", "#c2583f", "#6f8f6a", "#2f4a6d", "#e3a9b4", "#d9a441", "#7d6a9c", "#8b8f96"]
SHAPES = [("cardigan", "v-neck"), ("pullover", "crew"), ("pullover", "v-neck"), ("pullover", "turtleneck")]


def picture(item, yarn, seed):
    hem = 690 if item["length"] == "regular" else 560
    light = sum(hexc(yarn)) > 1.7
    image = sweater(DRAW.get(item["texture"], item["texture"]), yarn, "#8e3b34" if light else "#f1e7d3",
                    NECK[item["neckline"]], item["garment"] == "cardigan", seed, hem)
    return image.resize((W // 2, H // 2), Image.LANCZOS)


def main():
    (OUT / "images").mkdir(parents=True, exist_ok=True)
    rng = random.Random(4)
    styles = [dict(texture=t, garment=g, neckline=n, length=l)
              for t, (g, n), l in product(ADJECTIVE, SHAPES, ("regular", "cropped"))]
    patterns = []
    for i, s in enumerate(styles):
        yarn = "#e2d3b5" if (s["texture"], s["garment"], s["length"]) == ("cable", "cardigan", "regular") \
            else YARN[(i * 5 + i // 8) % len(YARN)]
        picture(s, yarn, i + 1).save(OUT / f"images/p{i:03d}.webp", quality=84)
        neck = {"crew": "crew", "v-neck": "V-neck", "turtleneck": "turtleneck"}[s["neckline"]]
        name = f"{ADJECTIVE[s['texture']]} {neck} {s['garment']}" + (", cropped" if s["length"] == "cropped" else "")
        extra = "Button band" if s["garment"] == "cardigan" else (
            "German short rows" if s["texture"] in ("colorwork", "lace") else "Knit in the round")
        patterns.append({"id": f"p{i:03d}", "image": f"images/p{i:03d}.webp", "title": name, "designer": "", "source": "",
                         "url": "", "level": LEVEL[s["texture"]], "techniques": f"{SKILL[s['texture']]}|{extra}", **s})
    # Query photos: other colours, off centre, on coloured backgrounds.
    queries = []
    first = next(s for s in styles if (s["texture"], s["garment"], s["length"]) == ("cable", "cardigan", "regular"))
    picks = [first] + rng.sample([s for s in styles if s is not first], 23)
    for i, s in enumerate(picks):
        image = picture(s, "#8fb0cf" if i == 0 else rng.choice(YARN), 100 + i)
        if i:
            back = Image.new("RGB", (400, 420), rng.choice(["#f4f4f2", "#a87e58", "#aabaa4", "#3a3c44", "#d8c8d0"]))
            scale = rng.uniform(0.82, 1.0)
            image = image.resize((int(image.width * scale), int(image.height * scale))).rotate(
                rng.uniform(-3, 3), Image.BICUBIC)
            back.paste(image, (rng.randint(0, 400 - image.width), rng.randint(0, 420 - image.height)), image)
            image = back
        image.save(OUT / f"images/q{i:03d}.webp", quality=84)
        queries.append({"id": f"q{i:03d}", "image": f"images/q{i:03d}.webp", "split": "dev" if i < 12 else "test", **s})
    labels = []
    for q in queries:
        for p in patterns:
            if q["texture"] == p["texture"]:
                grade = 3 - sum(q[k] != p[k] for k in ("garment", "neckline", "length"))
                if grade > 0:
                    labels.append({"query_id": q["id"], "pattern_id": p["id"], "grade": grade})
    for name, rows in (("patterns", patterns), ("queries", queries), ("labels", labels)):
        with open(OUT / f"{name}.csv", "w", newline="") as f:
            writer = csv.DictWriter(f, rows[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
