# 阿里云单机部署

目标环境：Ubuntu 22.04、2 vCPU、8 GiB、100 GB 磁盘，无域名。公网只需要开放 TCP 80；SSH 22 用于维护。API 和数据库端口不直接暴露。

## 1. 私密配置

在服务器的仓库根目录执行：

```bash
cp deploy/.env.example .env
python3 backend/tools/hash_review_password.py
openssl rand -hex 32
chmod 600 .env
```

把第一条命令输出的密码哈希写入 `.env` 的 `APP_AUTH_PASSWORD_HASH`，把第二条命令输出写入 `APP_SESSION_SECRET`。随后填写 `MODEL_API_KEY`。不要在 `.env` 中填写网站明文密码，也不要提交该文件。

云 OCR 使用同一份仓库根目录私有 `.env`；填写方法和单页验收见 [云 OCR 接入说明](../backend/CLOUD_OCR.md)。云 OCR 默认关闭（`OCR_PROVIDER=local`），不要填完密钥就直接启动全量扫描任务。

网站用户名固定为 `reviewer`。当前无域名，使用 `APP_COOKIE_SECURE=false`；后续配置 HTTPS 后改成 `true`。

## 2. 首次启动

服务器需安装 Docker Engine 和 Compose 插件。安装完成后，在仓库根目录执行：

```bash
docker compose config --quiet
docker compose build
docker compose up -d
docker compose ps
curl -fsS http://127.0.0.1/healthz
curl -fsS http://127.0.0.1/api/v1/health/live
```

浏览器访问 `http://服务器公网IP/`。未经登录访问业务 API 应返回 401，健康检查仍可用。

## 3. 更新与回滚

只从已经验证的 Git 提交部署。更新前记录当前提交：

```bash
git rev-parse HEAD
git pull --ff-only
docker compose build
docker compose up -d
docker compose ps
```

SQLite 数据库、上传文件和模型缓存均保存在 Docker 命名卷中，重新构建镜像不会删除。不要执行 `docker compose down -v`，该命令会删除这些数据卷。

查看故障日志：

```bash
docker compose logs --tail=200 api worker web
```

## 4. 模型策略

默认使用 `deepseek-flash`。先完成 `/models` 与小样本真实抽取探测，再上传全量数据。`deepseek-v4-pro` 仅用于复杂样本复核或对比；切换时同步修改 `MODEL_NAME`、`MODEL_VERSION`，然后重启：

```bash
docker compose up -d --force-recreate api worker
```

生产部署前仍须依据比赛当前规则单独确认模型版本与参数规模是否满足合规口径；官方 API 可用不等于赛事合规证据已经完备。
