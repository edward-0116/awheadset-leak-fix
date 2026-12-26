"""Patch your own copy of AWHeadsetService.exe (version 2.2.104.63654) to stop its leaks.

Usage:  python patch_awheadset.py
Reads C:\\Windows\\System32\\AWHeadsetService.exe and writes two files next to this script:
AWHeadsetService.original.exe (your backup) and AWHeadsetService.patched.exe.
It does not modify anything in System32. Requires: pip install pefile
"""
import hashlib, os, struct, sys
import pefile

ORIGINAL_SHA256 = '1bd4bfe4baca562955e62b39f656d13e16f4c53859e3061b1eefb51ff3004c6a'
folder = os.path.dirname(os.path.abspath(__file__))
backup = os.path.join(folder, 'AWHeadsetService.original.exe')
source = backup if os.path.exists(backup) else r'C:\Windows\System32\AWHeadsetService.exe'
orig=open(source,'rb').read()
if hashlib.sha256(orig).hexdigest() != ORIGINAL_SHA256:
    sys.exit('This is not the exact build this patch was written for. Nothing was changed.')
pe=pefile.PE(data=orig)
sec=pe.OPTIONAL_HEADER.DATA_DIRECTORY[4]
assert sec.VirtualAddress+sec.Size==len(orig)
last=pe.sections[-1]
salign,falign=pe.OPTIONAL_HEADER.SectionAlignment,pe.OPTIONAL_HEADER.FileAlignment
up=lambda v,a:(v+a-1)//a*a
new_va=up(last.VirtualAddress+last.Misc_VirtualSize,salign)
data=bytearray(orig[:sec.VirtualAddress])           # drop the (now invalid) signature
new_raw=up(len(data),falign); data+=b'\0'*(new_raw-len(data))
base_iat={i.name.decode():i.address-pe.OPTIONAL_HEADER.ImageBase for e in pe.DIRECTORY_ENTRY_IMPORT for i in e.imports if i.name}
code=bytearray()
def here(): return new_va+len(code)
def emit(h): code.extend(bytes.fromhex(h))
def rel(op,target): emit(op); code.extend(struct.pack('<i',target-(here()+4)))
DLL=new_va+0x200; FN=new_va+0x240; CRYPT=new_va+0x280; N1=new_va+0x2c0; N2=new_va+0x2e0; N3=new_va+0x300
# stub 1: call the original value reader, then close the key it was given
s1=here()
emit('4883ec38'); emit('48894c2420')                  # sub rsp,38 ; save hKey
rel('e8',0x8e4d0)                                     # call GetDwValue
emit('89442428'); emit('488b4c2420')                  # save result ; rcx=hKey
rel('ff15',base_iat['RegCloseKey'])
emit('8b442428'); emit('4883c438'); emit('c3')
# stub 2: destroy the device list in rsi, then redo the displaced load
s2=here()
emit('4883ec28')
emit('4885f6'); emit('7400'); j1=len(code)            # test rsi,rsi ; je done
emit('4883feff'); emit('7400'); j2=len(code)          # cmp rsi,-1 ; je done
rel('488d0d',DLL); rel('ff15',base_iat['GetModuleHandleW'])
emit('4889c1'); rel('488d15',FN); rel('ff15',base_iat['GetProcAddress'])
emit('4885c0'); emit('7400'); j3=len(code)
emit('4889f1'); emit('ffd0')                          # rcx=rsi ; call rax
for j in (j1,j2,j3): code[j-1]=len(code)-j
emit('4883c428'); emit('488b442470'); emit('c3')      # mov rax,[rsp+68] (+8 for return address)
def call_crypt(name_rva, args):
    """resolve crypt32!name, then run the argument-loading instructions and call it"""
    rel('488d0d',CRYPT); rel('ff15',base_iat['GetModuleHandleW'])
    emit('4889c1'); rel('488d15',name_rva); rel('ff15',base_iat['GetProcAddress'])
    emit('4885c0'); emit('7400'); j=len(code)
    for x in args: emit(x)
    emit('ffd0'); code[j-1]=len(code)-j
