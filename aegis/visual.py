"""Exact screenshot comparison, with an explicit changed-pixel mask."""
import sys
from PySide6.QtCore import QByteArray,QBuffer,QIODevice
from PySide6.QtGui import QImage

def compare_png(a,b,include_mask=False):
    left=QImage.fromData(a);right=QImage.fromData(b)
    if left.isNull() or right.isNull():raise ValueError("Invalid screenshot image")
    if left.size()!=right.size():raise ValueError("Image dimensions differ; comparison requires identical dimensions")
    count=left.width()*left.height()
    if not 0<count<=8_000_000:raise ValueError("Image exceeds comparison budget")
    left=left.convertToFormat(QImage.Format.Format_RGBA8888)
    right=right.convertToFormat(QImage.Format.Format_RGBA8888)
    av=left.constBits().cast("I");bv=right.constBits().cast("I")
    changed=0
    mask=None
    if include_mask:
        mask=QImage(left.size(),QImage.Format.Format_RGBA8888)
        mv=mask.bits().cast("I")
        bright=int.from_bytes(bytes((255,100,145,255)),sys.byteorder)
        dark=int.from_bytes(bytes((22,24,40,255)),sys.byteorder)
        for i,(x,y) in enumerate(zip(av,bv)):
            different=x!=y
            changed+=different;mv[i]=bright if different else dark
    else:changed=sum(x!=y for x,y in zip(av,bv))
    result={"width":left.width(),"height":left.height(),"pixels":count,"changed":changed,
            "percentage":round(changed/count*100,4)}
    if mask is not None:
        data=QByteArray();buf=QBuffer(data);buf.open(QIODevice.OpenModeFlag.WriteOnly)
        if not mask.save(buf,"PNG"):raise ValueError("Unable to encode difference mask")
        result["mask_png"]=bytes(data)
    return result
