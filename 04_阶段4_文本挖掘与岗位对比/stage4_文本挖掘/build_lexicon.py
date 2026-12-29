# -*- coding: utf-8 -*-
"""生成 lexicon/tech_terms.json —— 技术词典（规范名 + 类别 + 别名）。

每条格式：规范名 | 类别 | 别名1,别名2,...
别名统一映射到规范名；正则匹配时按「最长优先」，所以 "react native" 不会被拆成 react。
改词表：直接编辑本文件的 ROWS 后重跑，或直接改 lexicon/tech_terms.json。
"""
import json
from pathlib import Path

# 类别：编程语言 / 前端基础 / 前端框架 / 前端工程 / 后端框架 / 数据库 / 中间件 /
#      云原生 / 大数据 / AI框架 / 大模型 / 测试 / 移动端 / 系统基础 / 工程实践
ROWS = """
python|编程语言|py,python3
java|编程语言|jdk,j2ee,javaee
go|编程语言|golang
c++|编程语言|cpp,c/c++
c#|编程语言|csharp
dotnet|后端框架|.net,.net core,netcore,asp.net
javascript|编程语言|js,es5,es6,ecmascript
typescript|编程语言|ts
rust|编程语言|
php|编程语言|
kotlin|编程语言|
swift|编程语言|
scala|编程语言|
sql|编程语言|pl/sql,t-sql
matlab|编程语言|
shell|编程语言|bash,shell脚本
ruby|编程语言|
lua|编程语言|
dart|编程语言|
objective-c|编程语言|objective c
solidity|编程语言|
html|前端基础|html5
css|前端基础|css3
sass|前端基础|scss,less
dom|前端基础|
ajax|前端基础|
小程序|前端基础|微信小程序,小程序开发
react|前端框架|react.js,reactjs
vue|前端框架|vue.js,vuejs,vue2,vue3
angular|前端框架|angularjs
svelte|前端框架|
jquery|前端框架|
next.js|前端框架|nextjs
nuxt|前端框架|nuxt.js,nuxtjs
three.js|前端框架|threejs,three
echarts|前端框架|
ant design|前端框架|antd
element ui|前端框架|element-ui,element plus
tailwind|前端框架|tailwindcss
bootstrap|前端框架|
webpack|前端工程|webpack5
vite|前端工程|
babel|前端工程|
npm|前端工程|
pnpm|前端工程|
yarn|前端工程|
node.js|前端工程|nodejs
electron|前端工程|
taro|前端工程|
uni-app|前端工程|uniapp,uni app
flutter|移动端|
react native|移动端|react-native
weex|移动端|
android|移动端|安卓
ios|移动端|苹果开发
harmonyos|移动端|鸿蒙
arkts|移动端|arkui
spring|后端框架|spring framework
spring boot|后端框架|springboot,spring-boot
spring cloud|后端框架|springcloud,spring-cloud
spring mvc|后端框架|springmvc
mybatis|后端框架|mybatis-plus
spring security|后端框架|shiro
dubbo|后端框架|
netty|后端框架|
flask|后端框架|
django|后端框架|
fastapi|后端框架|
tornado|后端框架|
express|后端框架|express.js
koa|后端框架|koa2
nestjs|后端框架|nest.js
gin|后端框架|
grpc|后端框架|
thrift|后端框架|
graphql|后端框架|
restful|后端框架|rest,rest api,restapi
mysql|数据库|
oracle|数据库|
postgresql|数据库|postgres
sql server|数据库|sqlserver,mssql
mongodb|数据库|mongo
redis|数据库|redis cluster
hbase|数据库|
clickhouse|数据库|ck
tidb|数据库|
sqlite|数据库|
elasticsearch|数据库|elastic search
starrocks|数据库|
doris|数据库|apache doris
kafka|中间件|
rabbitmq|中间件|rabbit mq
rocketmq|中间件|rocket mq,rmq
zookeeper|中间件|zk
nacos|中间件|
xxl-job|中间件|xxljob
nginx|中间件|
haproxy|中间件|
istio|云原生|service mesh,服务网格
envoy|云原生|
docker|云原生|容器
kubernetes|云原生|k8s,kube
helm|云原生|
docker compose|云原生|docker-compose
ci/cd|云原生|cicd,持续集成,持续交付,持续构建
jenkins|云原生|
devops|云原生|
prometheus|云原生|
grafana|云原生|
ansible|云原生|
terraform|云原生|
serverless|云原生|
aws|云原生|
azure|云原生|
阿里云|云原生|aliyun
腾讯云|云原生|tencentcloud
linux|系统基础|linux内核,ubuntu,centos
git|工程实践|
svn|工程实践|
jira|工程实践|
agile|工程实践|敏捷开发,scrum,敏捷
code review|工程实践|代码评审
hadoop|大数据|hdfs,mapreduce
spark|大数据|spark streaming,spark sql
flink|大数据|
storm|大数据|
airflow|大数据|
datax|大数据|
flume|大数据|
sqoop|大数据|
presto|大数据|trino
iceberg|大数据|
hudi|大数据|
hive|大数据|hivesql,hive sql
tcp/ip|系统基础|tcp,udp
http|系统基础|https,http协议
dns|系统基础|
cdn|系统基础|
操作系统|系统基础|os
计算机网络|系统基础|网络协议,网络编程
数据结构|系统基础|
算法|系统基础|算法设计,算法与数据结构
多线程|系统基础|多进程,并发编程,线程池
高并发|系统基础|高可用,高性能
分布式|系统基础|分布式系统,分布式事务,分布式存储,分布式计算
微服务|系统基础|microservice,microservices,微服务架构
设计模式|系统基础|
性能优化|系统基础|性能调优,性能分析
中间件|系统基础|
消息队列|系统基础|mq
缓存|系统基础|
分库分表|系统基础|读写分离
网关|系统基础|api网关
负载均衡|系统基础|
事务|系统基础|
索引|系统基础|慢查询
音视频|系统基础|流媒体,编解码
图形学|系统基础|计算机图形学
低代码|系统基础|可视化搭建
机器学习|AI框架|machine learning
深度学习|AI框架|deep learning
pytorch|AI框架|torch
tensorflow|AI框架|
keras|AI框架|
paddlepaddle|AI框架|paddle
scikit-learn|AI框架|sklearn
xgboost|AI框架|xgb
lightgbm|AI框架|lgb
opencv|AI框架|cv2
transformers|AI框架|huggingface,hugging face
nlp|AI框架|自然语言处理
计算机视觉|AI框架|computer vision
推荐系统|AI框架|推荐算法,推荐模型
搜索排序|AI框架|搜索排序,召回,粗排,精排
强化学习|AI框架|reinforcement learning
特征工程|AI框架|
模型训练|AI框架|训练框架
模型压缩|AI框架|模型量化,知识蒸馏
大模型|大模型|大语言模型,llm,llms,large language model
agent|大模型|agents,ai agent,agentic,智能体,智能体开发
多智能体|大模型|multi-agent,multi agent
mcp|大模型|model context protocol
rag|大模型|检索增强,检索增强生成,retrieval augmented generation
langchain|大模型|
llamaindex|大模型|llama index
dify|大模型|
coze|大模型|
autogen|大模型|
crewai|大模型|
function calling|大模型|function call,tool calling,工具调用
prompt|大模型|提示词,prompt engineering,提示词工程,提示工程
向量数据库|大模型|vector database,vectordb,faiss,milvus,chroma,qdrant
知识库|大模型|knowledge base,知识图谱,knowledge graph
微调|大模型|fine-tuning,finetune,lora,qlora,sft
rlhf|大模型|人类反馈强化学习
预训练|大模型|pretrain,pre-training
推理|大模型|推理加速,推理框架,模型部署,model serving
moe|大模型|混合专家
多模态|大模型|multimodal,multimodality
embedding|大模型|向量化,词向量
tokenizer|大模型|分词器
上下文|大模型|context,上下文窗口,长文本
幻觉|大模型|hallucination
评测|大模型|模型评估,benchmark,基准测试
思维链|大模型|chain of thought,cot
单元测试|测试|unit test,junit,pytest,testng
自动化测试|测试|ui自动化,自动化测试
接口测试|测试|api测试,接口自动化
性能测试|测试|压力测试,负载测试,压测,jmeter
回归测试|测试|
冒烟测试|测试|冒烟
测试用例|测试|测试案例
测试开发|测试|测开,test development,sdet
selenium|测试|
appium|测试|
postman|测试|
mock|测试|
白盒测试|测试|白盒
黑盒测试|测试|黑盒
功能测试|测试|业务测试
兼容性测试|测试|
安全测试|测试|渗透测试
混沌工程|测试|
持续测试|测试|持续质量
缺陷管理|测试|bug管理,缺陷跟踪
"""


def parse(rows: str):
    terms, owner = [], {}
    for line in rows.strip().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 2:
            continue
        canonical, category = parts[0], parts[1]
        aliases = [canonical]
        if len(parts) > 2 and parts[2]:
            aliases += [a.strip() for a in parts[2].split(",") if a.strip()]
        # 别名去重：同一个别名只能属于一个规范名，先到先得
        keep = []
        for a in aliases:
            key = a.lower()
            if key in owner and owner[key] != canonical:
                print(f"  [别名冲突] “{a}” 已属于 {owner[key]}，从 {canonical} 移除")
                continue
            owner[key] = canonical
            keep.append(a)
        terms.append({"canonical": canonical, "category": category,
                      "aliases": sorted(set(keep))})
    return terms


def main():
    terms = parse(ROWS)
    out = Path(__file__).resolve().parent / "lexicon" / "tech_terms.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"version": "1.0", "terms": terms},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    cats = {}
    for t in terms:
        cats[t["category"]] = cats.get(t["category"], 0) + 1
    print(f"词条 {len(terms)} 条，类别 {len(cats)} 个")
    for k, v in sorted(cats.items(), key=lambda x: -x[1]):
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
