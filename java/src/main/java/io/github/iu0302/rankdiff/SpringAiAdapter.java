package io.github.iu0302.rankdiff;

import java.util.List;
import org.springframework.ai.document.Document;

/** Maps ordered Spring AI search results to stable parent document IDs. */
public record SpringAiAdapter(String idKey) {
    public SpringAiAdapter {
        if (idKey == null || idKey.isBlank()) {
            throw new IllegalArgumentException("Specify the document ID metadata key");
        }
    }

    public Ranking ranking(String queryId, List<Document> documents) {
        return Ranking.capture(queryId, documents,
                doc -> Ranking.metadataId(doc.getMetadata().get(idKey)));
    }
}
