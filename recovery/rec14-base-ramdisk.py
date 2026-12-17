from pathlib import Path
import hashlib, struct, subprocess as sp, sys
root=Path(__file__).resolve().parent
src, dst=map(Path, sys.argv[1:3])
rev='09'
orig=src.read_bytes()

def align(n):return (n+3)&~3

def entries(data):
 pos=0;seen=set()
 while True:
  head=data[pos:pos+110];assert head[:6]==b'070701',pos
  fields=[int(head[i:i+8],16) for i in range(6,110,8)]
  mode,size,names=fields[1],fields[6],fields[11]
  name=data[pos+110:pos+109+names].decode();off=align(pos+110+names)
  assert name not in seen and not name.startswith('/') and '..' not in name.split('/')
  seen.add(name); yield name,fields,data[off:off+size]
  pos=align(off+size)
  if name=='TRAILER!!!':assert not any(data[pos:]);break

ent={n:(f,d) for n,f,d in entries(orig)}
files={n:d for n,(f,d) in ent.items()}
assert files['adb_keys']==b'/product/etc/security/adb_keys'
assert files['default.prop']==b'prop.default' and files['init']==b'/system/bin/init'
boot=files['system/etc/init/hw/init.rc'].replace(b'on boot\n',b'''on boot
    setprop sys.usb.config adb
''',1)
needle=b'    write /config/usb_gadget/g1/UDC ${sys.usb.controller}'
# The USB handoff hook is a no-op in REC14.
assert boot.count(needle)==3
boot=boot.replace(needle,b'    exec u:r:recovery:s0 root root -- /system/bin/sh /system/etc/p580-usb.sh\n'+needle)
# Run the volume/menu binary only when the P580 partition probe succeeded.
assert boot.count(b'service recovery /system/bin/recovery\n')==1
boot=boot.replace(b'service recovery /system/bin/recovery\n',b'service recovery /system/bin/recovery\n    disabled\n')
boot+=b'\non property:p580.recovery.layout=ok\n    start recovery\n'
props=files['prop.default'].replace(b'SM-T580',b'SM-P580').replace(b'gtaxlwifi',b'gtanotexlwifi')
assert props.count(b'ro.debuggable=0')==1 and b'ro.adb.secure=1' in props
props=props.replace(b'ro.debuggable=0',b'ro.debuggable=1').replace(b'ro.recovery.usb.vid=18D1',b'ro.recovery.usb.vid=04E8').replace(b'ro.recovery.usb.adb.pid=D001',b'ro.recovery.usb.adb.pid=6860')
props+=f'\nro.p580.recovery={rev}\n'.encode()
key=b''
assert key==b''
mods={
 'adb_keys':key,
 'prop.default':props,
 'system/etc/init/hw/init.rc':boot,
 'system/etc/recovery.fstab':b'ramdisk / ramdisk defaults defaults\n',
 'system/etc/gtaxl-misc.sh':(root/'rec14-layout.sh').read_bytes(),
 'system/etc/init/gtaxl-recovery.rc':b'''on post-fs
    exec u:r:recovery:s0 root root -- /system/bin/sh /system/etc/gtaxl-misc.sh
''',
 'system/etc/init/init.recovery.mainline.usb.rc':b'''on early-fs
    setprop sys.usb.configfs 1
    setprop sys.usb.controller 13600000.usb
''',
}
# The reference kernel has no enabled write-capable SM5703 charger module.
if rev in {'04','05','06','07','08','09'}:
 # The donor module list includes a charger and a different fuel gauge.
 # Do not allow first-stage init to load either on this hardware.
 for name in ('lib/modules/modules.load','lib/modules/modules.dep','lib/modules/modules.alias','lib/modules/modules.softdep'):
  mods[name]=b''
 mods['system/etc/init/hw/init.rc']=boot.replace(b'start console', b'# No Android console in REC04')
# Load the same read-only monitor as dev72 before the health process starts.
rc=mods['system/etc/init/gtaxl-recovery.rc']
mod=dst.parent/'p580-battery.ko'
assert mod.read_bytes().startswith(b'\x7fELF')
mods['system/etc/init/gtaxl-recovery.rc']=b'on init\n    insmod /p580-battery.ko\n\n'+rc if rev not in {'07','08','09'} else rc

if rev in {'08','09'}:
 init='system/etc/init/hw/init.rc'
 health='system/etc/init/android.hardware.health-service.example_recovery.rc'
 action=b'on property:p580.recovery.layout=ok\n    start recovery\n'
 assert mods[init].count(action)==1 and files[health].count(b'    class hal\n')==1
 mods[init]=mods[init].replace(action,b'''service p580-battery-ready /system/bin/sh /system/etc/p580-battery-ready.sh
    disabled
    oneshot
    user root
    seclabel u:r:recovery:s0

on property:p580.recovery.layout=ok
    start p580-battery-ready

on property:p580.recovery.battery=ready && property:p580.recovery.layout=ok
    start vendor.health-default
    start recovery

on property:p580.recovery.battery=timeout && property:p580.recovery.layout=ok
    start vendor.health-default
    start recovery
''')
 mods[health]=files[health].replace(b'    class hal\n',b'    class hal\n    disabled\n')

def record(name, fields, data):
 f=fields.copy();path=name.encode()+b'\0';f[6]=len(data);f[11]=len(path)
 head=b'070701'+b''.join(f'{v:08x}'.encode() for v in f)+path
 return head+b'\0'*(-len(head)%4)+data+b'\0'*(-len(data)%4)

assert set(mods)<=set(ent)
extra = {
 'p580-early': (0o100755, (dst.parent/'p580-early').read_bytes()),
 'system/etc/p580-usb.sh': (0o100644, (root/'rec14-usb.sh').read_bytes().replace(b'\r\n',b'\n')),
}
if rev in {'08','09'}:
 extra['system/etc/p580-battery-ready.sh']=(0o100644,(root/'rec08-battery-ready.sh').read_bytes().replace(b'\r\n',b'\n'))
out=[]
for name,(fields,data) in ent.items():
 if name=='TRAILER!!!':
  for i,(path,(mode,content)) in enumerate(extra.items(),1):
   out.append(record(path,[0x58072+i,mode,0,0,1,0,0,0,0,0,0,0,0],content))
  out.append(record('p580-battery.ko',[0x58072,0o100400,0,0,1,0,0,0,0,0,0,0,0],mod.read_bytes()))
 if name=='adb_keys':fields=fields.copy();fields[1]=0o100444
 out.append(record(name,fields,mods.get(name,data)))
blob=b''.join(out);check={n:d for n,f,d in entries(blob)}
assert check=={**files,**mods,'p580-battery.ko':mod.read_bytes(),**{path:content for path,(_,content) in extra.items()}}
assert all(word not in check['system/etc/recovery.fstab'] for word in [b'/metadata ext4',b'fileencryption',b'/system ext4'])
dst.write_bytes(blob)
