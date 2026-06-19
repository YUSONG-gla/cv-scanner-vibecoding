# HR Resume Management MVP

一个给 HR 使用的简历管理 Web App 第一版，基于 FastAPI、Jinja2、SQLite 和 SQLAlchemy。

## 功能

- HR 员工账号登录
- 招聘仪表盘统计简历、开放岗位、面试候选人
- 上传 PDF / DOC / DOCX 简历
- 自动创建候选人档案并进行可替换的 mock AI 解析
- 按岗位、状态、关键词搜索筛选候选人
- 编辑候选人解析字段、状态、审核状态
- 保存面试备注、HR 评价和下一步

## 运行

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

打开：

```text
http://127.0.0.1:8000
```

Demo 登录：

```text
员工 ID: HR-1024
密码: password
```

## 当前限制

- AI 解析层目前是本地 mock/规则解析，后续可替换成真实 LLM 服务。
- `.doc` 文件会被保存和建档，但正文抽取暂未实现。
- 当前使用开发用 session secret，上线前需要改成环境变量。
