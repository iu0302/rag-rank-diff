# Java SDK 与 Spring Boot 接入

[English](README.md) · [在线报告](https://iu0302.github.io/rag-rank-diff/) · [下载 JAR](https://github.com/iu0302/rag-rank-diff/releases/download/v0.4.0/rankdiff-java-0.4.0.jar)

Java 模块在应用拿到检索结果后提取文档 ID，按原排名写入 JSONL 文件。Python 工具读取两次导出的结果，计算指标并生成交互式报告。应用自行决定何时导出，SDK 不会后台采集数据或调用模型。

## 在仓库根目录跑通示例

需要 JDK 17 及以上版本、Maven 3.9 及以上版本和 Python 3.10 及以上版本。首次构建会下载依赖。示例用真实框架对象装载模拟结果，无需向量数据库或模型密钥。

```bash
mvn -f java/pom.xml clean verify "-Drankdiff.demoDir=target/demo"
python -m rankdiff examples/labels.jsonl java/target/demo/spring.jsonl java/target/demo/langchain4j.jsonl -k 2 --html java/target/demo/review.html
```

用浏览器打开 `java/target/demo/review.html`，展开 `backup`，可以看到同一篇指南的分块占据前两位，导致 `storage` 从第 1 名降到第 3 名。[样例代码](src/test/java/io/github/iu0302/rankdiff/AdapterTest.java) 用于复现这次退化，不能据此比较两个框架的性能。

如果只想试用普通 Java 接口，构建后可运行[独立示例](examples/ExportRun.java)。

```bash
java -cp "java/target/*" java/examples/ExportRun.java candidate-run.jsonl
python -m rankdiff examples/labels.jsonl examples/baseline.jsonl candidate-run.jsonl -k 2
```

## 接入现有 Maven 项目

先在本仓库根目录运行 `mvn -f java/pom.xml install`，再把以下依赖加入业务项目。当前版本提供 GitHub Release 下载和本地安装，尚未发布到 Maven Central。

```xml
<dependency>
  <groupId>io.github.iu0302</groupId>
  <artifactId>rankdiff-java</artifactId>
  <version>0.4.0</version>
</dependency>
```

沿用应用已有的框架依赖，SDK 不会自动引入另一套框架。普通 Java 的 `Ranking` 类只需要 JDK。[CI](../.github/workflows/ci.yml) 覆盖 Spring Boot 3.5.16 搭配 Spring AI 1.1.8，以及 Spring Boot 4.2.0 搭配 Spring AI 2.1.0。两组都使用 LangChain4j Core 1.25.0。

## 从真实检索结果提取 ID

入库时，把稳定的原文档 ID 写进每个分块的元数据，字段类型用字符串。同一篇文档的所有分块共用一个 ID，人工标注也使用该 ID。重建索引可能改变自动生成的分块 ID。跨系统 ID 不一致时，使用 `Ranking.capture` 自定义映射。

### Spring AI

假设现有检索方法返回按排名排列的 `List<org.springframework.ai.document.Document> documents`。适配器读取 [Document 的元数据](https://docs.spring.io/spring-ai/docs/current/api/org/springframework/ai/document/Document.html)。

```java
import io.github.iu0302.rankdiff.SpringAiAdapter;

// 在检索方法中
var adapter = new SpringAiAdapter("document_id");
var row = adapter.ranking("backup", documents);
```

### LangChain4j

假设检索方法返回 `List<dev.langchain4j.rag.content.Content> contents`。适配器从每条 [Content 的文本分块](https://docs.langchain4j.dev/apidocs/dev/langchain4j/rag/content/Content.html) 中读取元数据。

```java
import io.github.iu0302.rankdiff.LangChain4jAdapter;

// 在检索方法中
var adapter = new LangChain4jAdapter("document_id");
var row = adapter.ranking("backup", contents);
```

### Spring Boot 自动配置

在 `application.properties` 中开启自动配置。

```properties
rankdiff.enabled=true
rankdiff.id-key=document_id
```

通过构造器注入对应的适配器即可。默认关闭，开启后仅注册已有框架对应的 Bean。应用自行声明的同类型 Bean 优先。非 Spring Boot 项目直接调用上面的构造器即可。

### 按批次写入文件

每个问题生成一条 `Ranking`，未命中也要保留。一个批次结束后统一写入。以下示例中，`row` 是上述任一适配器的返回值。

```java
import io.github.iu0302.rankdiff.Ranking;
import java.nio.file.Path;
import java.util.List;

// 在处理 IOException 的方法中
Ranking.write(Path.of("before.jsonl"), List.of(row, new Ranking("no-hit", List.of())));
```

调整检索配置后，用同一批问题再次检索并写入 `after.jsonl`。准备覆盖相同问题 ID 的[人工标注文件](../README.zh-CN.md)，运行对比。

```bash
python -m rankdiff labels.jsonl before.jsonl after.jsonl -k 5 --html review.html --fail-on lost
```

- 重复命中保留原始排名。缺失、数值型或非法文档 ID 会触发错误，并指出所在名次。
- 输出只包含问题 ID 和文档 ID。对外分享前请检查 ID 是否敏感。
- 空批次、重复问题 ID 和已存在的输出文件都会被拒绝。请事先创建父目录，每次写入使用新文件名。