# stub 3: keep the found certificate, release store, message and signer buffer
s3=here()
emit('4883ec28'); emit('4989c5')                      # sub rsp,28 ; mov r13,rax
call_crypt(N1,['488b4d80','31d2'])                    # CertCloseStore([rbp-80],0)
call_crypt(N2,['488b8c24a8000000'])                   # CryptMsgClose([old rsp+78])
emit('4889d9'); rel('ff15',base_iat['LocalFree'])     # LocalFree(rbx)
emit('4883c428'); emit('4c89e8'); emit('4d85ed'); emit('c3')   # mov rax,r13 ; test r13,r13
# stub 4: release the certificate, then redo the displaced instructions
s4=here()
emit('4883ec28')
call_crypt(N3,['4c89e9'])                             # CertFreeCertificateContext(r13)
emit('4883c428'); emit('488b4540'); emit('4883f808'); emit('c3')
assert len(code)<=0x200
code+=b'\xcc'*(0x200-len(code))
def text(at,b_):
    assert len(code)<=at-new_va
    code.extend(b'\0'*(at-new_va-len(code))); code.extend(b_+b'\0\0')
text(DLL,'setupapi.dll'.encode('utf-16le'))
text(FN,b'SetupDiDestroyDeviceInfoList')
text(CRYPT,'crypt32.dll'.encode('utf-16le'))
text(N1,b'CertCloseStore'); text(N2,b'CryptMsgClose'); text(N3,b'CertFreeCertificateContext')
vsize=len(code); rawsize=up(vsize,falign)
data+=code.ljust(rawsize,b'\0')
# redirect the three sites
def redirect(rva,expect,target):
    off=pe.get_offset_from_rva(rva)
    assert bytes(data[off:off+5])==bytes.fromhex(expect),(hex(rva),data[off:off+5].hex())
    data[off:off+5]=b'\xe8'+struct.pack('<i',target-(rva+5))
g=pe.get_offset_from_rva(0x47d1c)
assert data[g]==0xe8 and 0x47d21+struct.unpack_from('<i',data,g+1)[0]==0x8e4d0
redirect(0x47d1c,bytes(data[g:g+5]).hex(),s1)
redirect(0x24528,'488b442468',s2)
redirect(0x2459a,'488b442468',s2)
def redirect_pad(rva,expect,target):
    n=len(expect)//2; off=pe.get_offset_from_rva(rva)
    assert bytes(data[off:off+n])==bytes.fromhex(expect),(hex(rva),data[off:off+n].hex())
    data[off:off+n]=b'\xe8'+struct.pack('<i',target-(rva+5))+b'\x90'*(n-5)
redirect_pad(0x39f43,'4c8be84885c0',s3)      # mov r13,rax ; test rax,rax
redirect_pad(0x3a123,'488b45404883f808',s4)
# watchdog: do not require the 32-bit helper task, which exits normally, to stay running
o=pe.get_offset_from_rva(0x23f94)
assert data[o]==0xe8 and 0x23f99+struct.unpack_from('<i',data,o+1)[0]==0x3cad0
data[o:o+5]=bytes.fromhex('31c0909090')            # xor eax,eax (= task OK) ; nop nop nop
# add the section header
hdr=pe.sections[-1].get_file_offset()+40
assert hdr+40<=pe.OPTIONAL_HEADER.SizeOfHeaders and not any(orig[hdr:hdr+40]), 'no room for a section header'
data[hdr:hdr+40]=struct.pack('<8sIIIIIIHHI',b'.awfix',vsize,new_va,rawsize,new_raw,0,0,0,0,0x60000020)
out=pefile.PE(data=bytes(data))
struct.pack_into('<H',data,out.FILE_HEADER.get_field_absolute_offset('NumberOfSections'),len(pe.sections)+1)
struct.pack_into('<I',data,out.OPTIONAL_HEADER.get_field_absolute_offset('SizeOfImage'),up(new_va+vsize,salign))
for f in ('VirtualAddress','Size'):
    struct.pack_into('<I',data,out.OPTIONAL_HEADER.DATA_DIRECTORY[4].get_field_absolute_offset(f),0)
out=pefile.PE(data=bytes(data))
struct.pack_into('<I',data,out.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum'),out.generate_checksum())
if not os.path.exists(backup):
    open(backup,'wb').write(orig)
open(os.path.join(folder,'AWHeadsetService.patched.exe'),'wb').write(data)
print('Backup and patched copy written to', folder)
print('Patched SHA-256:', hashlib.sha256(data).hexdigest())
print('Next, in an administrator PowerShell:  .\\swap.ps1 patched')
