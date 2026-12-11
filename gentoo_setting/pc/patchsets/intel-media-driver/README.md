# Intel VA-API：显式声明 errno

Gentoo `media-libs/libva-intel-media-driver-26.3.5-r2` 在 musl／Clang 23／libc++
构建中，`media_libva_caps.cpp` 包含的
`media_softlet/linux/common/os/i915/include/mos_bufmgr_api.h` 使用 `errno`，
但未直接包含 `<errno.h>`，导致编译停止。

唯一补丁位于
[`portage/patches/media-libs/libva-intel-media-driver/`](../../portage/patches/media-libs/libva-intel-media-driver/)。
只补上标准头文件，不改变 ioctl、错误处理、优化选项或沙箱；不另建 overlay，
由现有 `deploy-portage.py musl config` 部署到新机和现机。

在 Gentoo Manifest 校验的 `intel-media-26.3.5.tar.gz` 上进行严格应用、重复识别
及撤回检查。完整构建和硬件查询结果另见 PC 根 README，不能以补丁可应用代替运行验收。
升级前用 `scripts/apply-patch-if-needed.py` 检查目标源码；上游已直接包含此头文件
或提供等价实现时，移除已部署的用户补丁后重建验证，不强行套用不兼容补丁。
目录按包命名，不锁定日常发布版本；这里的版本仅作为复现基线。
