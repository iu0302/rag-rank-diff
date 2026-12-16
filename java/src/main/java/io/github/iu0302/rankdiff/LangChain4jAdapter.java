package io.github.iu0302.rankdiff;

import dev.langchain4j.rag.content.Content;
import java.util.List;

/** Reads IDs from text segment metadata, preserving the ContentRetriever's order. */
public record LangChain4jAdapter(String idKey) {
    public LangChain4jAdapter {
        if (idKey == null || idKey.isBlank()) {
            throw new IllegalArgumentException("Specify the document ID metadata key");
        }
    }

    public Ranking ranking(String queryId, List<Content> contents) {
        return Ranking.capture(queryId, contents, content ->
                Ranking.metadataId(content.textSegment().metadata().toMap().get(idKey)));
    }
}
