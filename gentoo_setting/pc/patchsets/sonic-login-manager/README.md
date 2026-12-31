# Sonic Login Manager：直接包含 POSIX 类型定义

`SelfProvisioner.h` 声明使用 `uid_t`、`gid_t` 和 `mode_t` 的接口，却未直接包含
定义这些 POSIX 类型的头文件。musl/Clang 编译 `DaemonApp.cpp` 时因此失败。

`source/0001-include-posix-id-types.patch` 只给该头文件补上 `<sys/types.h>`，
不改变用户创建、权限设置、PAM 或登录逻辑。原验收基线为
[6.8.0.3 源码](https://github.com/Sonic-DE/sonic-login-manager/blob/6.8.0.3/src/daemon/SelfProvisioner.h)，
当时已通过应用／撤回检查和正常 musl/Clang 编译安装。

2026-11-21 升级到 6.8.2 时同一错误再次出现：旧补丁仅安装在精确版本目录，
没有应用到新版。新版归档 Manifest 的 BLAKE2B／SHA512／大小校验及源码精确
应用预检通过，因此将同一补丁移到包目录，不新增 overlay 或修改配方：

```text
/etc/portage/patches/sonicde-base/sonic-login-manager/0001-include-posix-id-types.patch
```

同时撤下旧精确版本目录里的副本，避免旧版本重建时重复应用。6.8.2 已通过正常
Portage 沙箱编译安装，VDB 文件清单非空；不代表已重新登录验收。以后升级先复核新源码；上游已直接包含
所需定义时移除该用户补丁，不兼容时停止，不强制覆盖或模糊应用。

## X11／elogind 会话恢复 setuid 能力修正

6.8.2 的 `UserSession` 为 rootless Xorg 临时启用 `SECBIT_NO_SETUID_FIXUP`。
`HelperStartX11User` 在启动桌面前已经清除 ambient 能力和部分 bounding 能力，
但没有恢复临时 securebits。普通桌面程序的继承值因此为 4，导致 setuid 程序
使用真实 UID 的 `faccessat2` 写权限检查仍可能保留能力。sudo-rs 0.2.16 的
`sudoedit` 会保守地拒绝 root 所有的只读路径。

`source/0002-restore-session-setuid-fixups.patch` 仅在现有 X11／elogind
桌面子进程的能力释放回调中，于 `CAP_SETPCAP` 尚可用时清除该临时位，保留
其他 securebits、Xorg 进程及既有能力清理。失败时中止该会话子进程，避免继续
启用异常的身份语义。

2026-12-22 在 Manifest 校验后的 6.8.2 源码完成应用／撤回检查、正常沙箱
重建和 207/207 文件检查。独立短命进程验证旧 securebits 的 `faccessat2`
返回可写，清除该位后正确拒绝；正常 securebits 的普通账户终端成功完成
`sudoedit`。随后实际启动 XanMod 7.3.10 并登录 SonicDE，普通桌面会话
securebits 为 0，标准 sudo-rs 的 `sudoedit` 对 root 所有的测试文件执行成功，
非授权 RunAs 用户仍被拒绝，elogind 和 `soniclogin` 服务正常。
上游在相同会话边界恢复该位后移除补丁；升级前检查，不强行应用。

2026-12-31 复查 6.8.4 后，上游已保留完整 bounding set 并继续清除 ambient 能力，
但桌面子进程仍继承 `SECBIT_NO_SETUID_FIXUP`。已按新版上下文适配原 0002，
在 ambient 能力清理前恢复临时 securebits。两份补丁均通过 6.8.4 发布归档
Manifest SHA512 与严格应用检查，并使用正常 Portage 沙箱完成整包构建安装；
VDB 文件检查为 207/207。当前会话未重启，真实新登录验收仍待完成。
