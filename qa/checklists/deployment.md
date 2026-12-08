# 部署验收

- [ ] `web` 是唯一暴露宿主端口的服务。
- [ ] `/api/` 反向代理到 `api:8000`，Vue history fallback 可刷新。
- [ ] 上传上限至少 6 GiB，上传/长任务超时满足处理需求。
- [ ] `api` 和 `worker` 使用同一镜像并共享 data/uploads/cache 持久卷。
- [ ] live/ready 健康检查和依赖条件有效。
- [ ] API Key 仅从环境注入，配置和错误页不暴露密钥、路径或堆栈。
- [ ] 生产镜像使用 `VITE_USE_MOCK=false` 构建。
