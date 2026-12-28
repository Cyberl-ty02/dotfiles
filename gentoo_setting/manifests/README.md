# Gentoo role manifests

这些文件是从 PC/WSL world 中提取的可选角色，不是自动安装脚本，也不是
某台机器 world 的副本。一个新系统通常先选择 `core.txt`，然后按用途叠加：

- `development.txt`：通用开发工具链。
- `desktop.txt`：SonicDE、输入法、Flatpak 与桌面基础。
- `nvidia.txt`：NVIDIA/CUDA 用户空间与驱动。
- `pc-host.txt`：当前实体机的内核和 UEFI/rEFInd 引导。
- `wsl.txt`：WSL 的 LLVM 工具链。
- `optional.txt`：个人应用，重建时逐项选择。

先预览单个角色：

```sh
xargs emerge --pretend --verbose --noreplace < gentoo_setting/manifests/core.txt
```

不要一次盲目安装全部清单。Portage 的 USE、关键字、mask 和仓库选择仍分别
由 `pc/portage/` 或 `wsl/portage/` 决定。

权限提升工具不放在 `core.txt` 中，以便各角色独立核对：PC 与 WSL 都使用
各自 world 清单中的 `app-admin/sudo-rs`。OpenDoas 已退役，不再作为新机或
WSL 的安装选项。

RSCode 在 Gentoo PC 上通过用户级 Flatpak 部署，因此不列入 Portage 桌面清单；
VSCodium 已退役，正常新机部署不再安装它。
