# FlClash：musl 宿主上的私有 glibc 前端

当前基线为 Gentoo-Zh `net-proxy/flclash-bin-0.9.7`。补丁只修改已有仓库，不新增
overlay；原生 glibc 配方保留。旧的 0.9.3 `0000` 保留配方、`0001` 运行时和
`0002` 辅助命令补丁已从当前树删除，由单一
`repository/0001-private-runtime-0.9.7.patch` 管理；历史实现可从 Git 读取。

`package.mask/desktop` 使用 `>net-proxy/flclash-bin-0.9.7::gentoo-zh` 作为重新
验收门槛，不阻止经过本次适配的 0.9.7。未来上游版本仍需核对 ELF 重定位、Core
摘要及 OpenRC／TUN 路径，不能仅放宽 mask 后直接纳入普通 world 更新。

## 组成与边界

- `glibc-compat` 只适用于 amd64 musl。它将 FlClash 前端和插件的解释器及
  `DT_RPATH` 指向系统级 Freedesktop Platform 26.08 与匹配的 GL 扩展，不复制
  Flatpak 共享运行库，也不把 glibc 暴露给原生 musl 程序。
- 五个小型托盘库来自 Debian 的 Ayatana／dbusmenu 包，由 Portage 安装到
  `/opt/FlClash/compat/tray` 并保留各自 copyright；不安装 Debian 包管理器。
- JVM 使用 `dev-java/dragonwell-bin:21[glibc-runtime]` 的私有 glibc Standard 21。
  入口核对宿主 Standard 21 的 `JAVA_VERSION` 与 `IMPLEMENTOR_VERSION`，不注册
  第二个系统 VM，也不拉入 glibc 版 GCC。
- 重定位器只改动态 ELF 的装载元数据；`libapp.so`、Core 和可选的
  `libconcord_tsnet.so` 保留原始字节。动态 Core 重定位前核对上游
  `coreSha256`，安装后记录并检查不可变文件摘要。
- `/usr/bin/FlClash` 是程序私有启动器。启动前核对 FDO/GL、私有 Standard 21、
  不可变摘要，并清理会污染私有运行时的库与 GIO 环境；`FlClash --check-runtime`
  用私有 loader 检查所有受管 ELF 的依赖解析。
- `xdg-open`、`gio`、`gsettings`、`pkexec`、`kwriteconfig`、`dbus-send`、`which`
  等经 PATH 调用的辅助命令由小型 `.dispatch` 包装恢复调用者原生环境。任意绝对
  路径启动器不在这一保证内。
- 私有 Mesa 默认自动选择渲染器，保留 `LIBGL_ALWAYS_SOFTWARE=1 FlClash` 作为软件
  渲染回退；不修改宿主 GL。2026-12-31 同一私有 EGL 环境实测 llvmpipe 与 Intel
  硬件上下文均成功，两个隔离 GUI 启动均存活且没有渲染初始化错误。九秒采样中
  硬件模式 CPU 时间约为软件模式的 14%，RSS 约为 264 MiB（软件约 509 MiB）。
  保留 AOT、Core、私有 ABI 和原有辅助命令。上游在没有
  `/run/systemd/system` 时从应用内直接启动 Core，不要求建立 systemd unit；
  OpenRC、Polkit、桌面系统代理和真实 TUN 授权仍需在真实会话中验收。

## 安装顺序

先按 PC README 准备 musl/LLVM profile 与 Gentoo-Zh，再在目标根或 chroot 内执行：

```sh
python3 gentoo_setting/pc/scripts/restore-repository-patches.py
python3 gentoo_setting/pc/scripts/restore-repository-patches.py --apply

# 运行库是私有 ELF 的 ABI 基线；保留 Flathub 签名。
bash gentoo_setting/pc/scripts/install-flatpak-apps.sh --system --flclash-runtime

# package.use、关键词、mask 与 @musl-private-apps 由仓库配置管理。
emerge --pretend --verbose @musl-private-apps
emerge --verbose @musl-private-apps
FlClash --check-runtime
```

真实桌面中以普通用户启动 `FlClash`。不要从 chroot 启动 GUI 或预置真实订阅。
卸载 FlClash 时不要盲删 FDO 26.08 等共享运行时；RSCode、WPS 或其他 Flatpak
应用可能仍依赖相应组件。也不要把宿主默认 Java 改成私有 glibc VM。

## 验证状态与限制

旧 0.9.3 配方曾完成正常沙箱安装、受保护 AOT/Core、私有 JNI／托盘、GUI 代理
启停、YAML 导入和隔离 TUN 路由验证。0.9.7 新补丁已在临时源码副本上完成 ELF
重定位、依赖解析、`libconcord_tsnet.so` 字节保持和独立 Core Unix socket 冒烟检查；
2026-12-31 又通过正常 Portage 沙箱真实安装，`qcheck` 的 385/385 个文件通过，
`FlClash --check-runtime` 使用私有 glibc 检查 15 个 ELF 依赖并确认私有 Dragonwell
Standard 21 未改变宿主 VM。安装时旧 0.9.3 进程仍在运行，GUI 设置导入、当前订阅、
新 Core、桌面代理及真实 TUN 必须在用户正常退出并重开 FlClash 后验收。

## 移除条件

上游或 Gentoo-Zh 提供可维护的 musl 界面及权限路线后，先完成真实桌面、设置导入
与 TUN 回归，再移除本组配方、私有辅助命令和不再使用的 `glibc-runtime` 开关。
共享 Flatpak 运行时应按实际引用者分别保留或清理。

卡顿复核：优化后的 0.9.7 启动器已通过同版本 Portage 重装与文件校验。真实配置导入、
订阅及 TUN 仍需在正式窗口单独验收；不将隔离启动性能用于宣称全部场景性能。
