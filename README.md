# UESTC Elec · 宿舍电费看板

面向电子科技大学清水河校区的非官方工具。通过本人登录的云中成电定时读取宿舍电费余额，把零散的余额快照整理成趋势图、扣费记录和剩余可用时间。程序只查询，不操作充值。

| 使用场景 | 部署方式 | 登录与采集 |
| --- | --- | --- |
| 平时使用 Windows 电脑 | [Windows 托盘版](#windows-托盘版) | 独立 Edge 窗口完成学校认证，关闭看板后托盘继续采集 |
| 想在电脑关机后继续采集 | [Docker 版](#docker-版) | NAS 或 Linux 主机运行，浏览器通过 HTTPS 管理 |

两版共用同一套计算和图表逻辑，各自保存数据。默认每 60 分钟查询一次，可设为 5 至 1440 分钟。支持手动刷新、低余额提示、CSV 导入导出和可选的 RAND 0 投屏。

## Windows 托盘版

需要 Windows 10 或 11、Microsoft Edge 和 Python 3.12。以下命令在 PowerShell 中执行。如果下载了源码 ZIP，请解压并进入包含 `start.cmd` 的目录，跳过前两行。

```powershell
git clone https://github.com/TraFamTo/uestc-elec.git
cd uestc-elec
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start.cmd
```

1. 首次采集需要认证时，在独立的 Edge 窗口核对学校域名后登录。程序只读取当前账号绑定的宿舍。设置中的宿舍名仅用于显示。
2. 点击任务栏通知区域的闪电图标打开看板。关闭窗口后采集仍在运行，右键托盘图标可退出，也可运行 `stop.cmd`。
3. 后续双击 `start.cmd` 即可。程序不会自行设置开机启动。电脑关机或退出后，新产生的余额变化归到下次成功采集。

如果系统未安装 `py` 启动器，可用已安装的 Python 3.12 的 `python -m venv .venv` 创建环境。Windows 版使用已有 Edge，无需另外下载 Playwright 浏览器。

## Docker 版

需要 Docker Engine 和 Docker Compose v2。可在 Linux 主机或支持 Docker 的 NAS 上构建。镜像内包含 Chromium、中文字体和学校登录所需的浏览器组件。首次构建需联网下载依赖。

```sh
git clone https://github.com/TraFamTo/uestc-elec.git
cd uestc-elec
docker compose config -q
docker compose up -d --build
docker compose exec elec python login.py --info
```

默认仅在 Docker 主机的 [https://127.0.0.1:18443](https://127.0.0.1:18443/) 提供服务。极空间远程访问如果由 NAS 本机发起连接，协议选 **HTTPS**，地址填 `127.0.0.1:18443`。在另一台电脑上输入回环地址会连接那台电脑自身。

**需要局域网直连时**，在首次启动前于仓库根目录新建 `.env`，将示例 IP 换成 Docker 主机实际的固定局域网 IPv4 地址。端口可按需调整。此配置将监听地址从回环地址改为指定的局域网地址。

```dotenv
ELEC_IP=192.168.1.50
ELEC_PORT=18443
```

按上例配置后访问 `https://192.168.1.50:18443/`。请只在可信网络使用，避免直接暴露到公网。

### 首次登录与更新

1. 上面的 `login.py --info` 在终端显示自签名证书的 SHA-256 指纹、初始用户名 `elec` 和随机密码。若容器刚启动，请稍等几秒再运行。先核对指纹，再向浏览器输入看板账号。
2. 在「设置 → 修改看板用户名和密码」中设置自己的密码。修改后初始密码文件会被删除，新密码不能通过该命令查看。
3. 学校认证和看板账号相互独立。请在 NAS 浏览器画面内核对学校统一认证域名后登录。弹窗被拦截时可点「当前页登录」。认证成功后会刷新余额。若登录已过期，定时采集会保留原记录并提示重新登录。
4. 更新时在仓库目录执行以下命令。账本和学校浏览器状态保存在命名卷中，使用同一 Compose 项目名并保留卷即可继续使用。

```sh
git pull --ff-only
docker compose up -d --build
docker compose ps
```

停止服务可用 `docker compose down`。请勿添加 `-v`，该选项会删除数据卷。更多安装选项见 [NAS 说明](nas/README.md)。

## 如何读图

- **余额走势**按实际采集时间排列，缺测时不会插入虚构读数。区间电费等于上次余额加期间入账再减本次余额。表格中扣费用红色负数，入账用绿色正数，零扣费仅在图中保留。
- **充值识别**结合余额上涨、历史同时间段扣费和整元充值假设给出候选金额。小额充值有可能被同期扣费抵消。请按实际账单确认或标记未充值，未核对的区间不参加均值计算。
- **日均与时均**按有效区间总费用和总时长计算，日均为时均乘 24。预计可用时间由可用余额除以时均扣费得出，已入账的充值不会重复计算。样本很少时估计可能偏差较大。
- **估算用电量**按程序内置的成都居民阶梯和低谷电价模型换算。学校实际计费方式、历史缺口和月初累计量均可能造成偏差。请以学校账单或实测电表为准。
- **RAND 0 投屏**默认关闭。可在设置里填写同一可信局域网内的设备 IPv4 地址。成功刷新后会投送余额、日均和预计可用时间，NAS 检测到学校登录失效时会投送提醒。清空地址即可关闭。

## 数据和隐私

Windows 版账本和配置保存在项目目录的 `history.js`、`manual.local.json`、`settings.local.json`、`state.js`。专用 Edge 配置位于 `%LOCALAPPDATA%\UestcElec\Edge`。Docker 版将账本、看板账号与证书保存到 `ledger` 卷，学校浏览器配置保存到 `school` 卷。浏览器配置可能包含有效登录状态，请按敏感信息保护。

建议定期导出 CSV，并在切换采集设备前备份数据。CSV 不包含登录凭据。请勿在公开 issue、提交或截图中附上真实账单、学号、宿舍号、登录链接、浏览器目录和凭据。只使用本人获授权的账号，并遵守学校服务使用规则。

## 开发与测试

在安装了桌面依赖的环境执行 `python test_persistence.py`、`python test_ui.py` 和 `python test_tray.py`。运行 `node test_ledger.js` 验证计费和充值识别，运行 `python nas/test_nas.py` 验证模拟账本与后台接口。测试默认无需学校账号。GitHub Actions 使用断网容器和模拟页面检查登录画面、点击及重试。

本仓库当前提供的全部版本均采用 [MIT + NO CLAUDE 许可证（MITNC-1.0）](LICENSE)。第三方依赖和数据保留各自的许可。

2026-12-21 重新发布时统一了项目许可。此前已按 MIT 许可取得的副本不受此次变更影响。
