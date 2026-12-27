# work-dashboard | 工作管理看板

独立部署的经营看板：项目进度、销售业绩、重要事项；CRM 同步数据只读，销售数据统一在 CRM 维护；管理员及明确授权的编辑者可新增、编辑工作站自有工作事项，查看者只读。CRM 接入后按北京时间每天 12:00 与 21:00 增量同步。仓库仅含程序代码和合成测试，不含生产数据、员工名单、账号密码、API 或 SSH 密钥。

## 部署（Ubuntu + Python 3.12）
仓库含已编译的前端 `public/assets`；不需要 Node 或 npm 运行看板。将本仓库明确批准的版本部署至 `/apps/work`。创建独立低权限服务账户，生产数据库及配置放在代码目录外：
```sh
sudo useradd --system --no-create-home --shell /usr/sbin/nologin shixu-work
sudo install -d -m 0700 -o shixu-work -g shixu-work /var/lib/shixu-work
sudo -u shixu-work env SHIXU_DATA=/var/lib/shixu-work python3 /apps/work/deploy/server.py init
sudo cp /apps/work/deploy/shixu-work.service.example /etc/systemd/system/shixu-work.service
sudo systemctl daemon-reload
sudo systemctl enable --now shixu-work
curl -fsS http://127.0.0.1:18083/health
```
创建员工账号需管理员根据已批准名单在目标服务器操作（例子如下，替换为实际工号、公司邮箱），不会自动创建账号：
```sh
sudo -u shixu-work env SHIXU_DATA=/var/lib/shixu-work python3 /apps/work/deploy/server.py add-user <工号> --email <工作邮箱> --role viewer
sudo -u shixu-work env SHIXU_DATA=/var/lib/shixu-work python3 /apps/work/deploy/server.py set-password <工号>
```
密码现场隐藏输入，至少 12 字符；勿通过邮件、GitHub、聊天传输密码。角色 owner、editor 可编辑工作站自有事项，viewer 只能查看；不允许修改 CRM 快照或删除事项。
将服务绑定的本机端口 18083 通过有效 HTTPS 的专用 Nginx 虚拟主机代理。参考 deploy/nginx-https-location.example，明文 HTTP 仅重定向到经验证 HTTPS 域名，不能直接代理到认证接口。切换前 nginx -t，禁止公共开放后端端口或文件目录。
## 数据与权限
初始无数据；如首次迁移需导入原站的脱敏 report.json，由 IT 通过受控内部通道将其放置于 /var/lib/shixu-work/report.json，设置服务账户所有权、0600 文件权限，服务初始化时读取。此文件不提交 GitHub。CRM 为业务源，接口未授权前不读取真实业务数据。
通过已授权、独立服务令牌调用 /api/work-sync；令牌在服务器以同一服务账户执行 sync-token 生成，保存于服务端安全凭据存储，不写进源代码或日志。新快照格式含 generated、excluded、days、items，以现有工作台账脱敏格式校验。同步失败保留上一份成功快照；CRM API 字段映射和定时机制需技术人员在接口获授权后联调，不做 CRM 写回。服务端自有工作事项支持授权编辑与操作审计；CRM 同步快照不对登录用户开放写入。
## GitHub 发布
此仓库为公开源码仓库，无需 GitHub 账号或部署密钥即可通过 HTTPS 只读拉取。服务器可先执行 git clone https://github.com/nixiaoyu99/work-dashboard.git，再检出经批准的版本；代码发布权仍限有权限的维护人员。建议锁定版本/提交并验证签名或经授权的版本哈希；不要未经审查拉取任意分支并直接执行。部署前进行测试、备份运行状态及 SQLite（采用 SQLite 在线备份 API）、保留上一发布目录；切换后校验 health 和权限，通过后记录部署版本，异常则回滚。不要开放公网 SSH，也不要将 root 密钥复制到仓库。
## 开发验证
`npm install` 后用 `npm run build` 重新编译前端。后端测试使用 Python 标准库，执行 `python3 deploy/test_server.py`；合成样例验证 TLS 限制、登录、查看与编辑角色、独立更新接口、退出登录。测试不需要真实 CRM 或员工资料。

