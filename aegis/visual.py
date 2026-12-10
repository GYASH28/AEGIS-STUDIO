"""Exact same-size screenshot comparison. Pixel changes are not design defects."""
from PySide6.QtGui import QImage

def compare_png(a,b):
    left=QImage.fromData(a);right=QImage.fromData(b)
    if left.isNull() or right.isNull():raise ValueError("Invalid screenshot image")
    if left.size()!=right.size():raise ValueError("Image dimensions differ; comparison requires identical dimensions")
    count=left.width()*left.height()
    if not 0<count<=8_000_000:raise ValueError("Image exceeds comparison budget")
    left=left.convertToFormat(QImage.Format.Format_RGBA8888)
    right=right.convertToFormat(QImage.Format.Format_RGBA8888)
    av=left.constBits().cast("I");bv=right.constBits().cast("I")
    changed=sum(x!=y for x,y in zip(av,bv))
    return {"width":left.width(),"height":left.height(),"pixels":count,"changed":changed,
            "percentage":round(changed/count*100,4)}
