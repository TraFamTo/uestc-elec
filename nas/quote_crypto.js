'use strict';
// Input and output only on a private pipe. No credentials in argv or environment.
const crypto=require('node:crypto'), fs=require('node:fs');
try {
  const raw=fs.readFileSync(0);
  const key=raw.subarray(0,32),data=raw.subarray(32);
  const aad=Buffer.from('elec-quote-v1');
  if(process.argv[2]==='seal'){
    const iv=crypto.randomBytes(12);
    const cipher=crypto.createCipheriv('aes-256-gcm',key,iv);
    cipher.setAAD(aad);
    const ciphertext=Buffer.concat([cipher.update(data),cipher.final()]);
    process.stdout.write(Buffer.concat([iv,cipher.getAuthTag(),ciphertext]));
  }else if(process.argv[2]==='open'){
    const cipher=crypto.createDecipheriv('aes-256-gcm',key,data.subarray(0,12));
    cipher.setAAD(aad);
    cipher.setAuthTag(data.subarray(12,28));
    process.stdout.write(Buffer.concat([cipher.update(data.subarray(28)),cipher.final()]));
  }else process.exitCode=1;
} catch {process.exitCode=1}