## Central account management (opt-in, separate private release channel)
The code repository remains public. **Production account identities, password verifiers, and private keys must never be tracked here.** `deploy/accounts_sync.py` maintains an independent central SQLite registry (directory mode 0700, file mode 0600). Passwords are entered interactively and only salted PBKDF2 verifiers persist. The application supports owner/editor/viewer; only explicitly authorized owners/editors may create or edit site-native work items (CRM snapshots remain read-only). Pending accounts cannot authenticate. The exporter refuses to produce a manifest with no active owner.

One-time setup by the administrator: OpenSSL 3, Git and Python 3.9+ are required. Create independent RSA 3072-bit signing and recipient certificates using `openssl req -x509 -newkey rsa:3072 -nodes -sha256 -days 3650 -subj /CN=work-accounts -keyout <private-key> -out <public-cert>` on the coordinating computer and production server respectively. Private keys stay on their respective hosts (0600), and public certificates are exchanged and their SHA-256 fingerprint verified through a trusted channel. Pin the coordinating signer's certificate on the server. The coordinator registers authorized accounts and configures their individual passwords using the hidden prompt, e.g.:

```sh
python3 deploy/accounts_sync.py register --registry /secure/registry/accounts.sqlite3 DEMO001 --email demo@example.invalid --role owner
python3 deploy/accounts_sync.py set-password --registry /secure/registry/accounts.sqlite3 DEMO001
python3 deploy/accounts_sync.py set-role --registry /secure/registry/accounts.sqlite3 DEMO001 --role owner  # change role without changing password
python3 deploy/accounts_sync.py status --registry /secure/registry/accounts.sqlite3
python3 deploy/accounts_sync.py export --registry /secure/registry/accounts.sqlite3 --signer-cert /secure/keys/signer.pem --signer-key /secure/keys/signer.key --recipient-cert /secure/keys/recipient.pem --output /private-release/accounts.cms
```

The only artifact committed to a separately restricted private data repository is the encrypted, signed `accounts.cms` (CMS AES-256-GCM encryption, SHA-256 signature; no plaintext manifest). Configure a read-only deploy key for this repository on the server; verify the GitHub host key, and keep the code checkout and account-data checkout separate. Run `deploy/pull-accounts.sh` with `SHIXU_ACCOUNTS_REPO`, `SHIXU_ACCOUNT_KEYS`, and `SHIXU_DATA` set to those private paths as the service user after each approved release or on a timer. This fetches only the encrypted artifact, verifies signature, identity and monotonic revision, and atomically updates account records without overwriting business data. Existing unrecognized accounts or mismatched identities block the first import instead of silently deleting them; an active owner is required; changed/revoked accounts lose active sessions. Inspect and reconcile the existing production account list securely before first import. Schedule only after a successful test import; do not expose the account repository, credential files, or server backend port publicly. No credentials should be transmitted via the public HTTP site. Test: `python3 deploy/test_accounts_sync.py` (use `SHIXU_OPENSSL` to select OpenSSL 3 if needed).

## Self-service password changes
A signed-in user can open “修改密码”, enter their current and new passwords, and sign in again. A new password is at least 12 characters. Password changes require the existing secure connection, invalidate active sessions, and persist only a salted verifier on the production host. Subsequent central account/role updates preserve a self-chosen password unless the coordinator explicitly changes that account’s central initial-password verifier. An intentional central reset revokes current sessions. Initial passwords must be unique, issued only to the intended holder, and changed promptly; never use an unencrypted public login or commit secrets to source control.

## Optional HTTP-only deployment
If HTTPS is not currently available, the administrator may explicitly opt into controlled HTTP access by adding `Environment=SHIXU_ALLOW_HTTP=1` in a systemd service override (`sudo systemctl edit shixu-work`), under `[Service]`, then `sudo systemctl daemon-reload && sudo systemctl restart shixu-work`. Use `deploy/nginx-http-location.example` in the server vhost; Nginx must override `X-Forwarded-Proto` with `$scheme` (do not claim an HTTP request is HTTPS). The backend remains bound to loopback, and uses a separate HTTP-only `HttpOnly; SameSite=Strict` session cookie so browsers can log in over HTTP; HTTPS remains the default and retains its Secure cookie. Limit HTTP access to an explicitly trusted LAN or VPN; HTTP on the open internet exposes passwords and authentication cookies to interception. Do not forward backend ports or treat plain HTTP as encrypted. Restore the default when HTTPS becomes available.

