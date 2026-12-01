"""Generate a Windows COFF icon resource for Go's internal PE linker, no external tools."""
import struct,sys
from pathlib import Path
p=Path(sys.argv[1]); output=Path(sys.argv[2]); ico=p.read_bytes()
_,kind,n=struct.unpack_from('<HHH',ico);assert kind==1 and 0<n<100
images=[]; group=bytearray(ico[:6])
for i in range(n):
    w,h,c,res,planes,bpp,size,offset=struct.unpack_from('<BBBBHHII',ico,6+16*i)
    assert size>0 and offset+size<=len(ico)
    images.append(ico[offset:offset+size]);group+=struct.pack('<BBBBHHIH',w,h,c,res,planes,bpp,size,i+1)
buf=bytearray();rel=[]
def reserve(n):
    o=len(buf);buf.extend(b'\0'*n);return o
def put(fmt,o,*v):struct.pack_into(fmt,buf,o,*v)
def directory(entries):
    o=reserve(16+8*len(entries));put('<HH',o+12,0,len(entries));return o
root=directory([3,14]);types=[directory(images),directory([group])]
for j,(typ,files) in enumerate([(3,images),(14,[group])]):
    t=types[j];put('<II',root+16+8*j,typ,t|0x80000000)
    for i,data in enumerate(files):
        lang=directory([1033]);put('<II',t+16+i*8,i+1,lang|0x80000000)
        entry=reserve(16);put('<II',lang+16,1033,entry);rel.append((entry,data))
relocations=bytearray()
for entry,data in rel:
    reserve((-len(buf))%4);pos=reserve(len(data));buf[pos:pos+len(data)]=data;put('<IIII',entry,pos,len(data),0,0)
    relocations+=struct.pack('<IIH',entry,0,3)
raw=60;relptr=raw+len(buf);symptr=relptr+len(relocations)
header=struct.pack('<HHIIIHH',0x8664,1,0,symptr,1,0,0)
section=struct.pack('<8sIIIIIIHHI',b'.rsrc',0,0,len(buf),raw,relptr,0,len(rel),0,0x40000040)
symbol=struct.pack('<8sIhHBB',b'.rsrc',0,1,0,3,0)
output.write_bytes(header+section+buf+relocations+symbol+struct.pack('<I',4))
