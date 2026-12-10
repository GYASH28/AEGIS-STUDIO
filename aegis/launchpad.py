"""Launchpad artwork and charts drawn behind native controls."""
from pathlib import Path
from PySide6.QtCore import Qt,QPointF,QRectF
from PySide6.QtGui import QColor,QPainter,QPainterPath,QPen,QBrush,QLinearGradient,QFont,QPixmap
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
    """Original artwork behind the Launchpad controls."""

    def __init__(self):
        super().__init__()
        self.art = QPixmap(str(Path(__file__).with_name("assets") / "launchpad-ridge.jpg"))
        self.setObjectName("atmosphere")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        ground = QColor("#0b1120")
        painter.fillRect(self.rect(), ground)
        if not self.art.isNull():
            width = self.width() * .91
            height = width * self.art.height() / self.art.width()
            left = -width * .12
            top = -height * .12
            painter.drawPixmap(QRectF(left, top, width, height), self.art, QRectF(self.art.rect()))
            bottom = QLinearGradient(0, height * .26, 0, height + top)
            bottom.setColorAt(0, QColor(11, 17, 32, 0))
            bottom.setColorAt(.55, QColor(11, 17, 32, 125))
            bottom.setColorAt(1, ground)
            painter.fillRect(QRectF(0, height * .26, width, height), bottom)
            edge = QLinearGradient(left + width * .83, 0, left + width, 0)
            edge.setColorAt(0, QColor(11, 17, 32, 0))
            edge.setColorAt(1, ground)
            painter.fillRect(QRectF(left + width * .83, 0, width * .17 + 1, height), edge)
        painter.end()


class EvidenceChart(QWidget):
    def __init__(self,kind):
        super().__init__();self.kind=kind;self.rows=[];self.setMinimumHeight(108)
        self.setAccessibleName("No recorded campaign data")
    def set_rows(self,rows):
        self.rows=rows[-14:];self.setAccessibleName(self.kind+"; "+str(len(self.rows))+" recorded campaigns; "+str(self.rows));self.update()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);w,h=self.width(),self.height()
        left=34;right=max(left+1,w-26);top=12;bottom=max(top+1,h-23)
        p.setFont(font("Segoe UI",10));p.setPen(QColor("#a7b0c6"))
        if self.kind=="observations":
            values=[r["observations"] for r in self.rows];maxval=max(1,max(values,default=1));colors=["#b298ff"]
        else:
            keys=["low","medium","high","critical","other"];values=[sum(r[k] for k in keys) for r in self.rows];maxval=max(1,max(values,default=1));colors=["#648de8","#e6be63","#e68d63","#f47384","#a0a7bc"]
        if not self.rows:
            p.setPen(QColor("#a7afc6"))
            p.drawText(QRectF(0, top, w, bottom - top), Qt.AlignmentFlag.AlignCenter,
                       "No recorded campaigns")
            p.end()
            return
        for value in sorted({round(maxval * i / 4) for i in range(5)}):
            y = bottom - (bottom - top) * value / maxval
            p.setPen(QPen(QColor(111, 124, 163, 43), 1))
            p.drawLine(QPointF(left, y), QPointF(right, y))
            p.setPen(QColor("#a1a9c0"))
            p.drawText(QRectF(0, y - 8, left - 6, 16),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(value))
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
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);s=min(self.width()-18,self.height()-5,205);x=(self.width()-s)/2;y=(self.height()-s)/2
        rect=QRectF(x,y,s,s);ring=rect.adjusted(9,9,-9,-9)
        p.setPen(QPen(QColor("#343d56"),12,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap));p.drawArc(ring,220*16,-260*16)
        g=QLinearGradient(x,y,x+s,y+s);g.setColorAt(0,QColor("#3e8d8b"));g.setColorAt(.5,QColor("#656b9b"));g.setColorAt(1,QColor("#8261ae"))
        p.setPen(QPen(QBrush(g),10,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap));p.drawArc(ring,220*16,-260*16)
        p.setPen(QColor("#f4f0ff"));p.setFont(font("Georgia",37));p.drawText(QRectF(x,y+s*.24,s,s*.44),Qt.AlignmentFlag.AlignCenter,"—")
        p.setPen(QColor("#b8c5d8"));p.setFont(font("Segoe UI",11));p.drawText(QRectF(x,y+s*.64,s,24),Qt.AlignmentFlag.AlignCenter,"Not certified");p.end()
