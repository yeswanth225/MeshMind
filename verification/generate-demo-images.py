"""Generate ten tiny, valid PNG fixtures for the Network Lab demo dataset."""
import struct
import zlib
from pathlib import Path

root=Path(__file__).resolve().parents[1]/'demo-dataset'/'images'
root.mkdir(parents=True,exist_ok=True)

def chunk(kind,data):
    return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)

for number in range(1,11):
    width,height=8+number,6+number
    rgb=((number*23)%256,(number*47)%256,(number*71)%256)
    row=b'\x00'+bytes(rgb)*width
    pixels=row*height
    png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(pixels))+chunk(b'IEND',b'')
    (root/f'image-{number:02d}.png').write_bytes(png)
