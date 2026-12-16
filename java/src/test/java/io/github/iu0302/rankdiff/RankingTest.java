package io.github.iu0302.rankdiff;

import static org.junit.jupiter.api.Assertions.*;

import java.io.IOException;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class RankingTest {
    @TempDir Path folder;

    @Test
    void capturesOnlyTheMappedIdInRankOrder() {
        record Match(String source, String secretText) {}
        List<Match> hits = List.of(new Match("a", "private"), new Match("a", "different"));
        assertEquals("{\"id\":\"q\",\"results\":[\"a\",\"a\"]}",
                Ranking.capture("q", hits, Match::source).toJson());
    }

    @Test
    void writesEscapedUtf8AndAnEmptyRow() throws IOException {
        Path path = folder.resolve("run.jsonl");
        Ranking.write(path, List.of(new Ranking("备份", List.of("a\\b", "say \"hi\"")),
                new Ranking("miss", List.of())));
        assertEquals("{\"id\":\"备份\",\"results\":[\"a\\\\b\",\"say \\\"hi\\\"\"]}\n"
                + "{\"id\":\"miss\",\"results\":[]}\n", Files.readString(path));
    }

    @Test
    void changingTheListCannotChangeCapturedRanks() {
        var ids = new ArrayList<>(List.of("a"));
        var row = new Ranking("q", ids);
        ids.clear();
        assertEquals(List.of("a"), row.results());
        assertThrows(UnsupportedOperationException.class, () -> row.results().clear());
    }

    @Test
    void rejectsInvalidIdsBeforeWriting() {
        for (String invalid : List.of("", " trailing ", "a\tb", "line\nbreak", "\u200B", "\uD800")) {
            assertThrows(IllegalArgumentException.class, () -> new Ranking(invalid, List.of()));
            assertThrows(IllegalArgumentException.class, () -> new Ranking("q", List.of(invalid)));
        }
    }

    @Test
    void validatesTheFullRunBeforeCreatingAnOutput() {
        Path path = folder.resolve("out");
        var row = new Ranking("q", List.of());
        assertThrows(IllegalArgumentException.class, () -> Ranking.write(path, List.of(row, row)));
        assertThrows(IllegalArgumentException.class, () -> Ranking.write(path, List.of()));
        assertFalse(Files.exists(path));
    }

    @Test
    void refusesToOverwriteAnExistingFile() throws IOException {
        Path path = Files.writeString(folder.resolve("out"), "keep");
        assertThrows(FileAlreadyExistsException.class,
                () -> Ranking.write(path, List.of(new Ranking("q", List.of()))));
        assertEquals("keep", Files.readString(path));
    }
}
