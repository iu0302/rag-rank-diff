# Rankdiff for Java

[中文指南](README.zh-CN.md) · [Report demo](https://iu0302.github.io/rag-rank-diff/) · [Download the JAR](https://github.com/iu0302/rag-rank-diff/releases/download/v0.4.0/rankdiff-java-0.4.0.jar)

Capture ordered document IDs from your existing retrieval code, then compare two runs with the [Python CLI](../README.md). The Java module does no retrieval, model calls or background logging. The application decides which results to export.

## Try it from the repository root

Use JDK 17+, Maven 3.9+ and Python 3.10+. These commands use synthetic hits wrapped in real framework objects. No database or provider key is needed. Maven downloads dependencies on the first build.

```bash
mvn -f java/pom.xml clean verify "-Drankdiff.demoDir=target/demo"
python -m rankdiff examples/labels.jsonl java/target/demo/spring.jsonl java/target/demo/langchain4j.jsonl -k 2 --html java/target/demo/review.html
```

Open `java/target/demo/review.html` and expand **backup**. The same guide occupies two slots, pushing **storage** from rank 1 to rank 3. These samples illustrate a regression, not a benchmark of the frameworks. See the [fixture and both adapters](src/test/java/io/github/iu0302/rankdiff/AdapterTest.java).

To try the JAR with only the JDK on your classpath, use the [plain Java example](examples/ExportRun.java).

```bash
java -cp "java/target/*" java/examples/ExportRun.java candidate-run.jsonl
python -m rankdiff examples/labels.jsonl examples/baseline.jsonl candidate-run.jsonl -k 2
```

## Add it to an application

Run `mvn -f java/pom.xml install` from the repository root to install the artifact locally. These coordinates are for your local Maven repository. The project has not been published to Maven Central.

```xml
<dependency>
  <groupId>io.github.iu0302</groupId>
  <artifactId>rankdiff-java</artifactId>
  <version>0.4.0</version>
</dependency>
```

Keep your existing framework dependencies. They are optional in this POM. The plain `Ranking` class has no third-party dependencies. The [CI matrix](../.github/workflows/ci.yml) pairs Boot 3.5.16 with Spring AI 1.1.8 and Boot 4.2.0 with Spring AI 2.1.0. Both use LangChain4j Core 1.25.0.

## Capture your own results

At ingestion, put the same **string** parent ID, such as `storage`, in the metadata of every chunk from that document. Use that ID in the relevance labels. Generated chunk IDs can change on a reindex. If the two systems use different IDs, supply a mapping function with `Ranking.capture`.

### Spring AI

Given a `List<org.springframework.ai.document.Document> documents` in retrieval order, read its [document metadata](https://docs.spring.io/spring-ai/docs/current/api/org/springframework/ai/document/Document.html).

```java
import io.github.iu0302.rankdiff.SpringAiAdapter;

// In your retrieval method
var adapter = new SpringAiAdapter("document_id");
var row = adapter.ranking("backup", documents);
```

### LangChain4j

Given a `List<dev.langchain4j.rag.content.Content> contents`, the adapter reads the metadata on each [text segment](https://docs.langchain4j.dev/apidocs/dev/langchain4j/rag/content/Content.html).

```java
import io.github.iu0302.rankdiff.LangChain4jAdapter;

// In your retrieval method
var adapter = new LangChain4jAdapter("document_id");
var row = adapter.ranking("backup", contents);
```

### Spring Boot

Enable automatic bean registration in `application.properties`.

```properties
rankdiff.enabled=true
rankdiff.id-key=document_id
```

Inject the corresponding adapter through your constructor. Only adapters with their framework on the classpath are registered. Custom beans take precedence. Outside Boot, create the adapter directly as above.

### Save a batch

Collect one `Ranking` per unique query ID, including misses. Write all rows once after the batch completes.

```java
import io.github.iu0302.rankdiff.Ranking;
import java.nio.file.Path;
import java.util.List;

// Inside a method that handles IOException
Ranking.write(Path.of("before.jsonl"), List.of(row, new Ranking("no-hit", List.of())));
```

Repeat with the same queries after the retrieval change, writing to a new path. Supply a labels file with exactly the same query IDs. See the [input format and CI gates](../README.md#connect-your-retriever).

```bash
python -m rankdiff labels.jsonl before.jsonl after.jsonl -k 5 --html review.html --fail-on lost
```

- Repeated IDs consume slots. Empty results are valid. A missing, numeric or invalid ID stops capture and identifies the rank.
- Only the query ID and ranked IDs are written. Keep sensitive identifiers out of shared reports.
- Empty batches, duplicate query IDs and existing output files are rejected. Create the parent directory first. Use a fresh path for every run.
