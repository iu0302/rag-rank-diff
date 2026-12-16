package io.github.iu0302.rankdiff;

import static org.junit.jupiter.api.Assertions.*;

import dev.langchain4j.data.document.Metadata;
import dev.langchain4j.data.segment.TextSegment;
import dev.langchain4j.rag.content.Content;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.ai.document.Document;

class AdapterTest {
    private final SpringAiAdapter spring = new SpringAiAdapter("source_id");
    private final LangChain4jAdapter lang = new LangChain4jAdapter("source_id");

    private Document doc(String id) {
        return new Document("private chunk", Map.of("source_id", id));
    }

    private Content hit(String id) {
        return Content.from(TextSegment.from("private chunk", Metadata.from("source_id", id)));
    }

    @Test
    void rejectsMissingMetadataInsteadOfSilentlyUsingChunkIds() {
        var error = assertThrows(IllegalArgumentException.class, () ->
                spring.ranking("q", List.of(doc("one"), new Document("unknown"))));
        assertTrue(error.getMessage().contains("rank 2"));
        assertThrows(IllegalArgumentException.class, () ->
                lang.ranking("q", List.of(Content.from("unknown"))));
    }

    @Test
    void numericMetadataNeedsAnExplicitMapping() {
        var doc = new Document("x", Map.of("source_id", 42));
        var hit = Content.from(TextSegment.from("x", Metadata.from(Map.of("source_id", 42))));
        assertThrows(IllegalArgumentException.class, () -> spring.ranking("q", List.of(doc)));
        assertThrows(IllegalArgumentException.class, () -> lang.ranking("q", List.of(hit)));
    }

    @Test
    void exportExample() throws IOException {
        // Synthetic hits reproduce the existing CLI example. No retrieval or model calls.
        var before = List.of(
                spring.ranking("backup", List.of(doc("storage"), doc("backup-guide"))),
                spring.ranking("reset-password", List.of(doc("login"), doc("billing"), doc("accounts"))),
                spring.ranking("stream", List.of()));
        var after = List.of(
                lang.ranking("stream", List.of(hit("sse"), hit("api"))),
                lang.ranking("backup", List.of(hit("backup-guide"), hit("backup-guide"), hit("storage"))),
                lang.ranking("reset-password", List.of(hit("accounts"), hit("login"))));
        assertEquals(List.of("storage", "backup-guide"), before.get(0).results());
        assertTrue(before.get(2).results().isEmpty());
        assertEquals(List.of("backup-guide", "backup-guide", "storage"), after.get(1).results());
        String demo = System.getProperty("rankdiff.demoDir");
        if (demo != null) {
            Path directory = Files.createDirectories(Path.of(demo));
            Ranking.write(directory.resolve("spring.jsonl"), before);
            Ranking.write(directory.resolve("langchain4j.jsonl"), after);
        }
    }
}
