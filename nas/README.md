# NAS 部署补充说明

优先使用[首页的 Docker Compose 步骤](../README.md#docker-版)。在仓库根目录运行 Compose，构建时使用根目录的 Dockerfile 和 .dockerignore。nas 子目录中的 Dockerfile 供分层构建工具使用。

## NAS 管理界面导入构建包

如果 NAS 只能导入构建目录，在电脑的仓库根目录执行 `python nas/deploy.py --package`。将生成的 `nas/elec-docker.tar.gz` 解压至 NAS 独立目录，在其中执行 `docker compose up -d --build`。该压缩包只含白名单源码和 Compose 配置，不能当成已构建的镜像导入。自定义监听地址和首次登录步骤与首页相同。

## 可选的 Windows SSH 迁移工具

这是一条独立的安装路径，供需要把 Windows 账本一起带到新 NAS 的用户选择。它和 Compose 的容器及卷命名方式不同，避免将两套工具混用于同一个实例。

1. 确认 NAS 已安装 Docker，SSH 用户可使用 sudo 管理 Docker。先在 Windows 导出 CSV 备份并退出托盘。
2. 双击 `upgrade.cmd`，输入 NAS 局域网 IPv4、SSH 端口和用户名。按系统 OpenSSH 提示核对主机指纹并登录。也可预设环境变量 ELEC_IP 和 ELEC_SSH_PORT，密码只在终端输入。
3. 首次安装会把当前副本的余额历史、手工账本和设置通过 SSH 发送至指定 NAS，专用 Edge 登录配置不会迁移。该工具使用 18443 端口，并映射 NAS 回环地址和指定局域网地址。安装完成后按提示查看看板账号。
4. 使用 `web-update.cmd` 只更新程序，使用 `login.cmd` 查看证书指纹、初始密码状态或启动临时 SSH 登录通道。学校账号仅在学校认证页面输入。若已通过 Compose 安装，请用首页的 Compose 命令更新和查看登录信息。

操作前确认目标 NAS、端口和现有部署。SSH 工具会在目标机器构建镜像并创建或替换本项目的容器。ARM64 主机下载依赖困难时，可先在电脑运行 `python nas/fetch_wheels.py`，再用 SSH 工具安装。