### One-command account activation and database write check
For an existing running Linux dashboard, `deploy/activate_accounts.py` identifies the actual server process, its data directory and service identity, checks the service mount is writable, repairs ownership/modes only on that dedicated SQLite directory and its exact database files, then verifies/imports a signed encrypted account bundle under the actual service UID and performs a rolled-back database write probe. Existing business rows and already self-changed passwords are preserved; no network changes or service restart. Run as root with the files and pinned certificate fingerprint from your approved release, for example:
```
sudo python3 deploy/activate_accounts.py --keys /secure/server/keys --bundle /secure/release/accounts.cms --signer-cert /secure/release/signer.pem --signer-sha256 <verified-signing-cert-fingerprint>
```
`--keys` is the original directory containing `recipient.pem` and `recipient.key`; the private key stays on the server. Output `applied` or `unchanged` and `write_check: OK` means import and write preflight succeeded. If the actual service mounts its data directory read-only, the installer stops and identifies the issue instead of writing to a different database. No credentials are printed. Test with `python3 deploy/test_activate_accounts.py`.

## 区域销售目标（独立私有数据文件）

首页采用规模优先、四区分列及最右合计的年度指标表，展示金额与 MW 的目标、实际和各自完成率。仅保底目标展示，销售阶段、问题、提醒和协作进度不重复统计。金额实绩以 CRM 有效合同为准；USD 按最新公开 USD/CNY 中间报价折算 CNY，取得汇率失败时保留最近已核行情或待折算，不虚构实绩，也不将原币目标改成浮动人民币指标。真实数据不进入公开源码、静态资源或外部报价请求。

IT 按既有部署流程更新代码（含预编译前端）并重启原服务；将内部交付的 `regional-sales.json` 放到服务器，执行：
```sh
sudo python3 /apps/work/deploy/regional_sales.py --update-targets /path/to/regional-sales.json
```
命令定位运行中的服务，仅在私有数据目录安装或原子更新配置文件（0600），保留旧配置备份和已有实绩；如果不同年度则停止。现有数据库、账号、会话、任务、历史报告无需迁移或重置。页面每分钟读取快照。原有数据若未恢复，继续使用此前单独的恢复包。

CRM 接口接通后，授权的本地同步程序通过现有私有服务令牌 POST `/api/regional-sales-sync`（JSON：year、generated Unix毫秒、四区 regions，每区 id、actual 原币有效净签约额、actualMW、actualAsOf），按北京时间12:00、21:00同步，不从网页或外部直接写CRM。反向代理阻断该服务写接口；缺失数据填 null，不填0。四区实绩日期一致且完整时才汇总，不覆盖已有更晚或已核实数据。

## 每周使用复盘

服务仅记录按北京时间日期分组的汇总计数（ dashboard_open、login_success、task_create、task_save、crm_snapshot、work_snapshot），不记录点击明细或人员标识。管理员登录后可查看 `/api/usage` 最近一周汇总；页面打开次数不是独立人数。由工作站负责人在已授权环境汇总，结合用户反馈复盘；未经批准不对外发布数据、变更权限或自动部署功能。

测试：`python3 deploy/test_regional_sales.py`、`python3 deploy/test_server.py`（本机环回地址，合成账号、目标和行情）、原账号及报告回归测试。

## GitHub 发布版本自动升级

已批准的 main 版本可由公司服务器每天北京时间 03:00 检查并自动更新。在原服务健康且代码工作树干净时升级，不更改数据库位置、账号、私有数据或 Nginx 设置，失败回退代码并保持数据库。参见 [服务器一次性安装及验收](deploy/UPDATE.md)。
