# Telegram Desktop：musl／libc++ 兼容补丁

2026-11-30 在 Gentoo-Zh `a2d27719a0950ceab5316d25952f2e46d1e4db32`
的 7.4.7 配方编译时，Linux widget helper 的 seccomp 过滤代码引用
`__X32_SYSCALL_BIT`，但 musl 的 `<sys/syscall.h>` 不间接包含定义它的 Linux
UAPI `<asm/unistd.h>`。

补丁只在 `__x86_64__` 分支直接包含该头文件，保留 x32 拒绝规则和其余沙箱逻辑，
不关闭 seccomp、Landlock 或 Portage 沙箱。常量定义以本机已安装 Linux UAPI
头文件及 Linux `arch/x86/include/uapi/asm/unistd.h` 为依据，不自行替换数值。

唯一源码补丁位于
[`portage/patches/net-im/telegram-desktop/`](../../portage/patches/net-im/telegram-desktop/)；
本组不重复保存副本、不修改配方或另建 overlay。常规 `deploy-portage.py musl config`
会部署它，新机 chroot 与现机采用相同入口。升级前在新版源码上使用现有
`scripts/apply-patch-if-needed.py` 严格检查；不兼容时停止。

2026-12-11 在同一版本的 Telegram 7.4.7 主体中，第三方 `tgcalls` 调用
`std::back_inserter` 却未包含 `<iterator>`；`lib_base` 使用 `std::abort()`
却未包含 `<cstdlib>`。Clang 23／libc++ 不再从当前传递包含的头文件提供这些
声明，因此增加两份单行头文件补丁。三份补丁均按顺序检查；它们不关闭警告、
不改变 C++ 标准，也不修改 Telegram 的运行时功能。

未修改源码的单个翻译单元已重现错误；修复后在原生 musl／Clang 22 中以
`-Werror=macro-redefined -fsyntax-only` 编译通过，严格应用、重复识别及撤回检查通过。
完整 Portage 构建／安装结果以 [PC 根 README](../../README.md) 的当轮验收记录为准，
不能把该最小编译检查当作整个应用或真实 widget 沙箱的运行验收。
上游直接包含所需定义或采用等价实现后，先撤回补丁并验证 helper 构建／沙箱，
再删除本组和用户补丁。包级目录不锁定发布版本；正反检查识别已包含的相同补丁，
不能因新版源码不同就强制套用。
