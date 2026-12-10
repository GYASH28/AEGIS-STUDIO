"""Native, reference-led launchpad. Artwork is procedural; charts use ledger data."""
import math
import random
from PySide6.QtCore import Qt,QPointF,QRectF
from PySide6.QtGui import QColor,QPainter,QPainterPath,QPen,QBrush,QLinearGradient,QRadialGradient,QFont,QPixmap
from PySide6.QtWidgets import QWidget

def font(family,size,weight=QFont.Weight.Normal):
    f=QFont(family);f.setPixelSize(size);f.setWeight(weight);return f

class BrandMark(QWidget):
    def __init__(self):
        super().__init__();self.setFixedSize(39,39);self.setAccessibleName("AEGIS")
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.setPen(Qt.PenStyle.NoPen)
        g=QLinearGradient(7,34,29,3);g.setColorAt(0,QColor("#6351da"));g.setColorAt(.65,QColor("#ab88fb"));g.setColorAt(1,QColor("#ece3ff"))
        path=QPainterPath(QPointF(3,34));path.lineTo(17,5);path.quadTo(20,0,23,5);path.lineTo(37,34);path.lineTo(28,34);path.lineTo(19.8,16);path.lineTo(12,34);path.closeSubpath()
        p.fillPath(path,g)
        t=QPainterPath(QPointF(15,26));t.lineTo(24,26);t.lineTo(28,34);t.lineTo(11,34);t.closeSubpath();p.fillPath(t,QColor("#7770dc"))
        p.end()

class Atmosphere(QWidget):
    """A painted landscape behind native content, never a screenshot of the UI."""
    def __init__(self):
        super().__init__();self.cache=QPixmap()
        self.setObjectName("atmosphere");self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,False)
    def paintEvent(self,event):
        w,h=self.width(),self.height()
        if w<=0 or h<=0:return
        if self.cache.size()!=self.size():
            self.cache=QPixmap(self.size());self.cache.fill(QColor("#0b1120"))
            p=QPainter(self.cache);p.setRenderHint(QPainter.RenderHint.Antialiasing)
            sky=QLinearGradient(0,0,w,h*.8);sky.setColorAt(0,QColor("#10192b"));sky.setColorAt(.5,QColor("#121b30"));sky.setColorAt(1,QColor("#090d18"));p.fillRect(self.rect(),sky)
            def glow(x,y,r,c,alpha):
                g=QRadialGradient(QPointF(x,y),max(1,r));v=QColor(c);v.setAlpha(alpha);g.setColorAt(0,v);v.setAlpha(0);g.setColorAt(1,v);p.fillRect(self.rect(),g)
            glow(w*.57,24,w*.34,"#c4657b",102);glow(w*.20,h*.38,w*.4,"#4734a2",44);glow(w*.92,h*.92,w*.40,"#6634c9",62)
            # The lit crescent is behind the ridge, rather than a foreground decoration.
            p.setPen(Qt.PenStyle.NoPen)
            sun=QLinearGradient(0,-70,0,180);sun.setColorAt(0,QColor("#f0b4a6"));sun.setColorAt(1,QColor("#a84c72"))
            p.setBrush(sun);p.drawEllipse(QRectF(w*.42,-178,w*.23,300));p.setBrush(QColor("#1f2036"));p.drawEllipse(QRectF(w*.395,-194,w*.23,300))
            rng=random.Random(81);top= min(330,h*.47)
            peaks=[(.25,.83),(.31,.70),(.37,.74),(.43,.49),(.47,.56),(.53,.28),(.57,.36),(.60,.11),(.64,.27),(.68,.23),(.72,.48),(.78,.32),(.84,.65),(.92,.58),(1,.78)]
            points=[]
            for (x,y),(xx,yy) in zip(peaks,peaks[1:]):
                for j in range(11):
                    t=j/11;points.append((w*(x+(xx-x)*t),top*(y+(yy-y)*t)+rng.uniform(-4,4)*math.sin(math.pi*t)))
            points.append((w,top*.78))
            ridge=QPainterPath(QPointF(*points[0]))
            for x,y in points[1:]:ridge.lineTo(x,y)
            ridge.lineTo(w,top*1.19);ridge.lineTo(w*.25,top*1.19);ridge.closeSubpath()
            rock=QLinearGradient(0,0,0,top*1.2);rock.setColorAt(0,QColor("#15172e"));rock.setColorAt(.56,QColor("#0b1830"));rock.setColorAt(1,QColor("#15243a"));p.fillPath(ridge,rock)
            p.save();p.setClipPath(ridge)
            # Many narrow, irregular facets make the relief read as rock instead of flat triangles.
            for i,(x,y) in enumerate(points[::2]):
                length=rng.uniform(35,130);dx=rng.uniform(-75,36)
                a=QPainterPath(QPointF(x,y));a.lineTo(x+dx-12,y+length*.55);a.lineTo(x+dx*1.8,y+length);a.lineTo(x+8,y+length*.40);a.closeSubpath()
                c=QColor(rng.choice(["#252743","#35334e","#524058","#76506b","#b66d80","#d88890"]));c.setAlpha(rng.randint(30,155));p.fillPath(a,c)
                p.setPen(QPen(QColor(209,139,154,rng.randint(35,105)),.8));p.drawLine(QPointF(x,y),QPointF(x+dx*.5,y+length*.55))
            p.restore()
            for i in range(15):
                glow(w*(.32+i*.045),top*(.80+rng.uniform(-.08,.25)),w*.09,"#4f4277",rng.randint(24,48))
            veil=QLinearGradient(0,0,w*.69,0);veil.setColorAt(0,QColor(12,19,34,255));veil.setColorAt(.37,QColor(12,19,34,239));veil.setColorAt(.78,QColor(12,19,34,20));veil.setColorAt(1,QColor(12,19,34,0));p.fillRect(QRectF(0,0,w,top*1.2),veil)
            fade=QLinearGradient(0,top*.55,0,top*1.22);fade.setColorAt(0,QColor(11,17,32,0));fade.setColorAt(1,QColor(11,17,32,255));p.fillRect(QRectF(0,top*.55,w,top*.8),fade)
            p.end()
        p=QPainter(self);p.drawPixmap(0,0,self.cache);p.end()

