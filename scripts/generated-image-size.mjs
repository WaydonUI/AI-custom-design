/** Decode dimensions from supported image containers without resizing the image. */
export function generatedImageSize(buf,ext) {
  if(ext==='png' && buf.length>=24)return {width:buf.readUInt32BE(16),height:buf.readUInt32BE(20)};
  if(ext==='jpg'){
    let i=2;
    while(i+4<buf.length){
      if(buf[i]!==0xff)return null;
      while(buf[i+1]===0xff)i++;
      const marker=buf[i+1];if(marker===0xd9||marker===0xda)return null;
      if(marker===0x01||(marker>=0xd0&&marker<=0xd7)){i+=2;continue;}
      const len=buf.readUInt16BE(i+2);if(len<2||i+2+len>buf.length)return null;
      if(marker>=0xc0&&marker<=0xcf&&![0xc4,0xc8,0xcc].includes(marker)&&len>=7)return{width:buf.readUInt16BE(i+7),height:buf.readUInt16BE(i+5)};
      i+=2+len;
    }
  }
  if(ext==='webp'){
    let i=12;
    while(i+8<=buf.length){const kind=buf.toString('ascii',i,i+4),len=buf.readUInt32LE(i+4),p=i+8;if(p+len>buf.length)return null;
      if(kind==='VP8X'&&len>=10)return{width:1+buf.readUIntLE(p+4,3),height:1+buf.readUIntLE(p+7,3)};
      if(kind==='VP8 '&&len>=10)return{width:buf.readUInt16LE(p+6)&0x3fff,height:buf.readUInt16LE(p+8)&0x3fff};
      if(kind==='VP8L'&&len>=5&&buf[p]===0x2f){const bits=buf.readUInt32LE(p+1);return{width:1+(bits&0x3fff),height:1+((bits>>>14)&0x3fff)};}
      i=p+len+(len&1);
    }
  }
  return null;
}
