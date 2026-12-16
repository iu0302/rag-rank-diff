package io.github.iu0302.rankdiff;

import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.function.Function;
import java.util.stream.Collectors;

/** One query ID and the document ID at each rank. Duplicate hits occupy slots. */
public record Ranking(String id, List<String> results) {
    public Ranking {
        checkId(id, "query ID");
        results = new ArrayList<>(results);
        for (int i = 0; i < results.size(); i++) {
            checkId(results.get(i), "document ID at rank " + (i + 1));
        }
        results = List.copyOf(results);
    }

    /** Capture an ordered list from any retriever, without retaining the hits. */
    public static <T> Ranking capture(String id, List<T> hits, Function<? super T, String> extract) {
        return new Ranking(id, hits.stream().map(extract).toList());
    }

    static String metadataId(Object value) {
        return value instanceof String text ? text : null;
    }

    private static void checkId(String value, String field) {
        if (value == null || value.isEmpty() || value.startsWith(" ") || value.endsWith(" ")
                || !value.codePoints().allMatch(Ranking::printable)) {
            throw new IllegalArgumentException("Invalid or missing " + field
                    + ". Use a nonempty printable string without surrounding whitespace.");
        }
    }

    // Match the Python reader's printable identifiers, including ordinary internal spaces.
    private static boolean printable(int cp) {
        return switch (Character.getType(cp)) {
            case Character.SPACE_SEPARATOR -> cp == ' ';
            case Character.CONTROL, Character.FORMAT, Character.LINE_SEPARATOR,
                    Character.PARAGRAPH_SEPARATOR, Character.SURROGATE, Character.PRIVATE_USE,
                    Character.UNASSIGNED -> false;
            default -> true;
        };
    }

    // Control characters and unpaired surrogates are rejected in the constructor.
    private static String quote(String value) {
        return "\"" + value.replace("\\", "\\\\").replace("\"", "\\\"") + "\"";
    }

    public String toJson() {
        String ids = results.stream().map(Ranking::quote).collect(Collectors.joining(","));
        return "{\"id\":" + quote(id) + ",\"results\":[" + ids + "]}";
    }

    /** Write a new UTF-8 JSONL run. Validate the complete batch before opening the file. */
    public static void write(Path output, List<Ranking> rows) throws IOException {
        List<Ranking> snapshot = List.copyOf(rows);
        if (snapshot.isEmpty()) {
            throw new IllegalArgumentException("A run must contain at least one query");
        }
        var seen = new HashSet<String>();
        for (Ranking row : snapshot) {
            if (!seen.add(row.id())) {
                throw new IllegalArgumentException("Duplicate query ID: " + row.id());
            }
        }
        try (BufferedWriter writer = Files.newBufferedWriter(
                output, StandardCharsets.UTF_8, StandardOpenOption.CREATE_NEW)) {
            for (Ranking row : snapshot) {
                writer.write(row.toJson());
                writer.write('\n');
            }
        }
    }
}