class EvidenceChart(QWidget):
    def __init__(self,kind):
        super().__init__();self.kind=kind;self.rows=[];self.setMinimumHeight(100)
        self.setAccessibleName("No recorded campaign data")
    def set_rows(self,rows):
        self.rows=rows[-14:];self.setAccessibleName(self.kind+"; "+str(len(self.rows))+" recorded campaigns; "+str(self.rows));self.update()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);w,h=self.width(),self.height()
        left=35;right=max(left+1,w-10);top=12;bottom=max(top+1,h-23)
        p.setFont(font("Segoe UI",10));p.setPen(QColor("#a7b0c6"))
        if self.kind=="observations":
            values=[r["observations"] for r in self.rows];maxval=max(1,max(values,default=1));colors=["#b298ff"]
        else:
            keys=["low","medium","high","critical","other"];values=[sum(r[k] for k in keys) for r in self.rows];maxval=max(1,max(values,default=1));colors=["#648de8","#e6be63","#e68d63","#f47384","#a0a7bc"]
        for i in range(5):
            y=bottom-(bottom-top)*i/4;p.setPen(QPen(QColor(111,124,163,43),1));p.drawLine(QPointF(left,y),QPointF(right,y));p.setPen(QColor("#a1a9c0"));p.drawText(QRectF(0,y-8,left-6,16),Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter,str(round(maxval*i/4,1)).removesuffix(".0"))
        if not self.rows:
            p.setPen(QColor("#a7afc6"));p.drawText(QRectF(left,top,right-left,bottom-top),Qt.AlignmentFlag.AlignCenter,"No recorded campaigns");p.end();return
        n=len(values);xs=[left+(right-left)*(i/max(1,n-1)) for i in range(n)]
        if n==1:xs=[(left+right)/2]
        def y(v):return bottom-(bottom-top)*v/maxval
        if self.kind=="observations":
            points=[QPointF(x,y(v)) for x,v in zip(xs,values)];line=QPainterPath(points[0])
            for pt in points[1:]:line.lineTo(pt)
            area=QPainterPath(line);area.lineTo(xs[-1],bottom);area.lineTo(xs[0],bottom);area.closeSubpath()
            fill=QLinearGradient(0,top,0,bottom);fill.setColorAt(0,QColor(151,117,255,125));fill.setColorAt(1,QColor(151,117,255,5));p.fillPath(area,fill);p.setPen(QPen(QColor("#bca7ff"),1.8));p.drawPath(line)
            p.setBrush(QColor("#e0d5ff"));p.setPen(Qt.PenStyle.NoPen)
            for pt in points:p.drawEllipse(pt,3,3)
        else:
            old=[0]*n
            for k,c in zip(keys,colors):
                cur=[a+r[k] for a,r in zip(old,self.rows)];path=QPainterPath(QPointF(xs[0],y(cur[0])))
                for x,v in zip(xs[1:],cur[1:]):path.lineTo(x,y(v))
                for x,v in reversed(list(zip(xs,old))):path.lineTo(x,y(v))
                path.closeSubpath();col=QColor(c);col.setAlpha(125);p.fillPath(path,col);p.setPen(QPen(QColor(c),1.3))
                for i in range(1,n):p.drawLine(QPointF(xs[i-1],y(cur[i-1])),QPointF(xs[i],y(cur[i])))
                if n==1 and cur[0]>old[0]:p.fillRect(QRectF(xs[0]-8,y(cur[0]),16,y(old[0])-y(cur[0])),col)
                old=cur
        p.setPen(QColor("#a7afc6"))
        for i in sorted(set([0,n//2,n-1])):
            p.drawText(QRectF(xs[i]-27,bottom+6,54,15),Qt.AlignmentFlag.AlignCenter,self.rows[i]["label"])
        p.end()

class ReadinessRing(QWidget):
    def __init__(self):
        super().__init__();self.setMinimumSize(130,142);self.setAccessibleName("Release readiness not certified; no aggregate readiness score")
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);s=min(self.width()-18,self.height()-15,205);x=(self.width()-s)/2;y=6
        rect=QRectF(x,y,s,s);ring=rect.adjusted(9,9,-9,-9)
        p.setPen(QPen(QColor("#343d56"),12,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap));p.drawArc(ring,218*16,-256*16)
        g=QLinearGradient(x,y,x+s,y+s);g.setColorAt(0,QColor("#3e8d8b"));g.setColorAt(.5,QColor("#656b9b"));g.setColorAt(1,QColor("#8261ae"))
        p.setPen(QPen(QBrush(g),10,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap));p.drawArc(ring,218*16,-256*16)
        p.setPen(QColor("#f4f0ff"));p.setFont(font("Georgia",37));p.drawText(QRectF(x,y+s*.24,s,s*.44),Qt.AlignmentFlag.AlignCenter,"—")
        p.setPen(QColor("#b8c5d8"));p.setFont(font("Segoe UI",11));p.drawText(QRectF(x,y+s*.64,s,24),Qt.AlignmentFlag.AlignCenter,"Not certified");p.end()
