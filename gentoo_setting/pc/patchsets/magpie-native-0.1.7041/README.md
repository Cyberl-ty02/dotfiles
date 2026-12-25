# Magpie 原生 GUI

`gentoo-zh/app-misc/magpie-bin` 提供 glibc 预编译 GUI。本机 musl/LLVM
使用源码配方 `app-misc/magpie`，依赖原生 GTK3、WebKitGTK 4.1
和 X11。参考 `12101111/overlay` 的 musl 经验，仍在已有 Gentoo-Zh
维护配方，未引入第三个应用 overlay。

`repository/0001-add-magpie-native.patch` 以 Gentoo-Zh
`692bd570e98240f619177e15892144b546624fd1` 为复核基线，导入上游 v0.1.7041 标签及
针对该发布的 Go 模块 distfile 校验值。2026-12-21 从官方 codeload
下载标签源码，`go.mod`、`go.sum` 与当时主分支副本一致。通过全新
缓存和 Manifest 对应的 234 项模块记录重新运行 `go mod download`
和 `go mod verify`，均通过。配方沿用上游 `make build-release`，包括
压缩资源、helper 及 GTK3 GUI；`EGO_SUM` 使现有 Go eclass 可离线获取
已声明依赖。它已被 eclass 标为弃用，未来升级应改用上游依赖归档或
发布可校验的依赖包；不要为继续使用旧配方放宽网络沙箱。

从 `gentoo_setting/pc` 运行：

```sh
python3 scripts/apply-patch-if-needed.py \
    --root /var/db/repos/gentoo-zh \
    --patch patchsets/magpie-native-0.1.7041/repository/0001-add-magpie-native.patch
# 确认预检后由有权限的用户加入 --apply，并部署 desktop 关键词条目
emerge -pv app-misc/magpie
```

WebKitGTK 2.54.3-r410 使用原生 musl/LLVM 构建，首次 `-j13` 的编译在尾段
触发内核 OOM（其中一个 Clang 进程退出 137）。以 `FEATURES=keepwork`、
`MAKEOPTS="-j3 -l4"` 续编剩余 363 项，qcheck 418/418 文件通过，之后清理
保留构建目录。建议内存有限的机器预先降低此包的并行度。
Magpie 0.1.7041 在 Portage 正常沙箱内完成编译安装；Go eclass 的非致命
`go mod tidy` 提示缺少间接测试依赖，生产构建无缺失，qcheck 15/15 文件通过。
`/usr/bin/magpie` 和 WebKit helper 均使用 musl 动态解释器。隔离 Xvfb、D-Bus
及 XDG 目录下 GUI 窗口与独立网关通过；真实网关首次空闲时迁移本机配置，
原生进程接管 3425，模型列表、RTK 及现有 Codex 请求验证通过。
已执行 `magpie update auto off`，由 Portage 管理升级。旧 Flatpak 已退役。
如果 Gentoo 或 Gentoo-Zh 出现另一份源码配方，恢复工具跳过本次历史导入；
同版本补丁不兼容时严格停止，待复查后移除或更新。本基线不锁定日常安装版本。
