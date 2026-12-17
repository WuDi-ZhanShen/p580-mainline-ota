// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/fs.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>
int main(void) {
    mkdir("/dev",0755);mkdir("/proc",0755);mkdir("/sys",0755);
    if(mount("devtmpfs","/dev","devtmpfs",MS_NOSUID,NULL) && errno!=EBUSY)return 1;
    for(int retry=0;access("/dev/mmcblk0p22",F_OK) && retry<50;retry++)usleep(100000);
    for(int i=1;i<=22;i++) {
        char path[64];snprintf(path,sizeof(path),"/dev/mmcblk0p%d",i);
        int fd=open(path,O_RDONLY|O_CLOEXEC),ro=1;
        int locked=0;
        if(fd<0 || ioctl(fd,BLKROSET,&ro) || ioctl(fd,BLKROGET,&locked) || locked!=1)return 2;
        close(fd);
    }
    int fd=open("/p580-battery.ko",O_RDONLY|O_CLOEXEC);
    if(fd<0)return 3;
    int loaded=syscall(SYS_finit_module,fd,"",0);close(fd);
    (void)loaded; /* Health has a timeout, so a failed sample must not block the menu. */
    int ready=open("/p580-blocks-ready",O_WRONLY|O_CLOEXEC|O_CREAT,0600);
    if(ready>=0)close(ready);
    if(umount2("/dev",MNT_DETACH))return 5;
    execl("/init","/init",NULL);
    return 6;
}
